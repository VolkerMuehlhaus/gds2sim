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
"""The examples that come with setupSim, for File > Examples (examples_browser.py).

Each example is a folder in examples/ with everything that its model needs: the settings file (or the model script, if
the tabs can't show all that it does), the layout and the stackup. example.json says what the table shows and what the
search finds, layout.png is the picture. A new example is a new folder, nothing changes in the program.

The folders are a part of the package, so they are there after an installation with pip, also without internet. They
are never opened in place: copy_example() makes a copy for the designer. No Qt in here.
"""

import hashlib
import json
import os
import shutil
from dataclasses import dataclass, field

FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "examples")
ABOUT = "example.json"
PICTURE = "layout.png"
README = "README.md"        # if an example has one, it opens with the example (its pictures are copied with it)
# in a copy: the files of the example as they were copied, to tell a copy of an older version from one that was changed
STAMP = ".example_version.json"

# the groups of the table, by simulator
GROUPS = {"palace": "FEM EM (AWS Palace)", "elmer": "FEM EM (Elmer)", "openems": "FDTD (openEMS)",
          "mom25d": "MoM 2.5D (experimental)", "elmer_thermal": "FEM thermal (Elmer)"}

# how large a model is, by the time and the memory that the solver needs on a notebook with 4 cores. Time and memory both
# count, the worse one decides
SIZES = {"small": "up to 5 minutes and 4 GB", "medium": "up to 30 minutes and 8 GB", "large": "more than that"}

SOURCES = {"gds2palace": "https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/",
           "gds2openEMS": "https://github.com/VolkerMuehlhaus/gds2openEMS/blob/main/",
           "setupEM": "https://github.com/VolkerMuehlhaus/setupEM/blob/main/",
           "gds2sim": "https://github.com/VolkerMuehlhaus/gds2sim/blob/main/"}


@dataclass(frozen=True)
class Example:
    folder: str             # with all files of the example
    title: str
    simulator: str          # name in gds2sim
    ports: int
    frequency: str          # "0-50 GHz", "" for a thermal model
    size: str               # one of SIZES
    run: str                # what the size is based on: unknowns or cells, memory, time
    text: str               # what it shows, in one to three sentences
    keywords: tuple = field(default=())
    source: str = ""        # where it comes from: "gds2palace:workflow/palace_L2n0.py"
    more: str = ""          # a page that tells more about it, the same way

    @property
    def name(self):
        return os.path.basename(self.folder)

    @property
    def group(self):
        return GROUPS[self.simulator]

    @property
    def model(self):
        """The file that is opened: the settings file, or the model script"""
        files = {os.path.splitext(name)[1].lower(): name for name in os.listdir(self.folder)}
        return os.path.join(self.folder, next(files[end] for end in (".simcfg", ".tsimcfg", ".py") if end in files))

    @property
    def picture(self):
        return os.path.join(self.folder, PICTURE)

    @property
    def readme(self):
        """README.md of the example, or "" if it has none"""
        path = os.path.join(self.folder, README)
        return path if os.path.isfile(path) else ""

    @property
    def link(self):
        """The web page to read more"""
        package, _, path = (self.more or self.source).partition(":")
        return SOURCES[package] + path if path else ""


def load_examples(folder=FOLDER):
    """All examples, in the order of the groups, and in a group as example.json says ("order")."""
    found = []
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else ():
        about = os.path.join(folder, name, ABOUT)
        if os.path.isfile(about):
            with open(about, encoding="utf-8") as f:
                data = json.load(f)
            order = data.pop("order", 0)
            data["keywords"] = tuple(data.get("keywords", ()))
            found.append((list(GROUPS).index(data["simulator"]), order, Example(os.path.join(folder, name), **data)))
    return [example for _group, _order, example in sorted(found, key=lambda entry: entry[:2])]


def matches(example, words):
    """True if an example has all words of a search, whole or in part, in what the table shows or in its keywords.
    The text is not searched: a word that is only mentioned there would find too much."""
    content = " ".join((example.title, example.group, example.frequency, example.size, *example.keywords,
                        f"{example.ports} ports")).lower()
    return all(word in content for word in words.lower().replace(",", " ").split())


def place_for(example, folder):
    """The folder for the copy of an example: <folder>/<name of the example>"""
    return os.path.join(os.path.abspath(folder), example.name)


def free_place_for(example, folder):
    """The same, or with a number if there is such a folder: ..._2, ..._3"""
    place, number = place_for(example, folder), 2
    while os.path.exists(place):
        place, number = f"{place_for(example, folder)}_{number}", number + 1
    return place


def copied_model(example, place):
    """The model in an earlier copy of an example, None if it is not there"""
    path = os.path.join(place, os.path.basename(example.model))
    return path if os.path.isfile(path) else None


def readme_of_copy(example, model):
    """The README to show with an opened example: the one of the copy (model: its file), else the example's own, or
    "" if it has none"""
    if not example.readme:
        return ""
    copied = os.path.join(os.path.dirname(model), README)
    return copied if os.path.isfile(copied) else example.readme


def _files_to_copy(example):
    left_out = (ABOUT,) if example.readme else (ABOUT, PICTURE)       # a README shows the layout picture
    return [name for name in sorted(os.listdir(example.folder))
            if name not in left_out and os.path.isfile(os.path.join(example.folder, name))]


def _checksum(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def _example_checksums(example):
    return {name: _checksum(os.path.join(example.folder, name)) for name in _files_to_copy(example)}


def copy_example(example, place):
    """Copy an example to the new folder place. Returns the file to open. OSError if that is not possible."""
    os.makedirs(place)
    for name in _files_to_copy(example):
        # not the rights: an installation can be read-only
        shutil.copyfile(os.path.join(example.folder, name), os.path.join(place, name))
    with open(os.path.join(place, STAMP), "w", encoding="utf-8") as f:
        json.dump({"example": example.name, "files": _example_checksums(example)}, f, indent=1)
    return copied_model(example, place)


def state_of_copy(example, place):
    """An earlier copy of an example: "current", "older" (copied from an older version of the example), or
    "differs" (a copy without the record of what was copied, whose files are not the example's: from an older
    version, or changed since)"""
    try:
        with open(os.path.join(place, STAMP), encoding="utf-8") as f:
            copied = json.load(f)["files"]
    except (OSError, ValueError, KeyError, TypeError):
        copied = None
    if copied is not None:
        return "current" if copied == _example_checksums(example) else "older"
    for name, checksum in _example_checksums(example).items():
        path = os.path.join(place, name)
        if not os.path.isfile(path) or _checksum(path) != checksum:
            return "differs"
    return "current"
