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
    cost = simulator.estimate(built.folder) # what solving it will need: size, memory, run time
    advice = simulator.suggest_mesh_size(model)     # a mesh size for this model, with its reasons
    found = simulator.results(built.folder)

read() and build() raise ModelError (messages.py) if the model can't be built.

Loading this module doesn't load gmsh: the parts that need it are loaded when a model is read or built.
"""

import dataclasses
import glob
import importlib.util
import os
import shutil
import sys

from ..core import messages
from ..core import settings as util_settings
from ..core.messages import ModelError
from ..run.job import RUN_LINE, step_of_line
from ..results import Result    # a part of the interface: results() returns them
from ..run.plan import Step, read_plan, write_plan     # Step is a part of the interface: run_plan() returns steps
from .mesh_size import MeshSizeAdvice       # a part of the interface: suggest_mesh_size() returns it


# the window of gmsh on a file, as the command gmsh of the Python package does it, with the Python of this process
GMSH_WINDOW = "import sys, gmsh; gmsh.initialize(['gmsh'] + sys.argv[1:], run=True); gmsh.finalize()"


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


@dataclasses.dataclass(frozen=True)
class ScriptStart:
    """How a model script that runs by itself starts the solver after it has built the model, for programs that
    write such scripts. The start itself is the same for all: simulation_setup.run_simulation()."""
    made: str                   # what the script has made by then, for a comment
    run_script: str = ""        # a run script that the model script writes into the folder of the model
    run_script_call: str = ""   # the line that writes this run script into the folder


@dataclasses.dataclass
class Built:
    """A model as build() wrote it."""
    simulator: str          # name of the simulator
    model: object           # the Model it was built from. None for a calibration standard that create_model() of a
    #                         model script built: that function returns no Built
    folder: str             # of the model files
    basename: str
    files: dict             # what was written: 'mesh', and the input files of the solver, each with its path
    excite_ports: list      # EM: the ports that are solved
    standards: list = dataclasses.field(default_factory=list)   # the calibration standards of its port walls, each a
    #                                                             Built that is solved before this model
    record: dict = None     # of a calibration standard: its entry in port_information.json
    messages: list = dataclasses.field(default_factory=list)    # the warnings and notes of building it, also those
    #                                                             of its calibration standards


@dataclasses.dataclass
class Progress:
    """Where a run is, read from the lines of its log, in the same form for all simulators. What a simulator
    doesn't tell stays None."""
    step: str = ""              # the step of the run plan, by its label
    phase: str = ""             # what the solver does now, for the designer
    processes: int = None       # MPI processes
    unknowns: int = None
    cells: int = None           # cells of the grid (openEMS)
    port: tuple = None          # (number, of how many): the excitation that is solved. "of how many" can be None
    frequency: tuple = None     # (number, of how many): the place in the frequency sweep
    frequency_hz: float = None
    refinement: int = None      # adaptive mesh refinement: how often the mesh of this solve was refined
    solver_version: str = None  # as the solver names it in its log. It stays for the whole run
    warnings: list = dataclasses.field(default_factory=list)    # texts for the designer, e.g. a solve that did not
    #                                                             converge. They stay for the whole run
    private: dict = dataclasses.field(default_factory=dict)     # what the simulator keeps between two lines, and
    #                                                             "counted": the word for `port` if it isn't "port"

    def text (self):
        """One line for a status bar"""
        parts = [self.step, self.phase]
        if self.port:
            parts.append(f"{self.private.get('counted', 'port')} {self.port[0]}" + (f"/{self.port[1]}" if self.port[1] else ""))
        if self.frequency:
            parts.append(f"frequency {self.frequency[0]}/{self.frequency[1]}"
                         + (f" ({self.frequency_hz / 1e9:g} GHz)" if self.frequency_hz is not None else ""))
        elif self.frequency_hz is not None:
            parts.append(f"{self.frequency_hz / 1e9:g} GHz")
        if self.refinement is not None:
            parts.append(f"mesh refinement {self.refinement}")
        if self.unknowns:
            parts.append(f"{self.unknowns:,} unknowns")
        if self.cells:
            parts.append(f"{self.cells:,} cells")
        if self.processes:
            parts.append(f"{self.processes} process" + ("es" if self.processes > 1 else ""))
        if self.warnings:
            parts.append(f"{len(self.warnings)} warning" + ("s" if len(self.warnings) > 1 else ""))
        return " · ".join(part for part in parts if part)


