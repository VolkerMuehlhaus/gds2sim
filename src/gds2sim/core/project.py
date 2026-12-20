########################################################################
#
# Copyright 2025-2026 Volker Muehlhaus and IHP PDK Authors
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

"""The project file: one layout, several analyses (file format 2.0, *.simproj).

A project has the layout once: GDSII file, stackup, cell and stackup variables. An analysis is one simulation of
this layout: a name, a simulator, its settings (with the name and folder of its model) and its ports or its heat
sources.

    {
        "application": "setupSim",
        "data_format": "2.0",
        "layout": {"GdsFile": "chip.gds", "SubstrateFile": "SG13G2_300um.xml", "cellname": "",
                   "variable_overrides": {}},
        "current": "em",
        "analyses": [
            {"name": "em", "simulator": "palace", "settings": {...}, "ports": [...]},
            {"name": "thermal", "simulator": "elmer_thermal", "settings": {...}, "thermal": [...]}
        ]
    }

The settings, the ports and the heat sources are written as a settings file of setupEM or setupThermal has them
(format 1.0: *.simcfg, *.tsimcfg), with the same names. So an analysis goes into such a file and comes back from it
without a change: Project.settings_file() and Project.take_settings_file(). The files in format 1.0 stay what the
KLayout plug-in, setupEM and EMStudio read and write.

An analysis that came from a settings file, e.g. from the export of a layout tool, remembers that file:

    "export": {"file": "chip_em.simcfg", "state": "..."}

state stands for the ports, heat sources and layout settings that the file had when the analysis took them
(export_state()), so that a new export is noticed. The settings file names the project as "project", in turn.

The rules:

- A key that this module doesn't know is kept when the file is written, in the project and in each analysis.
- A file or folder inside the folder of the project file is written relative to it, so that the folder can be moved
  or copied to another computer. Project has absolute paths.
- The stackup is the one of the project for the simulators that can share it (Palace, Elmer EM, Elmer thermal). An
  openEMS model needs a stackup file of its own kind, so an openEMS analysis keeps its stackup in its settings, as
  "SubstrateFile". This rule goes away when there is one stackup file for all simulators.
- An analysis can have its own layout when needed (a thermal export is another GDSII file than the EM export): the
  LAYOUT_KEYS that differ are in its settings, and win over the ones of the project.
- A file of a later 2.x format is read. A file of another format (3.0) is refused.

Reading raises ModelError. Only Python's standard library is used here.
"""

import copy
import dataclasses
import hashlib
import json
import os
import pathlib

from . import settings as settings_description
from .messages import ModelError

APPLICATION = "setupSim"
DATA_FORMAT = "2.0"
SUFFIX = "simproj"

# the layout, once for all analyses; the other values of a settings file belong to its analysis
LAYOUT_KEYS = ("GdsFile", "SubstrateFile", "cellname", "variable_overrides")
LAYOUT_FILES = ("GdsFile", "SubstrateFile")
SETTINGS_FOLDERS = ("sim_path",)
LAYOUT = "GdsFile"
STACKUP = "SubstrateFile"
# simulators whose stackup files are of another kind than the ones of the project: their analyses keep their own
OWN_STACKUP = settings_description.OPENEMS

# format 1.0: the program that a settings file says it is for, and the ending of its file name
OLD_PROGRAMS = {"em": ("setupEM", "simcfg"), "thermal": ("setupThermal", "tsimcfg")}
# keys of a settings file in format 1.0 that don't go into an analysis: its head, the values (they are split into
# layout and settings), the simulator, and the links to the model script next to that file
_OLD_FILE_KEYS = ("application", "data_format", "saved_values", "elmer_mode", "simulator", "written_with",
                  "model_script", "project")
# what a layout tool writes into a settings file at each export
_EXPORT_OBJECTS = ("ports", "thermal")
_EXPORT_VALUES = ("GdsFile", "SubstrateFile", "cellname", "purpose")
# the simulators that a settings file of setupEM or setupThermal can name: by its kind and by "elmer_mode". setupSim
# writes the name of any other simulator as "simulator"
_OLD_SIMULATORS = ("palace", "elmer", "elmer_thermal")
_SPLIT_REGION_KEYS = ("pieces", "piece_of")


