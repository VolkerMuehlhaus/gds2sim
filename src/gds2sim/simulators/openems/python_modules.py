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
    python -m gds2sim.simulators.openems.python_modules --folder C:\openEMS     install them from this openEMS (Windows)
    python -m gds2sim.simulators.openems.python_modules --folder ~/opt/openEMS --source ~/openEMS-Project
                                                                                build them for this openEMS (Linux)

openEMS is installed by the user. Its package for Windows has the modules for some versions of Python in the folder
"python". They only work together with the DLLs of the same openEMS, which they find with the variable
CSXCAD_INSTALL_PATH. The folder is stored for this computer (this_computer.py), and use_folder() sets the
variable for the programs of gds2sim, so the user needs none. One that is set wins.

On Linux, the modules are built from the source of openEMS (the folder openEMS-Project) against the openEMS that was
built from it. They remember where its libraries are.

Not from PyPI: openEMS there is a placeholder that can't be installed (2026-12-22).

Exit code: 0 the modules work, 1 they are there but don't load, 2 they are missing or could not be installed.
"""

import argparse
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import sysconfig
import tempfile

from . import this_computer
from .this_computer import BUILT_WITH, DLL, VARIABLE, WINDOWS, dll_problem, has_dlls, use_folder

MODULES = ("CSXCAD", "openEMS")
NEEDED = ("numpy", "h5py", "matplotlib")        # by the two modules; from PyPI
BUILD_TOOLS = ("setuptools", "setuptools_scm", "cython")    # to build them on Linux; from PyPI
COMPILERS = ("c++", "g++", "clang++")
SOURCE_NAME = "openEMS-Project"
SOURCE_PARTS = tuple(f"{name}/python" for name in MODULES)      # the folders in the source that pip builds
DOWNLOAD = "https://github.com/thliebig/openEMS-Project/releases"
INSTRUCTIONS = "https://github.com/VolkerMuehlhaus/gds2sim/blob/main/doc/installation.md#openems"
NOT_READY = "The Python modules of openEMS are not ready"       # what a program that shows the output looks for


class ModulesError (Exception):
    """The modules can't be installed. The text is for the user."""


# ------------------------------------------------------------------------------------------------------------ the folder

def openems_folder (path):
    """The folder of openEMS for what the user chose: the folder itself, a folder in it ("python", "bin"), or one with
    openEMS in it (a ZIP file that was unpacked into a folder of the same name). None if there is no openEMS."""
    path = os.path.abspath(os.path.expanduser(path))
    for folder in (path, os.path.dirname(path), os.path.join(path, "openEMS")):
        if is_openems(folder):
            return folder
    return None


def is_openems (folder):
    """Windows: a folder with the DLLs. Linux: one with the header files that the modules are built with."""
    if WINDOWS:
        return has_dlls(folder)
    return bool(folder) and all(os.path.isdir(os.path.join(folder, "include", name)) for name in MODULES)


def find_folder ():
    """An openEMS on this computer: from the variable, the last choice, the PATH, or the usual places. None if not found."""
    program = shutil.which("openEMS")
    usual = ["C:\\openEMS"] if WINDOWS else ["~/opt/openEMS", "/opt/openEMS", "/usr/local", "/usr"]
    for folder in [os.environ.get(VARIABLE), this_computer.read_choice().get("folder"),
                   program and os.path.dirname(program), *usual]:
        found = folder and openems_folder(folder)
        if found:
            return os.path.normpath(found)
    return None


def source_folder (path):
    """Linux: the source of openEMS for what the user chose, the folder itself or the one above. None if it isn't there."""
    path = os.path.abspath(os.path.expanduser(path))
    for folder in (path, os.path.join(path, SOURCE_NAME)):
        if all(os.path.isfile(os.path.join(folder, part, "setup.py")) for part in SOURCE_PARTS):
            return folder
    return None


def find_source ():
    """Linux: the source of openEMS, from the last choice or the usual places. None if not found."""
    folder = find_folder()
    for place in (this_computer.read_choice().get("source"), "~", "~/src", "~/github", folder and os.path.dirname(folder)):
        found = place and source_folder(place)
        if found:
            return found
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


def missing_tools ():
    """Linux: what is not on this computer but is needed to build the modules, as text for the user."""
    found = []
    compiler = os.environ.get("CXX", "").split()
    if not any(shutil.which(name) for name in (*compiler[:1], *COMPILERS)):
        found.append("a C++ compiler (package g++, on Fedora gcc-c++)")
    if not os.path.isfile(os.path.join(sysconfig.get_path("include"), "Python.h")):
        found.append("the header files of Python (package python3-dev, on Fedora python3-devel)")
    return found


def tools_text (tools):
    return (f"To build the Python modules of openEMS, this computer still needs {' and '.join(tools)}. Install it with the "
            "package manager of your Linux, then try again.")


def build_commands (source):
    pip = [sys.executable, "-m", "pip", "install", "--disable-pip-version-check"]
    # --no-build-isolation: the module openEMS is built with the module CSXCAD of this environment.
    # --force-reinstall: also in place of a build of the same version for another openEMS
    build = pip + ["--no-build-isolation", "--no-deps", "--force-reinstall"]
    return [pip + [*NEEDED, *BUILD_TOOLS]] + [build + [os.path.join(source, part)] for part in SOURCE_PARTS]


