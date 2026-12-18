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

"""The input files of Elmer for a thermal model, written from the groups of the gmsh model.
"""

from ...core.thermal import devices as util_thermal_devices
from ...mesh.gmsh.build import (PEC_THERMAL_EQUIVALENT, _elmer_heat_conductivity, _is_pec_material,
                                 _material_from_layer_or_dielectric_name, _report_pec_layer_in_thermal_model)
from .. import elmer_files as util_elmer


def _elmer_thermal_config (groups, metals_list, materials_list, dielectrics_list, thermal_objects):
    """Elmer thermal model: materials, bodies, heat sources (body forces) and constant-temperature boundaries from the
    physical groups of the mesh, for util_elmer.write_elmer_thermal_file(). Bodies are identified by physical group
    name (Use Mesh Names).

    Returns:
        Elmer_materials, Elmer_bodies, Elmer_body_forces, Elmer_thermal_boundaryconditions
    """
    Elmer_materials, Elmer_bodies, Elmer_body_forces, Elmer_thermal_boundaryconditions = [], [], [], []
    pec_layers_reported = set()

    for group in groups.volumes:
        layername, groupname = group.layername, group.name
        metal = metals_list.getbylayername(layername)
        # fill factor of merged via arrays (fill_factor_correction, via rectangles) and of the conductor blocks
        # of coarse devices, else 1.0
        via_fill_factor = group.fill_factor if metal is not None else 1.0

        if metal is not None and _is_pec_material(metal.material):
            # PEC volume, or heat source with a PEC target layer
            _report_pec_layer_in_thermal_model(metal, pec_layers_reported)
            material = PEC_THERMAL_EQUIVALENT
        else:
            material = _material_from_layer_or_dielectric_name(layername, metals_list, materials_list, dielectrics_list)
        if material is None:
            continue

        # scaled via material gets its own name, e.g. TopVia2_x0.49
        Elmer_material = {'name': material.name if via_fill_factor == 1.0 else f'{material.name}_x{via_fill_factor:.2f}',
                          'permittivity': material.eps,
                          'conductivity': material.sigma * via_fill_factor,
                          'density': material.density}
        # constant or table, the same in all directions or per direction (size 3)
        thermalcond, size = _elmer_heat_conductivity(material, via_fill_factor)
        Elmer_material['thermalcond'] = thermalcond
        if size == 3:
            Elmer_material['thermalcond_size'] = 3
        if Elmer_material not in Elmer_materials:
            Elmer_materials.append(Elmer_material)

        # the layer name, or <layer>_x<fill factor> for a via layer split by fill_factor_correction
        Elmerbody = {'name': groupname, 'material': Elmer_materials.index(Elmer_material) + 1}
        if group.role == 'heat_source':
            # heat source: Volumetric Heat Source = -distribute <power> on this body
            source = thermal_objects.get_object_by_layernumber(int(groupname.replace("source_", "")))
            if source is not None:
                Elmer_body_forces.append(source.power)
                Elmerbody['bodyforce_number'] = len(Elmer_body_forces)
        Elmer_bodies.append(Elmerbody)

    for group in groups.surfaces:
        layername, groupname = group.layername, group.name
        metal = metals_list.getbylayername(layername)
        if metal is not None and _is_pec_material(metal.material) and group.role != 'fixed_temperature':
            # PEC sheet ignored; surfaces of a PEC volume need no thermal boundary
            _report_pec_layer_in_thermal_model(metal, pec_layers_reported)
            continue
        if group.role == 'fixed_temperature':
            thermal_boundary = thermal_objects.get_object_by_layernumber(int(groupname.replace("constanttemp_", "")))
            if thermal_boundary is not None:
                Elmer_thermal_boundaryconditions.append({'name': groupname, 'temp': thermal_boundary.temp})

    return Elmer_materials, Elmer_bodies, Elmer_body_forces, Elmer_thermal_boundaryconditions


def write_elmer_thermal_model (model, groups):
    """The input files of Elmer for a thermal model, and thermal_sources.json with the record of the heat sources."""
    Elmer_materials, Elmer_bodies, Elmer_body_forces, Elmer_thermal_boundaryconditions = _elmer_thermal_config(
        groups, model.metals_list, model.materials_list, model.dielectrics_list, model.thermal_objects)
    util_elmer.write_elmer_thermal_file(model.unit,
                                        model.file('case.sif'),
                                        Elmer_materials,
                                        Elmer_bodies,
                                        [],
                                        Elmer_body_forces,
                                        Elmer_thermal_boundaryconditions,
                                        # BiCGStabl by default, the direct solver is UMFPACK (MUMPS is not available
                                        # on Windows Elmer builds)
                                        iterative=model.settings['iterative'],
                                        # also write heat flux and temperature gradient (per body) to the result file
                                        heat_flux_output=model.settings['heat_flux_output'])
    with open(model.file('ELMERSOLVER_STARTINFO'), "w") as f:
        f.write('case.sif\n')
    util_thermal_devices.write_sources_record(
        model.sim_path, model.thermal_plan, model.thermal_objects,
        stackup=getattr(model.metals_list, 'xml_filename', None),
        gds=(getattr(model.allpolygons, 'gds_source', None) or {}).get('filename'), materials_list=model.materials_list)
