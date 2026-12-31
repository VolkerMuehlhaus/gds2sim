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
"""The simulators that gds2sim can build models for.

    from gds2sim import simulators
    for simulator in simulators.SIMULATORS: print(simulator.name, simulator.label)
    simulator = simulators.get("palace")

    python -m gds2sim.simulators --json      # the same for programs that are not in Python

How a simulator is used: see base.py. A new simulator is a class there and one entry in SIMULATORS here.
"""

import dataclasses

from .. import __version__
from ..core.settings import DATA_FORMAT
from .base import Simulator, Capabilities, Built, Step, Result, Progress, remove_results
from .palace import Palace
from .elmer_em import ElmerEM
from .elmer_thermal import ElmerThermal
from .openems import OpenEMS
from .mom25d import Mom25d

SIMULATORS = (Palace(), ElmerEM(), ElmerThermal(), OpenEMS(), Mom25d())

__all__ = ["SIMULATORS", "get", "names", "as_data", "Simulator", "Capabilities", "Built", "Step", "Result", "Progress"]


def names ():
    return [simulator.name for simulator in SIMULATORS]


def get (name):
    """The simulator with this name."""
    for simulator in SIMULATORS:
        if simulator.name == name:
            return simulator
    raise ValueError(f"unknown simulator {name!r}, use one of {', '.join(names())}")


def as_data ():
    """The simulators and what each one supports as plain dictionaries, for other programs (doc/FOR_OTHER_TOOLS.md).
    Without the experimental ones, whose results were compared with another solver for a few models only."""
    return {"format": DATA_FORMAT, "gds2sim": __version__, "simulators": [
        {"name": simulator.name, "label": simulator.label, "physics": simulator.physics,
         "script_package": simulator.script_package, "script_function": simulator.script_function,
         "model_folder": simulator.model_folder, "capabilities": dataclasses.asdict(simulator.capabilities)}
        for simulator in SIMULATORS if not simulator.experimental]}
