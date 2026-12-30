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
"""AWS Palace: EM, finite elements on a gmsh mesh."""

import json
import os

from ...mesh.gmsh.model import MeshRequest
from ..base import Simulator, Capabilities, ScriptStart, Step, Result, find, touchstone_files
from . import results as palace_results


class Palace (Simulator):
    name = "palace"
    label = "AWS Palace"
    model_folder = "palace_model"
    script_function = "create_palace"
    script_start = ScriptStart(
        made="Palace config.json", run_script="run_sim",
        run_script_call="utilities.create_run_script(settings['sim_path'])")
    physics = "em"
    programs = ("palace",)
    mesh_request = MeshRequest(airbox=True, markers='ports', faces_for_viewing=False, fine_mesh='conductor edges')
    capabilities = Capabilities(
        ports=True, multielement_ports=True, port_walls=True, port_selection=True, sheet_resistors="yes",
        loss_tangent=True, fem_orders=(1, 2, 3), conductor_models=("surface", "hybrid", "solve_inside", "solve_inside_skin"),
        adaptive_frequency_sweep=True, adaptive_mesh_refinement=True, open_boundaries=("ABC", "PML"),
        wall_boundaries=("PEC", "PMC"), field_output="at chosen frequencies")

    @staticmethod
    def result_folder (model):
        """Palace's folder for the results of a model, relative to the folder of the model."""
        return 'output/' + model.model_basename

    @staticmethod
    def config_name (model):
        return model.file('config' + model.settings['config_suffix'] + '.json')

    def _start (self, model):
        return {}       # 'groups': of the mesh, for _after_mesh()

    def _write_input (self, model, geometry, groups, excite_ports, state):
        from ...mesh.gmsh import build as setup
        from .config import palace_config
        files = {'port_information': setup.write_port_information(model, geometry), 'config': self.config_name(model)}
        config_data = palace_config(model, groups, self.result_folder(model), excite_ports, geometry.port_information)
        with open(files['config'], 'w', encoding='utf-8') as f:
            json.dump(config_data, f, ensure_ascii=False, indent=4)
        state['groups'] = groups
        return files

    def _after_mesh (self, model, msh_name, state):
        if model.settings['conductor_model'] != 'hybrid':
            return
        from ...mesh.gmsh import surface_impedance
        print('Hybrid conductor model: surface impedance by local width')
        surface_impedance.apply(
            msh_name, self.config_name(model),
            {group.tag: group.layername for group in state['groups'].surfaces
             if model.metals_list.getbylayername(group.layername) is not None},
            model.metals_list, model.materials_list, model.allpolygons, model.unit, model.frequencies.highest)

    def estimate (self, folder):
        """The unknowns, from the mesh, and the peak memory, from the unknowns (estimate.py)"""
        from .estimate import estimate
        return estimate(folder)

    def suggest_mesh_size (self, model, stackup_file=None):
        """From the widths and gaps of the lines, with the values of the mesh studies of gds2palace (mesh_size.py)"""
        from ..mesh_size import at_metal_edges
        return at_metal_edges(model, stackup_file)

    def _progress (self, line, state):
        from .progress import read_line
        read_line(line, state)

    def run_plan (self, built):
        steps = []
        for standard in built.standards:
            record = standard.record
            steps.append(Step(f"Calibration standard {record['name']}", "palace", (record['config'],), built.folder,
                              makes=(record['output'] + '/port-S.csv',), key=record['key'], result_of=record['output'],
                              needs=(record['config'], record['model'] + '.msh'),
                              results=(record['output'],), large=('paraview',)))
        config = os.path.basename(built.files['config'])
        output = self.result_folder(built.model)
        steps.append(Step("Palace", "palace", (config,), built.folder, makes=(output + '/port-S.csv',),
                          needs=(config, built.basename + '.msh'), results=(output,), large=('paraview',)))
        # also after a stop: Palace has written the results of the frequencies and mesh refinements that it finished
        steps.append(Step("S-parameter files", "python", ("-m", "gds2sim.scripts.combine_extend_snp", "."), built.folder,
                          also_after_failure=True))
        return steps

    def results (self, folder):
        found = touchstone_files(folder) + palace_results.summaries(folder, find)
        # Palace's own names and folders for field output: its collection files first, then the files of one result
        for pattern in ('*.pvd', '*.pvtu', '*.vtu'):
            fields = find(folder, pattern)
            if fields:
                found += [Result('fields', path, palace_results.field_note(path), palace_results.read_fields)
                          for path in fields]
                break
        return found
