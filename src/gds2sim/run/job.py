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
"""A run: the steps of a run plan on a target, started, followed and stopped.

    job = run.start(simulator.run_plan(built), "wsl")
    job.status()        # state, step, memory
    job.log(position)   # the new lines of the log
    job.stop()

start() writes the record of the run into the folder of the model (gds2sim_run/status.json) and starts a worker, a
process of its own that goes through the steps (worker.py). The run goes on when the program that started it ends, and
every program finds it again by the folder of the model: find(folder). The log of all steps is one file there,
gds2sim_run/log.txt, also when a step runs on a server.

going() lists the runs of this user that have not ended, for a program that doesn't know their folders: each start
leaves a small file with the folder of its model in ~/.gds2sim/runs (or in the folder that GDS2SIM_RUNS names).
"""

import contextlib
import datetime
import errno
import json
import os
import re
import shlex
import subprocess
import sys
import time
import uuid

from . import shell
from .plan import RUN_FOLDER, step_file
from .targets import RunError, Target, get_target

# in the folder of the model
JOB_FILE = os.path.join(RUN_FOLDER, "status.json")
LOG = os.path.join(RUN_FOLDER, "log.txt")
STOP = os.path.join(RUN_FOLDER, "stop")        # there while a stop is asked for
LOCK = os.path.join(RUN_FOLDER, "start.lock")  # only one program at a time starts a run, see only_one()
GOING = ("waiting", "running")      # the other states of a run: finished, failed, stopped, and interrupted (below)
RUN_LINE = "[gds2sim]"      # in front of the lines of the log that are not from a program of the plan
RUNS_ENV = "GDS2SIM_RUNS"
DEFAULT_RUNS_FOLDER = os.path.join("~", ".gds2sim", "runs")
NOT_ENDED = GOING + ("interrupted",)
IF_BUSY = ("start", "refuse")
STEP_LINE_RE = re.compile(r"^\[gds2sim\] Step (\d+) of (\d+): (.*?)\s*$")
STEP_FIELDS = ("label", "program", "arguments", "folder", "makes", "processes", "key", "result_of", "needs", "results", "large",
               "also_after_failure")


def step_line (number, count, label):
    """The line of the log that starts a step"""
    return f"Step {number} of {count}: {label}"


def step_of_line (line):
    """The label of the step that a line of the log starts, None for other lines"""
    match = STEP_LINE_RE.match(line)
    return match[3] if match else None


def now ():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def read_record (folder):
    for attempt in range(20):
        try:
            with open(os.path.join(folder, JOB_FILE), encoding="utf-8") as f:
                return json.load(f)
        except PermissionError:      # Windows: the worker replaces it just now
            if sys.platform != "win32" or attempt == 19:
                raise
            time.sleep(0.05)


def write_record (record):
    """Replace the record in one move, so that a reader never sees half of it"""
    path = os.path.join(record["folder"], JOB_FILE)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".new", "w", encoding="utf-8") as f:
        json.dump(record, f, indent=1)
    for attempt in range(20):
        try:
            os.replace(path + ".new", path)
            return
        except PermissionError:      # Windows: another program reads it just now
            time.sleep(0.05)
    os.replace(path + ".new", path)


@contextlib.contextmanager
def only_one (folder, timeout=10):
    """Only one program at a time is inside this block for a folder, so that two that start a run at the same moment
    don't both find that none is going on. The system gives the lock free when a program ends, also after a crash; the
    empty file stays. On a drive that has no locks, the block runs without one."""
    path = os.path.join(folder, LOCK)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    end = time.monotonic() + timeout
    with open(path, "a+b") as f:
        while True:
            try:
                _lock(f)
                break
            except OSError as error:
                if error.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                    break
                if time.monotonic() > end:
                    raise RunError(f"Another program is starting a run in {folder} just now.") from None
                time.sleep(0.05)
        yield       # closing the file gives the lock free


def _lock (f):
    """Lock an open file, or raise OSError if another program has it"""
    if sys.platform == "win32":
        import msvcrt
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)


def alive (pid):
    """Is there a process with this number that still runs? On Linux, a process that has ended stays in the list
    until the program that started it asks for its exit code (a "zombie"): that one counts as gone, so that a worker
    that died while setupSim, which started it, is still open shows the run as interrupted."""
    if not pid:
        return False
    if sys.platform == "win32":
        import ctypes
        handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, int(pid))    # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        code = ctypes.c_ulong()
        ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
        ctypes.windll.kernel32.CloseHandle(handle)
        return code.value == 259        # STILL_ACTIVE
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return not _ended(pid)