def build (path=None, source=None):
    """Linux: build and install the modules from the source of openEMS for the openEMS in the folder `path`, and remember
    both folders. Without a folder, it is looked for. Raises ModulesError."""
    folder = openems_folder(path) if path else find_folder()
    if folder is None:
        where = f"There is no openEMS in {path}" if path else "openEMS was not found"
        raise ModulesError(f"{where}: the folder is needed where openEMS was installed, with the folders bin, include and "
                           f"lib. Build openEMS first, see {INSTRUCTIONS}")
    code = source_folder(source) if source else find_source()
    if code is None:
        where = f"There is no source of openEMS in {source}" if source else "The source of openEMS was not found"
        raise ModulesError(f"{where}: the folder {SOURCE_NAME} is needed, with the folders {' and '.join(SOURCE_PARTS)}. "
                           "Get it with: git clone --recursive https://github.com/thliebig/openEMS-Project.git")
    tools = missing_tools()
    if tools:
        raise ModulesError(tools_text(tools))
    print(f"openEMS in {folder}, source in {code}, Python 3.{sys.version_info[1]}\n"
          "Building takes a minute or more.\n", flush=True)
    with tempfile.TemporaryDirectory(prefix="openems_modules_") as temporary:
        # a build folder of its own: setuptools would take over what an earlier build for another openEMS left in the
        # source, because it looks only at the source files
        config = os.path.join(temporary, "build.cfg")
        with open(config, "w", encoding="utf-8") as f:
            f.write(f"[build]\nbuild_base = {os.path.join(temporary, 'build')}\n")
        env = {**os.environ, "DIST_EXTRA_CONFIG": config, **{name: folder for name in BUILT_WITH}}
        for command in build_commands(code):
            if subprocess.run(command, env=env).returncode:
                raise ModulesError("The Python modules could not be built, see above. The source must be the one that this "
                                   "openEMS was built from.")
    this_computer.store(folder=folder, source=code)
    use_folder()


def install (path, source=None):
    """Install the modules of the openEMS in this folder, and remember the folder. Raises ModulesError."""
    if not WINDOWS:
        build(path, source)
        return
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


def say_what_is_missing ():
    """For programs that run a script: when it ends because CSXCAD or openEMS is not installed, two lines say so in
    place of the traceback. The error itself stays as it is, for a program that catches it."""
    if getattr(sys.excepthook, "of_openems", False):
        return
    others = sys.excepthook

    def hook (kind, error, trace):
        if isinstance(error, ModuleNotFoundError) and error.name in MODULES:
            print(f"The script stopped: the Python module {error.name} of openEMS is missing in this Python environment "
                  f"({sys.prefix}).\n"
                  f"To install it: Simulator > Check openEMS Installation in setupSim, or see {INSTRUCTIONS}",
                  file=sys.stderr, flush=True)
        else:
            others(kind, error, trace)
    hook.of_openems = True
    sys.excepthook = hook


DOCUMENT = "https://github.com/VolkerMuehlhaus/gds2sim/blob/main/doc/installation.md#a-solver-that-is-already-installed"


def existing_help ():
    """What a designer who has openEMS already can do, as lines for the report."""
    module = __spec__.name if __spec__ else __name__
    if WINDOWS:
        lines = ["", "If openEMS is on this computer already: its Python modules must be installed into this Python "
                     "environment too,", "from the folder of that openEMS (the one with openEMS.exe):",
                 f"    python -m {module} --folder <folder of openEMS>"]
    else:
        lines = ["", "If openEMS is on this computer already: its Python modules must be built for this Python "
                     "environment too,", "from its source, for the folder where it is installed:",
                 f"    python -m {module} --folder <folder of openEMS> --source <folder {SOURCE_NAME}>"]
    example = json.dumps({"folder": "<folder of openEMS>" if not WINDOWS else "C:\\openEMS"}, indent=4)
    lines += [f"That stores the folder in {this_computer.choice_path()}:", *("    " + line for line in example.splitlines())]
    if WINDOWS:
        lines.append(f"In this file, every \\ of a path is written twice, or as /. The variable {VARIABLE}, if it is "
                     "set, comes before the file.")
    return "\n".join(lines + [f"More: {DOCUMENT}"])


def report ():
    """Say whether the modules work. Returns the exit code."""
    names = missing()
    if names:
        print(f"{NOT_READY}: {' and '.join(names)} not installed in this Python environment ({sys.prefix}).")
        print(existing_help())
        return 2
    error = load_error()
    if error:
        problem = dll_problem()
        if WINDOWS and not problem:
            problem = (f"They use the openEMS in {os.environ[VARIABLE]} (variable {VARIABLE}). It must be the one that the "
                       "modules come from.")
        print(f"{NOT_READY}: they are installed, but don't load.\n{error}\n{problem}".rstrip())
        print(existing_help())
        return 1
    from importlib import metadata
    print(f"openEMS {metadata.version('openEMS')} is ready.")
    if WINDOWS:
        print(f"It is in {os.environ[VARIABLE]}")
    return 0


def main (argv=None):
    parser = argparse.ArgumentParser(prog="python -m gds2sim.simulators.openems.python_modules",
                                     description="Check the Python modules of openEMS, or install them from its folder.")
    parser.add_argument("--folder", help="install the modules for the openEMS in this folder")
    parser.add_argument("--source", help=f"Linux: build the modules from the source of openEMS in this folder ({SOURCE_NAME})")
    args = parser.parse_args(argv)
    use_folder()
    if args.source and WINDOWS:
        parser.error("--source is for Linux. On Windows the modules come with openEMS: use --folder")
    if args.folder or args.source:
        try:
            install(args.folder, args.source)
        except ModulesError as error:
            print(f"ERROR: {error}")
            return 2
        print()
    return report()


if __name__ == "__main__":
    sys.exit(main())