def physics_of(simulator):
    """"em" or "thermal" for the name of a simulator, None for a name that this version doesn't know."""
    if simulator not in settings_description.SIMULATORS:
        return None
    return "thermal" if simulator in settings_description.THERMAL else "em"


@dataclasses.dataclass
class Analysis:
    """One simulation of the layout."""
    name: str
    simulator: str                  # "palace", "elmer", "elmer_thermal", "openems"
    settings: dict = dataclasses.field(default_factory=dict)    # as in a settings file, without the layout
    more: dict = dataclasses.field(default_factory=dict)        # "ports" or "thermal", and keys of other tools
    export: str = None              # the settings file that it came from, None: none
    export_state: str = None        # export_state() of that file when its ports and layout were taken

    @property
    def physics(self):
        return physics_of(self.simulator)

    @property
    def own_layout(self):
        """The GDSII file of this analysis if it has one of its own, None if it has the one of the project."""
        return self.settings.get(LAYOUT) or None

    def copy(self, name):
        return dataclasses.replace(self, name=name, settings=copy.deepcopy(self.settings),
                                   more=copy.deepcopy(self.more))


@dataclasses.dataclass
class Project:
    """A layout and its analyses. Files and folders are absolute paths here."""
    layout: dict = dataclasses.field(default_factory=dict)      # LAYOUT_KEYS
    analyses: list = dataclasses.field(default_factory=list)
    current: str = None             # the analysis that was open last
    more: dict = dataclasses.field(default_factory=dict)        # keys of other tools
    data_format: str = DATA_FORMAT
    # layout files that the file named relative to its folder although they are outside of it (../stackup.xml):
    # written that way again
    relative: dict = dataclasses.field(default_factory=dict, repr=False, compare=False)

    # ------------------------------------------------------------ analyses

    def names(self):
        return [analysis.name for analysis in self.analyses]

    def has(self, name):
        return any(_same_name(name, analysis.name) for analysis in self.analyses)

    def analysis(self, name=None):
        """The analysis of a name. None: the one that was open last, else the first."""
        if name is None:
            if not self.analyses:
                raise ModelError("The project has no analysis.")
            name = self.current if self.current is not None and self.has(self.current) else self.analyses[0].name
        for analysis in self.analyses:
            if _same_name(name, analysis.name):
                return analysis
        raise ModelError(f"The project has no analysis '{name}'. It has: {', '.join(self.names()) or 'none'}.")

    def free_name(self, wish):
        """wish, or wish with a number: a name that no analysis has yet."""
        wish = _checked_name(wish)
        name, number = wish, 1
        while self.has(name):
            number += 1
            name = f"{wish}_{number}"
        return name

    def add(self, analysis):
        analysis.name = _checked_name(analysis.name)
        if self.has(analysis.name):
            raise ModelError(f"The project already has an analysis '{analysis.name}'.")
        self.analyses.append(analysis)
        if self.current is None:
            self.current = analysis.name
        return analysis

    def remove(self, name):
        analysis = self.analysis(name)
        if len(self.analyses) == 1:
            raise ModelError("A project needs one analysis: the last one can't be removed.")
        self.analyses.remove(analysis)
        if self.current is not None and _same_name(self.current, analysis.name):
            self.current = self.analyses[0].name

    def rename(self, name, new_name):
        analysis = self.analysis(name)
        new_name = _checked_name(new_name)
        if self.has(new_name) and not _same_name(new_name, analysis.name):
            raise ModelError(f"The project already has an analysis '{new_name}'.")
        if self.current is not None and _same_name(self.current, analysis.name):
            self.current = new_name
        analysis.name = new_name

    def same_models(self):
        """Analyses that would write the same model script: [(name, name, model name)]. Two analyses with one model
        name and one folder overwrite the script and the settings copy of each other."""
        found, seen = [], {}
        for analysis in self.analyses:
            model = analysis.settings.get("model_basename")
            if not model:
                continue
            key = (os.path.normcase(os.path.abspath(str(analysis.settings.get("sim_path") or ""))),
                   os.path.normcase(str(model)))
            if key in seen:
                found.append((seen[key], analysis.name, model))
            else:
                seen[key] = analysis.name
        return found

    # ------------------------------------------------------------ format 1.0

    def settings_file(self, name=None):
        """An analysis as a settings file in format 1.0 has it (*.simcfg, *.tsimcfg): the layout and its settings as
        one list of values, and its ports or heat sources."""
        analysis = self.analysis(name)
        if analysis.physics is None:
            raise ModelError(f"Analysis '{analysis.name}' is for the simulator '{analysis.simulator}', which this "
                             "version of gds2sim doesn't know.")
        values = {key: copy.deepcopy(self.layout[key]) for key in LAYOUT_KEYS if key in self.layout}
        values.update(copy.deepcopy(analysis.settings))
        data = {"application": OLD_PROGRAMS[analysis.physics][0], "data_format": "1.0", "saved_values": values}
        data.update(copy.deepcopy(analysis.more))
        if analysis.physics == "em":
            data["elmer_mode"] = analysis.simulator == "elmer"
        if analysis.simulator not in _OLD_SIMULATORS:
            data["simulator"] = analysis.simulator
        return data

    def take_settings_file(self, data, name=None, simulator=None, own_layout=False):
        """Put the content of a settings file in format 1.0 into the analysis name: its layout becomes the layout of
        the project, the other values the settings of the analysis. An analysis that the project doesn't have is
        added. What an analysis has of its own (GDSII file and cell, stackup) stays its own, and is shared again
        when it is the one of the project.

        Args:
            data: the content of a *.simcfg or *.tsimcfg file
            name: the analysis. None: "em" or "thermal", by the kind of file
            simulator: its simulator, if the caller knows it. None: what the file says ("simulator", "elmer_mode")
            own_layout: the layout of the project stays as it is, for the other analyses: what differs from it
                becomes the analysis's own

        Returns:
            the analysis
        """
        physics = old_physics(data)
        if any(data.get(key) for key in _SPLIT_REGION_KEYS):
            raise ModelError("These are the settings of a split region, which is a set of settings files. It can't "
                             "be an analysis of a project.")
        if simulator is None:
            simulator = old_simulator(data)
        if physics_of(simulator) != physics:
            raise ModelError(f"The settings are for {_kind_text(physics)}, not for the simulator '{simulator}'.")
        values = copy.deepcopy(data.get("saved_values") or {})
        own = set(LAYOUT_KEYS) if own_layout and self.layout else self._own_layout_keys(name or physics)
        other_file = "GdsFile" in own and not _same_value("GdsFile", values, self.layout)
        for key in LAYOUT_KEYS:
            if key not in values or (key == STACKUP and simulator in OWN_STACKUP):
                continue
            if key == "cellname" and other_file:
                continue                # a cell of the analysis's own file, also if it has the same name
            if key not in own:
                self.layout[key] = values.pop(key)
            elif _same_value(key, values, self.layout):
                del values[key]         # the one of the project
        more = {key: copy.deepcopy(value) for key, value in data.items() if key not in _OLD_FILE_KEYS}
        if name is None:
            name = physics
        if self.has(name):
            analysis = self.analysis(name)
            analysis.simulator = simulator
            analysis.settings = values
            analysis.more.update(more)
        else:
            analysis = self.add(Analysis(name, simulator, values, more))
        return analysis

    def _own_layout_keys(self, name):
        """The LAYOUT_KEYS that an analysis has of its own already. The stackup of an openEMS analysis is no choice
        of the designer: with another simulator, the analysis has the one of the project."""
        if not self.has(name):
            return set()
        analysis = self.analysis(name)
        return {key for key in LAYOUT_KEYS if key in analysis.settings
                and not (key == STACKUP and analysis.simulator in OWN_STACKUP)}

    # ------------------------------------------------------------ the file

    def data(self, folder=None):
        """The content of the project file, for JSON. folder: where the file is, for relative paths."""
        layout = copy.deepcopy(self.layout)
        for key in LAYOUT_FILES:
            if layout.get(key):
                layout[key] = _path_for_file(layout[key], folder, kept_relative=self.relative.get(key))
        data = {"application": APPLICATION, "data_format": self.data_format, "layout": layout}
        if self.current is not None:
            data["current"] = self.current
        data["analyses"] = []
        for analysis in self.analyses:
            settings = copy.deepcopy(analysis.settings)
            for key in SETTINGS_FOLDERS + LAYOUT_FILES:
                if settings.get(key):
                    settings[key] = _path_for_file(settings[key], folder)
            entry = copy.deepcopy(analysis.more)
            entry.update({"name": analysis.name, "simulator": analysis.simulator, "settings": settings})
            first = ["name", "simulator", "settings"]
            if analysis.export:
                entry["export"] = {"file": _path_for_file(analysis.export, folder), "state": analysis.export_state}
                first.insert(2, "export")
            # name, simulator and settings first: easier to read
            ordered = {key: entry[key] for key in first}
            ordered.update(entry)
            data["analyses"].append(ordered)
        for key, value in self.more.items():
            data.setdefault(key, copy.deepcopy(value))
        return data


