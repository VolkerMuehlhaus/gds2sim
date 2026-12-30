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
"""Elmer as thermal solver: temperatures from heat sources and fixed temperatures."""

from .. import elmer_files as util_elmer
from .. import elmer_progress
from ...core.thermal import devices as util_thermal_devices
from ...mesh.gmsh.model import MeshRequest, ELMERGRID_HIGHEST_GROUP
from ..base import Simulator, Capabilities, ScriptStart, Step, Result, find
from . import results as thermal_results


class ElmerThermal (Simulator):
    name = "elmer_thermal"
    label = "Elmer thermal"
    model_folder = "elmer_model"
    script_function = "create_elmer_thermal"
    script_start = ScriptStart(
        made="Elmer model files", run_script="run_elmer",
        run_script_call="utilities.create_elmer_run_script(settings['sim_path'],settings)")
    physics = "thermal"
    programs = ("ElmerGrid", "ElmerSolver")
    mesh_request = MeshRequest(airbox=False, markers='heat sources', faces_for_viewing=True, fine_mesh='heat sources',
                               highest_group=ELMERGRID_HIGHEST_GROUP)
    capabilities = Capabilities(heat_sources=True, sheet_resistors="left out", field_output="always")

    _find_program = staticmethod(util_elmer.find_program)

    def _start (self, model):
        return util_elmer.get_ELMER_MPI_THREADS(model.settings)

    def _write_input (self, model, geometry, groups, excite_ports, state):
        from .files import write_elmer_thermal_model
        write_elmer_thermal_model(model, groups)
        return {'case': model.file('case.sif'), 'heat_sources': model.file(util_thermal_devices.SOURCES_FILE)}

    def _after_mesh (self, model, msh_name, state):
        util_elmer.convert_mesh_to_elmer(msh_name, state)

    def estimate (self, folder):
        """The unknowns, which are the nodes of the Elmer mesh, and the peak memory with the iterative solver
        (../elmer_estimate.py)"""
        from ..elmer_estimate import estimate_thermal
        return estimate_thermal(folder)

    def suggest_mesh_size (self, model, stackup_file=None):
        """From the heat sources: a value for those that the device data have a rule for (mesh_size.py)"""
        from .mesh_size import suggest
        return suggest(model)

    def _progress (self, line, state):
        elmer_progress.read_line(line, state, steps_are_frequencies=False)

    def run_plan (self, built):
        return [Step("Elmer", "ElmerSolver", ("case.sif",), built.folder,
                     processes=built.model.settings.get('ELMER_MPI_THREADS') or 1, makes=("thermal_results.dat",),
                     needs=util_elmer.input_files(built.folder, util_elmer.THERMAL_INPUT_FILES), results=("thermal_*",))]

    def results (self, folder):
        found = []
        # the index file of a run with several processes stands for its parts
        for pattern in ('thermal_results*.pvtu', 'thermal_results*.vtu'):
            fields = find(folder, pattern)
            if fields:
                found += [Result('temperatures', path, reader=thermal_results.read_field) for path in fields]
                break
        found += [Result('temperatures', path, 'lowest and highest', thermal_results.read_temperatures)
                  for path in find(folder, thermal_results.RESULTS_DAT)]
        found += [Result('device temperatures', path, reader=thermal_results.read_device_temperatures)
                  for path in find(folder, util_thermal_devices.SOURCES_DAT)]
        found += [Result('heat flow', path, reader=thermal_results.read_heat_flow)
                  for path in find(folder, thermal_results.HEATFLOW_DAT)]
        return found
