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
"""openEMS: EM in the time domain (FDTD), on a rectangular grid made with CSXCAD.

OpenEMS is the simulator for programs, see ../base.py. This folder also holds the code of gds2openEMS, which model
scripts use under its old names (compat/gds2openEMS): util_simulation_setup.py with setupSimulation(),
runSimulation() and runOpenEMS(), and util_utilities.py. The class builds its models with the same functions, and
its run plan is the command of run.py, which solves them with the same functions.

Loading this module doesn't load the Python modules of openEMS: they are loaded when a model is built, or when a
script asks for one of the names below.
"""

import glob
import importlib
import importlib.util
import json
import math
import os

from ...core import messages
from ...core import port_walls
from ...core import settings as util_settings
from ...core.messages import ModelError
from ...mesh.grid.model import GridLines, Model
from ..base import Simulator, Capabilities, Built, ScriptStart, Step, Result, find, touchstone_files
from . import calibration_lines, this_computer


def _run_module():
    """run.py, the run command of an openEMS model (loads no openEMS). Not loaded with the package: Python starts it
    with `python -m`, and a module that the package has loaded before is then there twice, with a warning in the
    log of every run."""
    from . import run
    return run


def _python_modules():
    from . import python_modules        # not loaded with the package, for the same reason
    return python_modules


this_computer.use_folder()      # before a script loads openEMS: on Windows, it must know where the DLLs are

RUN_MODULE = __name__ + ".run"

__version__ = "0.12.0"   # version of gds2openEMS

# the short names of gds2openEMS, as "from gds2openEMS import *" gives them: loaded when they are asked for
_SHORT_NAMES = {"stackup_reader": "...util_stackup_reader",    # the stackup reader for all simulators
                "gds_reader": ".util_gds_reader",              # the GDSII reader for all simulators, see the module
                "utilities": ".util_utilities",
                "simulation_setup": ".util_simulation_setup",
                "util_meshlines": "...mesh.grid.meshlines"}
__all__ = list(_SHORT_NAMES)

# what a model needs besides its settings
_INPUTS = ("materials_list", "dielectrics_list", "metals_list", "allpolygons", "simulation_ports", "sim_path",
           "model_basename")


def __getattr__ (name):
    if name not in _SHORT_NAMES:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    try:
        module = importlib.import_module(_SHORT_NAMES[name], __name__)
    except ModuleNotFoundError:
        _python_modules().say_what_is_missing()     # if nobody catches it, two lines in place of the traceback
        raise
    globals()[name] = module
    return module


def __dir__ ():
    return sorted(set(globals()) | set(__all__))