def old_physics(data):
    """"em" or "thermal" for the content of a settings file in format 1.0. ModelError if it is none."""
    application = data.get("application") if isinstance(data, dict) else None
    for physics, (program, _suffix) in OLD_PROGRAMS.items():
        if application == program:
            return physics
    raise ModelError("This is not a settings file of setupEM or setupThermal.")


def old_simulator(data):
    """The simulator of the content of a settings file in format 1.0."""
    physics = old_physics(data)
    named = data.get("simulator")
    if isinstance(named, str) and physics_of(named) == physics:
        return named
    return "elmer_thermal" if physics == "thermal" else "elmer" if data.get("elmer_mode") else "palace"


def export_state(data):
    """A short text that stands for what a layout tool writes into a settings file: ports, heat sources, layout file,
    stackup, cell and purposes. It is another one after an export with other ports. The other settings and the links
    don't count."""
    values = data.get("saved_values") or {}
    part = [[key, data.get(key)] for key in _EXPORT_OBJECTS] + [[key, values.get(key)] for key in _EXPORT_VALUES]
    return hashlib.sha256(json.dumps(part, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:16]


def is_project(data):
    """True for the content of a project file, of any 2.x format."""
    return (isinstance(data, dict) and data.get("application") == APPLICATION
            and str(data.get("data_format", "")).split(".")[0] == DATA_FORMAT.split(".")[0])


def from_data(data, folder=None):
    """The project of the content of a project file. folder: where the file is, for relative paths."""
    if not isinstance(data, dict) or data.get("application") != APPLICATION:
        raise ModelError("This is not a project file of setupSim.")
    if not is_project(data):
        raise ModelError(f"The project file has the format {data.get('data_format')}. This version of gds2sim reads "
                         f"the format {DATA_FORMAT}: it is too old for this file.")
    layout = data.get("layout", {})
    entries = data.get("analyses", [])
    if not isinstance(layout, dict) or not isinstance(entries, list):
        raise ModelError("The project file is damaged: its layout or its list of analyses can't be read.")
    project = Project(layout=copy.deepcopy(layout), data_format=_later_format(data.get("data_format")),
                      more={key: copy.deepcopy(value) for key, value in data.items()
                            if key not in ("application", "data_format", "layout", "current", "analyses")})
    if folder is not None:
        for key in LAYOUT_FILES:
            stored = project.layout.get(key)
            if stored and isinstance(stored, str) and not _is_absolute(stored):
                project.layout[key] = _path_from_file(stored, folder)
                if _path_for_file(project.layout[key], folder) != str(stored).replace("\\", "/"):
                    project.relative[key] = project.layout[key]     # outside of the folder: ../stackup.xml
    for number, entry in enumerate(entries, 1):
        if not isinstance(entry, dict) or not isinstance(entry.get("name"), str) \
                or not isinstance(entry.get("simulator"), str) or not isinstance(entry.get("settings", {}), dict):
            raise ModelError(f"The project file is damaged: analysis {number} of its list can't be read. An analysis "
                             "needs a name, a simulator and its settings.")
        settings = copy.deepcopy(entry.get("settings", {}))
        if folder is not None:
            for key in SETTINGS_FOLDERS + LAYOUT_FILES:
                if settings.get(key) and isinstance(settings[key], str):
                    settings[key] = _path_from_file(settings[key], folder)
        known, export, state = ["name", "simulator", "settings"], entry.get("export"), None
        if isinstance(export, dict) and isinstance(export.get("file"), str) and export["file"]:
            known.append("export")
            export, state = export["file"], export.get("state")
            export = export if folder is None else _path_from_file(export, folder)
        else:
            export = None
        project.add(Analysis(entry["name"], entry["simulator"], settings,
                             {key: copy.deepcopy(value) for key, value in entry.items() if key not in known},
                             export, state))
    if not project.analyses:
        raise ModelError("The project file has no analysis.")
    current = data.get("current")
    project.current = project.analysis(current).name if isinstance(current, str) and project.has(current) \
        else project.analyses[0].name
    return project


def read(path):
    """The project of a project file."""
    try:
        with open(path, encoding="utf-8") as file:
            data = json.load(file)
    except OSError as error:
        raise ModelError(f"The project file {path} can't be read: {error.strerror or error}") from None
    except ValueError:
        raise ModelError(f"{path} is not a project file of setupSim: it can't be read as JSON.") from None
    try:
        return from_data(data, os.path.dirname(os.path.abspath(path)))
    except ModelError as error:
        raise ModelError(f"{path}: {error}") from None


def write(project, path):
    """Write the project file. A file that can't be written raises ModelError, and the file that was there before
    stays as it was: the new one is written next to it and then takes its place."""
    try:
        text = json.dumps(project.data(os.path.dirname(os.path.abspath(path))), indent=4) + "\n"
    except (TypeError, ValueError) as error:
        raise ModelError(f"The project file {path} can't be written: {error}") from None
    place = os.path.realpath(path)      # where a link points to: the link stays
    new = place + ".new"
    try:
        with open(new, "w", encoding="utf-8") as file:
            file.write(text)
            file.flush()
            os.fsync(file.fileno())
        os.replace(new, place)
    except OSError as error:
        try:
            os.remove(new)
        except OSError:
            pass
        raise ModelError(f"The project file {path} can't be written: {error.strerror or error}") from None


def from_settings_file(data, name=None, simulator=None):
    """A project with one analysis, from the content of a settings file in format 1.0 (*.simcfg, *.tsimcfg). Its
    files must be absolute paths already."""
    project = Project()
    project.take_settings_file(data, name, simulator)
    return project


# ---------------------------------------------------------------- names and paths

def _same_name(a, b):
    return str(a).strip().lower() == str(b).strip().lower()


def _same_value(key, values, others):
    """True if a layout key has the same value in both, or none in both."""
    a, b = values.get(key) or None, others.get(key) or None
    if key in LAYOUT_FILES and a and b:
        a, b = (os.path.normcase(os.path.normpath(str(path).replace("\\", "/"))) for path in (a, b))
    return a == b


def _checked_name(name):
    name = str(name).strip() if name is not None else ""
    if not name:
        raise ModelError("An analysis needs a name.")
    return name


def _kind_text(physics):
    return "a thermal model" if physics == "thermal" else "an EM model"


def _later_format(data_format):
    """What a project that was read writes as its format: 2.0, or the later 2.x of the file, whose keys are kept."""
    try:
        minor = int(str(data_format).split(".")[1])
    except (IndexError, ValueError):
        minor = 0
    return str(data_format) if minor > 0 else DATA_FORMAT


def _is_absolute(path):
    """True for an absolute path of this or the other operating system: a file written on Windows names D:/... or a
    network path, which Linux takes as relative."""
    path = str(path)
    return os.path.isabs(path) or bool(pathlib.PureWindowsPath(path).drive) or path.startswith(("/", "\\"))


def _path_from_file(stored, folder):
    """The absolute path of what the file names, with forward slashes."""
    if _is_absolute(stored):
        return stored
    return os.path.normpath(os.path.join(folder, str(stored).replace("\\", "/"))).replace("\\", "/")


def _path_for_file(path, folder, kept_relative=None):
    """A path as the file gets it: relative to folder if it is inside of it, or if the file had it relative before
    (kept_relative: the absolute path that it named then)."""
    path = str(path)
    if folder is None or not os.path.isabs(path):
        return path         # no folder, a path of the other operating system, or one that was never found
    try:
        relative = os.path.relpath(os.path.abspath(path), os.path.abspath(folder))
    except ValueError:      # another drive (Windows)
        return path
    outside = relative == os.pardir or relative.startswith(os.pardir + os.sep)
    if outside:
        same = kept_relative and os.path.normcase(os.path.abspath(kept_relative)) == \
            os.path.normcase(os.path.abspath(path))
        if not same:
            return path
    return relative.replace("\\", "/")
