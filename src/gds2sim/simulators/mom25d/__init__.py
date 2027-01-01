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
"""MoM 2.5D: EM with the method of moments on flat layers, solved by mom25d (https://github.com/erdarnel/mom25d,
its fast solver for chips, mom25d.skeleton).

The dielectrics are layers without an end, only the conductors are meshed, and the solver does that itself. So a
model is one file, the flat layers of mesh/planar/layers.py with the mesh sizes and the frequencies, and a run takes
seconds to minutes.

mom25d is not imported here, and not installed in the Python environment of gds2sim: run.py starts runner.py with
the python of mom25d's own environment (this_computer.py), which environment.py checks and makes. Building and
checking a model need no mom25d.

What the solver can't have is refused by check(), never approximated: a dielectric that is drawn in the layout
(with it the MIM capacitor and a passivation that follows the metal), layers with a sheet resistance, port walls, ports of
several shapes. It has no field output.

The preview shows the mesh that the solver makes of the conductors, in gmsh: run.py lets the solver mesh the model
without solving it, and mesh_file.py writes the file for gmsh. So a preview needs mom25d on this computer.
"""

import json
import numbers
import os
import sys

from ...core import messages
from ...core import temperature as model_temperature
from ...core import settings as util_settings
from ...core.messages import ModelError
from ...mesh.planar import layers
from ...mesh.planar.model import Model
from ... import util_stackup_reader
from ..base import Simulator, Capabilities, Built, Estimate, ScriptStart, Step, touchstone_files, GMSH_WINDOW
from . import this_computer

RUN_MODULE = __name__ + ".run"
THICK_METAL = 1.0       # in um: from this thickness on, a metal has settings['thick_metal_sheets'] sheets
THIN_METAL_SHEETS = 2   # the sheets of a thinner metal. Said here, so that another default of the solver changes nothing
CELL_RATIO = 3          # inner_cellsize, where it is not set, in multiples of refined_cellsize ...
# ... but not above this, in um. A conductor that is wider than this size gets two or more cells between its edge
# cells, which wide metal in the field of other conductors needs: mom25d's documentation (docs/skeleton.md, "Mesh")
# reports too much loss for a coil with a single one, and names 6 um for coils below some 50 GHz
LARGEST_INNER_CELL = 6.0
# The other sizes of mom25d's mesh, as the tested mom25d has them by default. Said here, so that another default of
# the solver changes nothing: the largest cell in um, and the largest cell length in widths of its conductor
LARGEST_CELL = 20.0
LARGEST_ASPECT = 30.0

# what a model needs besides its settings
_INPUTS = ("materials_list", "dielectrics_list", "metals_list", "allpolygons", "simulation_ports", "sim_path",
           "model_basename")


def _as_list (value):
    return list(value) if isinstance(value, (list, tuple)) else [value]


def _run_module():
    """run.py (loads no mom25d). Not loaded with the package: Python starts it with `python -m`, and a module that
    the package has loaded before is then there twice, with a warning in the log of every run."""
    from . import run
    return run