@dataclasses.dataclass
class Estimate:
    """What solving a model will need, estimated from its files before the run. What can't be said stays None.

    Every number has its basis: the runs behind a fit, or what was measured on this computer, with the limits of
    that. A number that nothing supports is left out."""
    size: int = None            # the unknowns of a finite element model, the cells of a grid
    counted: str = ""           # what size counts: "unknowns" or "cells"
    memory_gb: tuple = None     # peak memory of all processes together: (typical, upper bound)
    seconds: float = None       # the part of the run time that can be calculated: see time_is
    time_is: str = ""           # what `seconds` is, and what the rest of the run time depends on
    numbers: dict = dataclasses.field(default_factory=dict)     # more numbers of the simulator, by name
    basis: list = dataclasses.field(default_factory=list)       # sentences: where the numbers come from
    notes: list = dataclasses.field(default_factory=list)       # sentences: what the designer should know

    def text (self):
        """One line for a log or a status bar. "" if nothing can be said."""
        parts = []
        if self.size:
            parts.append(f"{amount(self.size)} {self.counted}")
        if self.memory_gb:
            typical, upper = self.memory_gb
            parts.append(f"about {gb(typical)} GB of memory" + (f" (up to {gb(upper)} GB)" if gb(upper) != gb(typical) else ""))
        if self.seconds is not None and self.time_is:
            parts.append(f"{duration(self.seconds)} for {self.time_is}")
        return ", ".join(parts)

    def as_dict (self):
        return dataclasses.asdict(self)


def amount (count):
    """A large number for a sentence: 1.7 million, 430,000"""
    if count >= 1e6:
        return f"{count / 1e6:.2g} million" if count < 9.95e6 else f"{count / 1e6:.0f} million"
    return f"{round(count, -3) if count >= 10000 else count:,}"


def gb (value):
    """Memory for a sentence: one digit below 10 GB"""
    return f"{value:.1f}".rstrip("0").rstrip(".") if value < 9.95 else f"{value:.0f}"


def duration (seconds):
    """A time for a sentence: 40 s, 12 min, 2.5 h"""
    if seconds < 90:
        return f"{max(round(seconds), 1)} s"
    if seconds < 5400:
        return f"{round(seconds / 60)} min"
    return f"{seconds / 3600:.1f} h"


def find (folder, *patterns):
    """The files below a folder that match one of the patterns, e.g. '*.pvd', sorted."""
    found = set()
    for pattern in patterns:
        found.update(glob.glob(os.path.join(glob.escape(folder), '**', pattern), recursive=True))
    return sorted(found)


