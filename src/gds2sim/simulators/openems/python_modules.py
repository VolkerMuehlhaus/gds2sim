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
r"""The Python modules of openEMS, CSXCAD and openEMS, in the Python environment of gds2sim.

    python -m gds2sim.simulators.openems.python_modules                         do they work here?
    python -m gds2sim.simulators.openems.python_modules --folder C:\openEMS     install them from this openEMS

openEMS is installed by the user. Its package for Windows has the modules for some versions of Python in the folder
"python". They only work together with the DLLs of the same openEMS, which they find with the variable
CSXCAD_INSTALL_PATH. The folder is stored for this computer (this_computer.py), and use_folder() sets the
variable for the programs of gds2sim, so the user needs none. One that is set wins.

Not from PyPI: openEMS there is a placeholder that can't be installed (2026-12-22).

Exit code: 0 the modules work, 1 they are there but don't load, 2 they are missing or could not be installed.
"""

import argparse
import importlib.util
import os
import re
import shutil
import subprocess
import sys

from . import this_computer
from .this_computer import DLL, VARIABLE, WINDOWS, dll_problem, has_dlls, use_folder

MODULES = ("CSXCAD", "openEMS")
NEEDED = ("numpy", "h5py", "matplotlib")        # by the two modules; from PyPI
DOWNLOAD = "https://github.com/thliebig/openEMS-Project/releases"
INSTRUCTIONS = "https://github.com/VolkerMuehlhaus/gds2sim/blob/main/doc/installation.md#openems"
NOT_READY = "The Python modules of openEMS are not ready"       # what a program that shows the output looks for


class ModulesError (Exception):
    """The modules can't be installed. The text is for the user."""


# ------------------------------------------------------------------------------------------------------------ the folder

def openems_folder (path):
    """The folder of openEMS for what the user chose: the folder itself, its folder "python", or one with openEMS in it
    (a ZIP file that was unpacked into a folder of the same name). None if there is no openEMS."""
    path = os.path.abspath(os.path.expanduser(path))
    for folder in (path, os.path.dirname(path), os.path.join(path, "openEMS")):
        if has_dlls(folder):
            return folder
    return None


def find_folder ():
    """An openEMS on this computer: from the variable, the last choice, the PATH, or C:/openEMS. None if not found."""
    program = shutil.which("openEMS")
    for folder in (os.environ.get(VARIABLE), this_computer.read_choice().get("folder"),
                   program and os.path.dirname(program), "C:\\openEMS"):
        if has_dlls(folder):
            return os.path.normpath(folder)
    return None


# ----------------------------------------------------------------------------------------------------------- the modules

def missing ():
    importlib.invalidate_caches()
    return [name for name in MODULES if importlib.util.find_spec(name) is None]


def load_error ():
    """Load the modules in a process of its own. Returns the last line of the error, "" if they load."""
    code = "import CSXCAD, openEMS; print('version', openEMS.__version__)"
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, errors="replace")
    return "" if done.returncode == 0 else (done.stderr.strip().splitlines() or ["no message"])[-1]


def python_versions (folder):
    """The versions of Python for which this openEMS has its modules: ["3.13", "3.14"]"""
    place = os.path.join(folder, "python")
    names = os.listdir(place) if os.path.isdir(place) else []
    found = [re.match(r"openems-.*-cp3(\d+)-cp3\d+-win_amd64\.whl$", name, re.IGNORECASE) for name in names]
    return [f"3.{minor}" for minor in sorted({int(match[1]) for match in found if match})]


def pip_commands (folder):
    pip = [sys.executable, "-m", "pip", "install", "--disable-pip-version-check"]
    # --no-index: the modules must be those of this openEMS. --force-reinstall: also in place of another build of the
    # same version, --no-deps: but without installing numpy and the others again
    return [pip + list(NEEDED),
            pip + ["--no-index", "--find-links", os.path.join(folder, "python"), "--force-reinstall", "--no-deps", *MODULES]]


def install (path):
    """Install the modules of the openEMS in this folder, and remember the folder. Raises ModulesError."""
    if not WINDOWS:
        raise ModulesError("On Linux, the Python modules are built from the source of openEMS. The steps are here:\n"
                           f"{INSTRUCTIONS}")
    folder = openems_folder(path)
    if folder is None:
        raise ModulesError(f"There is no openEMS in {path}: the folder with openEMS.exe and {DLL} is needed.\n"
                           f"openEMS for Windows: {DOWNLOAD}")
    here = f"3.{sys.version_info[1]}"
    versions = python_versions(folder)
    if not versions:
        raise ModulesError(f"The openEMS in {folder} has no Python modules (.whl files in the folder \"python\"). "
                           f"Install a newer openEMS: {DOWNLOAD}")
    if here not in versions:
        raise ModulesError(f"The openEMS in {folder} has modules for Python {' and '.join(versions)}. This Python "
                           f"environment has Python {here}. Install gds2sim again with Python {versions[0]}, or an openEMS "
                           f"with modules for Python {here}.")
    print(f"openEMS in {folder}, Python {here}\n", flush=True)
    for command in pip_commands(folder):
        if subprocess.run(command).returncode:
            raise ModulesError("pip could not install the modules, see above.")
    this_computer.store(folder=folder)
    if not has_dlls(os.environ.get(VARIABLE)) or openems_folder(os.environ[VARIABLE]) != folder:
        if os.environ.get(VARIABLE):
            print(f"\nWARNING: the variable {VARIABLE} is set to {os.environ[VARIABLE]}. It is used in place of {folder}: "
                  "change or remove it in the settings of Windows.", flush=True)
        else:
            os.environ[VARIABLE] = folder


def report ():
    """Say whether the modules work. Returns the exit code."""
    names = missing()
    if names:
        print(f"{NOT_READY}: {' and '.join(names)} not installed in this Python environment ({sys.prefix}).")
        return 2
    error = load_error()
    if error:
        problem = dll_problem()
        if WINDOWS and not problem:
            problem = (f"They use the openEMS in {os.environ[VARIABLE]} (variable {VARIABLE}). It must be the one that the "
                       "modules come from.")
        print(f"{NOT_READY}: they are installed, but don't load.\n{error}\n{problem}".rstrip())
        return 1
    from importlib import metadata
    print(f"openEMS {metadata.version('openEMS')} is ready.")
    if WINDOWS:
        print(f"It is in {os.environ[VARIABLE]}")
    return 0


def main (argv=None):
    parser = argparse.ArgumentParser(prog="python -m gds2sim.simulators.openems.python_modules",
                                     description="Check the Python modules of openEMS, or install them from its folder.")
    parser.add_argument("--folder", help="install the modules from the openEMS in this folder (Windows)")
    args = parser.parse_args(argv)
    use_folder()
    if args.folder:
        try:
            install(args.folder)
        except ModulesError as error:
            print(f"ERROR: {error}")
            return 2
        print()
    return report()


if __name__ == "__main__":
    sys.exit(main())
