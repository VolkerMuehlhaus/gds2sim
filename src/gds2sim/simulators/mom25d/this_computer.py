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
"""Where mom25d is on this computer, and which mom25d gds2sim was tested with.

mom25d is not in the Python environment of gds2sim: it has its own (it needs numba, and a newer mom25d is tried
there without touching gds2sim). What is stored: ~/.gds2sim/mom25d.json, or the file that GDS2SIM_MOM25D names:

    {"python": "<the python of the mom25d environment>"}

TESTED is the one mom25d that this version of gds2sim was tested with: the reference models were solved with it
and compared. It changes only together with those results (doc/architecture). Another mom25d runs, with a warning
in the log of every run.
"""

import json
import os

CHOICE_ENV = "GDS2SIM_MOM25D"
DEFAULT_FILE = os.path.join("~", ".gds2sim", "mom25d.json")

# mom25d 0.3.0 with the same cells for the two plates of a thin film (pull request 16 of https://github.com/erdarnel/mom25d),
# 2026-12-31. The commit is in the mirror that environment.SOURCE names
TESTED = "36d820c0c65770ab2534469615027be0313c5501"


def choice_path ():
    return os.path.expanduser(os.environ.get(CHOICE_ENV) or DEFAULT_FILE)


def read_choice ():
    """What is stored for this computer. Empty if nothing is."""
    try:
        with open(choice_path(), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def choice_problem ():
    """Why the file of this computer can't be used, "" if it can or if there is none."""
    path = choice_path()
    if not os.path.isfile(path):
        return ""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as error:
        return str(error)
    return "" if isinstance(data, dict) else "it must be one { ... } with the entry \"python\""


def store (**values):
    """Change what is stored."""
    path = choice_path()
    data = {**read_choice(), **values}
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path + ".new", "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4)
    os.replace(path + ".new", path)


def python ():
    """The python program of the mom25d environment, or None if none is stored or it is no longer there."""
    path = read_choice().get("python")
    return path if path and os.path.isfile(path) else None


def is_tested (commit):
    """Whether a commit of mom25d is the tested one. None if the commit is not known."""
    if not commit:
        return None
    return TESTED.startswith(commit) or commit.startswith(TESTED)