def _ended (pid):
    """Has the process ended and only waits for the program that started it? Linux only; elsewhere False."""
    try:
        with open(f"/proc/{int(pid)}/stat", encoding="utf-8", errors="replace") as f:
            # the state is the first field after the name, which can have spaces and brackets
            return f.read().rpartition(")")[2].split()[0] == "Z"
    except (OSError, IndexError):
        return False


def process_mark (pid):
    """What tells a process from a later one with the same number: when it was started. None: there is no such
    process, or the system doesn't tell."""
    if not pid:
        return None
    if sys.platform == "win32":
        import ctypes
        kernel32 = ctypes.WinDLL("kernel32")
        kernel32.OpenProcess.restype = ctypes.c_void_p
        handle = ctypes.c_void_p(kernel32.OpenProcess(0x1000, False, int(pid)))     # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return None
        times = [ctypes.c_ulonglong() for _ in range(4)]        # created, ended, time in the kernel, time in the program
        found = kernel32.GetProcessTimes(handle, *(ctypes.byref(value) for value in times))
        kernel32.CloseHandle(handle)
        return str(times[0].value) if found else None
    try:
        with open(f"/proc/{int(pid)}/stat", encoding="utf-8", errors="replace") as f:
            # the fields after the name, which can have spaces and brackets: number 22 is the start, since the boot
            started = f.read().rpartition(")")[2].split()[19]
        with open("/proc/sys/kernel/random/boot_id", encoding="ascii") as f:
            return f"{started} {f.read().strip()}"
    except (OSError, IndexError):
        pass
    try:        # no /proc (macOS)
        text = subprocess.run([shell.program("ps"), "-o", "lstart=", "-p", str(int(pid))], capture_output=True, text=True,
                              timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    return " ".join(text.split()) or None


def still_there (pid, mark):
    """Is the process that had this number and this mark still there? Systems use the number of a process again, after
    a restart of the computer very soon: without a mark the answer is no, so that nobody else's process is ended."""
    return bool(mark) and alive(pid) and process_mark(pid) == mark


def worker_there (record):
    """Is the worker of a run still there?"""
    if record.get("worker_mark"):
        return still_there(record.get("worker_pid"), record["worker_mark"])
    return alive(record.get("worker_pid"))      # the system gave no mark


def target_of (record):
    return Target(**record["target"])


class Job:
    """The run of a folder. It holds no state of its own: every call reads the record in the folder."""

    def __init__ (self, folder):
        self.folder = os.path.abspath(folder)

    def status (self):
        """The record of the run. 'state' is waiting, running, finished, failed, stopped, or interrupted: the worker
        is gone before the end (the computer was switched off, or a server doesn't answer), and resume() goes on."""
        record = read_record(self.folder)
        if record["state"] in GOING and not worker_there(record) and not self._just_started(record):
            record["state"] = "interrupted"
        return record

    @staticmethod
    def _just_started (record):
        """the worker hasn't written its number yet"""
        started = datetime.datetime.fromisoformat(record["submitted"])
        return record["state"] == "waiting" and not record.get("worker_pid") \
            and (datetime.datetime.now().astimezone() - started).total_seconds() < 30

    @property
    def log_path (self):
        return os.path.join(self.folder, LOG)

    def log (self, position=0):
        """(text, position): the complete lines of the log from a position on, and where the next call goes on"""
        try:
            with open(self.log_path, "rb") as f:
                f.seek(position)
                data = f.read()
        except FileNotFoundError:
            return "", position
        end = data.rfind(b"\n") + 1
        return data[:end].decode("utf-8", "replace"), position + end

    def stop (self, wait=30):
        """End the run: the running step is ended, with all its processes. Returns the status."""
        record = self.status()
        if record["state"] in GOING:
            open(os.path.join(self.folder, STOP), "w").close()      # the worker looks for it
            return self.wait(wait)
        if record["state"] == "interrupted":
            # no worker: end what may still run, and say so in the record
            record = read_record(self.folder)
            self._end_step(record, also_on_server=True)
            for step in record["steps"]:
                if step["state"] == "running":
                    step["state"] = "stopped"
            record.update(state="stopped", ended=now(), message="Stopped.")
            write_record(record)
        return self.status()

    def _end_step (self, record, also_on_server):
        """End the processes of the step that ran when the worker was lost. They are found by the name of the run in
        their environment, or by number and start time: never by the number alone."""
        from .worker import kill_tree
        target = target_of(record)
        for index, step in enumerate(record["steps"]):
            if step["state"] != "running":
                continue
            if step.get("pid") and (step.get("native") or target.type != "ssh"):
                if not step.get("native"):
                    where = shell.wsl_path(self.folder) if target.type == "wsl" else self.folder
                    shell.run_script(target, f"cd {shlex.quote(where)} || exit 0\n"
                                     + shell.kill_script(record["id"], step_file(index, "session")))
                if still_there(step["pid"], step.get("pid_mark")):
                    kill_tree(step["pid"])
            elif also_on_server and target.type == "ssh" and step.get("remote_started"):
                shell.run_script(target, f"cd {shlex.quote(record['remote_dir'])} || exit 0\n"
                                 + shell.kill_script(record["id"], step_file(index, "session")))

    def wait (self, timeout=None, interval=0.3):
        """Wait until the run is over, at most timeout seconds. Returns the status."""
        end = None if timeout is None else time.monotonic() + timeout
        while True:
            record = self.status()
            if record["state"] not in GOING or (end is not None and time.monotonic() > end):
                return record
            time.sleep(interval)

    def resume (self):
        """Go on with an interrupted run: a step that runs on a server is followed again, the others start again."""
        with only_one(self.folder):
            record = self.status()
            if record["state"] != "interrupted":
                raise RunError(f"The run in {self.folder} is {record['state']}, not interrupted.")
            record = read_record(self.folder)
            self._end_step(record, also_on_server=False)        # a step on this computer starts again
            for step in record["steps"]:
                if step["state"] == "running" and not step.get("remote_started"):
                    step["state"] = "waiting"
            record["worker_pid"] = record["worker_mark"] = None
            record["submitted"] = now()
            record["state"], record["message"] = "waiting", ""
            if os.path.exists(os.path.join(self.folder, STOP)):     # asked for when the worker was gone already
                os.remove(os.path.join(self.folder, STOP))
            write_record(record)
        _remember(record)       # also a run that an earlier version started
        _start_worker(self.folder)
        return self


def find (folder):
    """The run of a folder, or None"""
    return Job(folder) if os.path.isfile(os.path.join(folder, JOB_FILE)) else None


# ------------------------------------------------------------------------------------- the runs that have not ended

def runs_folder ():
    return os.path.expanduser(os.environ.get(RUNS_ENV) or DEFAULT_RUNS_FOLDER)


def _remember (record):
    """Leave the folder of a run where going() finds it. A run starts without it too."""
    try:
        os.makedirs(runs_folder(), exist_ok=True)
        with open(os.path.join(runs_folder(), record["id"] + ".json"), "w", encoding="utf-8") as f:
            json.dump({"id": record["id"], "folder": record["folder"]}, f)
    except OSError:
        pass


def going ():
    """The runs of this user that have not ended, as a list of Job, the oldest first: those that wait or run, and
    those that are interrupted, which stop() or resume() end. A run is listed on the computer that started it."""
    try:
        names = sorted(name for name in os.listdir(runs_folder()) if name.endswith(".json"))
    except OSError:
        return []
    found = []
    for name in names:
        path = os.path.join(runs_folder(), name)
        try:
            with open(path, encoding="utf-8") as f:
                entry = json.load(f)
            job = find(entry["folder"])
            record = job.status() if job else None
        except (OSError, ValueError, KeyError, TypeError):
            continue        # half written, or its drive is not there now: it stays
        if record is None or record.get("id") != entry.get("id") or record["state"] not in NOT_ENDED:
            # the run has ended, its folder is gone, or the folder has a newer run, with an entry of its own
            try:
                os.remove(path)
            except OSError:
                pass
            continue
        found.append((record.get("submitted", ""), job))
    return [job for _, job in sorted(found, key=lambda pair: pair[0])]


def missing_programs (steps, target=None):
    """The programs of a plan that are not found on the target: check before start(), for a clear message"""
    import shutil
    target = _target(target)
    programs = sorted({target.program_of(step) for step in steps if step.program != "python"})
    if not programs:
        return []
    if target.bash:
        found = shell.programs_found(target, programs)
        return [program for program in programs if not found[program]]
    return [program for program in programs if not shutil.which(program)]


def _target (target):
    return target if isinstance(target, Target) else get_target(target or "")


def _start_worker (folder, detached=True):
    import gds2sim
    package_parent = os.path.dirname(os.path.dirname(os.path.abspath(gds2sim.__file__)))
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [package_parent, env.get("PYTHONPATH")]))
    command = [sys.executable, "-m", "gds2sim.run.worker", folder]
    options = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "env": env,
               "cwd": folder}
    if not detached:
        return subprocess.Popen(command, **options)
    if sys.platform != "win32":
        return subprocess.Popen(command, start_new_session=True, **options)
    # without a window, and out of the job object of the program that starts it where Windows allows that, so that
    # the run goes on when that program ends
    flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
    try:
        return subprocess.Popen(command, creationflags=flags | subprocess.CREATE_BREAKAWAY_FROM_JOB, **options)
    except OSError:
        return subprocess.Popen(command, creationflags=flags, **options)


