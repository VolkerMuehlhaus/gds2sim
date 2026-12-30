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
"""A look at a target before a run: can it be reached, are the programs of the plan there, how much memory is free,
how many cores does it have, and is a solver running there already?

    state = run.look_at("server", plan)                     # TargetState: what is there now
    found = run.check(plan, "server", memory_gb=(12, 20))   # what speaks against a run, as messages
    run.start(plan, "server", if_busy="refuse")             # RunError while a solver runs there

A target counts as busy while a run of this user is going on there (job.going()), or while a solver program runs
there, whoever started it: two solvers at a time share the cores and the memory, and both get slow or fail.

Of other users, only the number of their solver processes and their login names are read. Their folders and the
names of their models never leave the target.
"""

import dataclasses
import re
import shlex
import subprocess
import sys

from ..core import messages
from . import job as jobs
from . import shell
from .targets import RunError, Target, get_target

# How the processes of the solvers start their names, whatever started them. A model of openEMS is solved inside
# Python, on this computer only: such a run is found among the runs of this user
SOLVER_NAMES = ("palace", "ElmerSolver")
PROCESSES_RE = re.compile(r"(?:^|\s)-(?:np|n)[\s=]+(\d+)")

# /proc/meminfo and not `free`, whose labels are translated. kB there: awk writes large numbers as 6.7e+10.
# Real cores are the pairs of physical id and core id; nproc counts hyper-threads too.
LOOK_SCRIPT = ('echo "@@memory"\n'
               "awk '/^MemTotal:/ {t = $2} /^MemAvailable:/ {a = $2} END {print t, a}' /proc/meminfo\n"
               'echo "@@cores"\n'
               "awk -F: '/^physical id/ {p = $2} /^core id/ {print p \":\" $2}' /proc/cpuinfo | sort -u | wc -l\n"
               "nproc 2>/dev/null || echo 0\n"
               'echo "@@processes"\n'
               "ps -eo user=,rss=,comm= 2>/dev/null\n")


@dataclasses.dataclass
class TargetState:
    """What look_at() found on a target. What a target doesn't tell stays None."""
    target: Target
    reachable: bool = True
    problem: str = ""               # why it can't be reached, for the designer
    memory_total_gb: float = None
    memory_free_gb: float = None    # what programs can still get now
    cores: int = None               # real cores: MPI starts no more processes than these
    threads: int = None             # with hyper-threading
    solver_processes: int = 0       # processes of solver programs that run there now
    solver_memory_gb: float = 0.0
    solver_users: dict = dataclasses.field(default_factory=dict)    # {login name: processes}
    runs: list = dataclasses.field(default_factory=list)            # folders of the runs of this user going on there
    programs: dict = dataclasses.field(default_factory=dict)        # {program of the plan: is it there?}

    @property
    def busy (self):
        """Does a solver run there now, or is a run of this user going on there?"""
        return bool(self.solver_processes or self.runs)

    def busy_text (self):
        """Why the target is busy, for the designer. "" if it is free."""
        name = self.target.name
        if self.runs:
            folders = ", ".join(self.runs)
            return (f"A run is going on on target '{name}' already ({folders}). One run at a time: wait until it has "
                    "ended, stop it, or use another target.")
        if self.solver_processes:
            users = ", ".join(f"{user}: {count}" for user, count in sorted(self.solver_users.items()))
            return (f"A solver is running on target '{name}' already ({self.solver_processes} "
                    f"process{'es' if self.solver_processes > 1 else ''}, {self.solver_memory_gb:g} GB"
                    + (f"; by user: {users}" if users else "") + "). One run at a time: wait until it has ended, or "
                    "use another target.")
        return ""

    def as_dict (self):
        values = dataclasses.asdict(self)
        values["target"] = self.target.name
        values["busy"] = self.busy
        return values


def _target (target):
    return target if isinstance(target, Target) else get_target(target or "")


def _same_place (target, other):
    """Do two targets run their programs on the same system?"""
    return (target.type, target.host, target.wsl_distro) == (other.get("type"), other.get("host", ""),
                                                             other.get("wsl_distro", ""))


def _solvers (lines):
    """(processes, GB, {user: processes}) of the solver programs in lines of user, memory in kB and name"""
    count, memory_kb, users = 0, 0, {}
    for line in lines:
        parts = line.split(None, 2)
        if len(parts) == 3 and parts[2].strip().lower().startswith(tuple(name.lower() for name in SOLVER_NAMES)):
            count += 1
            memory_kb += int(parts[1]) if parts[1].isdigit() else 0
            if parts[0] != "-":
                users[parts[0]] = users.get(parts[0], 0) + 1
    return count, round(memory_kb / 1e6, 1), users


def _look_with_bash (target, state, programs):
    script = LOOK_SCRIPT + "".join(f'echo "@@p{index}"\ncommand -v {shlex.quote(program)} || true\n'
                                   for index, program in enumerate(programs))
    found = shell.sections(shell.run_script(target, script))
    memory = (found.get("memory") or [""])[0].split()
    if len(memory) == 2 and all(value.isdigit() for value in memory):
        state.memory_total_gb, state.memory_free_gb = (round(int(value) * 1024 / 1e9, 1) for value in memory)
    cores = [line.strip() for line in found.get("cores", [])]
    if len(cores) == 2 and all(value.isdigit() for value in cores) and int(cores[1]):
        # without core ids in /proc/cpuinfo (some virtual machines, ARM), the threads count
        state.cores, state.threads = int(cores[0]) or int(cores[1]), int(cores[1])
    state.solver_processes, state.solver_memory_gb, state.solver_users = _solvers(found.get("processes", []))
    state.programs = {program: any(line.strip() for line in found.get(f"p{index}", []))
                      for index, program in enumerate(programs)}


