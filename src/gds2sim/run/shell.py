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
"""Commands on a target that has bash: WSL, a server over ssh, or this computer if it runs Linux.

A script goes to bash through stdin, so nothing is quoted through ssh or wsl.exe. The processes of a run are found by
a name in their environment, which all that the run starts inherit: MPI gives each solver process a session of its
own, and other runs on the same computer are not ours.
"""

import io
import ntpath
import os
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
import time

from .targets import RunError

SSH_OPTIONS = ["-o", "BatchMode=yes", "-o", "ConnectTimeout=10"]
RUN_ENV = "GDS2SIM_RUN"
BOOT_ID = "/proc/sys/kernel/random/boot_id"     # another one after each start of a Linux system
RESULT_NAME_RE = re.compile(r"^[A-Za-z0-9_.+=*-][A-Za-z0-9_.+=*/-]*$")      # a * finds several


def wsl_path (path):
    """/mnt/<drive>/... of a Windows path, as WSL sees it"""
    drive, rest = ntpath.splitdrive(ntpath.abspath(path) if sys.platform == "win32" else path)
    if not re.fullmatch(r"[A-Za-z]:", drive):
        raise RunError(f"{path} is not on a local drive: WSL needs the model on a local drive (C:, D:, ...), "
                       "not on a network path.")
    return f"/mnt/{drive[0].lower()}" + rest.replace("\\", "/")


def program (name):
    """A program of this computer with its folder. After gmsh.initialize(), Windows no longer finds a program by its
    name alone (seen with gmsh 4.15: SearchPath fails for the rest of the process), and a model script that builds
    and then runs has gmsh loaded."""
    return shutil.which(name) or name


def bash_here (target, arguments, cwd=None):
    """Command line for bash on a wsl or local target, started from this computer"""
    if target.type == "wsl":
        command = [program("wsl.exe")] + (["-d", target.wsl_distro] if target.wsl_distro else [])
        return command + (["--cd", wsl_path(cwd)] if cwd else []) + ["--", "bash", *arguments]
    return [program("bash"), *arguments]


def ssh (host, remote_command):
    return [program("ssh"), *SSH_OPTIONS, host, remote_command]


def run_script (target, script, timeout=120, as_bytes=False):
    """Run a bash script on the target as a login shell (PATH from ~/.profile). Returns what it printed."""
    command = ssh(target.host, "bash -l -s") if target.type == "ssh" else bash_here(target, ["-l", "-s"])
    wsl = target.type == "wsl"
    env = dict(os.environ, WSL_UTF8="1") if wsl else None
    try:
        result = subprocess.run(command, input=script.encode("utf-8"), capture_output=True, timeout=timeout, env=env)
    except FileNotFoundError:
        raise RunError(f"{os.path.basename(command[0])} was not found on this computer"
                       + (" (WSL is not installed)." if wsl else ".")) from None
    except subprocess.TimeoutExpired:
        raise RunError(f"Target '{target.name}' did not answer within {timeout} s.") from None
    stderr = result.stderr.decode("utf-8", "replace").strip()
    if target.type == "ssh" and result.returncode == 255:
        raise RunError(f"ssh to {target.host} failed: {stderr}. 'ssh -o BatchMode=yes {target.host} true' must work "
                       "without any question: an ssh key, and the fingerprint of the server confirmed once in a "
                       "terminal.")
    if wsl and result.returncode and not result.stdout:
        raise RunError(f"WSL failed (exit code {result.returncode}): {stderr}")
    return result.stdout if as_bytes else result.stdout.decode("utf-8", "replace")


def sections (text):
    """What a script printed, split at its '@@name' lines. Text before the first one (printed by ~/.profile) is
    left out."""
    found, current = {}, None
    for line in text.splitlines():
        if re.fullmatch(r"@@\w+", line.strip()):
            current = line.strip()[2:]
            found[current] = []
        elif current is not None:
            found[current].append(line.rstrip("\r"))
    return found


def _own_processes (run_id, session_file):
    """bash: pids of the processes of a run into $pids, by the name in their environment and by the session of its
    wrapper. The session counts only in the same start of the system: later, its number can belong to someone else"""
    return (f'pids=$(for d in /proc/[0-9]*; do grep -qz "^{RUN_ENV}={run_id}$" "$d/environ" 2>/dev/null '
            '&& echo "${d#/proc/}"; done)\n'
            f'sid=; boot=; {{ read -r sid boot < {shlex.quote(session_file)}; }} 2>/dev/null\n'
            f'[ "$boot" = "$(cat {BOOT_ID} 2>/dev/null)" ] || sid=\n'
            '[ -n "$sid" ] && pids="$pids $(ps -eo pid=,sid= 2>/dev/null | awk -v s="$sid" \'$2 == s {print $1}\')"\n'
            'pids=$(echo $pids | tr " " "\\n" | sort -un | tr "\\n" " ")\n')


def memory_script (run_id, session_file):
    """bash: the memory of each process of a run, in kB, after the line @@memory"""
    return (_own_processes(run_id, session_file)
            + 'echo "@@memory"\n[ -n "${pids// /}" ] && ps -o rss= -p "$(echo $pids | tr " " ",")" 2>/dev/null\n')


def kill_script (run_id, session_file):
    """bash: end the processes of a run"""
    find = _own_processes(run_id, session_file)
    return (find + '[ -n "${pids// /}" ] && kill -TERM $pids 2>/dev/null\nsleep 2\n'
            + find + '[ -n "${pids// /}" ] && kill -KILL $pids 2>/dev/null\ntrue\n')


