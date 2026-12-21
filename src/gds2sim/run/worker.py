########################################################################
#
# Copyright 2025 Volker Muehlhaus and IHP PDK Authors
#
# Licensed under the GNU General Public License, Version 3.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#    https://www.gnu.org/licenses/gpl-3.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
########################################################################
"""The worker of a run: a process of its own that goes through the steps of the record in a folder.

    python -m gds2sim.run.worker <folder>

Started by job.start(). A step runs on the target of the run, a 'python' step always here. The worker writes the log
of all steps into one file, keeps the record up to date, and looks for the stop file. It knows no simulator.
"""

import getpass
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import time
import traceback

from . import job as jobs
from . import shell
from .plan import step_file
from .targets import RunError, ServerLost

KEY_COPY, KEY_DATE = "cal.key", "cal.date"      # in the result folder of a step with a key: what was solved, and when
NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
RETRY = 30              # seconds until the next try when a server doesn't answer
DOWNLOAD_TRIES = 10     # of copying the results back
GONE_AFTER = 120        # seconds without a process and without an exit code: the step on a server is gone


def duration (seconds):
    seconds = int(round(seconds))
    hours, minutes, seconds = seconds // 3600, seconds % 3600 // 60, seconds % 60
    return f"{hours} h {minutes:02d} min" if hours else f"{minutes} min {seconds:02d} s" if minutes else f"{seconds} s"


def user_name ():
    try:
        return getpass.getuser()
    except (KeyError, OSError, ImportError):
        return os.environ.get("USER") or "user"


def tree_memory_gb (pid):
    """Memory of a process of this computer with all that it started, None if it can't be measured"""
    try:
        if sys.platform == "win32":
            command = [shell.program("powershell"), "-NoProfile", "-NonInteractive", "-Command",
                       "Get-CimInstance Win32_Process | ForEach-Object { \"$($_.ProcessId) $($_.ParentProcessId) "
                       "$($_.WorkingSetSize)\" }"]
            text = subprocess.run(command, capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL,
                                  creationflags=subprocess.CREATE_NO_WINDOW).stdout
            unit = 1.0
        else:
            text = subprocess.run([shell.program("ps"), "-eo", "pid=,ppid=,rss="], capture_output=True, text=True, timeout=30).stdout
            unit = 1024.0
    except (OSError, subprocess.SubprocessError):
        return None
    children, memory = {}, {}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) == 3 and all(part.isdigit() for part in parts):
            children.setdefault(int(parts[1]), []).append(int(parts[0]))
            memory[int(parts[0])] = int(parts[2]) * unit
    if pid not in memory:
        return None
    total, todo, seen = 0.0, [pid], set()
    while todo:
        current = todo.pop()
        if current in seen:
            continue
        seen.add(current)
        total += memory.get(current, 0.0)
        todo += children.get(current, [])
    return round(total / 1e9, 2)