class OpenEMS (Simulator):
    name = "openems"
    label = "openEMS"
    physics = "em"
    model_folder = "output"
    # create_openems() builds a model through this class, as create_palace() does for Palace. The scripts of
    # gds2openEMS call setupSimulation() and runSimulation() themselves, and solve inside the script.
    script_function = "create_openems"
    script_package = "gds2sim.openems"      # gds2openEMS from PyPI has no create_openems()
    script_start = ScriptStart(made="openEMS model files")
    mesh_kind = "grid"
    viewer = "AppCSXCAD"
    preview_shows = "model and mesh"    # the grid is a part of the model file
    mesh_is_a_step = False
    reuses_results = True
    modules = ("CSXCAD", "openEMS")     # the Python modules that build a model. They come with openEMS
    mesh_request = None                 # no gmsh model: the grid is a part of the model file
    repair_polygons = False             # the layout is read as drawn, see util_gds_reader.py
    capabilities = Capabilities(
        ports=True, multielement_ports=True, port_walls=True, port_selection=True, sheet_resistors="yes",
        loss_tangent=False, open_boundaries=("MUR", "PML_8"), wall_boundaries=("PEC", "PMC"),
        field_output="at chosen frequencies")

    @property
    def engines (self):
        from . import engines       # not loaded with the package, see _run_module()
        return engines

    @property
    def python_modules (self):
        return _python_modules()

    def installed (self):
        """What is missing to build a model. Quick: whether the modules really load is said by python_modules."""
        found = [messages.error(f"The Python module {module} is not installed in this Python environment. It comes "
                                "with openEMS and builds the model.")
                 for module in self.modules if importlib.util.find_spec(module) is None]
        problem = "" if found else this_computer.dll_problem()
        return found + ([messages.error(problem)] if problem else [])

    def read (self, settings, *, in_place=False):
        """Check the settings of a model. The layout, the stackup and the ports are taken as they are, except at port
        walls: there, the gaps are cut into a copy of the layout (also with in_place).

        Returns:
            Model (mesh/grid/model.py). Its messages are the warnings and notes of reading it.

        Raises ModelError. Works without the Python modules of openEMS.
        """
        with messages.collect() as found:
            try:
                values = util_settings.resolve(settings, report=messages.tell, simulator=self.name)
            except util_settings.SettingsError as error:
                raise ModelError(str(error), setting=error.setting) from error
            for name in _INPUTS:
                if values.get(name) is None:
                    raise ModelError(f"settings['{name}'] is missing.", setting=name)
            # the names are passed on to openEMS, which has more of them than the description lists (PML_12)
            if not isinstance(values['Boundaries'], (list, tuple)) or len(values['Boundaries']) != 6:
                raise ModelError(f"settings['Boundaries'] must be 6 values [xmin, xmax, ymin, ymax, zmin, zmax], not "
                                 f"{values['Boundaries']!r}.", setting='Boundaries')
            if not values['fstop'] > values['fstart']:
                raise ModelError(f"settings['fstop'] = {values['fstop']:g} must be above settings['fstart'] = "
                                 f"{values['fstart']:g}: the excitation pulse covers the range between them.",
                                 setting='fstop')
            if values.get('cells_per_wavelength') is not None:
                # the largest mesh cell from the wavelength in the dielectric, in drawing units, as setupSimulation() does
                wavelength_air = 3e8 / values['fstop'] / values['unit']
                max_cellsize = wavelength_air / (math.sqrt(values['materials_list'].eps_max) * values['cells_per_wavelength'])
            elif values.get('max_cellsize') is not None:
                max_cellsize = values['max_cellsize']
            else:
                raise ModelError("settings['cells_per_wavelength'] is missing: the model needs it, or "
                                 "settings['max_cellsize'].", setting='cells_per_wavelength')
            port_walls = None
            if calibration_lines.is_used(values):
                port_walls = calibration_lines.read(values)
        return Model(values, self.name, values['unit'], values['sim_path'], values['model_basename'],
                     values['materials_list'], values['dielectrics_list'], values['metals_list'], values['allpolygons'],
                     values['simulation_ports'], max_cellsize, port_walls=port_walls, messages=found)

    def check (self, model):
        found = []
        ports = model.simulation_ports.ports
        if not ports:
            found.append(messages.error("The model has no ports.", setting='simulation_ports'))
        numbers = sorted(port.portnumber for port in ports)
        if numbers != list(range(1, len(numbers) + 1)):
            # the S-parameter file has one row for each port: found here, not after the simulation
            found.append(messages.error(f"The ports must be numbered 1 to {len(numbers)}, each number once, in any "
                                        f"order. Port numbers of this model: {', '.join(map(str, numbers))}.",
                                        setting='simulation_ports'))
        for port in ports:
            for name in (port.target_layername, port.from_layername, port.to_layername):
                # GND: the bottom of the simulation box
                if name is not None and name != 'GND' and model.metals_list.getbylayername(name) is None:
                    found.append(messages.error(f"Port {port.portnumber}: the layer {name} is not in the stackup.",
                                                layer=name))
        lossy = []
        for dielectric in model.dielectrics_list.dielectrics:
            material = model.materials_list.get_by_name(dielectric.material)
            if material is not None and getattr(material, 'tand', 0) and material.name not in lossy:
                lossy.append(material.name)
        if lossy:
            found.append(messages.note("openEMS models have no dielectric loss tangent, only the conductivity of a "
                                       f"material. The loss tangent is left out for: {', '.join(lossy)}."))
        return found + self.check_ports(model)

    def viewer_command (self, folder):
        """The model of the first port in the viewer AppCSXCAD."""
        files = sorted(glob.glob(os.path.join(glob.escape(folder), 'sub-*', '*.xml')))
        if not files:
            raise ModelError(f"{folder} has no model file of openEMS (sub-<port>/<model>.xml): build the model first.")
        try:
            from CSXCAD import AppCSXCAD_BIN
        except ImportError:
            raise ModelError("The Python modules of openEMS (CSXCAD) are not installed here: they say where the "
                             "viewer AppCSXCAD is.") from None
        return [AppCSXCAD_BIN, files[0]]

    def preview (self, model, excite_ports=None):
        """Show the model of the first port in the viewer AppCSXCAD, and wait until it is closed."""
        import subprocess
        built = self.build(model, self._excitations(model, excite_ports)[:1], mesh=False)
        from CSXCAD import AppCSXCAD_BIN
        # flush: shown while the viewer starts, also in a program that reads this output
        print("The model is built. Starting the viewer AppCSXCAD"
              + (": this can take up to a minute while Windows checks the program." if os.name == "nt" else "."),
              flush=True)
        print("Close AppCSXCAD to end the preview.", flush=True)
        try:
            subprocess.run([AppCSXCAD_BIN, next(iter(built.files.values()))], stderr=subprocess.DEVNULL)
        except FileNotFoundError:
            raise ModelError(f"The viewer {AppCSXCAD_BIN} was not found. It comes with openEMS: add the folder with its "
                             "programs to the PATH.") from None
        return built

    def build (self, model, excite_ports=None, *, mesh=True, viewer=None, standard_builder=None):
        """Write one model file for each port that is excited, and the list of ports.

        Args:
            model (Model): from read()
            excite_ports (list): the ports that are excited, e.g. [[1], [2]] or [1, 2]. Default: all ports with a
                voltage.
            mesh: the grid is a part of the model file and takes no time. False only says that this is a preview,
                which leaves no run plan in the folder

        Returns:
            Built. files has one entry for each excitation, 'model_1', 'model_2', ...: sub-1/<name>.xml in the folder
            of the model, which the program openEMS can run (openEMS 0.37.0 and newer). And 'port_information', and
            'run': how the model is run and what is calculated from it, for the run plan. A model that can be solved
            also gets the script run_openems (Windows: run_openems.bat), which starts the run without this program.

        Raises ModelError. The polygons and the stackup layers of the model get marks (is_via, is_used), as in a model
        script.
        """
        built = super().build(model, excite_ports, mesh=mesh, viewer=viewer, standard_builder=standard_builder)
        if mesh and not model.settings.get('preview_only'):
            built.files['run_script'] = _run_module().write_run_script(built.folder)
        return built

    def _build (self, model, excite_ports, mesh, viewer, standard_builder):
        errors = [message for message in self.check(model) + self.installed() if message.level == messages.ERROR]
        if errors:
            raise ModelError(errors[0].text, errors[0].setting, errors[0].layer)
        from . import util_simulation_setup as setup
        from . import util_utilities as utilities

        excitations = self._excitations(model, excite_ports)
        setup._printed_once.clear()     # what gds2openEMS prints once per script is a message of every build here
        # with port walls, a simulation ends when the port signals are over (run.py)
        end_by_signals = model.port_walls is not None and not model.settings['resonance_estimation']
        files, model_files, mesh_of_device = self._write_models(
            setup, utilities, model, excitations, calibration_lines.ENERGY_LIMIT if end_by_signals else None)
        information = {**setup.all_port_information_struct, 'name': model.model_basename}
        # the calibration lines of port walls, each in a folder of its own. Their grid is copied from the device
        lines = []
        if model.port_walls is not None:
            grids = calibration_lines.name_lines(model, mesh_of_device)
            information['port_walls'] = port_walls.port_information_record(model.port_walls)
            if mesh and not model.settings.get('preview_only'):
                for record, line, line_excitations in calibration_lines.line_models(model, grids):
                    print(f"Writing calibration line {record['name']}, length {record['length']:g}")
                    _, names, _ = self._write_models(setup, utilities, line, line_excitations, is_line=True)
                    self._write_port_information(line, {**setup.all_port_information_struct, 'name': record['name']})
                    _run_module().write_run_file(line, line_excitations, names, stop_on_port_signals=True)
                    lines.append(record['name'])
        files['port_information'] = self._write_port_information(model, information)
        files['run'] = _run_module().write_run_file(model, excitations, model_files, calibration_lines=lines,
                                                    stop_on_port_signals=end_by_signals)
        return Built(self.name, model, model.sim_path, model.model_basename, files, excitations)

    @staticmethod
    def _write_port_information (model, information):
        path = model.file('port_information.json')
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(information, f, ensure_ascii=False, indent=4)
        return path

    def _write_models (self, setup, utilities, model, excitations, energy_limit=None, is_line=False):
        """The model file for each excitation. Returns {name: path}, the paths, and the grid lines of the model.
        energy_limit: in place of the one in the settings. is_line: a calibration line of a port wall"""
        import numpy as np
        settings = model.settings
        ports = self._ports(setup, model.simulation_ports)

        # end of the run, excitation pulse and boundaries, as runOpenEMS() sets them
        FDTD = setup.openEMS(EndCriteria=np.exp((energy_limit or settings['energy_limit']) / 10 * np.log(10)))
        FDTD.SetGaussExcite((settings['fstart'] + settings['fstop']) / 2, (settings['fstop'] - settings['fstart']) / 2)
        FDTD.SetBoundaryCond(settings['Boundaries'])
        # how the model is run is not in the file: these are only for the command line that is printed with it
        run_options = {'numThreads': settings['numThreads'], 'verbose': 1}
        run_options.update(setup._engine_options(settings.get('engine'), settings.get('gpu_device'))[0])

        special = {}
        if model.port_walls is not None:
            special['xy_mesh_function'] = calibration_lines.mesh_function(model)
        if is_line:
            # no check of PML sides (setup.pml_notes()): the line has the mesh and the width of the device, which was
            # checked, but its sides have other names
            special['Boundaries'] = None
        files, model_files = {}, []
        with setup.raising():
            for excitation in excitations:
                setup.setupSimulation(FDTD=FDTD, settings={**settings, **special, 'simulation_ports': ports,
                                                           'excite_portnumbers': excitation})
                folder = utilities.get_excitation_path(model.sim_path, excitation)
                name = os.path.join(folder, model.model_basename + '.xml')
                setup._write_model_xml(FDTD, FDTD.GetCSX(), name, folder, run_options)
                files['model_' + '_'.join(str(number) for number in excitation)] = name
                model_files.append(name)
        mesh = FDTD.GetCSX().GetGrid()
        return files, model_files, GridLines({axis: mesh.GetLines(axis, do_sort=True) for axis in 'xyz'})

    def run_plan (self, built):
        """One step: the command of run.py. It solves the ports one after another, each until its energy has decayed
        or its S-parameters have settled (resonance_estimation), and writes the Touchstone file.

        With port walls, it solves their calibration lines first, and also writes the de-embedded Touchstone file.

        openEMS runs inside that Python process, so the step runs on this computer, not on a server. A port whose
        results are of the same model file is not solved again.
        """
        numbers = [port.portnumber for port in built.model.simulation_ports.ports]
        complete = not _run_module().ports_without_own_run(built.excite_ports, numbers)
        return [Step("openEMS", "python", ("-u", "-m", RUN_MODULE, "."), built.folder,
                     makes=(f"{built.basename}.s{len(numbers)}p",) if complete else ())]

    def estimate (self, folder):
        """The cells, the time step, and the time that the excitation pulses take with the engine of this computer:
        a run takes at least that long. openEMS is asked for the time step, which takes seconds (estimate.py)."""
        from . import estimate      # not loaded with the package, see _run_module()
        return estimate.estimate(folder)

    def suggest_mesh_size (self, model, stackup_file=None):
        """No value: what the layout has, a place to start, and the studies that exist (mesh_size.py)"""
        from . import mesh_size
        return mesh_size.suggest(model)

    def _progress (self, line, state):
        _run_module().read_progress(line, state)

    def results (self, folder):
        from . import fields
        return touchstone_files(folder) + [Result('fields', path, fields.field_note(path), fields.read_fields)
                                           for path in find(folder, fields.COLLECTION)]

    # ------------------------------------------------------------------------------------------------------------

    @staticmethod
    def _excitations (model, excite_ports):
        """[[1], [2]]: the port numbers of each simulation"""
        if excite_ports is None:
            excite_ports = model.simulation_ports.all_active_excitations()
        return [list(numbers) if isinstance(numbers, (list, tuple)) else [numbers] for numbers in excite_ports]

    @staticmethod
    def _ports (setup, given):
        """The ports as objects of gds2openEMS, new for each build: building a model puts its CSXCAD ports into them.
        The ports of the settings can be the ones of gds2openEMS, or the ones that the other simulators use."""
        ports = setup.all_simulation_ports()
        for port in given.ports + getattr(given, 'elements', []):
            sign = '-' if getattr(port, 'reversed_direction', False) else ''
            ports.add_port(setup.simulation_port(port.portnumber, port.voltage, port.port_Z0, port.source_layernum,
                                                 port.target_layername, port.from_layername, port.to_layername,
                                                 sign + port.direction))
        return ports
