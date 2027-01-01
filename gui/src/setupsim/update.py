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
"""A newer setupSim: is there one on PyPI, can it be installed here, and the update itself. No Qt.

The window Help > Check for updates (version_window.py) asks installed(), newest() and why_not(). Its button closes
setupSim and runs this file as a program of its own, because Windows doesn't replace the start programs while they run:

    python update.py [--wait PID] [--pause] [--open FILE] setupsim==0.2.0 gds2sim==0.2.0

  1. waits until setupSim is closed (Windows)
  2. installs exactly these versions with pip
  3. python -m setupsim.set_up --update, of the new version: the menu entry and the commands, if they are of this setupSim
  4. starts setupSim, with the settings file that was open

The program part needs only the standard library: the packages change while it runs.
"""

import argparse
import importlib.metadata
import importlib.util
import json
import os
import subprocess
import sys
import sysconfig
import time

OWN = ("setupsim", "gds2sim", "simstackup")
OPTIONAL = ("snp2le",)          # used by Model Fit, shown and updated if it is installed
WINDOWS = sys.platform == "win32"

WORKING_COPY = "This setupSim runs from a copy of its repository, not from PyPI. Update it in the repository."
NOT_WRITABLE = "You can't change this installation. Ask the person who installed it for an update."
NO_PIP = "This Python environment has no pip. Update setupSim with the program that made the environment."


# ------------------------------------------------------------------------------------------------ for the version window

def installed():
    """{package: version} of what is installed. The three own ones: what runs now, also in a working copy."""
    found = {}
    for name in OWN + OPTIONAL:
        try:
            found[name] = importlib.import_module(name).__version__ if name in OWN else importlib.metadata.version(name)
        except (ImportError, AttributeError):       # PackageNotFoundError is an ImportError
            continue
    return found


def solvers():
    """The solvers that setupSim installed into a Python environment of their own (MoM 2.5D), for the version window:
    [(simulator, {"version": "0.3.0", "earlier": True})]. `earlier`: it is the one of an earlier setupSim, older than the
    one that this setupSim was tested with. The check window of the simulator replaces it. A solver that the designer
    installed is not listed: setupSim leaves it as it is."""
    from gds2sim import simulators
    found = []
    for simulator in simulators.SIMULATORS:
        here = getattr(simulator.own_environment, "on_this_computer", lambda: None)()
        if here:
            found.append((simulator, here))
    return found


def newest_solver(simulator):
    """The newest release of such a solver: (number, what it is for the one that is there: "newer", "unfit" or "").
    Raises an exception without internet."""
    environment = simulator.own_environment
    tag = environment.newest_release()
    return tag.lstrip("v"), environment.update_there(tag)


def newest(name, timeout=5):
    """The newest version on PyPI that this Python can use, None if there is none. Raises an exception without internet."""
    import requests
    from packaging.specifiers import SpecifierSet
    answer = requests.get(f"https://pypi.org/pypi/{name}/json", timeout=timeout)
    answer.raise_for_status()
    info = answer.json()["info"]
    python = ".".join(str(number) for number in sys.version_info[:3])
    if info.get("yanked") or not SpecifierSet(info.get("requires_python") or "").contains(python, prereleases=True):
        return None
    return info["version"]


def newer(have, latest):
    """What to install, as pip wants it: ["setupsim==0.2.0", ...]. Both are {package: version}."""
    from packaging.version import Version
    return [f"{name}=={latest[name]}" for name in have
            if latest.get(name) and Version(latest[name]) > Version(have[name])]


def from_folder(name):
    """True if a package was installed from a folder or a repository, or runs without an installation."""
    try:
        source = importlib.metadata.distribution(name).read_text("direct_url.json")
    except importlib.metadata.PackageNotFoundError:
        return True
    source = json.loads(source) if source else {}
    return "dir_info" in source or "vcs_info" in source


def why_not():
    """Why setupSim can't update itself here, "" if it can."""
    if any(from_folder(name) for name in OWN):
        return WORKING_COPY
    if not os.access(sysconfig.get_path("purelib"), os.W_OK):
        return NOT_WRITABLE
    if importlib.util.find_spec("pip") is None:
        return NO_PIP
    return ""


