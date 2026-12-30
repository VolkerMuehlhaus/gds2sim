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
"""Elmer as EM solver: finite elements on a gmsh mesh, converted by ElmerGrid."""

from ...core import messages
from .. import elmer_files as util_elmer
from .. import elmer_progress
from .. import elmer_results
from ...mesh.gmsh.model import MeshRequest, ELMERGRID_HIGHEST_GROUP
from ..base import Simulator, Capabilities, ScriptStart, Step, Result, find, touchstone_files


class ElmerEM (Simulator):
    name = "elmer"
    label = "Elmer EM"
    model_folder = "elmer_model"
    script_function = "create_elmer"
    script_start = ScriptStart(
        made="Elmer model files", run_script="run_elmer",
        run_script_call="utilities.create_elmer_run_script(settings['sim_path'],settings)")
    physics = "em"
    programs = ("ElmerGrid", "ElmerSolver")
    mesh_request = MeshRequest(airbox=True, markers='ports', faces_for_viewing=False, fine_mesh='conductor edges',
                               highest_group=ELMERGRID_HIGHEST_GROUP)
    capabilities = Capabilities(
        ports=True, multielement_ports=False, port_walls=False, port_selection=False, sheet_resistors="yes",
        loss_tangent=True, fem_orders=(1, 2), conductor_models=("surface", "solve_inside", "solve_inside_skin"),
        adaptive_frequency_sweep=False, adaptive_mesh_refinement=False, open_boundaries=("ABC", "PML"),
        wall_boundaries=("PEC", "PMC"), field_output="at all solved frequencies")

    _find_program = staticmethod(util_elmer.find_program)

    def check (self, model):
        from ...mesh.gmsh import build as setup
        found = []
        sheets = []
        for polygon in model.allpolygons.polygons:
            metal = model.metals_list.getbylayernumber(polygon.layernum)
            if metal is None or not metal.is_sheet or metal in sheets or setup._is_pec_material(metal.material):
                continue
            sheets.append(metal)
            material = model.materials_list.get_by_name(metal.material)
            if material is not None and material.Rs <= 0:
                found.append(messages.error(f'sheet layer {metal.name}: material {material.name} has no sheet '
                                            'resistance Rs, which an Elmer model needs', layer=metal.name))
        for number, elements in setup.port_elements(model.allpolygons, model.simulation_ports).items():
            if elements > 1:
                found.append(messages.error(
                    f'port {number} has several shapes on its port layer, or its shape is drawn with an area (a tube '
                    'port): a multielement port. This is supported for Palace only, not for Elmer.'))
        return found + self.check_ports(model)

    def _start (self, model):
        # the number of Elmer processes is part of the model: case.sif names it, and the mesh is divided for it
        return util_elmer.get_ELMER_MPI_THREADS(model.settings)

    def _write_input (self, model, geometry, groups, excite_ports, state):
        from ...mesh.gmsh import build as setup
        from .files import write_elmer_em_model
        files = {'port_information': setup.write_port_information(model, geometry)}
        write_elmer_em_model(model, groups, state)
        files['case'] = model.file('case.sif')
        return files

    def _after_mesh (self, model, msh_name, state):
        util_elmer.convert_mesh_to_elmer(msh_name, state)

    def estimate (self, folder):
        """The unknowns, from the Elmer mesh, and the peak memory for order 2 with the direct solver
        (../elmer_estimate.py)"""
        from ..elmer_estimate import estimate_em
        return estimate_em(folder)

    def suggest_mesh_size (self, model, stackup_file=None):
        """The values of Palace: the mesh is made by the same code. No mesh study with Elmer confirms them, and the
        advice says so (mesh_size.py)"""
        from ..mesh_size import at_metal_edges
        return at_metal_edges(model, stackup_file, not_studied_with="Elmer")

    def _progress (self, line, state):
        elmer_progress.read_line(line, state, steps_are_frequencies=True)

    def run_plan (self, built):
        processes = built.model.settings.get('ELMER_MPI_THREADS') or 1
        return [Step("Elmer", "ElmerSolver", ("case.sif",), built.folder, processes=processes, makes=("SMatrix.dat",),
                     needs=util_elmer.input_files(built.folder, util_elmer.EM_INPUT_FILES), results=("SMatrix.dat*", "mesh/scalar_results*", "mesh/fields*"),
                     large=("fields*",)),
                Step("S-parameter files", "python", ("-m", "gds2sim.scripts.combine_extend_snp", "."), built.folder)]

    def results (self, folder):
        found = touchstone_files(folder)
        for pattern in ('fields*.pvd', 'fields*.pvtu', 'fields*.vtu'):
            fields = find(folder, pattern)
            if fields:
                found += [Result('fields', path, reader=elmer_results.read_fields) for path in fields]
                break
        return found