def _refuse_second_run (folder):
    previous = find(folder)
    if previous is not None and previous.status()["state"] in GOING:
        raise RunError(f"A run in {folder} is still going on. Stop it first, or wait.")


def start (steps, target=None, *, fields=False, memory_limit_gb=None, memory_interval=10, detached=True,
           if_busy="start"):
    """Start a run plan on a target.

    Args:
        steps: list of Step, all in the folder of one model: run_plan() of a simulator
        target: a Target or its name. None: the only one of the targets file, or this computer
        fields: a server also sends back the large result folders (Step.large)
        memory_limit_gb: the running step is stopped when its processes use more
        memory_interval: seconds between two measurements of the memory
        detached: False ends the run with the program that started it (for tests)
        if_busy: "refuse": no second run on a target. While a solver runs there, or a run of this user is going on
            there, the start is refused with a RunError that says what runs (target_state.py). "start": start in any case

    Returns:
        Job
    """
    if if_busy not in IF_BUSY:
        raise ValueError(f"if_busy must be one of {IF_BUSY}, not {if_busy!r}.")
    steps = list(steps)
    if not steps:
        raise RunError("The run plan is empty.")
    folder = os.path.abspath(steps[0].folder)
    if any(os.path.abspath(step.folder) != folder for step in steps):
        raise RunError("The steps of a run plan must be in the folder of one model.")
    if not os.path.isdir(folder):
        raise RunError(f"{folder} does not exist: build the model first.")
    if all(step.program == "python" for step in steps):
        # nothing in such a plan can run on a target: a 'python' step always runs here (openEMS, inside Python)
        if target is None:
            target = Target("local", "local", "this computer")
        elif _target(target).type != "local":
            raise RunError(f"This run plan ('{steps[0].label}') runs on this computer only, not on the target "
                           f"'{_target(target).name}'. Start it without a target.")
    target = _target(target)
    _refuse_second_run(folder)
    for step in steps:
        target.command(step)        # a program that can't run there is an error now, not in the middle
        if target.type == "ssh" and step.program != "python" and not step.needs:
            raise RunError(f"Step '{step.label}' doesn't say which files {step.program} reads (needs), so they can't "
                           "be copied to the server.")
        for name in step.results:
            if target.type == "ssh" and not shell.RESULT_NAME_RE.match(name):
                raise RunError(f"Step '{step.label}': a server can't send back '{name}' (letters, digits and "
                               "_ . - + = / * only).")
    if target.type == "wsl":
        shell.wsl_path(folder)
    if if_busy == "refuse":
        from . import target_state
        state = target_state.look_at(target)
        if not state.reachable or state.busy:
            raise RunError(state.problem or state.busy_text())
    record = {"id": uuid.uuid4().hex[:8], "folder": folder, "target": target.as_dict(), "submitted": now(),
              "state": "waiting", "step": 0, "fields": bool(fields), "memory_limit_gb": memory_limit_gb,
              "memory_interval": memory_interval,
              "worker_pid": None, "worker_mark": None, "message": "",
              "steps": [dict({name: getattr(step, name) for name in STEP_FIELDS}, state="waiting") for step in steps]}
    for step in record["steps"]:
        step["folder"] = folder
        for name in ("arguments", "makes", "needs", "results", "large"):
            step[name] = [str(value) for value in step[name]]
    with only_one(folder):
        _refuse_second_run(folder)      # again: another program can have started one since
        for name in (STOP, LOG):
            if os.path.exists(os.path.join(folder, name)):
                os.remove(os.path.join(folder, name))
        write_record(record)
    _remember(record)
    _start_worker(folder, detached)
    return Job(folder)
