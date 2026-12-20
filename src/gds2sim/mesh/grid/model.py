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
"""The data of a model on a rectangular grid, as the openEMS simulator reads it from the settings.

The model for gmsh has more parts (mesh/gmsh/model.py): there the steps of building pass on geometry and groups. Here
the model file of openEMS holds geometry, grid and ports in one, and CSXCAD writes it.
"""

import dataclasses
import os


class GridLines:
    """The lines of a grid, with the function of CSXCAD's grid that reads them. Needs no CSXCAD."""

    def __init__ (self, lines):
        self.lines = lines      # {'x': array, 'y': array, 'z': array}

    def GetLines (self, axis, do_sort=False):
        return self.lines[axis]


@dataclasses.dataclass
class Model:
    """What a model is built from, as checked by read(). Lengths are in drawing units."""
    settings: dict              # the checked settings with their defaults, see core/settings.py
    simulator: str              # 'openems'
    unit: float                 # drawing unit in m
    sim_path: str               # folder of the model
    model_basename: str

    materials_list: object      # stackup
    dielectrics_list: object
    metals_list: object
    allpolygons: object         # layout
    simulation_ports: object    # ports, as the settings have them

    max_cellsize: float         # largest mesh cell, from the highest frequency
    port_walls: dict = None     # box sides with calibrated ports, see core/port_walls.py; None without

    messages: list = dataclasses.field(default_factory=list)    # the warnings and notes of reading it, see messages.py

    def file (self, name):
        """Path of a file in the folder of the model."""
        return os.path.join(self.sim_path, name)
