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

"""The simulator that a window is set up for, and what follows from it.

setupSim doesn't ask "Palace or Elmer?". It asks the simulator of gds2sim what it can do (its capabilities), which
settings it has (the description of the settings) and what its model scripts look like. So another simulator needs no
new questions in the tabs. No Qt in here.

What is not a property of the simulator, but a choice of setupSim, is in the tables OFFERED and NOT_OFFERED.
"""

import functools
import os
import re

from gds2sim import simulators
from gds2sim.core import settings as settings_description
from gds2sim.core import utilities as core_utilities

if __package__ in (None, ""):
    from script_model import OPENEMS_RUN_CALLS
else:
    from .script_model import OPENEMS_RUN_CALLS

# the simulators that setupSim offers, by what is simulated; the first one is the start value
OFFERED = {"em": ("palace", "elmer", "openems"), "thermal": ("elmer_thermal",)}

# settings that a simulator has, but that setupSim doesn't offer for it, with the reason
_FOR_PIECES = "set by the program for the pieces of a split region, not by hand"
NOT_OFFERED = {"palace": {"wall_extension": _FOR_PIECES},
               "elmer": {"wall_extension": _FOR_PIECES,
                         "conductor_model": "volume conductors in Elmer EM models are not tried from the GUI yet",
                         "filled_metals": "the old name of conductor_model"},
               "elmer_thermal": {"ELMER_MPI_THREADS": "setupThermal has no field for it, and a thermal model on "
                                                      "several processes is not tried from the GUI yet"}}

# the name of the solver for "Check Solver Installation" (solver_check.py)
SOLVER_CHECKS = {"palace": "Palace", "elmer": "Elmer", "elmer_thermal": "Elmer"}
# openEMS has no entry: its check is Simulator.installed() of gds2sim, which the window asks before it builds a model


# what the 3D field viewer calls the files of a simulator (field_viewer.py: array names, units, what to show first).
# A simulator without field output from the window has no entry.
FIELD_VIEWER_SOURCE = {"palace": "palace", "elmer": "elmer_em", "elmer_thermal": "elmer_thermal", "openems": "openems"}


def get(name):
    """The simulator of gds2sim with this name: 'palace', 'elmer', 'elmer_thermal'."""
    return simulators.get(name)


def offered(physics):
    """The simulators that setupSim offers for 'em' or 'thermal' models."""
    return [get(name) for name in OFFERED[physics]]


@functools.lru_cache(maxsize=None)
def _settings(name):
    return frozenset(get(name).settings)


def has_setting(simulator, key):
    """Does the simulator read settings[key]?"""
    return key in _settings(simulator.name)


@functools.lru_cache(maxsize=None)
def _settings_of_all():
    return frozenset(key for simulator in simulators.SIMULATORS for key in simulator.settings)


def of_another_simulator(simulator, key):
    """Is settings[key] a setting of another simulator, which this one doesn't read?"""
    return key in _settings_of_all() and not has_setting(simulator, key)


def offers(simulator, key):
    """Does setupSim show settings[key] for this simulator?"""
    return has_setting(simulator, key) and key not in NOT_OFFERED.get(simulator.name, {})


# What a form of settings shows (settings_form.py). 'expert' settings are for model scripts. Settings of the scope
# 'preference' come from the Preferences, those of the scope 'control' are set by the program when it runs a model.
LEVELS_IN_A_FORM = ("basic", "advanced")
SCOPES_IN_A_FORM = ("model", "run")


def settings_to_show(simulator, skip_groups=(), taken=(), scopes=SCOPES_IN_A_FORM):
    """The settings of a simulator for a form, {group: [Setting, ...]}, in the order of their description.
    skip_groups: the groups that have their own tab. taken: settings that have their own fields or window.
    scopes: also 'preference' for the form of the Preferences window."""
    groups = {}
    for key, setting in simulator.settings.items():
        if setting.group in skip_groups or key in taken or not offers(simulator, key):
            continue
        # a preference of the user is shown at every level: it is no setting of a model script
        if setting.scope in scopes and (setting.level in LEVELS_IN_A_FORM or setting.scope == "preference"):
            groups.setdefault(setting.group, []).append(setting)
    return groups


