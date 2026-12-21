########################################################################
#
# Copyright 2026 Volker Muehlhaus and IHP PDK Authors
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
"""Port walls in openEMS models: the calibration lines as models of their own, and the calibration of the result.

The analysis of the walls is core/port_walls.py, as for Palace. The grid is mesh/grid/port_walls.py, the maths
results/port_calibration.py. Loading this module doesn't load the Python modules of openEMS.

Each line is a model in a folder of the device's folder, cal_xmin_L and cal_xmin_2L, with the same files as any model:
sub-1/cal_xmin_L.xml, port_information.json, openems_run.json. The run command solves them before the device. Only the
ports at one end are excited: the lines are symmetric, also their grid.
"""

import dataclasses
import json
import os

from ...core import messages
from ...core import port_walls
from ...core import ports as core_ports
from ...core.messages import ModelError
from ...mesh.grid import meshlines
from ...mesh.grid import port_walls as grid

ENERGY_LIMIT = -120         # dB, for the lines and the device: they end when their port signals are over


# ------------------------------------------------------------------------------------------------- reading a model

def is_used (values):
    """Is one of the box sides a port wall?"""
    return any(str(value).upper() == 'PORTWALL' for value in values['Boundaries'])


def with_full_direction (simulation_ports):
    """Copies of the ports as the analysis needs them, with the sign in the direction. The ports of gds2openEMS scripts
    keep it in a field of its own."""
    ports = core_ports.all_simulation_ports()
    for port in simulation_ports.ports + getattr(simulation_ports, 'elements', []):
        sign = '-' if getattr(port, 'reversed_direction', False) else ''
        ports.add_port(core_ports.simulation_port(port.portnumber, port.voltage, port.port_Z0, port.source_layernum,
                                                  port.target_layername, port.from_layername, port.to_layername,
                                                  sign + port.direction))
    return ports


def read (values):
    """Put the port walls of a model into its settings: PEC at the layout edge, the gaps cut into copies of the layout,
    the ports at the gaps. Returns the analysis of the port walls (core/port_walls.py). Raises ModelError."""
    cellsize = values['refined_cellsize']
    layout, ports, margin, air, boundary, found = port_walls.prepare(
        values['allpolygons'], with_full_direction(values['simulation_ports']), values['metals_list'],
        values['materials_list'], values['dielectrics_list'], values['Boundaries'],
        meshlines.get_margins(as_list(values['margin'])), list(meshlines.get_air_around(values.get('air_around') or 0)),
        values['fstop'], values['unit'], values['model_basename'],
        reference_plane_shift=values.get('reference_plane_shift'), deembedding_length=values.get('deembedding_length'),
        port_wall_extension=values.get('port_wall_extension'),
        adjust=lambda result: grid.fit_gaps(result, cellsize), gmsh_standards=False)
    values.update(allpolygons=layout, simulation_ports=ports, margin=list(margin), air_around=list(air),
                  Boundaries=list(boundary))
    return found


def as_list (value):
    return list(value) if isinstance(value, (list, tuple)) else value


# ----------------------------------------------------------------------------------------------------- the models

def mesh_function (model):
    """The function that makes the mesh lines in x and y for a device with port walls: the one of the model, and then the
    walls and the gaps on the grid."""
    chosen = model.settings.get('xy_mesh_function') or meshlines.create_xy_mesh_from_polygons

    def with_port_walls (mesh, allpolygons, margin, air_around, cellsize, max_cellsize):
        mesh = chosen(mesh, allpolygons, margin, air_around, cellsize, max_cellsize)
        try:
            grid.fix_walls(mesh, model.port_walls, allpolygons, cellsize, max_cellsize)
        except port_walls.PortWallError as error:
            raise ModelError(str(error), setting='Boundaries') from error
        return mesh

    return with_port_walls


def name_lines (model, mesh):
    """Give each port wall the names of its calibration lines, after the device has its grid. Walls with the same
    cross-section, box and grid use the same lines. Returns {side: FeedGrid}."""
    settings = model.settings
    grids = {group['side']: grid.FeedGrid(mesh, group) for group in model.port_walls['groups']}
    shared, only_grid = grid.share_lines(
        model.port_walls, grids, lambda a, b: port_walls._same_standards(a, b, settings['margin'], settings['air_around'],
                                                                         settings['Boundaries']))
    records = {}
    for group in model.port_walls['groups']:
        side = group['side']
        group.pop('shared_with', None)
        if side in shared:
            group['standards'], group['shared_with'] = records[shared[side]], shared[side]
            print(f"Port wall {side}: same calibration lines as port wall {shared[side]}")
            continue
        records[side] = group['standards'] = [
            {'name': port_walls.standard_name(side, tag), 'length': round(factor * group['L'], 6)}
            for tag, factor in port_walls.STANDARDS]
    for side in only_grid:
        messages.tell(f"Note: port wall {side} has calibration lines of its own: its cross-section is that of another port wall, "
                      "but not the mesh next to it", setting='Boundaries')
    return grids


