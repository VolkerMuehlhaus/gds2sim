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
"""What is stored about openEMS for this computer: ~/.gds2sim/openems.json, or the file that GDS2SIM_OPENEMS names.

    {"engine": "gpu", "seen": <version of openEMS that the designer was asked about>, "folder": "C:\\openEMS"}

On Linux also "source": the folder that the Python modules of openEMS were built from.

engines.py has the engine, python_modules.py the folders. This module is loaded with the package, those two are not:
they are programs too (python -m), and Python warns about a program that is loaded already.
"""

import json
import os
import sys

CHOICE_ENV = "GDS2SIM_OPENEMS"
DEFAULT_FILE = os.path.join("~", ".gds2sim", "openems.json")

VARIABLE = "CSXCAD_INSTALL_PATH"    # where the Python modules of openEMS look for its DLLs (Windows)
BUILT_WITH = (VARIABLE, "OPENEMS_INSTALL_PATH")     # which openEMS the modules are built for (Linux)
DLL = "CSXCAD.dll"
WINDOWS = sys.platform == "win32"


def choice_path ():
    return os.path.expanduser(os.environ.get(CHOICE_ENV) or DEFAULT_FILE)


def read_choice ():
    """What is stored for this computer: {"engine": "gpu", "seen": <version of openEMS>}. Empty if nothing is."""
    try:
        with open(choice_path(), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def store (**values):
    """Change what is stored."""
    path = choice_path()
    data = {**read_choice(), **values}
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path + ".new", "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4)
    os.replace(path + ".new", path)


def has_dlls (folder):
    return bool(folder) and os.path.isfile(os.path.join(folder, DLL))


def use_folder ():
    """From the stored folder, for this process and the ones that it starts: set the variable (Windows), or let the
    programs of openEMS be found, such as the viewer AppCSXCAD (Linux). Loads no openEMS."""
    folder = read_choice().get("folder")
    if not folder:
        return
    if WINDOWS:
        if not os.environ.get(VARIABLE) and has_dlls(folder):
            os.environ[VARIABLE] = folder
        return
    programs = os.path.join(folder, "bin")
    path = os.environ.get("PATH", "")
    if programs not in path.split(os.pathsep) and os.path.isdir(programs):
        os.environ["PATH"] = path + os.pathsep + programs if path else programs     # at the end: the user's own comes first


def dll_problem ():
    """Windows: why the modules can't find their DLLs, "" if they can."""
    if not WINDOWS or has_dlls(os.environ.get(VARIABLE)):
        return ""
    if os.environ.get(VARIABLE):
        return f"The variable {VARIABLE} names the folder {os.environ[VARIABLE]}, which has no {DLL}."
    return f"It is not known where openEMS is on this computer: its Python modules need the {DLL} there."