def memory_gb (lines):
    """GB from the lines after @@memory, None without a process"""
    values = [int(line) for line in lines if line.strip().isdigit()]
    return round(sum(values) / 1e6, 2) if values else None


def wrapper (run_id, command, session_file, log=None, exit_file=None):
    """The script that runs one step in the folder of its model. The script itself is one folder below (the folder
    of the run), and the names of the other files are relative to the folder of the model. On a server it also keeps
    the log and the exit code, because nothing waits for it there."""
    lines = ['#!/bin/bash', '# Written by gds2sim: runs one step of a run plan in the folder of its model.',
             'cd "$(dirname "$0")/.." || exit 1']
    if log:
        lines += ['umask 077', f'exec > {shlex.quote(log)} 2>&1 < /dev/null']
    lines += [f'echo "$(ps -o sid= -p $$ 2>/dev/null | tr -d " ") $(cat {BOOT_ID} 2>/dev/null)" > '
              f'{shlex.quote(session_file)}', f'export {RUN_ENV}={run_id}',
              # OpenMPI loads hwloc, whose OpenGL plug-in asks every X display. On a Linux desktop with a display
              # that doesn't answer, a solver waits there forever. The plug-in only looks for graphics cards
              'export HWLOC_COMPONENTS="${HWLOC_COMPONENTS--gl}"', command]
    if exit_file:
        lines += [f'echo $? > {shlex.quote(exit_file)}']
    return "\n".join(lines) + "\n"


# ---------- files to a server and back ----------

def _private (info):
    info.mode = 0o700 if info.isdir() or info.name.endswith(".sh") else 0o600
    info.uid = info.gid = 0
    info.uname = info.gname = ""
    return info


def upload (target, remote_dir, folder, names, texts):
    """Copy files and folders (names, relative to folder) and texts ({name: content}) to a folder on the server"""
    remote = shlex.quote(remote_dir)
    process = subprocess.Popen(ssh(target.host, f"umask 077 && mkdir -p {remote} && cd {remote} && tar xf -"),
                               stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        with tarfile.open(fileobj=process.stdin, mode="w|") as tar:
            for name in names:
                tar.add(os.path.join(folder, name), arcname=name.replace("\\", "/"), filter=_private)
            for name, text in texts.items():
                data = text.encode("utf-8")
                info = _private(tarfile.TarInfo(name))
                info.size, info.mtime = len(data), time.time()
                tar.addfile(info, io.BytesIO(data))
        process.stdin.close()
    except OSError:          # ssh ended early (e.g. login failed): its message is on stderr
        pass
    stderr = process.stderr.read().decode("utf-8", "replace").strip()
    if process.wait() != 0:
        raise RunError(f"Copying the model to {target.host} failed: {stderr}")


def _extract (stream, destination):
    """Extract a tar stream: files and folders only, inside the destination (no links, no absolute or .. paths)"""
    names = []
    with tarfile.open(fileobj=stream, mode="r|") as tar:
        for member in tar:
            parts = member.name.split("/")
            if member.name.startswith("/") or ".." in parts or not (member.isfile() or member.isdir()):
                continue
            if hasattr(tarfile, "data_filter"):
                tar.extract(member, destination, filter="data")
            else:       # pragma: no cover
                tar.extract(member, destination)
            if member.isfile():
                names.append(member.name)
    return names


def download (target, remote_dir, folder, names, leave_out=()):
    """Copy files and folders (names, those that exist; a * finds several) from a folder on the server back into
    folder. What has a name in leave_out stays there. Returns the names of the files."""
    if not all(RESULT_NAME_RE.match(name) and ".." not in name.split("/") for name in names):
        raise RunError(f"Not names of result files: {', '.join(names)}")
    wanted = " ".join(names)    # not quoted: bash finds the files for a *
    exclude = "".join(f" --exclude={shlex.quote(name)}" for name in leave_out)
    script = (f'cd {shlex.quote(remote_dir)} || exit 1; set --; for f in {wanted}; do [ -e "$f" ] && set -- "$@" "$f"; '
              f'done; [ $# -eq 0 ] && exit 0; tar cf -{exclude} "$@"')
    # bash -c without login: the tar stream is stdout, nothing else may print there
    process = subprocess.Popen(ssh(target.host, f"bash -c {shlex.quote(script)}"),
                               stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        found = _extract(process.stdout, folder)
    except tarfile.ReadError as e:
        if str(e) != "empty file":      # nothing of it is there
            raise RunError(f"Copying the results back failed ({e}).") from None
        found = []
    except tarfile.TarError as e:
        process.wait()
        raise RunError(f"Copying the results back failed ({e}): "
                       f"{process.stderr.read().decode('utf-8', 'replace').strip()}") from None
    stderr = process.stderr.read().decode("utf-8", "replace").strip()
    if process.wait() != 0:
        raise RunError(f"Copying the results back from {target.host} failed: {stderr}")
    return found


def programs_found (target, programs):
    """{program: True or False}: is it on the PATH of a login shell there?"""
    script = "".join(f'echo "@@p{i}"\ncommand -v {shlex.quote(program)} || true\n' for i, program in enumerate(programs))
    found = sections(run_script(target, script))
    return {program: any(line.strip() for line in found.get(f"p{i}", [])) for i, program in enumerate(programs)}
