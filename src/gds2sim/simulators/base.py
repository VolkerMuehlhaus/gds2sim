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

"""The interface of a simulator, and what its functions return.

A program uses a simulator only through the functions of Simulator, and never asks for its name to decide something:

    from gds2sim import simulators
    simulator = simulators.get("palace")
    model = simulator.read(settings)        # the settings of a model script, with layout, stackup and ports
    messages = simulator.check(model)       # what this simulator can't do with the model
    built = simulator.build(model)          # mesh and input files
    steps = simulator.run_plan(built)       # the commands that solve it
    found = simulator.results(built.folder)

read() and build() raise ModelError (messages.py) if the model can't be built.

Loading this module doesn't load gmsh: the parts that need it are loaded when a model is read or built.
"""

import dataclasses
import glob
import importlib.util
import os
import shutil

from ..core import messages
from ..core import settings as util_settings
from ..core.messages import ModelError


@dataclasses.dataclass(frozen=True)
class Capabilities:
    """What a simulator supports. A program offers only what works, and check() uses it for its messages."""
    ports: bool = False                     # in-plane ports and via ports
    multielement_ports: bool = False        # several shapes on one port layer, and via ports drawn with an area
    port_walls: bool = False                # calibrated ports at the side of the box
    port_selection: bool = False            # solve only some of the ports
    heat_sources: bool = False              # heat sources and fixed temperatures
    sheet_resistors: str = "no"             # "yes", "no", or "left out": such layers are not in the model
    loss_tangent: bool = False              # dielectric loss tangent
    fem_orders: tuple = ()
    conductor_models: tuple = ()            # values of settings['conductor_model']; empty: always volumes
    adaptive_frequency_sweep: bool = False
    adaptive_mesh_refinement: bool = False
    open_boundaries: tuple = ()             # values of settings['boundary']
    wall_boundaries: tuple = ()
    field_output: str = ""                  # "at chosen frequencies", "at all solved frequencies" or "always"


@dataclasses.dataclass
class Built:
    """A model as build() wrote it."""
    simulator: str          # name of the simulator
    model: object           # the Model it was built from
    folder: str             # of the model files
    basename: str
    files: dict             # what was written: 'mesh', and the input files of the solver, each with its path
    excite_ports: list      # EM: the ports that are solved
    standards: list = dataclasses.field(default_factory=list)   # the calibration standards of its port walls, each a
    #                                                             Built that is solved before this model
    record: dict = None     # of a calibration standard: its entry in port_information.json


@dataclasses.dataclass(frozen=True)
class Step:
    """One step of a run plan: a program that is started in the folder of the model."""
    label: str              # for the designer
    program: str            # 'palace', 'ElmerSolver', or 'python' for a module of this package
    arguments: tuple
    folder: str
    makes: tuple = ()       # files that exist after the step, relative to the folder
    processes: int = 0      # MPI processes. 0: as many as the computer is set up for. Elmer needs the number that
    #                         its mesh was divided for
    key: str = None         # a file that names what the step solves. If the folder in result_of holds a copy of it
    #                         with the same content (cal.key), the result there is still good and the step is left out
    result_of: str = None


@dataclasses.dataclass(frozen=True)
class Result:
    """One thing to look at after a run."""
    kind: str               # 'S-parameters', 'fields', 'temperatures', 'device temperatures' or 'heat flow'
    path: str
    note: str = ""          # e.g. 'de-embedded'


def find (folder, *patterns):
    """The files below a folder that match one of the patterns, e.g. '*.pvd', sorted."""
    found = set()
    for pattern in patterns:
        found.update(glob.glob(os.path.join(glob.escape(folder), '**', pattern), recursive=True))
    return sorted(found)


def touchstone_files (folder):
    """The S-parameter files below a folder, as results."""
    found = []
    for path in find(folder, '*.s[0-9]p', '*.s[0-9][0-9]p'):
        name = os.path.splitext(path)[0]
        note = 'de-embedded' if name.endswith('_deembedded') else 'with DC point' if name.endswith('_dc') else ''
        found.append(Result('S-parameters', path, note))
    return found