def kill_tree (pid):
    """End a process of this computer that a step started, with all that it started"""
    if sys.platform == "win32":
        subprocess.run([shell.program("taskkill"), "/T", "/F", "/PID", str(pid)], capture_output=True,
                       stdin=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
        return
    for sign in (signal.SIGTERM, signal.SIGKILL):       # the step is the leader of a process group of its own
        try:
            os.killpg(pid, sign)
        except (ProcessLookupError, PermissionError):
            return
        for wait in range(25):
            time.sleep(0.2)
            if not jobs.alive(pid):
                return


class Worker:

    def __init__ (self, folder):
        self.folder = os.path.abspath(folder)
        self.record = jobs.read_record(self.folder)
        self.target = jobs.target_of(self.record)
        self.log = open(os.path.join(self.folder, jobs.LOG), "ab")
        self.stop_seen = False
        self.over_limit = False

    # ---------- small things ----------

    def say (self, text):
        self.log.write(f"{jobs.RUN_LINE} {text}\n".encode("utf-8"))
        self.log.flush()

    def save (self):
        jobs.write_record(self.record)

    def stop_asked (self):
        if not self.stop_seen and os.path.exists(os.path.join(self.folder, jobs.STOP)):
            self.stop_seen = True
            self.say("Stop requested.")
        return self.stop_seen or self.over_limit

    def pause (self, seconds):
        """Wait, but not longer than until the designer asks for a stop"""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.stop_asked()
            if self.stop_seen:
                return
            time.sleep(0.5)

    def note_memory (self, memory):
        """Keep the memory of the running step in the record. True: it is over the limit of the run."""
        if memory is None:
            return False
        self.record["memory_gb"] = memory
        self.record["peak_memory_gb"] = max(memory, self.record.get("peak_memory_gb") or 0)
        self.save()
        limit = self.record.get("memory_limit_gb")
        if limit and memory > limit and not self.over_limit:
            self.over_limit = True
            self.say(f"The step uses {memory:g} GB, more than the limit of {limit:g} GB: it is stopped.")
        return self.over_limit

    def path (self, *names):
        return os.path.join(self.folder, *names)

    # ---------- a result that is still good ----------

    def reusable (self, step):
        if not step["key"] or not step["result_of"]:
            return False
        try:
            with open(self.path(step["key"]), "rb") as f, open(self.path(step["result_of"], KEY_COPY), "rb") as g:
                same = f.read() == g.read()
        except OSError:
            return False
        return same and all(os.path.exists(self.path(name)) for name in step["makes"])

    def keep_key (self, step):
        if step["key"] and step["result_of"] and os.path.isdir(self.path(step["result_of"])):
            shutil.copyfile(self.path(step["key"]), self.path(step["result_of"], KEY_COPY))
            with open(self.path(step["result_of"], KEY_DATE), "w", encoding="utf-8") as f:
                f.write(time.strftime("%Y-%m-%d %H:%M:%S") + "\n")

    def solved_on (self, step):
        try:
            with open(self.path(step["result_of"], KEY_DATE), encoding="utf-8") as f:
                return f.read().strip()
        except OSError:
            return "earlier"

    # ---------- a step on this computer: directly, or through bash (WSL, Linux) ----------

    def step_here (self, index, step):
        from .plan import Step
        native = step["program"] == "python" or not self.target.bash
        as_step = Step(**{name: step[name] for name in jobs.STEP_FIELDS})
        session = step_file(index, "session")
        if native:
            command = self.target.command(as_step)
            found = shutil.which(command[0])
            if found is None:
                self.say(f"{command[0]} was not found on this computer.")
                return 127
            command[0] = found
        else:
            script = step_file(index, "sh")
            with open(self.path(script), "w", encoding="utf-8", newline="\n") as f:
                f.write(shell.wrapper(self.record["id"], self.target.command(as_step), session))
            command = shell.bash_here(self.target, ["-l", script], cwd=self.folder)
        options = {"cwd": self.folder, "stdin": subprocess.DEVNULL, "stdout": self.log, "stderr": subprocess.STDOUT,
                   "env": dict(os.environ, **{shell.RUN_ENV: self.record["id"]})}
        if sys.platform == "win32":
            options["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
        else:
            options["start_new_session"] = True
        self.log.flush()
        try:
            process = subprocess.Popen(command, **options)
        except OSError as e:
            self.say(f"{command[0]} could not be started: {e}")
            return 127
        step["pid"], step["pid_mark"], step["native"] = process.pid, jobs.process_mark(process.pid), native
        self.save()
        killed, last_memory = False, time.monotonic()
        while process.poll() is None:
            time.sleep(0.2)
            if time.monotonic() - last_memory > self.record["memory_interval"]:
                last_memory = time.monotonic()
                self.note_memory(self.memory_here(process.pid, native, session))
            if self.stop_asked() and not killed:
                killed = True
                self.kill_here(process, native, session)
        if not native:
            # the script and the session number of the step were for starting, measuring and stopping it
            for name in (script, session):
                try:
                    os.remove(self.path(name))
                except OSError:
                    pass
            if process.returncode == 127 and not killed:
                self.say_if_not_found(as_step)
        return process.returncode

    def say_if_not_found (self, step):
        """Exit code 127 of bash: a command was not found. If it was the program of the step, say so as on Windows,
        not only in the words of bash (which can be another language)."""
        program = self.target.program_of(step)
        try:
            found = shell.programs_found(self.target, [program])[program]
        except RunError:
            return
        if not found:
            where = "in WSL" if self.target.type == "wsl" else "on this computer"
            self.say(f"{program} was not found {where}.")

    def bash_folder (self):
        return shell.wsl_path(self.folder) if self.target.type == "wsl" else self.folder

    def memory_here (self, pid, native, session):
        if native:
            return tree_memory_gb(pid)
        try:
            text = shell.run_script(self.target, f"cd {shlex.quote(self.bash_folder())} || exit 0\n"
                                    + shell.memory_script(self.record["id"], session), timeout=60)
        except RunError:
            return None
        return shell.memory_gb(shell.sections(text).get("memory", []))

    def kill_here (self, process, native, session):
        if not native:
            try:
                shell.run_script(self.target, f"cd {shlex.quote(self.bash_folder())} || exit 0\n"
                                 + shell.kill_script(self.record["id"], session), timeout=60)
            except RunError as e:
                self.say(str(e))
        if process.poll() is None:
            kill_tree(process.pid)

    # ---------- a step on a server ----------

    def remote_names (self, index):
        return {kind: step_file(index, kind) for kind in ("sh", "log", "exit", "session")}

    def upload (self):
        """Copy what all steps on the server read, and a script for each of them, into a new folder there"""
        from .plan import Step
        record = self.record
        user = NAME_RE.sub("_", user_name()) or "user"
        project = NAME_RE.sub("_", os.path.basename(os.path.dirname(os.path.dirname(self.folder)))) or "project"
        model = NAME_RE.sub("_", os.path.basename(self.folder).removesuffix("_data")) or "model"
        record["remote_dir"] = f"{self.target.remote_dir}/{user}/{project}/{model}_{record['id']}"
        names, scripts = [], {}
        for index, step in enumerate(record["steps"]):
            if step["program"] == "python" or step["state"] not in ("waiting", "running") or self.reusable(step):
                continue
            names += [name for name in step["needs"] if name not in names]
            files = self.remote_names(index)
            command = self.target.command(Step(**{name: step[name] for name in jobs.STEP_FIELDS}))
            scripts[files["sh"]] = shell.wrapper(record["id"], command, files["session"], files["log"], files["exit"])
        missing = [name for name in names if not os.path.exists(self.path(name))]
        if missing:
            raise RunError(f"Not in {self.folder}: {', '.join(missing)}. Build the model first.")
        self.say(f"Copying the model to {self.target.host}:{record['remote_dir']}")
        shell.upload(self.target, record["remote_dir"], self.folder, names, scripts)
        self.save()

    def poll_remote (self, index, offset):
        """(exit code or None, memory, new bytes of the log, has it started) of a step on the server. None: the folder of
        the run is no longer there."""
        files = self.remote_names(index)
        remote = shlex.quote(self.record["remote_dir"])
        script = (f'cd {remote} 2>/dev/null || {{ echo "@@missing"; exit 0; }}\n'
                  f'echo "@@exit"\ncat {files["exit"]} 2>/dev/null\n'
                  f'echo "@@started"\n[ -e {files["log"]} ] && echo yes\n'
                  + shell.memory_script(self.record["id"], files["session"])
                  + f'echo "@@log"\ntail -c +{offset + 1} {files["log"]} 2>/dev/null | head -c 4000000\n')
        data = shell.run_script(self.target, script, as_bytes=True)
        head, mark, new = data.partition(b"@@log\n")
        found = shell.sections(head.decode("utf-8", "replace"))
        if "missing" in found:
            return None
        code = "".join(found.get("exit", [])).strip()
        return ((int(code) if code.lstrip("-").isdigit() else None), shell.memory_gb(found.get("memory", [])), new,
                bool(found.get("started")))

    def step_on_server (self, index, step):
        record, files = self.record, self.remote_names(index)
        if not record.get("remote_dir"):
            self.upload()
        remote = shlex.quote(record["remote_dir"])
        if not step.get("remote_started"):
            # setsid -f: with 'setsid ... &' instead, ssh only returns when the run has ended
            shell.run_script(self.target, f"cd {remote} && setsid -f nohup bash -l {files['sh']} > /dev/null 2>&1 "
                                          "< /dev/null\n")
            step["remote_started"], step["log_offset"] = True, 0
            self.save()
        else:
            self.say(f"Following the step on {self.target.host} again.")
        killed, lost, interval, begin, last_seen = None, False, 1.0, time.monotonic(), time.monotonic()
        while True:
            try:
                found = self.poll_remote(index, step["log_offset"])
                if killed is None and self.stop_asked():
                    shell.run_script(self.target, f"cd {remote} || exit 0\n"
                                     + shell.kill_script(record["id"], files["session"]))
                    killed = time.monotonic()
            except RunError as e:
                if killed is not None:
                    code = -1       # its processes were ended before the connection was lost
                    break
                if self.stop_seen:
                    raise ServerLost(f"{e} The step could not be stopped, it can still go on there. Stop the run again "
                                     "when the server answers, or resume it.") from None
                if not lost:
                    self.say(f"{e} Trying again every {RETRY} s; the step goes on there.")
                    lost = True
                self.pause(RETRY)
                last_seen = time.monotonic()
                continue
            lost = False
            if found is None:
                raise RunError(f"The folder {record['remote_dir']} is not on {self.target.host} any more.")
            code, memory, new, started = found
            if new:
                self.log.write(new)
                self.log.flush()
                step["log_offset"] += len(new)
                self.save()
            if code is not None and not new:
                break
            if not started and time.monotonic() - begin > 30:
                raise RunError(f"The step did not start on {self.target.host}: no {files['log']} in "
                               f"{record['remote_dir']}.")
            if killed is not None and time.monotonic() - killed > 30:
                code = -1       # its processes are ended, but the script there wrote no exit code
                break
            if memory is not None or new:
                last_seen = time.monotonic()
            elif code is None and killed is None and time.monotonic() - last_seen > GONE_AFTER:
                self.say(f"The processes of the step are no longer on {self.target.host}, and it left no exit code. Was "
                         "the server restarted?")
                code = -1
                break
            self.note_memory(memory)
            time.sleep(interval)
            interval = min(interval * 1.3, 5.0)
        names = [name.replace("\\", "/") for name in step["results"] or step["makes"]]
        if names:
            leave_out = [] if record.get("fields") else step["large"]
            copied = self.copy_back(names, leave_out)
            if copied is not None:
                self.say(f"{len(copied)} result files copied back from {self.target.host}"
                         + (f" (without {', '.join(leave_out)})" if leave_out else "") + ".")
        return code

    def copy_back (self, names, leave_out):
        """The results from the server. A solver that ran for hours must not fail because the network is gone for a
        moment: it is tried again, and then the run can be resumed. A stopped run goes on without them: None."""
        for number in range(1, DOWNLOAD_TRIES + 1):
            stopped = self.stop_seen or self.over_limit
            try:
                return shell.download(self.target, self.record["remote_dir"], self.folder, names, leave_out)
            except (RunError, OSError) as e:
                where = f"The results are on {self.target.host} in {self.record['remote_dir']}."
                if stopped:
                    self.say(f"{e} {where}")
                    return None
                if number == DOWNLOAD_TRIES or self.stop_asked():
                    raise ServerLost(f"{e} {where} Resume the run to copy them.") from None
                self.say(f"{e} {where} Trying again in {RETRY} s.")
                self.pause(RETRY)
                if self.stop_asked():
                    raise ServerLost(f"{e} {where} Resume the run to copy them.") from None

    # ---------- the plan ----------

    def run (self):
        record = self.record
        record.update(worker_pid=os.getpid(), worker_mark=jobs.process_mark(os.getpid()), state="running")
        self.save()
        steps = record["steps"]
        self.say(f"Run {record['id']} on target '{self.target.name}', {time.strftime('%Y-%m-%d %H:%M:%S')}. "
                 "The run goes on when the program that shows this log is closed.")
        failed = any(step["state"] in ("failed", "stopped") for step in steps)
        for index, step in enumerate(steps):
            if step["state"] in ("done", "reused", "skipped", "failed", "stopped"):
                continue
            record["step"] = index
            self.say(jobs.step_line(index + 1, len(steps), step["label"]))
            if failed and not step["also_after_failure"]:
                step["state"] = "skipped"
                self.say("left out, because an earlier step did not finish")
                self.save()
                continue
            if self.reusable(step):
                step["state"] = "reused"
                self.say(f"reused, solved {self.solved_on(step)}")
                self.save()
                continue
            if failed:
                # a stop ends one step: what runs also after a failure (results of what is there) is not stopped by it
                if os.path.exists(self.path(jobs.STOP)):
                    os.remove(self.path(jobs.STOP))
                self.stop_seen = self.over_limit = False
            elif self.stop_asked():
                step["state"], record["message"], failed = "stopped", "Stopped.", True
                self.save()
                continue
            step.update(state="running", started=jobs.now())
            self.save()
            begin = time.monotonic()
            on_server = self.target.type == "ssh" and step["program"] != "python"
            code = self.step_on_server(index, step) if on_server else self.step_here(index, step)
            missing = [name for name in step["makes"] if not os.path.exists(self.path(name))] if code == 0 else []
            step.update(exit_code=code, ended=jobs.now())
            record.pop("memory_gb", None)
            if self.stop_seen or self.over_limit:
                step["state"] = "stopped"
                record["message"] = ("Stopped: more memory than the limit." if self.over_limit else "Stopped.")
                failed = True
            elif code != 0 or missing:
                step["state"] = "failed"
                record["message"] = (f"{step['label']}: {', '.join(missing)} was not written." if missing else
                                     f"{step['label']} ended with exit code {code}.")
                failed = True
            else:
                step["state"] = "done"
                self.keep_key(step)
            self.say(f"{step['label']}: {step['state']} after {duration(time.monotonic() - begin)}"
                     + ("" if step["state"] == "done" else f", exit code {code}"))
            self.save()
        states = [step["state"] for step in steps]
        record["state"] = "stopped" if "stopped" in states else "failed" if "failed" in states else "finished"
        record["ended"] = jobs.now()
        self.say(f"Run {record['id']} {record['state']}.")
        self.save()

    def main (self):
        try:
            self.run()
        except ServerLost as e:
            # the step keeps its state "running": without a worker the run counts as interrupted, so that it can be
            # resumed, or stopped when the server answers again
            self.say(str(e))
            self.say(f"Run {self.record['id']} is interrupted.")
            self.record["message"] = str(e)
            self.save()
        except Exception as e:      # the record must say that the run is over, whatever happened
            self.say(str(e) if isinstance(e, RunError) else traceback.format_exc())
            for step in self.record["steps"]:
                if step["state"] == "running":
                    step["state"] = "failed"
            self.record.update(state="failed", ended=jobs.now(), message=str(e))
            self.save()
        finally:
            if os.path.exists(self.path(jobs.STOP)):
                os.remove(self.path(jobs.STOP))
            self.log.close()


if __name__ == "__main__":
    Worker(sys.argv[1]).main()
