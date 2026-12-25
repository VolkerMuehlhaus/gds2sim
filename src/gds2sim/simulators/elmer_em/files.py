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

"""The input files of Elmer for an EM model, written from the groups of the gmsh model.
"""

from ...core import messages
from ...core.messages import ModelError
from ...mesh.gmsh.build import (PEC_VIA_EQUIVALENT_CONDUCTIVITY, _is_pec_material, _material_from_layer_or_dielectric_name,
                                 port_number_from_group)
from ...util_stackup_reader import PEC_MATERIAL_NAME
from .. import elmer_files as util_elmer


def _elmer_em_config (groups, metals_list, materials_list, dielectrics_list):
    """Elmer EM model: materials, bodies, conductor boundaries and PEC boundaries from the physical groups of the mesh.

    Returns:
        Elmer_materials, Elmer_bodies, Elmer_boundaries, Elmer_boundaries_PEC
    """
    Elmer_materials, Elmer_bodies, Elmer_boundaries, Elmer_boundaries_PEC = [], [], [], []
    lossy_dielectrics = []      # loss tangent in the stackup, which the Elmer model leaves out

    for group in groups.volumes:
        # groups can be from via layer, filled/solid metal volume, or dielectric stackup
        layername, groupname = group.layername, group.name
        metal = metals_list.getbylayername(layername)
        via_fill_factor = group.fill_factor if (metal is not None and metal.is_via) else 1.0

        if metal is not None and _is_pec_material(metal.material):
            # PEC via or filled/solid metal: Elmer has no ideal-conductor volume either,
            # approximate with the same fixed very high conductivity domain as Palace output
            print(f'Layer "{metal.name}" uses the reserved "PEC" material - approximated as a '
                  f'{PEC_VIA_EQUIVALENT_CONDUCTIVITY:.0e} S/m conductivity domain, since Elmer '
                  f'has no ideal-conductor volume.')
            Elmer_material = {'name': PEC_MATERIAL_NAME, 'permittivity': 1.0,
                              'conductivity': PEC_VIA_EQUIVALENT_CONDUCTIVITY}
            if Elmer_material not in Elmer_materials:
                Elmer_materials.append(Elmer_material)
            # body name must match the gmsh physical group name (Use Mesh Names)
            Elmer_bodies.append({'name': groupname, 'material': Elmer_materials.index(Elmer_material) + 1})
            continue

        if layername == 'airbox':
            Elmer_material = {'name': 'airbox', 'permittivity': 1.0, 'conductivity': 0.0}
        else:
            material = _material_from_layer_or_dielectric_name(layername, metals_list, materials_list, dielectrics_list)
            if material is None:
                continue
            if metal is None and material.tand > 0 and material.name not in lossy_dielectrics:
                lossy_dielectrics.append(material.name)
            # scaled via material gets its own name, e.g. TopVia2_x0.49
            Elmer_material = {'name': material.name if via_fill_factor == 1.0 else f'{material.name}_x{via_fill_factor:.2f}',
                              'permittivity': material.eps,
                              'conductivity': material.sigma * via_fill_factor}
        if Elmer_material not in Elmer_materials:
            Elmer_materials.append(Elmer_material)
        # volumes are identified by physical group name (Use Mesh Names): the layer
        # name, or <layer>_x<fill factor> for a via layer split by fill_factor_correction
        Elmer_bodies.append({'name': groupname, 'material': Elmer_materials.index(Elmer_material) + 1})

    if lossy_dielectrics:
        messages.tell(f"WARNING: Elmer EM models leave out the dielectric loss tangent. It is set for: "
                      f"{', '.join(lossy_dielectrics)}. The loss of the model is too low; Palace uses the loss tangent.")

    for group in groups.surfaces:
        # groups can be from surface of metal conductor
        layername, groupname, grouptag = group.layername, group.name, group.tag
        metal = metals_list.getbylayername(layername)

        if metal is not None and _is_pec_material(metal.material):
            if metal.is_metal or metal.is_sheet:
                # ideal conductor: literal PEC boundary, same "E re/im {e} = Real 0"
                # construct already used for the outer airbox faces
                Elmer_boundaries_PEC.append(groupname)
            # metal.is_via: no boundary needed, same as a regular via lateral surface below
            continue

        material = _material_from_layer_or_dielectric_name(layername, metals_list, materials_list, dielectrics_list)
        if material is None:
            # this should not happen!
            print(f'No material found for this conductor: {layername} {groupname}')
            continue
        if metal is None:
            continue
        if metal.is_metal:
            # regular metal
            Elmer_boundaries.append({'name': groupname,
                                     'conductivity': material.sigma,
                                     'thickness': metal.thickness})
        elif metal.is_sheet:
            # sheet resistor: a boundary with the sheet resistance of the material
            if material.Rs <= 0:
                raise ModelError(f'sheet layer {metal.name}: material {material.name} has no sheet resistance Rs, '
                                 'which an Elmer model needs', layer=metal.name)
            Elmer_boundaries.append({'name': groupname, 'Rs': material.Rs})
        elif metal.is_via:
            # via lateral surface, registered only for mesh refinement/visualization -
            # the via itself is already a domain conductor via physical_groups_3D, so no
            # boundary condition is needed for its surface
            pass
        else:
            # we should never get here
            print(f'Invalid surface found, layer {metal}, physical group {grouptag}')

    return Elmer_materials, Elmer_bodies, Elmer_boundaries, Elmer_boundaries_PEC