def _look_at_windows (state, programs):
    """This computer, when it is Windows"""
    import ctypes
    import os
    import shutil

    class Memory (ctypes.Structure):
        _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong),
                    ("free", ctypes.c_ulonglong)] + [(name, ctypes.c_ulonglong) for name in "abcde"]

    memory = Memory(length=ctypes.sizeof(Memory))
    if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory)):
        state.memory_total_gb, state.memory_free_gb = round(memory.total / 1e9, 1), round(memory.free / 1e9, 1)
    state.threads = os.cpu_count()
    state.cores = _windows_cores() or state.threads
    try:
        text = subprocess.run([shell.program("tasklist"), "/FO", "CSV", "/NH"], capture_output=True, text=True,
                              timeout=60, stdin=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW).stdout
    except (OSError, subprocess.SubprocessError):
        text = ""
    lines = []
    for line in text.splitlines():
        parts = [part.strip('"') for part in line.split('","')]
        if len(parts) >= 5:     # name, number, session, its number, memory as "12.345 K" in the format of the country
            lines.append(f"- {re.sub(r'[^0-9]', '', parts[4]) or 0} {parts[0]}")
    state.solver_processes, state.solver_memory_gb, _ = _solvers(lines)
    state.programs = {program: shutil.which(program) is not None for program in programs}


def _windows_cores ():
    """The number of real cores, None if Windows doesn't tell"""
    import ctypes
    try:
        kernel32 = ctypes.WinDLL("kernel32")
        size = ctypes.c_ulong(0)
        kernel32.GetLogicalProcessorInformation(None, ctypes.byref(size))
        if not size.value:
            return None
        data = (ctypes.c_ubyte * size.value)()
        if not kernel32.GetLogicalProcessorInformation(data, ctypes.byref(size)):
            return None
        # one entry: the processors as bits, what the entry is about (0: one core), and 16 bytes about it
        entry = 2 * ctypes.sizeof(ctypes.c_void_p) + 16
        kinds = [int.from_bytes(bytes(data[start + ctypes.sizeof(ctypes.c_void_p):][:4]), sys.byteorder)
                 for start in range(0, size.value - entry + 1, entry)]
        return kinds.count(0) or None
    except (OSError, AttributeError):
        return None


def look_at (target=None, steps=()):
    """What is on a target now.

    Args:
        target: a Target or its name. None: the only one of the targets file, or this computer
        steps: a run plan. Its programs are looked for on the target

    Returns:
        TargetState. A target that can't be reached has reachable = False and the reason in problem.
    """
    target = _target(target)
    state = TargetState(target)
    try:
        programs = sorted({target.program_of(step) for step in steps if step.program != "python"})
        if target.bash:
            _look_with_bash(target, state, programs)
        else:
            _look_at_windows(state, programs)
    except RunError as error:
        state.reachable, state.problem = False, str(error)
        return state
    for job in jobs.going():
        record = job.status()
        if record["state"] in jobs.GOING and _same_place(target, record["target"]):
            state.runs.append(job.folder)
    return state


def _memory_messages (state, memory_gb):
    if memory_gb is None or state.memory_free_gb is None:
        return []
    typical, upper = memory_gb if isinstance(memory_gb, (tuple, list)) else (memory_gb, memory_gb)
    free, name = state.memory_free_gb, state.target.name
    if typical > free:
        return [messages.warning(f"The model needs about {typical:.0f} GB of memory, and target '{name}' has "
                                 f"{free:g} GB free now: the run will probably fail, or get very slow.")]
    if upper > free:
        return [messages.warning(f"The model can need up to {upper:.0f} GB of memory (typical: {typical:.0f} GB), "
                                 f"and target '{name}' has {free:g} GB free now.")]
    return []


def _process_messages (state, steps):
    """MPI counts real cores, and stops ("not enough slots") when it is asked for more processes than that"""
    found = []
    for step in steps:
        if step.program == "python" or not state.cores:
            continue
        asked = PROCESSES_RE.search(state.target.template(step.program, step.processes))
        processes = int(asked[1]) if asked else step.processes
        if processes > state.cores:
            found.append(messages.warning(
                f"Step '{step.label}' starts {processes} processes, but target '{state.target.name}' has "
                f"{state.cores} real cores ({state.threads} with hyper-threading). MPI counts real cores and can stop "
                f"with 'not enough slots': use {state.cores} processes or less."))
    return found


def check (steps, target=None, memory_gb=None, state=None):
    """What speaks against a run of a plan on a target now.

    Args:
        steps: the run plan
        target: a Target or its name. None: the only one of the targets file, or this computer
        memory_gb: the memory that the model needs, from the estimate of its simulator: one number, or
            (typical, upper bound)
        state: the TargetState of look_at(target, steps), if the caller has it already

    Returns:
        list of Message. An error: the run can't start there, or should not (the target is busy). A warning: it can
        fail (memory, more processes than cores).
    """
    steps = list(steps)
    state = state or look_at(target, steps)
    if not state.reachable:
        return [messages.error(state.problem)]
    found = [messages.error(f"{program} was not found on target '{state.target.name}'"
                            + (" (on the PATH of a login shell)." if state.target.bash else "."))
             for program, there in state.programs.items() if not there]
    if state.busy:
        found.append(messages.error(state.busy_text()))
    return found + _memory_messages(state, memory_gb) + _process_messages(state, steps)