def line_models (model, grids):
    """Yields (record, Model, excitations) for each calibration line of a device."""
    settings = model.settings
    for group in model.port_walls['groups']:
        if group.get('shared_with'):
            continue
        feed = grids[group['side']]
        for (tag, factor), record in zip(port_walls.STANDARDS, group['standards']):
            polygons, ports = port_walls.standard_model(group, factor, model.metals_list)
            polygons.via_fill_factors_computed = True       # nothing was merged here: no note about it
            lo, hi = (port_walls.BOX_SIDES.index(side) for side in port_walls.TRANSVERSE[group['side']])
            margin, air, boundary = settings['margin'], settings['air_around'], settings['Boundaries']
            along = feed.along(record['length'], model.max_cellsize)
            folder = model.file(record['name'])
            os.makedirs(folder, exist_ok=True)
            line = {**settings, 'allpolygons': polygons, 'simulation_ports': ports, 'field_dumps': False, 'fdump': [],
                    'margin': [0, 0, margin[lo], margin[hi]], 'air_around': [0, 0, air[lo], air[hi], air[4], air[5]],
                    'Boundaries': ['PEC', 'PEC', boundary[lo], boundary[hi], boundary[4], boundary[5]],
                    'energy_limit': ENERGY_LIMIT, 'resonance_estimation': False,
                    'xy_mesh_function': _given_lines(('x', along), ('y', feed.across)),
                    'z_mesh_function': _given_lines(('z', feed.z)),
                    'sim_path': folder, 'model_basename': record['name']}
            yield (record, dataclasses.replace(model, settings=line, allpolygons=polygons, simulation_ports=ports,
                                               sim_path=folder, model_basename=record['name'], port_walls=None, messages=[]),
                   [[number] for number in range(1, len(group['ports']) + 1)])


def _given_lines (*axes):
    def mesh_lines (mesh, *_):
        for axis, lines in axes:
            mesh.SetLines(axis, lines)
        return mesh
    return mesh_lines


# ----------------------------------------------------------------------------------------------------- the result

def line_names (information):
    """The folders of the calibration lines in port_information.json, in the order in which they are solved"""
    return list(dict.fromkeys(record['name'] for group in information.get('port_walls', [])
                              for record in group['standards']))


def s_parameters_of_line (folder, f):
    """S [frequency, 2N, 2N] at 50 ohm of a solved calibration line, at the frequencies f, from the simulations of the
    N ports at one end."""
    import numpy as np
    from ...results import port_calibration as calibration
    from . import run
    from . import util_utilities as utilities
    ports = run.ports_for_results(folder).ports
    a, b = [], []
    for excited in range(1, len(ports) // 2 + 1):
        waves = [utilities.port_waves(port, utilities.get_excitation_path(folder, [excited], create=False), f)
                 for port in ports]
        a.append([wave[0] for wave in waves])
        b.append([wave[1] for wave in waves])
    a, b = calibration.mirror_symmetric(*(np.swapaxes(np.array(wave), 0, 1) for wave in (a, b)))
    return np.moveaxis(utilities.solve_S_matrix(a, b), 2, 0)


def calibrate (information, folder, f, fstart, fstop):
    """[(group, calibration)] of the port walls of a solved model. Raises ValueError or OSError."""
    from ...results import port_calibration as calibration
    unit = information.get('unit', 1e-6)
    points = calibration.line_frequencies(f, fstop, fmin=fstart)
    solved = {name: (points, s_parameters_of_line(os.path.join(folder, name), points)) for name in line_names(information)}
    return [(group, calibration.calibrate(group, *(solved[record['name']] for record in group['standards']), unit))
            for group in information['port_walls']]


def write_json (path, name, pairs, lines):
    """<name>_deembedding.json, as for Palace models"""
    from ...results import port_calibration as calibration
    with open(path, 'w', encoding='utf-8') as file:
        json.dump({'file': name, 'ports': lines, 'port_walls': [calibration.record(*pair) for pair in pairs]}, file, indent=2)