class Mom25d (Simulator):
    name = "mom25d"
    label = "MoM 2.5D"
    physics = "em"
    experimental = True                 # compared with Palace for a few models only
    model_folder = "mom25d_model"
    script_function = "create_mom25d"
    script_package = "gds2sim.palace"
    script_start = ScriptStart(made="MoM 2.5D model file")
    mesh_kind = "planar"
    viewer = "gmsh"
    preview_shows = "conductor mesh"    # the one that the solver makes, so it is there after a second or two
    preview_needs_solver = True
    mesh_is_a_step = False              # the solver meshes the conductors itself, in seconds
    mesh_request = None                 # no gmsh model
    capabilities = Capabilities(ports=True, loss_tangent=True, adaptive_frequency_sweep=True)

    @property
    def own_environment (self):
        from . import environment       # not loaded with the package, see _run_module()
        return environment

    def installed (self):
        """What is missing here. A note: models can be built and checked, but not solved on this computer."""
        if this_computer.python() is None:
            return [messages.note("mom25d, the solver of MoM 2.5D models, was not found on this computer: no "
                                  f"Python environment of it is stored in {this_computer.choice_path()}. "
                                  f"`python -m {__name__}.environment --install` installs it.")]
        return []

    def read (self, settings, *, in_place=False):
        """Check the settings of a model. Layout, stackup and ports are taken as they are.

        Returns:
            Model (mesh/planar/model.py). Its messages are the warnings and notes of reading it.

        Raises ModelError.
        """
        for key in ("boundary", "Boundaries"):
            # settings of the other simulators are left out with a note. Not this one: it changes what the ports are
            if "PORTWALL" in _as_list(settings.get(key)):
                raise ModelError(f"settings['{key}'] has port walls (PORTWALL). A MoM 2.5D model has no box, so it "
                                 "has no port walls: give the model ports between two layers or within a layer.",
                                 setting=key)
        with messages.collect() as found:
            try:
                values = util_settings.resolve(settings, report=messages.tell, simulator=self.name)
            except util_settings.SettingsError as error:
                raise ModelError(str(error), setting=error.setting) from error
            for name in _INPUTS:
                if values.get(name) is None:
                    raise ModelError(f"settings['{name}'] is missing.", setting=name)
            if not values['fstop'] > values['fstart']:
                raise ModelError(f"settings['fstop'] = {values['fstop']:g} must be above settings['fstart'] = "
                                 f"{values['fstart']:g}.", setting='fstop')
            if values['numfreq'] < 2:
                raise ModelError(f"settings['numfreq'] = {values['numfreq']} must be 2 or more.", setting='numfreq')
            # the kinds of simulation the stackup names (Simulators="FDTD FEM_EM MOM"): a warning only, the designer
            # chooses the stackup
            note = util_stackup_reader.simulator_note(values['metals_list'], 'MOM')
            if note:
                messages.tell(note)
            # temperature coefficients of the stackup at the model temperature, as in the models of the other simulators
            temperature, materials = values.get('temperature'), values['materials_list']
            if temperature is not None:
                if not isinstance(temperature, numbers.Real) or isinstance(temperature, bool):
                    raise ModelError(f"settings['temperature'] = {temperature!r} must be a number (degC)",
                                     setting='temperature')
                for line in model_temperature.lines(materials, temperature):
                    messages.tell(line)
                values['materials_list'] = materials.at_temperature(temperature)
            inner = values.get('inner_cellsize')
            if inner is not None and inner < values['refined_cellsize']:
                raise ModelError(f"settings['inner_cellsize'] = {inner:g} must not be smaller than "
                                 f"settings['refined_cellsize'] = {values['refined_cellsize']:g}: the cells at the "
                                 "conductor edges are the narrow ones.", setting='inner_cellsize')
        return Model(values, self.name, values['unit'], values['sim_path'], values['model_basename'],
                     values['materials_list'], values['dielectrics_list'], values['metals_list'], values['allpolygons'],
                     values['simulation_ports'], messages=found)

    def check (self, model):
        """What can't be a model of flat layers, and the port check of all simulators."""
        return layers.describe(model).messages + self.check_ports(model)

    def port_elements (self, model):
        """A port between two layers is a sheet at the low edge of its shape here, also where the shape has an area
        (layers.describe()): a gmsh model has a tube there, and the port check would look at four walls that this
        model doesn't have."""
        from ...core import port_shapes
        return port_shapes.of_model(model.allpolygons.polygons, model.metals_list, model.simulation_ports,
                                    port_shapes.SHEETS, tubes=False)

    def preview (self, model, excite_ports=None):
        """Show the mesh that the solver makes of the conductors in the gmsh window, and wait until it is closed.
        The model file is written, as for a run, but nothing is solved. Needs mom25d on this computer."""
        built = self.build(model, excite_ports, mesh=False)
        meshed_before = _run_module().current_mesh(built.folder)
        command = self.viewer_command(built.folder)
        built.files["mesh"] = command[-1]
        if meshed_before:       # else the solver has just said it
            print(f"Mesh: {self.preview_numbers(built.folder)}, as in the last preview of this model.", flush=True)
            for text in meshed_before[1].get("warnings") or []:
                # the runner keeps its own lines whole, and of a warning of mom25d the text
                print(text if text.startswith(("WARNING: ", "Note: ")) else f"WARNING: mom25d: {text}", flush=True)
        if sys.platform.startswith("linux") and not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
            print("No display found: the mesh file is written, without the gmsh window.", flush=True)
            return built
        # flush: shown while the viewer starts, also in a program that reads this output
        print("Close gmsh to end the preview.", flush=True)
        # the window of this process, as the preview of the other simulators: a program that ends the preview
        # (Stop in setupSim) closes it with the process
        import gmsh
        gmsh.initialize(["gmsh", *command[command.index(GMSH_WINDOW) + 1:]], run=True)
        gmsh.finalize()
        return built

    def viewer_command (self, folder):
        """The command that shows the mesh of the conductors in gmsh. The solver makes the mesh here, before the
        command is returned (a second or two), unless the folder has the one of its model already: a model that
        the solver refuses is a ModelError, and not a window that never comes."""
        run = _run_module()
        there = run.current_mesh(folder)
        mesh = there[0] if there else run.mesh_for_preview(folder)
        return [sys.executable, "-c", GMSH_WINDOW, *run.mesh_file.view_arguments(), mesh]

    def preview_numbers (self, folder):
        found = _run_module().mesh_numbers(folder)
        return f"{found[0]} cells, {found[1]} unknowns" if found else ""

    def build (self, model, excite_ports=None, *, mesh=True, viewer=None, standard_builder=None):
        """Write the model file.

        Args:
            model (Model): from read()
            excite_ports: not used: the solver always solves all ports together
            mesh: False only says that nothing is left to run

        Returns:
            Built. files has 'model', the file that the run command solves.

        Raises ModelError.
        """
        return super().build(model, excite_ports, mesh=mesh, viewer=viewer, standard_builder=standard_builder)

    def _build (self, model, excite_ports, mesh, viewer, standard_builder):
        planar = layers.describe(model)
        for message in planar.messages + self.check_ports(model):
            if message.level == messages.ERROR:
                raise ModelError(message.text, message.setting, message.layer)
            messages.tell(f"{'WARNING' if message.level == messages.WARNING else 'Note'}: {message.text}",
                          setting=message.setting, layer=message.layer)
        data = {**planar.data, "solve": self._solve_settings(model, planar.data)}
        os.makedirs(model.sim_path, exist_ok=True)
        path = model.file(_run_module().MODEL_FILE)
        with open(path + ".new", "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.replace(path + ".new", path)
        numbers = [port.portnumber for port in model.simulation_ports.ports]
        return Built(self.name, model, model.sim_path, model.model_basename, {"model": path}, [[n] for n in numbers])

    @staticmethod
    def _solve_settings (model, data):
        """What the solver is told besides the layers: mesh sizes and sheets in m, and the frequencies in Hz."""
        import numpy as np
        settings, unit = model.settings, model.unit
        edge = settings['refined_cellsize']
        # the default never below the edge cell: the cells at the conductor edges are the narrow ones
        cell = settings.get('inner_cellsize') or max(edge, min(CELL_RATIO * edge, LARGEST_INNER_CELL * 1e-6 / unit))
        sheets = {}
        for metal in data["metals"]:
            if metal["plane"]:
                sheets[metal["name"]] = 1
            elif metal["thickness"] >= THICK_METAL * 1e-6:
                sheets[metal["name"]] = int(settings['thick_metal_sheets'])
            else:
                sheets[metal["name"]] = THIN_METAL_SHEETS
        return {"edge_cell": edge * unit, "cell": cell * unit, "largest": LARGEST_CELL * 1e-6,
                "aspect": LARGEST_ASPECT, "sheets": sheets,
                "accuracy": settings['sweep_accuracy'], "threads": int(settings['numThreads'] or 0),
                "frequencies": [float(f) for f in np.linspace(settings['fstart'], settings['fstop'],
                                                              int(settings['numfreq']))]}

    def run_plan (self, built):
        """One step: the command of run.py, which solves all ports together and writes the Touchstone file. The solver
        runs on this computer."""
        ports = len(built.model.simulation_ports.ports)
        run = _run_module()
        return [Step("MoM 2.5D", "python", ("-u", "-m", RUN_MODULE, "."), built.folder,
                     makes=(f"{built.basename}.s{ports}p",), results=(run.RESULT_DATA, run.RESULT_RECORD))]

    def earlier_results (self, folder):
        return _run_module().earlier_results(folder)

    def estimate (self, folder):
        return Estimate(notes=["There is no estimate for MoM 2.5D models yet. They are small: the inductors that "
                               "were tried took seconds and a few GB."])

    def _progress (self, line, state):
        _run_module().read_progress(line, state)

    def results (self, folder):
        return touchstone_files(folder)