# What the lists call the boundaries of Palace and Elmer. PML is the same as ABC for them. A port wall is only for
# single sides, for every simulator (the window for the box sides adds it).
PORT_WALL = "PORTWALL"
BOX_BOUNDARY_NAMES = {"boundary": {"Absorbing": "ABC", "PEC": "PEC", "PMC": "PMC"}}


def box_boundary_names(setting):
    """{text in a list: value} of the boundaries that one list for all box sides offers."""
    if setting.key in BOX_BOUNDARY_NAMES:
        return dict(BOX_BOUNDARY_NAMES[setting.key])
    return {text: value for text, value in zip(setting.choice_labels or setting.choices, setting.choices)
            if value != PORT_WALL}


def box_boundary(simulator):
    """The setting that has the boundary of each side of the simulation box: settings['boundary'] of Palace and
    Elmer, settings['Boundaries'] of openEMS. None if the simulator has no such setting."""
    for key, setting in simulator.settings.items():
        if setting.group == "Simulation box" and setting.per_side == 6 and setting.choices and offers(simulator, key):
            return setting
    return None


def _walls(boundary):
    """the sides with a port wall in a list of six boundaries; None if it is no such list"""
    if not isinstance(boundary, (list, tuple)) or len(boundary) != len(BOX_SIDES):
        return None
    return [side for side, value in zip(BOX_SIDES, boundary) if str(value).upper() == PORT_WALL]


def port_wall_sides(values):
    """The port walls of a model (values: its saved_values), for every simulator. Port walls belong to the layout,
    and a layout tool writes them into 'boundary', also in the file of an openEMS model, which has its boundaries in
    'Boundaries'. So 'boundary' counts where a file has both; same_port_walls() keeps them the same."""
    walls = _walls(values.get("boundary"))
    return (_walls(values.get("Boundaries")) or []) if walls is None else walls


def with_port_walls(boundary, walls, other):
    """A list of six boundaries with port walls at these sides only. A side that had one before gets the boundary
    that most of the other sides have, or `other` if all have one."""
    rest = [value for value in boundary if str(value).upper() != PORT_WALL]
    plain = max(rest, key=rest.count) if rest else other
    return [PORT_WALL if side in walls else plain if str(value).upper() == PORT_WALL else value
            for side, value in zip(BOX_SIDES, boundary)]


def same_port_walls(values, key):
    """Before settings are saved: 'boundary' gets the port walls of the boundaries in use, settings[key]."""
    if key != "boundary" and _walls(values.get("boundary")) is not None:
        values["boundary"] = with_port_walls(values["boundary"], _walls(values[key]) or [], "ABC")


def fields_at_chosen_frequencies(simulator):
    """Field output at the frequencies of a list (settings['fdump'])."""
    return simulator.capabilities.field_output == "at chosen frequencies"


def fields_at_all_frequencies(simulator):
    """Field output is on or off, for all frequencies that are solved: one checkbox instead of a list."""
    return simulator.capabilities.field_output == "at all solved frequencies"


def stale_name_prefixes(simulator):
    """The start of a model name that belongs to another simulator, e.g. 'elmer_' for Palace: a model name taken
    over from a model of the other simulator loses it."""
    own = simulator.name.split("_")[0] + "_"
    names = [name for group in OFFERED.values() for name in group]
    return sorted({name.split("_")[0] + "_" for name in names} - {own})


# ---------------------------------------------------------------- settings that are no longer supported

def drop_unsupported(values):
    """Take the settings of the mesher easyMesh, which is no longer supported, out of the values of a file that
    was opened. Returns lines for the designer: one if the file had easyMesh switched on, because its model now gets
    the standard mesh."""
    found = [key for key in settings_description.EASYMESH_SETTINGS if key in values]
    wanted = bool(values.get("easyMesh"))
    for key in found:
        del values[key]
    if not wanted:
        return []
    return ["⚠️ This file has the mesher easyMesh switched on, which is no longer supported. The model is built "
            f"with the standard mesh. Left out: {', '.join(found)}."]


# ---------------------------------------------------------------- the stackup file
# The designer chooses the stackup file for each simulator. setupSim never changes it: it only says so when the name
# of the file is for the other kind of simulator. The word in the file name, by the kind of mesh of the simulator.
BOX_SIDES = ("xmin", "xmax", "ymin", "ymax", "zmin", "zmax")
STACKUP_NAME_WORDS = {"gmsh": ("FEM", "Palace and Elmer"), "grid": ("FDTD", "openEMS")}