def write_elmer_em_model (model, groups, mpi_threads):
    """The input files of Elmer for an EM model."""
    frequencies = model.frequencies
    Elmer_materials, Elmer_bodies, Elmer_boundaries, Elmer_boundaries_PEC = _elmer_em_config(
        groups, model.metals_list, model.materials_list, model.dielectrics_list)

    # PORTS
    Elmer_ports = []
    for group in groups.ports:
        portname = group.name
        if '_' in portname:
            raise ModelError(f'port {port_number_from_group(portname)} has several shapes on its port layer, '
                             'or its shape is drawn with an area (a tube port): a multielement port. '
                             'This is supported for Palace only, not for Elmer.')
        portnum = int(portname.replace('P',''))
        port = model.simulation_ports.get_port_by_number(portnum)
        Elmer_port_boundary = {}
        Elmer_port_boundary['name'] = portname
        Elmer_port_boundary['portnum'] = portnum
        Elmer_port_boundary['Z0'] = port.port_Z0

        # convert direction to number for Elmer
        if 'X' in port.direction.upper():
            direction = 1
        elif 'Y' in port.direction.upper():
            direction = 2
        else:
            direction = 3
        # polarity
        if '-' in port.direction:
            direction = - direction
        Elmer_port_boundary['direction'] = direction
        Elmer_ports.append(Elmer_port_boundary)

    # write simulation frequencies for Elmer
    elmer_freq_file = model.file('frequencies.dat')
    num_frequencies = util_elmer.write_elmer_frequencies (elmer_freq_file, frequencies.start, frequencies.stop,
                                                          frequencies.step, frequencies.points, frequencies.dump)

    # write *.sif file for Elmer
    elmer_physics_file = model.file('physics.sif')
    util_elmer.write_elmer_physics_file (model.unit,
                                            elmer_physics_file,
                                            num_frequencies,
                                            Elmer_materials,
                                            Elmer_bodies,
                                            Elmer_boundaries,
                                            Elmer_boundaries_PEC,
                                            Elmer_ports,
                                            groups.outer_boundary['PEC'].entities,
                                            groups.outer_boundary['absorbing'].entities,
                                            groups.outer_boundary['PMC'].entities,
                                            f_dump_list=frequencies.dump)

    util_elmer.write_case_and_solver_files (model.sim_path, model.settings['order'], model.settings['iterative'],
                                            ELMER_MPI_THREADS=mpi_threads)

    with open(model.file('ELMERSOLVER_STARTINFO'), "w") as f:
        f.write('case.sif\n')