class Simulator:
    """One simulator. The base class holds the interface and what is the same for all."""

    name = ""               # in project files and scripts
    label = ""              # for the designer
    physics = ""            # "em" or "thermal"
    capabilities = Capabilities()
    mesh_request = None     # what it needs from the gmsh model, see model.MeshRequest
    programs = ()           # the programs that solve a model

    @property
    def settings (self):
        """{key: Setting}: the description of its settings, see util_settings.py"""
        return util_settings.describe(self.name)

    # ------------------------------------------------------------------------------------------------- the interface

    def installed (self):
        """What is missing on this computer, as messages. An error: models can't be built here. A note: a solver
        program was not found here, so that models can be built, and are solved on another computer."""
        found = []
        if importlib.util.find_spec("gmsh") is None:
            found.append(messages.error("The Python package gmsh is not installed, it builds the mesh."))
        for program in self.programs:
            if self._find_program(program) is None:
                found.append(messages.note(f"{program} was not found on this computer."))
        return found

    def read (self, settings):
        """Check the settings of a model and prepare layout, ports and heat sources for this simulator.

        Args:
            settings (dict): as in a model script, with layout, stackup, and ports or heat sources. The dictionary is
                not changed. The layout in it is: at port walls, the gaps of the ports are cut into the lines. So a
                model is read once, and then checked and built.

        Returns:
            Model

        Raises ModelError.
        """
        from .. import util_simulation_setup as setup
        return setup.read_model(settings, self)

    def check (self, model):
        """What this simulator can't do with the model, before anything is built.

        Args:
            model (Model): from read()

        Returns:
            list of Message. With an error in it, build() refuses the model.
        """
        return []

    def preview (self, model, excite_ports=None):
        """Show the geometry in the gmsh window, with the mesh sizes set, without meshing. The input files of the
        solver are written, so that they can be read while the window is open."""
        import gmsh
        return self.build(model, excite_ports, mesh=False,
                          viewer=lambda stage, model: gmsh.fltk.run() if stage == 'geometry' else None)

    def build (self, model, excite_ports=None, *, mesh=True, viewer=None, standard_builder=None):
        """Write the mesh and the input files of the solver, and those of the calibration standards of port walls.

        Args:
            model (Model): from read()
            excite_ports (list of int): EM: the ports that are solved. Default: all ports with a voltage.
            mesh (bool): False: geometry and input files only, as with settings['preview_only']

        For create_model(), which opens the gmsh window and builds the standards through its own name:
            viewer: called with ('geometry', model) before meshing and ('mesh', model) after it
            standard_builder: called with (excite_ports, settings) for each calibration standard

        Returns:
            Built

        Raises ModelError. gmsh then stays as it was at the error; the next build starts a new gmsh model.
        """
        from .. import util_simulation_setup as setup
        from ..mesh.gmsh import port_walls as util_calibration

        errors = [message for message in self.check(model) if message.level == messages.ERROR]
        if errors:
            raise ModelError(errors[0].text, errors[0].setting, errors[0].layer)

        if excite_ports is None:
            excite_ports = model.simulation_ports.all_active_excitations() if self.capabilities.ports else []
        preview_only = model.settings['preview_only'] or not mesh
        state = self._start(model)
        files = {}
        msh_name = model.file(model.model_basename + '.msh')
        setup.build_gmsh_model(
            model, msh_name, preview_only, viewer,
            lambda geometry, groups: files.update(self._write_input(model, geometry, groups, excite_ports, state)))
        if not preview_only:
            files['mesh'] = msh_name
            self._after_mesh(model, msh_name, state)
        built = Built(self.name, model, model.sim_path, model.model_basename, files, list(excite_ports))

        # calibration standards of the port walls, into the same folder: they are solved before the device
        if model.port_walls is not None and not preview_only:
            if standard_builder is None:
                def standard_builder (ports, standard):
                    return self.build(self.read(standard), ports)
            for record, standard, standard_ports in setup.calibration_standards(model):
                standard_built = standard_builder(standard_ports.all_active_excitations(), standard)
                if standard_built is not None:
                    standard_built.record = record
                    built.standards.append(standard_built)
                util_calibration.write_key(model.sim_path, record)
        return built

    def run_plan (self, built):
        """The steps that solve a model and convert its results.

        Args:
            built (Built): from build()

        Returns:
            list of Step, in their order
        """
        raise NotImplementedError

    def progress (self, line, state):
        """One line of the solver's log, in a common form. Comes with the code that runs a plan."""
        return None

    def results (self, folder):
        """What there is to look at in the folder of a model.

        Returns:
            list of Result
        """
        raise NotImplementedError

    # ----------------------------------------------------------------------------------------- for the simulators

    def _start (self, model):
        """Before the geometry is built. Returns what the other steps of this build need."""
        return None

    def _write_input (self, model, geometry, groups, excite_ports, state):
        """Write the input files of the solver from the groups, without gmsh. Returns {name: path}."""
        raise NotImplementedError

    def _after_mesh (self, model, msh_name, state):
        """After the mesh file msh_name is written and gmsh is closed. Not called for a preview."""

    @staticmethod
    def _find_program (program):
        return shutil.which(program)