def command(packages, settings_file=None, own_window=False):
    """The command line that runs the update."""
    line = [sys.executable, "-u", os.path.abspath(__file__)]
    if own_window:
        line += ["--wait", str(os.getpid()), "--pause"]
    if settings_file:
        line += ["--open", settings_file]
    return line + list(packages)


# ------------------------------------------------------------------------------------------------------ the update itself

def start_program(name="setupSim"):
    """The start program in this Python environment"""
    return os.path.join(sysconfig.get_path("scripts"), name + (".exe" if WINDOWS else ""))


def is_running(pid):
    """Windows: is this process still there?"""
    import ctypes
    from ctypes import wintypes
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    handle = kernel32.OpenProcess(0x00100000, False, pid)       # SYNCHRONIZE
    if not handle:
        return False
    try:
        return kernel32.WaitForSingleObject(handle, 0) == 0x102     # WAIT_TIMEOUT
    finally:
        kernel32.CloseHandle(handle)


def programs_in_use():
    """Windows: the start programs of setupSim that are running. Windows doesn't let anyone write to them."""
    folders = [sysconfig.get_path("scripts"),
               os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "setupSim", "bin")]
    used = []
    for folder in folders:
        for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
            if name.lower().startswith("setupsim") and name.lower().endswith(".exe"):
                try:
                    with open(os.path.join(folder, name), "r+b"):
                        pass
                except PermissionError:
                    used.append(name[:-4])
                except OSError:
                    pass
    return sorted(set(used))


def wait_until_closed(pid, patience=3):
    told, start = None, time.monotonic()
    while True:
        used = programs_in_use() or (["setupSim"] if is_running(pid) else [])
        if not used:
            return
        if used != told and time.monotonic() - start > patience:
            print(f"Still open: {', '.join(used)}. The update starts when all windows of setupSim are closed.", flush=True)
            told = used
        time.sleep(0.3)


def update(packages, settings_file=None):
    """0 if the new version is installed and started"""
    print("Updating setupSim: " + ", ".join(package.replace("==", " ") for package in packages) + "\n", flush=True)
    pip = [sys.executable, "-m", "pip", "install", "--no-input", "--disable-pip-version-check", *packages]
    if subprocess.run(pip, stdin=subprocess.DEVNULL).returncode:
        print("\nERROR: setupSim was not updated, see above. If the version was not found: a new one takes some minutes "
              "until\neverybody can get it, try again later.", flush=True)
        return 1
    print(flush=True)
    if subprocess.run([sys.executable, "-m", "setupsim.set_up", "--update"], stdin=subprocess.DEVNULL).returncode:
        print("\nThe new version is installed, but its menu entry or commands could not be renewed, see above.", flush=True)
        return 1
    line = [start_program()]
    if not os.path.isfile(line[0]):
        line = [sys.executable, "-m", "setupsim"]
    if settings_file and os.path.isfile(settings_file):
        line += ["-simcfg", settings_file]
    print("\nDone. setupSim starts again.", flush=True)
    own = {"creationflags": subprocess.CREATE_NEW_CONSOLE} if WINDOWS else {
        "start_new_session": True, "stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    subprocess.Popen(line, **own)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="update.py", description="Update setupSim. Started by Help > Check for updates.")
    parser.add_argument("--wait", type=int, metavar="PID", help="Windows: first wait until this setupSim is closed")
    parser.add_argument("--pause", action="store_true", help="after an error, wait for Enter before the window closes")
    parser.add_argument("--open", metavar="FILE", help="settings file to open afterwards")
    parser.add_argument("packages", nargs="+", metavar="PACKAGE==VERSION")
    args = parser.parse_args(argv)
    try:
        if args.wait and WINDOWS:
            wait_until_closed(args.wait)
        code = update(args.packages, args.open)
    except KeyboardInterrupt:
        code = 1
    except OSError as error:
        print(f"\nERROR: {error}", flush=True)
        code = 1
    if code and args.pause:
        input("\nPress Enter to close this window.")
    return code


if __name__ == "__main__":
    sys.exit(main())
