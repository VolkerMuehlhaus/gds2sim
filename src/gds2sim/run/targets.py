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
"""Where a run plan can run: this computer, WSL, or a server over ssh.

The designer lists the targets in a file, ~/.gds2sim/targets.toml (or the file that GDS2SIM_TARGETS names):

    [targets.server]
    type = "ssh"                    # "local": this computer, "wsl": Linux on this Windows computer, "ssh": a server
    host = "simserver"              # as in "ssh simserver", which must work without a password
    remote_dir = "gds2sim_runs"     # below the home folder there
    description = "16 cores"

    [targets.server.programs]       # how a program of a plan is started there, if not as usual
    palace = "run_palace {arguments}"
    ElmerSolver = "mpirun -np {processes} ElmerSolver {arguments}"

A program can only choose from this list. Without a file there is "local", and on Windows also "wsl".
A step says which program runs with which arguments. In a container, or with how many processes: that is the target.
"""

import dataclasses
import os
import re
import shlex
import shutil
import sys

if sys.version_info >= (3, 11):
    import tomllib
else:       # pragma: no cover
    import tomli as tomllib

TARGETS_ENV = "GDS2SIM_TARGETS"
DEFAULT_FILE = os.path.join("~", ".gds2sim", "targets.toml")
DEFAULT_REMOTE_DIR = "gds2sim_runs"
TYPES = ("local", "wsl", "ssh")
# option: (target types, required)
OPTIONS = {"type": (TYPES, True), "description": (TYPES, False), "programs": (TYPES, False),
           "host": (("ssh",), True), "remote_dir": (("ssh",), False), "wsl_distro": (("wsl",), False)}
# names that become command line arguments: no spaces, no leading '-' (would be read as an option)
WORD_RE = re.compile(r"^[A-Za-z0-9_.@:+=%/~-]+$")

# How a program is started when the target doesn't say: (with one process, with several). run_palace is the
# designer's own script from gds2palace/scripts, which knows the container and the number of processes
BASH_PROGRAMS = {"palace": ("run_palace {arguments}", "run_palace {arguments}"),
                 "ElmerSolver": ("ElmerSolver {arguments}", "mpirun -np {processes} ElmerSolver {arguments}")}
WINDOWS_PROGRAMS = {"ElmerSolver": ("ElmerSolver {arguments}", "mpiexec -n {processes} ElmerSolver {arguments}")}
NOT_ON_WINDOWS = {"palace": 'Palace does not run on Windows itself. Use the target "wsl", or a server.'}


class RunError(Exception):
    """A run can't be started or followed. The text is for the designer."""


class ServerLost (RunError):
    """A server doesn't answer while one of its steps is followed. The step can still go on there."""


def _words (command, bash):
    """The words of a command. For Windows itself, a backslash is a part of a path and not an escape."""
    if bash:
        return shlex.split(command)
    return [word[1:-1] if len(word) > 1 and word[0] == word[-1] and word[0] in "\"'" else word
            for word in shlex.split(command, posix=False)]


@dataclasses.dataclass(frozen=True)
class Target:
    name: str
    type: str                   # 'local', 'wsl' or 'ssh'
    description: str = ""
    host: str = ""              # ssh
    remote_dir: str = DEFAULT_REMOTE_DIR
    wsl_distro: str = ""        # wsl: empty for the default distribution
    programs: dict = dataclasses.field(default_factory=dict)    # program: command with {arguments}, {processes}

    @property
    def bash (self):
        """Commands go through bash there. If not, they are started directly, on Windows too."""
        return self.type != "local" or sys.platform != "win32"

    def template (self, program, processes=0):
        """The command for a program, with {arguments} and {processes} still in it"""
        if program in self.programs:
            return self.programs[program]
        if not self.bash and program in NOT_ON_WINDOWS:
            raise RunError(NOT_ON_WINDOWS[program])
        known = BASH_PROGRAMS if self.bash else WINDOWS_PROGRAMS
        one, several = known.get(program, (program + " {arguments}",) * 2)
        return several if processes > 1 else one

    def command (self, step):
        """The command line of a step on this target: for bash a text, else a list for this computer.
        A 'python' step is a module of this package, and always runs here, with this Python."""
        arguments = [str(argument) for argument in step.arguments]
        if step.program == "python":
            return [sys.executable, *arguments]
        template = self.template(step.program, step.processes)
        processes = str(max(step.processes, 1))
        if self.bash:
            return template.replace("{arguments}", " ".join(shlex.quote(a) for a in arguments)) \
                           .replace("{processes}", processes)
        command = []
        for word in _words(template, False):
            command += arguments if word == "{arguments}" else [word.replace("{processes}", processes)]
        return command

    def program_of (self, step):
        """The first word of the command of a step: what must be installed on the target"""
        if step.program == "python":
            return sys.executable
        return _words(self.template(step.program, step.processes), self.bash)[0]

    def as_dict (self):
        return dataclasses.asdict(self)


def targets_path ():
    return os.path.expanduser(os.environ.get(TARGETS_ENV) or DEFAULT_FILE)


