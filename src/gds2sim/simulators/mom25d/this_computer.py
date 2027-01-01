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
"""Where mom25d is on this computer, and which release of mom25d gds2sim was tested with.

mom25d is not in the Python environment of gds2sim: it has its own (it needs numba, and a newer mom25d is tried
there without touching gds2sim). What is stored: ~/.gds2sim/mom25d.json, or the file that GDS2SIM_MOM25D names:

    {"python": "<the python of the mom25d environment>"}

environment.py keeps more there: "installed" (the python of the environment that it made), "offered" and "unfit".

TESTED is the newest release of mom25d that this version of gds2sim was tested with: the reference models were solved
with it and compared. It changes only together with those results (doc/architecture). environment.py installs the
newest release, which can be a newer one: that runs, with a note in the log of every run. An older one runs with a
warning.
"""

import json
import os
import re

CHOICE_ENV = "GDS2SIM_MOM25D"
DEFAULT_FILE = os.path.join("~", ".gds2sim", "mom25d.json")

TESTED = "0.3.1"        # of 2027-01-01. The first release that solves thin films (MIM capacitors)
# what standing() says about a mom25d
SAME, EARLIER, NEWER, OWN, UNKNOWN = "same", "earlier", "newer", "own", "unknown"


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


def numbers (release):
    """(0, 3, 1) for "0.3.1", "v0.3.1" or "0.3.1rc1", to compare two releases. None if it has no number."""
    found = re.match(r"v?(\d+(?:\.\d+)*)", release or "")
    if not found:
        return None
    parts = [int(part) for part in found.group(1).split(".")]
    while len(parts) > 1 and parts[-1] == 0:
        parts.pop()
    return tuple(parts)


def is_newer (release, other):
    """Whether a release is newer than another one. False if one of them has no number."""
    one, two = numbers(release), numbers(other)
    return one is not None and two is not None and one > two


def standing (found):
    """How a mom25d compares with the tested release: SAME, EARLIER, NEWER, UNKNOWN, or OWN for a source of the
    designer with the number of the tested release, which can have changes since.

    found: what the runner says about it (runner.installed())."""
    release = found.get("release") or found.get("version")
    if numbers(release) is None:
        return UNKNOWN
    if is_newer(TESTED, release):
        return EARLIER
    if is_newer(release, TESTED):
        return NEWER
    return OWN if found.get("source") and not found.get("release") else SAME


def name_of (found):
    """"mom25d 0.3.1", with the commit if it is not a release."""
    release, commit = (found.get("release") or "").lstrip("v"), found.get("commit") or ""
    return " ".join(["mom25d", release or found.get("version") or "of an unknown version"]) + (
        f", commit {commit[:10]}" if commit and not release else "")


def remark (found):
    """A line for the log of a run if its mom25d is not the tested release, "" if it is."""
    how = standing(found)
    if how == SAME:
        return ""
    if how == UNKNOWN:
        return "WARNING: this result is from a mom25d whose version can't be told."
    if how == EARLIER:
        return (f"WARNING: this result is from {name_of(found)}, which is older than the release that this version of "
                f"gds2sim was tested with ({TESTED}). Results can differ.")
    return f"Note: solved with {name_of(found)}. This version of gds2sim was tested with the release {TESTED}."