def stackup_note(simulator, path):
    """A line for the designer if the name of the stackup file says that it is for the other kind of simulator
    (SG13G2_FEM_300um.xml for an openEMS model), else ""."""
    name = os.path.basename(str(path or ""))
    if core_utilities.for_all_simulators(name):
        return ""
    for kind, (word, users) in STACKUP_NAME_WORDS.items():
        if kind != simulator.mesh_kind and re.search(rf"(?<![A-Za-z]){word}(?![A-Za-z])", name, re.IGNORECASE):
            return (f"⚠️ The stackup {name} is named for {users} ({word}), and this is a model for "
                    f"{simulator.label}. The stackups of the two kinds of simulators describe some layers in "
                    "different ways, and the wrong one can give wrong results. If this is not what you want, "
                    "choose the stackup for this simulator on the Input Files tab.\n")
    return ""


def stackup_bar(simulator, path):
    """The same in one sentence, for the bar at the top of the window."""
    if not stackup_note(simulator, path):
        return ""
    return (f"The stackup {os.path.basename(str(path))} is named for another kind of simulator than "
            f"{simulator.label}. Choose the stackup for this simulator on the Input Files tab.")


def export_note(simulator, data):
    """A line for the designer if a settings file, e.g. the export of a layout tool, has port walls and the
    simulator has none, else ""."""
    walls = port_wall_sides(data.get("saved_values") or {})
    if simulator.capabilities.port_walls or not walls:
        return ""
    return (f"⚠️ The file has port walls ({', '.join(walls)}), which {simulator.label} doesn't have. Check the ports "
            "at these sides of the layout, and the boundaries on the Mesh tab.")


# ---------------------------------------------------------------- settings files of format 1.0
# A settings file of setupEM or of the KLayout plug-in names the simulator of an EM model by one flag.

# Any other simulator is named by "simulator", which setupEM doesn't read: it opens such a file as a Palace model.
_NAMED_BY_FLAG = ("palace", "elmer")


def from_config(data, physics="em"):
    """The simulator of a settings file."""
    if physics == "em":
        named = data.get("simulator")
        if named in OFFERED[physics]:
            return get(named)
        return get("elmer" if data.get("elmer_mode", False) else "palace")
    return offered(physics)[0]


def config_entry(simulator):
    """What a settings file of an EM model says about its simulator."""
    entry = {"elmer_mode": simulator.name == "elmer"}
    if simulator.name not in _NAMED_BY_FLAG:
        entry["simulator"] = simulator.name
    return entry


def kept_entries(data, new):
    """The entries of a settings file that stay when it is saved again with the entries `new`, e.g. those of a layout
    tool. The simulator that it was for doesn't stay: config_entry() has no "simulator" for Palace and Elmer."""
    return {key: value for key, value in data.items() if key != "simulator" or "elmer_mode" not in new}


# ---------------------------------------------------------------- model scripts

def of_script(text, physics="em"):
    """The simulator of a model script: by the function that it calls to build the model, or by the flag that this
    function sets (settings['elmer'] = True). The first simulator that setupSim offers, if the text has neither."""
    candidates = offered(physics)
    for simulator in candidates[1:] + candidates[:1]:
        call = re.search(re.escape(simulator.script_function) + r"\s*\(", text)
        flag = re.search(r"settings\s*\[\s*['\"]" + re.escape(simulator.name) + r"['\"]\s*\]\s*=\s*True\b", text,
                         re.IGNORECASE)
        if call or flag:
            return simulator
    if physics == "em" and "openems" in OFFERED[physics] and sets_up_openems_itself(text):
        return get("openems")
    return candidates[0]


def sets_up_openems_itself(text):
    """An openEMS script in the long form: it loads the Python modules of openEMS or sets the simulation up step by
    step, in place of one call to create_openems(). Such a script is not written or edited by setupSim; its
    settings can be used for a new model. It is never run for that: it would simulate."""
    return bool(re.search(r"^\s*(?:from|import)\s+(?:openEMS|CSXCAD)\b", text, re.MULTILINE)
                or re.search(r"^[^#\n]*\b(?:" + "|".join(OPENEMS_RUN_CALLS) + r")\s*\(", text, re.MULTILINE))
