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

"""Which simulators setupSim and the script writer offer, and what follows from the simulator for a model script
and a settings file. The questions are answered by the simulator itself: which settings it has (the description of
the settings) and what it can do (its capabilities). What is a choice of the programs, and no property of the
simulator, is in the tables OFFERED and NOT_OFFERED.

setupSim has more of these questions, for its window: gui/src/setupsim/simulator_choice.py, which also has the names
of this module.
"""

import functools

from .. import simulators
from ..core import settings as settings_description

# the simulators that setupSim offers, by what is simulated; the first one is the start value
OFFERED = {"em": ("palace", "elmer", "openems", "mom25d"), "thermal": ("elmer_thermal",)}

# settings that a simulator has, but that setupSim doesn't offer for it, with the reason
_FOR_PIECES = "set by the program for the pieces of a split region, not by hand"
NOT_OFFERED = {"palace": {"wall_extension": _FOR_PIECES},
               "elmer": {"wall_extension": _FOR_PIECES,
                         "conductor_model": "volume conductors in Elmer EM models are not tried from the GUI yet",
                         "filled_metals": "the old name of conductor_model"},
               "elmer_thermal": {"ELMER_MPI_THREADS": "setupThermal has no field for it, and a thermal model on "
                                                      "several processes is not tried from the GUI yet"}}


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


def fields_at_chosen_frequencies(simulator):
    """Field output at the frequencies of a list (settings['fdump'])."""
    return simulator.capabilities.field_output == "at chosen frequencies"


def fields_at_all_frequencies(simulator):
    """Field output is on or off, for all frequencies that are solved: one checkbox instead of a list."""
    return simulator.capabilities.field_output == "at all solved frequencies"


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
