########################################################################
#
# Copyright 2026 Volker Muehlhaus and IHP PDK Authors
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
"""Set up Palace for gds2sim: python -m gds2sim.scripts.setup_palace

gds2sim starts Palace with a command, run_palace. This script makes sure that there is one that works:

  1. A run_palace is there already: nothing is changed, only checked (--force: set up a new one).
  2. Linux with Apptainer, or with sudo to install it: the ready-made Palace container.
  3. Linux without both: the pip package palace-solver (install_palace.py). It needs no sudo.
  4. Windows: the same steps in WSL (Windows Subsystem for Linux), where Palace runs.

--route container or pip chooses the way on purpose. run_palace goes to ~/.local/bin, so it is found without the
Python environment. At the end check_palace solves a small model.

Exit code: 0 Palace is ready, 1 the check failed, 2 Palace could not be set up.

Only the standard library, and run as a file: WSL has a Python, but no gds2sim.
"""

import argparse
import os
import platform
import shlex
import shutil
import subprocess
import sys

MARKER = "# written by gds2sim setup_palace"
MARKERS = (MARKER, "# written by gds2palace install_palace")        # the second one: install_palace.py, the pip package
IMAGE_VERSION = "0200"                                  # Palace 0.20.0
IMAGE = "oras://ghcr.io/volkermuehlhaus/palace_{version}:latest"
MAX_PROCESSES = 16                                      # the default in run_palace; a server can have many more cores

RUN_PALACE = """#!/bin/bash
{marker}: Palace from the container {image}
# Number of processes: PALACE_NP, else what a job scheduler gives, else {np}. For one run: PALACE_NP=8 ./run_sim
np="${{PALACE_NP:-${{SLURM_CPUS_PER_TASK:-${{SLURM_CPUS_ON_NODE:-{np}}}}}}}"
exec apptainer -q exec {quoted} palace -np "$np" "$1"
"""


class SetupError (Exception):
    """Palace can't be set up this way. The text is for the user."""


def say (text=""):
    print(text, flush=True)     # the output of the commands that are started comes in between


# --------------------------------------------------------------------------------------------------- Windows: over to WSL

def wsl_path (path):
    """C:\\Users\\me -> /mnt/c/Users/me"""
    drive, rest = os.path.splitdrive(os.path.abspath(path))
    return f"/mnt/{drive.rstrip(':').lower()}{rest.replace(chr(92), '/')}"


def wsl_distributions ():
    """The Linux distributions in WSL; None if there is no WSL."""
    wsl = shutil.which("wsl.exe")
    if wsl is None:
        return None
    result = subprocess.run([wsl, "-l", "-q"], capture_output=True, stdin=subprocess.DEVNULL)
    if result.returncode:
        return []
    names = result.stdout.decode("utf-16-le", errors="replace").replace("\ufeff", "").split("\n")
    # docker-desktop is a part of Docker, without a login shell for users
    return [name.strip() for name in names if name.strip() and not name.startswith("docker-desktop")]


WSL_MISSING = """Palace runs in Linux. On Windows this is WSL, the Windows Subsystem for Linux, which is {what}.

   1. Open PowerShell as administrator and run:   wsl --install
   2. Restart the computer.
   3. Open "Ubuntu" from the Start menu once and choose a user name and a password for Linux.
   4. Start this setup again."""


def wsl_command (script, arguments):
    line = "python3 -u " + shlex.quote(wsl_path(script)) + "".join(" " + shlex.quote(a) for a in arguments)
    # a login shell: ~/.profile sets the PATH, as for a run. -e: wsl.exe passes the line unchanged
    return ["wsl.exe", "-e", "bash", "-lc", line]


def setup_in_wsl (arguments):
    names = wsl_distributions()
    if not names:
        say(WSL_MISSING.format(what="not installed yet" if names is None else "there, but without a Linux distribution"))
        return 2
    if subprocess.run(["wsl.exe", "-e", "bash", "-lc", "command -v python3 >/dev/null"], stdin=subprocess.DEVNULL).returncode:
        say("The Linux in WSL has no Python. Open it and run:   sudo apt update && sudo apt install python3\n"
            "Then start this setup again.")
        return 2
    say("Setting up Palace in WSL ...")
    return subprocess.run(wsl_command(os.path.abspath(__file__), arguments)).returncode


# -------------------------------------------------------------------------------------------------------------- questions

def confirm (question, yes):
    """Ask, with yes as the answer to Enter. Nobody there to answer: no, except with --yes."""
    if yes:
        return True
    if not sys.stdin or not sys.stdin.isatty():
        return False
    return input(f"   {question} [Y/n] ").strip().lower() not in ("n", "no")


def sudo_works ():
    """Is this account allowed to install software? Asks for the password, if there is a terminal."""
    if os.geteuid() == 0:
        return True
    if shutil.which("sudo") is None:
        return False
    terminal = sys.stdin and sys.stdin.isatty()
    if terminal:
        say("   Your Linux password may be asked now (nothing is shown while you type it).")
    return subprocess.run(["sudo", "-v"] if terminal else ["sudo", "-n", "-v"], stderr=None if terminal else
                          subprocess.DEVNULL).returncode == 0