def remove_results (paths):
    """Delete files and folders, as earlier_results() of a simulator names them."""
    for path in paths:
        if os.path.isdir(path):
            shutil.rmtree(path)
        elif os.path.exists(path):
            os.remove(path)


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

    name = ""               # in settings files and scripts
    label = ""              # for the designer
    physics = ""            # "em" or "thermal"
    capabilities = Capabilities()
    mesh_request = None     # what it needs from the gmsh model, see model.MeshRequest
    programs = ()           # the programs that solve a model
    # True: its results were compared with a trusted solver for a few models only. setupSim says so in its list of
    # simulators. The server and other tools don't offer it: as_data() doesn't list it
    experimental = False
    # what model scripts do by convention, for programs that write or read such scripts
    model_folder = ""       # the folder of its models, next to the script: 'palace_model'
    script_function = ""    # the function that a script calls to build a model: 'create_palace'
    script_package = "gds2sim.palace"   # what a script imports: from gds2sim.palace import *
    script_start = None     # ScriptStart: how a script starts the solver itself
    # The mesh that a model has. Mesh, solver and box settings are not comparable between two kinds: a program
    # doesn't take them over when the designer changes to a simulator of the other kind.
    mesh_kind = "gmsh"      # or "grid"
    # for the designer: the program that shows a preview, and what it shows
    viewer = "gmsh"
    preview_shows = "model geometry"
    # True: the preview shows what the solver makes of the model, so it needs the solver on this computer
    preview_needs_solver = False
    # Making the mesh is a step of its own that can take long. False: it takes no time, so that a program can write the
    # files of the model each time before it runs them
    mesh_is_a_step = True
    # True: a run solves only what has changed since the last one, and removes the results that are no longer of the
    # model by itself, so that a program needn't ask about old results before it starts a run
    reuses_results = False
    # A module that says which engines of the solver work on this computer, how fast they are, and which one is chosen
    # for it: simulators/openems/engines.py. None: there is nothing to choose
    engines = None
    # A module that checks and installs what the solver needs in this Python environment: simulators/openems/
    # python_modules.py. None: it needs nothing there
    python_modules = None
    # A module that checks and installs a solver with a Python environment of its own: simulators/mom25d/
    # environment.py. None: the solver has none
    own_environment = None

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

    def read (self, settings, *, in_place=False):
        """Check the settings of a model and prepare layout, ports and heat sources for this simulator.

        Args:
            settings (dict): as in a model script, with layout, stackup, and ports or heat sources. Nothing in it is
                changed: where a model needs another layout or other ports, as at port walls, it has its own copies.
            in_place (bool): for create_model(). True: at port walls, the layout and the ports of the settings are
                changed, as gds2palace did: the port gaps are cut into the lines. Such settings are read once.

        Returns:
            Model. Its messages are the warnings and notes of reading it.

        Raises ModelError.
        """
        from ..mesh.gmsh import build as setup
        with messages.collect() as found:
            model = setup.read_model(settings, self, in_place)
        model.messages = found
        return model

    def check (self, model):
        """What this simulator can't do with the model, before anything is built.

        Args:
            model (Model): from read()

        Returns:
            list of Message. With an error in it, build() refuses the model.
        """
        return self.check_ports(model)

    def port_elements (self, model):
        """What this simulator makes of the port shapes of the model: list of core.port_shapes.Element"""
        from ..core import port_shapes
        style = port_shapes.BOXES if self.mesh_kind == "grid" else port_shapes.SHEETS
        return port_shapes.of_model(model.allpolygons.polygons, model.metals_list, model.simulation_ports, style)

    def check_ports (self, model):
        """Warnings about ports that touch no conductor or are shorted (core/port_check.py). The ports at a port
        wall are left out: core/port_walls.py has checked them. check() of a simulator includes these."""
        if not self.capabilities.ports or getattr(model, "simulation_ports", None) is None:
            return []
        from ..core import port_check
        walls = model.port_walls if isinstance(getattr(model, "port_walls", None), dict) else {}
        at_walls = {number for group in walls.get("groups", []) for number in group.get("ports", [])}
        return port_check.check(self.port_elements(model), model.allpolygons.polygons, model.metals_list, at_walls,
                                bottom_is_metal=self.mesh_kind == "grid")

    def earlier_results (self, folder):
        """What an earlier run has left in the folder of a model, for a program that asks before it starts a new
        run: the files and folders that the solver steps of the run plan leave (Step.results), and the S-parameter
        files. Not the result of a calibration standard: a run solves it again only when the standard has changed.
        Never a file that a step reads. remove_results() deletes them.

        Returns:
            list of paths. Empty for a simulator that solves only what has changed and removes old results by
            itself (reuses_results), and for a folder without a run plan.
        """
        try:
            plan = read_plan(folder) if os.path.isdir(folder) else None
        except Exception:       # noqa: BLE001 - a plan that can't be read: nothing is known to be a result
            plan = None
        if not plan or self.reuses_results:
            return []

        def same (path):
            return os.path.normcase(os.path.normpath(path))

        def inside (path, other):
            return same(path) == same(other) or same(path).startswith(same(other) + os.sep)

        needed = [os.path.join(folder, name) for step in plan for name in step.needs]
        kept = [os.path.join(folder, step.result_of) for step in plan if step.result_of]
        found = []
        for step in plan:
            if step.key:
                continue
            for pattern in step.results:
                found += glob.glob(os.path.join(glob.escape(folder), pattern))
        found += [result.path for result in self.results(folder) if result.kind == 'S-parameters']
        paths = []
        for path in sorted(set(os.path.normpath(path) for path in found), key=len):
            if any(inside(path, other) for other in kept) or any(inside(need, path) for need in needed):
                continue
            if any(inside(path, other) for other in paths):
                continue        # in a folder that is in the list itself
            if os.path.isdir(path) and not os.listdir(path):
                continue
            paths.append(path)
        return paths

    def viewer_command (self, folder):
        """The command that shows the model of a folder in the viewer of this simulator, for a program that starts
        it as a process of its own: the mesh in gmsh.

        Returns:
            list: the program and its arguments

        Raises ModelError if the folder has nothing to show.
        """
        meshes = sorted(glob.glob(os.path.join(glob.escape(folder), '*.msh')))
        if not meshes:
            raise ModelError(f"{folder} has no mesh file (.msh): build the model first.")
        return [sys.executable, "-c", GMSH_WINDOW, meshes[0]]

    def preview_numbers (self, folder):
        """What the last preview of the model in a folder found, as a few words for the designer ("1744 cells,
        5129 unknowns"). "" for a simulator whose preview counts nothing, and for a folder without a preview."""
        return ""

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
            Built. Its messages are the warnings and notes of building it.

        A model that can be solved (not a preview) leaves its run plan in its folder: run.read_plan(folder) returns
        it, also to a program that did not build the model.

        Raises ModelError. gmsh then stays as it was at the error; the next build starts a new gmsh model.
        """
        with messages.collect() as found:
            built = self._build(model, excite_ports, mesh, viewer, standard_builder)
        built.messages = found
        # a calibration standard is solved by the plan of its model
        if mesh and not model.settings.get('preview_only') and not model.settings.get('_calibration_standard'):
            write_plan(built.folder, self.run_plan(built), self.name)
        return built

    def _build (self, model, excite_ports, mesh, viewer, standard_builder):
        from ..mesh.gmsh import build as setup
        from ..core import port_walls as util_calibration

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
                standard_excitations = standard_ports.all_active_excitations()
                standard_built = standard_builder(standard_excitations, standard)
                if standard_built is None:
                    # create_model() of a model script built it: the run plan needs its record
                    standard_built = Built(self.name, None, model.sim_path, record['model'], {}, list(standard_excitations))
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

    def estimate (self, folder):
        """What solving the model in a folder will need: its size, the memory, and what can be said about the run
        time. From the files that build() wrote, so it also works in a program that did not build the model.

        Returns:
            Estimate. Empty where the simulator has no numbers that something supports: its notes say so.

        Raises ModelError if the folder has no model of this simulator.
        """
        return Estimate(notes=[f"There is no estimate for {self.label} models yet."])

    def suggest_mesh_size (self, model, stackup_file=None):
        """A mesh size for this model, from what its layout has and the rule of this simulator.

        The same mesh size doesn't give the same accuracy in every simulator, and the setting doesn't even mean the
        same everywhere: so each simulator has its rule. A value has a study behind it, which the basis names. Where
        there is none, the advice has no value and says what is known.

        Args:
            model: from read()
            stackup_file: the stackup of the model, if its settings don't name it (SubstrateFile). Values that were
                found for one technology are only given for its stackups.

        Returns:
            MeshSizeAdvice (mesh_size.py)
        """
        return MeshSizeAdvice(basis=[f"There is no rule for the mesh size of {self.label or 'this simulator'} models."])

    def progress (self, line, state=None):
        """Take one line of the log of a run into its progress.

        Args:
            line: a line of the log that gds2sim.run writes, or of the solver alone
            state: the Progress that the lines before gave. None: the first line

        Returns:
            Progress: the state, changed. A new one when the line starts the next step of the run plan
        """
        state = state or Progress()
        step = step_of_line(line)
        if step is not None:
            return Progress(step=step, warnings=state.warnings, solver_version=state.solver_version)
        if not line.startswith(RUN_LINE):
            self._progress(line.rstrip("\r\n"), state)
        return state

    def _progress (self, line, state):
        """One line of the solver. The simulator reads from it what it knows."""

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