def _word (name, option, value):
    if not WORD_RE.match(value) or value.startswith("-"):
        raise RunError(f"Target '{name}': {option} = '{value}' is not a valid name (no spaces, no leading '-').")
    return value


def target_from (name, raw):
    """A Target from its section of the targets file, checked"""
    _word(name, "name", name)
    if not isinstance(raw, dict):
        raise RunError(f"targets.{name} must be a section [targets.{name}].")
    kind = raw.get("type")
    if kind not in TYPES:
        raise RunError(f"Target '{name}': type must be one of {list(TYPES)}, not {kind!r}.")
    for option, value in raw.items():
        if option not in OPTIONS:
            raise RunError(f"Target '{name}': unknown option '{option}' (known: {', '.join(OPTIONS)}).")
        if kind not in OPTIONS[option][0]:
            raise RunError(f"Target '{name}': '{option}' is not an option of {kind} targets.")
        if not isinstance(value, dict if option == "programs" else str):
            raise RunError(f"Target '{name}': {option} must be a {'section' if option == 'programs' else 'text'}.")
    missing = [option for option, (types, required) in OPTIONS.items() if required and kind in types and option not in raw]
    if missing:
        raise RunError(f"Target '{name}' ({kind}) needs {', '.join(missing)}.")
    programs = raw.get("programs", {})
    for program, command in programs.items():
        if not isinstance(command, str) or not command.strip():
            raise RunError(f"Target '{name}': programs.{program} must be a command, for example "
                           f"\"{BASH_PROGRAMS.get(program, (program + ' {arguments}',))[0]}\".")
        if program == "python":
            raise RunError(f"Target '{name}': 'python' steps always run on this computer, with the Python of gds2sim.")
    values = {"name": name, "type": kind, "description": raw.get("description", ""), "programs": dict(programs)}
    if kind == "ssh":
        values["host"] = _word(name, "host", raw["host"])
        remote_dir = raw.get("remote_dir", DEFAULT_REMOTE_DIR).strip("/")
        if remote_dir.startswith("~") or ".." in remote_dir.split("/") or not remote_dir:
            raise RunError(f"Target '{name}': remote_dir must be a folder relative to the home folder on the server "
                           f"(e.g. '{DEFAULT_REMOTE_DIR}'), without '..'.")
        values["remote_dir"] = "/".join(_word(name, "remote_dir", part) for part in remote_dir.split("/"))
    if kind == "wsl":
        if sys.platform != "win32":
            raise RunError(f"Target '{name}': wsl targets are for Windows. On Linux, use type = \"local\".")
        values["wsl_distro"] = _word(name, "wsl_distro", raw["wsl_distro"]) if raw.get("wsl_distro") else ""
    return Target(**values)


def default_targets ():
    """Without a targets file: this computer, and on Windows its WSL if there is one"""
    targets = {"local": Target("local", "local", "this computer")}
    if sys.platform == "win32" and shutil.which("wsl.exe"):
        targets["wsl"] = Target("wsl", "wsl", "Linux on this computer (WSL)")
    return targets


def load_targets (path=None):
    """{name: Target} of the targets file. Without a file: default_targets()."""
    path = path or targets_path()
    if not os.path.isfile(path):
        return default_targets()
    with open(path, "rb") as f:
        try:
            data = tomllib.load(f)
        except tomllib.TOMLDecodeError as e:
            raise RunError(f"{path} is not valid TOML: {e}") from None
    unknown = [key for key in data if key != "targets"]
    if unknown or not isinstance(data.get("targets"), dict) or not data["targets"]:
        raise RunError(f"{path}: expected one [targets.<name>] section per target"
                       + (f", found {', '.join(unknown)}" if unknown else "") + ".")
    try:
        return {name: target_from(name, raw) for name, raw in data["targets"].items()}
    except RunError as e:
        raise RunError(f"{path}: {e}") from None


def target_here (steps, path=None):
    """The target on this computer that can run a plan: the computer itself, or its WSL for a program that does not
    run on Windows (Palace). A targets file can say how programs are started on them; its servers are not chosen."""
    listed = [target for target in load_targets(path).values() if target.type != "ssh"]
    candidates = listed + [target for target in default_targets().values()
                           if target.type not in [known.type for known in listed]]
    candidates.sort(key=lambda target: TYPES.index(target.type))
    reason = None
    for target in candidates:
        try:
            for step in steps:
                target.command(step)
            return target
        except RunError as e:
            reason = reason or e
    raise reason or RunError("No target on this computer.")


def get_target (name="", path=None):
    """The target with this name. Without a name: the only one, or 'local'."""
    targets = load_targets(path)
    if not name:
        if len(targets) == 1:
            return next(iter(targets.values()))
        if "local" in targets:
            return targets["local"]
        raise RunError(f"Several targets are there ({', '.join(targets)}): say which one.")
    if name not in targets:
        raise RunError(f"No target '{name}' (there are: {', '.join(targets)}).")
    return targets[name]