def real_cores ():
    """The number of real cores that this process may use. MPI starts no more processes than that, and os.cpu_count()
    counts most cores twice (hyper-threading)."""
    try:
        cores = set()
        for cpu in os.sched_getaffinity(0):
            with open(f"/sys/devices/system/cpu/cpu{cpu}/topology/thread_siblings_list") as f:
                cores.add(f.read().strip())
        return len(cores)
    except (AttributeError, OSError):       # no Linux, or a Linux that doesn't tell
        return max(1, (os.cpu_count() or 2) // 2)


def run (*command):
    say("   > " + " ".join(shlex.quote(word) for word in command))
    return subprocess.run(command).returncode == 0


# --------------------------------------------------------------------------------------------------------------- container

def install_apptainer (yes):
    """Apptainer from its package source for Ubuntu. SetupError if that is not possible."""
    if shutil.which("add-apt-repository") is None:
        raise SetupError("Apptainer is not installed, and this Linux is no Ubuntu, for which this setup can install it. "
                         "See https://apptainer.org/docs/admin/main/installation.html")
    if not confirm("The Palace container needs the program Apptainer. Install it now?", yes):
        raise SetupError("Apptainer is not installed.")
    if not sudo_works():
        raise SetupError("Apptainer is not installed, and this account may not install software (no sudo).")
    sudo = [] if os.geteuid() == 0 else ["sudo"]
    if not (run(*sudo, "add-apt-repository", "-y", "ppa:apptainer/ppa") and run(*sudo, "apt-get", "update")
            and run(*sudo, "apt-get", "install", "-y", "apptainer") and shutil.which("apptainer")):
        raise SetupError("Apptainer could not be installed, see above.")


def get_image (version):
    path = os.path.join(os.path.expanduser("~"), f"palace_{version}.sif")
    if os.path.isfile(path):
        say(f"   The container is there: {path}")
        return path
    say("   Downloading the Palace container (about 370 MB) ...")
    part = path + ".part"       # an interrupted download must not look like the container
    if not run("apptainer", "pull", "--force", part, IMAGE.format(version=version)):
        raise SetupError("The container could not be downloaded, see above. Is there internet access?")
    os.replace(part, path)
    return path


def make_room (folder):
    """Where the new run_palace goes. One that is there already and was not written by a setup is kept."""
    path = os.path.join(folder, "run_palace")
    if os.path.lexists(path):
        ours = written_here(path)
        keep = path + ".before_gds2sim"
        if ours or os.path.lexists(keep):       # only the first one is worth keeping
            os.remove(path)     # not written into: it can be a link to a script somewhere else
        else:
            os.replace(path, keep)
            say(f"   Your run_palace is kept as {keep}")
    return path


def write_run_palace (folder, image, processes):
    path = make_room(folder)
    with open(path, "w", newline="\n") as f:
        f.write(RUN_PALACE.format(marker=MARKER, image=image, quoted=shlex.quote(image), np=processes))
    os.chmod(path, 0o755)
    say(f"   Written: {path} ({processes} processes)")
    return path


def container (args, folder):
    if platform.machine() not in ("x86_64", "AMD64"):
        raise SetupError(f"There is no ready-made container for this processor ({platform.machine()}).")
    if shutil.which("apptainer") is None:
        install_apptainer(args.yes)
    image = get_image(args.image)
    if not run("apptainer", "-q", "exec", image, "palace", "--version"):
        raise SetupError("The container is there, but Palace doesn't start in it, see above.")
    write_run_palace(folder, image, args.np or min(real_cores(), MAX_PROCESSES))


# ------------------------------------------------------------------------------------------------------------ pip package

def pip_python ():
    """A Python that pip may install into: this one in an environment, else a new environment for Palace."""
    if sys.prefix != sys.base_prefix:
        return sys.executable
    place = os.path.join(os.path.expanduser("~"), ".local", "share", "gds2sim", "palace")
    python = os.path.join(place, "bin", "python")
    # an environment without pip is left behind when python3-venv is missing: --clear makes it new
    if not os.path.isfile(os.path.join(place, "bin", "pip")) and not run(sys.executable, "-m", "venv", "--clear", place):
        raise SetupError("Python can't make an environment here. On Ubuntu and Debian, this helps, then start this setup "
                         "again:\n   sudo apt update && sudo apt install python3-venv")
    return python


def pip_package (args, folder):
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "install_palace.py")
    make_room(folder)
    command = [pip_python(), "-u", script, "--install", "--bin-dir", folder, "--force", "--no-test", "--no-libs-check"]
    command += ["--np", str(args.np or min(real_cores(), MAX_PROCESSES))]
    if subprocess.run(command).returncode:
        raise SetupError("The pip package palace-solver can't be used here, see above.")


# ----------------------------------------------------------------------------------------------------------- PATH, check

