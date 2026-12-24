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

"""The data that the steps of a model pass on: Model, Geometry and Groups, and the MeshRequest of a simulator.

This module doesn't need gmsh. The functions that fill these classes are in util_simulation_setup.py.
"""

import dataclasses
import os


@dataclasses.dataclass
class Frequencies:
    """The frequencies of an EM model, in Hz."""
    start: float    # sweep, None without one
    stop: float
    step: float
    points: list    # single frequencies in addition to the sweep
    dump: list      # frequencies with field output

    @property
    def highest (self):
        return max([self.stop or 0, *self.points, *self.dump])


@dataclasses.dataclass(frozen=True)
class MeshRequest:
    """What a simulator needs from the gmsh model. Geometry, groups and mesh are made by the same code for all of them."""
    airbox: bool                # air around the stackup, and groups for the six sides of the box
    markers: str                # the shapes on marker layers: 'ports', or 'heat sources' (and fixed temperatures)
    faces_for_viewing: bool     # the conductors are volumes, and their faces are groups too, only for viewing the results
    fine_mesh: str              # where the mesh is fine: at 'conductor edges' or 'heat sources'
    highest_group: dict = None  # highest group number for volumes (3) and surfaces (2); each is numbered from 1. None: no
                                # limit, gmsh numbers them


# ElmerGrid keeps the name of a physical group only below a fixed tag number (volumes 1000, surfaces 4000: MAXBODIES and
# MAXBCS in its egtypes.h) and ignores the others ("Index ... too high").
# gmsh's automatic tags count surfaces and volumes together, so a model with many surface groups (e.g. unmerged
# vias) pushed the dielectrics and heat sources past 1000, and case.sif, which finds bodies by name, lost their
# materials and heat. For Elmer, volumes and surfaces are numbered separately from 1 (gmsh allows the same tag in
# two dimensions, ElmerGrid keeps bodies and boundaries apart). Palace models keep gmsh's automatic tags.
ELMERGRID_HIGHEST_GROUP = {3: 999, 2: 3999}

@dataclasses.dataclass
class Model:
    """What a model is built from, as checked and prepared by read_model(). Lengths are in drawing units."""
    settings: dict              # the checked settings with their defaults, see util_settings.py
    simulator: str              # 'palace', 'elmer' or 'elmer_thermal'
    request: MeshRequest        # what this simulator needs from the gmsh model
    unit: float                 # drawing unit in m
    sim_path: str               # folder of the model
    model_basename: str

    materials_list: object      # stackup
    dielectrics_list: object
    metals_list: object
    allpolygons: object         # layout
    simulation_ports: object    # EM: ports
    thermal_objects: object     # thermal: heat sources and fixed temperatures
    thermal_plan: dict          # thermal: how the heat sources are modelled, see util_thermal_devices

    margin: tuple               # oversize of the dielectrics on each side
    air_around: list            # air on each side of the dielectrics
    boundary_condition: list    # EM: condition on each side of the box
    port_walls: dict            # EM: box sides with calibrated ports, see core/port_walls.py; None without

    frequencies: Frequencies
    max_cellsize_air: float     # largest mesh size in air, from the highest frequency
    refined_cellsize_override_dict: dict    # layer name: refined cell size

    filled_metals: bool         # conductors are volumes
    filled_layers: set          # EM: names of the conductor layers that are volumes, without surface impedance
    skin_layers: bool           # EM: thin layers along all faces of filled conductors
    plane_layers: dict          # EM, 'hybrid': layers that are volumes with skin layers (a plane, or beyond the impedance table), with the reason
    no_gui: bool                # no gmsh window

    messages: list = dataclasses.field(default_factory=list)    # the warnings and notes of reading it, see messages.py

    def file (self, name):
        """Path of a file in the folder of the model."""
        return os.path.join(self.sim_path, name)


@dataclasses.dataclass
class Geometry:
    """The shapes in gmsh, see build_geometry(). The dicts have the layer or group name as key and a list of tags."""
    fillfactor_by_tag: dict         # fill factor of each volume
    metal_sheet_dict: dict          # sheet layers: surfaces
    sheetlayer_dimtags: list        # the same surfaces in one list
    port_dimtags_created_2D: dict   # EM: surfaces of the ports
    port_information: dict          # EM: content of port_information.json, from add_ports()
    thermal_volume_dict: dict       # thermal: names of the heat sources, without tags
    thermal_volume_dimtags: list    # thermal: all heat source volumes
    thermal_boundary_dict: dict     # thermal: surfaces with a fixed temperature
    airbox_bounds: dict             # position of the sides of the simulation box


@dataclasses.dataclass
class Group:
    """A named group of volumes or surfaces in the mesh. The input files of the solver refer to it."""
    dim: int            # 3: volumes, 2: surfaces
    tag: int            # number of the group in the mesh
    name: str
    layername: str      # stackup layer or <Dielectric>, for a heat source the layer it is in
    role: str           # dielectric, conductor, via, sheet, port, heat_source, fixed_temperature or outer_boundary
    entities: list      # gmsh tags of the volumes or surfaces
    fill_factor: float = 1.0    # of the merged vias in it
    # A hollow conductor that lost its top or bottom face at the side of the box. Palace's Conductivity boundary
    # assumes that two main faces share the current (Zs -> 2/(sigma h) when thin), so a conductor with one main face
    # needs "External": true (Zs -> 1/(sigma h)). A lost side wall or end face leaves both main faces: no change there.
    one_face: bool = False


class Groups:
    """All groups of a model, see define_groups()."""

    def __init__ (self):
        self.all = []
        self.outer_boundary = {}            # EM: the Group for 'absorbing', 'PEC' and 'PMC', also if it is empty
        self.edges = {}                     # layer or port name: edges of its shapes, for the mesh size
        self.number = {2: 0, 3: 0}          # of surface and volume groups

    @property
    def volumes (self):
        return [group for group in self.all if group.dim == 3]

    @property
    def surfaces (self):
        """Surfaces of conductors, sheets, heat sources and fixed temperatures."""
        return [group for group in self.all if group.dim == 2 and group.role not in ('port', 'outer_boundary')]

    @property
    def ports (self):
        return [group for group in self.all if group.role == 'port']