def startup_file ():
    """The file that a login shell of this user reads, and the line that puts a folder on the PATH there"""
    home = os.path.expanduser("~")
    if os.path.basename(os.environ.get("SHELL", "")) in ("csh", "tcsh"):
        name = ".tcshrc" if os.path.isfile(os.path.join(home, ".tcshrc")) else ".cshrc"
        return os.path.join(home, name), 'setenv PATH "${{PATH}}:{0}"'
    for name in (".bash_profile", ".bash_login", ".profile"):       # bash reads only the first one that exists
        if os.path.isfile(os.path.join(home, name)):
            break
    return os.path.join(home, name), 'export PATH="$PATH:{0}"'


def put_on_path (folder):
    """At the end of the PATH, so that no other program of the user is hidden."""
    on_path = [os.path.realpath(entry) for entry in os.environ.get("PATH", "").split(os.pathsep) if entry]
    if os.path.realpath(folder) in on_path:
        return
    os.environ["PATH"] = os.environ.get("PATH", "") + os.pathsep + folder
    path, line = startup_file()
    line = line.format(folder)
    text = ""
    if os.path.isfile(path):
        with open(path, errors="replace") as f:
            text = f.read()
    if line not in text:
        with open(path, "a", newline="\n") as f:
            f.write(("" if not text or text.endswith("\n") else "\n") + line + "\n")
        say(f"   {folder} added to the PATH in {path}. New terminals know it.")


def check (run_palace, touchstone):
    """Solve the small model that comes with gds2sim. Returns the exit code of check_palace."""
    here = os.path.dirname(os.path.abspath(__file__))
    data = os.path.join(os.path.dirname(here), "testdata", "palace_smoke")
    command = [sys.executable, "-u", os.path.join(here, "check_palace.py"), "--run-palace", run_palace, "--testdata", data]
    return subprocess.run(command + ([] if touchstone else ["--no-touchstone"])).returncode


# ------------------------------------------------------------------------------------------------------------------ main

def written_here (path):
    try:
        with open(path, errors="replace") as f:
            head = f.read(400)
    except OSError:
        return False
    return any(marker in head for marker in MARKERS)


def set_up (args):
    folder = os.path.join(os.path.expanduser("~"), ".local", "bin")
    found = shutil.which("run_palace")
    if found and not args.force:
        say(f"There is a run_palace already: {found}\n")
        code = check(found, not args.no_touchstone)
        if not code:
            return 0
        if not (written_here(found) and os.path.realpath(os.path.dirname(found)) == os.path.realpath(folder)):
            say("\nThe run_palace that is there doesn't work, see above. It is not changed. To set up a new one, start this "
                "setup with --force.")
            return code
        say("\nThis run_palace is from an earlier setup and doesn't work, see above. Setting it up again ...")
    os.makedirs(folder, exist_ok=True)
    try:
        if args.route == "pip":
            pip_package(args, folder)
        else:
            try:
                container(args, folder)
            except SetupError as error:
                if args.route == "container":
                    raise
                say(f"   {error}\n   Installing Palace as the pip package palace-solver, which needs no sudo.")
                pip_package(args, folder)
    except SetupError as error:
        say(f"\nERROR: {error}")
        return 2
    put_on_path(folder)
    say()
    code = check(os.path.join(folder, "run_palace"), not args.no_touchstone)
    first = shutil.which("run_palace")
    if first and os.path.realpath(first) != os.path.realpath(os.path.join(folder, "run_palace")):
        say(f"\nWARNING: another run_palace comes first in your PATH and will be used: {first}")
    return code


def main (argv=None):
    parser = argparse.ArgumentParser(prog="python -m gds2sim.scripts.setup_palace",
                                     description="Set up Palace for gds2sim and setupSim. On Windows: in WSL.")
    parser.add_argument("--route", choices=("auto", "container", "pip"), default="auto",
                        help="container: with Apptainer. pip: the package palace-solver, without sudo. auto (default): the "
                             "container if possible, else pip")
    parser.add_argument("--force", action="store_true", help="set up a new run_palace, also when there is one")
    parser.add_argument("--np", type=int, help=f"number of processes in run_palace (default: the real cores, at most {MAX_PROCESSES})")
    parser.add_argument("--image", default=IMAGE_VERSION, help="version of the container (default: %(default)s)")
    parser.add_argument("--yes", action="store_true", help="don't ask, answer all questions with yes")
    parser.add_argument("--pause", action="store_true", help="wait for Enter at the end, for a window that closes by itself")
    parser.add_argument("--no-touchstone", action="store_true", help=argparse.SUPPRESS)     # Windows: setupSim writes them
    args = parser.parse_args(argv)
    if sys.platform == "win32":
        given = list(sys.argv[1:] if argv is None else argv)
        code = setup_in_wsl([a for a in given if a not in ("--pause", "--no-touchstone")] + ["--no-touchstone"])
    elif sys.platform.startswith("linux"):
        code = set_up(args)
    else:
        say("This setup is for Linux and Windows. On macOS, build Palace with spack: "
            "https://awslabs.github.io/palace/stable/install/")
        code = 2
    if args.pause:
        input("\nPress Enter to close this window. ")
    return code


if __name__ == "__main__":
    sys.exit(main())
