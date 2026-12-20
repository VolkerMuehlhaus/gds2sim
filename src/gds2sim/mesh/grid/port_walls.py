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
"""The grid of a model with port walls, and of its calibration lines.

A port wall is calibrated with two lines that have the cross-section at the wall (core/port_walls.py). On a rectangular
grid, the port is only the same in the device and in the lines if the cells around it are the same. Found with openEMS
on 2026-12-20, TopMetal2 line over a plate, largest difference in S up to 100 GHz, 0.0001 with equal grids: 0.0076 with
other cells in z, 0.0021 with other cells across the line at its edges, 0.0047 with two cells in the gap against one,
0.0008 with another first cell behind the gap. Farther away than half of D, the cells along the line don't matter.

So the lines are not meshed, their grid is copied from the device: all lines across the feed and in z, and along the feed
the lines up to D / 2 from the wall. And in the device, the wall and the end of the gap are grid lines: the mesher moves
lines that are closer than 0.8 cells, which can move the wall and lose the gap.

Only numpy. "u" is the distance from the wall, into the layout. Lengths are in drawing units.
"""

import numpy as np

from ...core.port_walls import INWARD, PortWallError

GROWTH = 1.25           # of the cells behind the gap
SMOOTH_GROWTH = 1.3     # as the mesh lines of the model
SAME = 1e-6             # grid lines this close are the same line
MAX_GAP = 0.1           # of D: the largest gap that the program makes


def axis_of (side):
    """'x' or 'y': the direction along the feed at a wall"""
    return INWARD[side][-1]


def across (side):
    return 'y' if axis_of(side) == 'x' else 'x'


def from_wall (lines, side, wall):
    """Grid lines as distances from the wall, in increasing order. The same function does the way back."""
    lines = np.asarray(lines, dtype=float)
    return np.sort(lines - wall if side in ('xmin', 'ymin') else wall - lines)


def to_layout (u, side, wall):
    u = np.asarray(u, dtype=float)
    return np.sort(wall + u if side in ('xmin', 'ymin') else wall - u)


def wall_position (group):
    """Where the wall is: at the layout edge, or outside of it by the port wall extension"""
    outward = group.get('extension', 0.0)
    return group['wall'] + (-outward if group['side'] in ('xmin', 'ymin') else outward)


# ------------------------------------------------------------------------------------------------------- the gaps

def fit_gaps (port_walls, cellsize):
    """Before the gaps are cut: gaps that the grid can have. Changes the gaps in the result of analyze_port_walls() and
    adds notes there.

    A gap is at least one cell wide, but the program doesn't make it wider than D / 10: then the cells there get smaller.
    Gaps of one wall that differ by less than a cell get the same length, or there would be a very thin cell."""
    for group in port_walls['groups']:
        details = group['port_details']
        before = {p['portnumber']: p['gap'] for p in details}
        smallest = min(cellsize, MAX_GAP * group['D'])
        for p in details:
            p['gap'] = max(p['gap'], smallest)
        ordered = sorted(details, key=lambda p: p['gap'])
        start = 0
        for k in range(1, len(ordered) + 1):
            if k == len(ordered) or ordered[k]['gap'] - ordered[start]['gap'] >= smallest:
                for p in ordered[start:k]:
                    p['gap'] = round(ordered[k - 1]['gap'], 6)
                start = k
        for p in details:
            if p['gap_origin'] == 'drawing' and p['gap'] > before[p['portnumber']] + SAME:
                port_walls['notes'].append(
                    f"port wall {group['side']}: the gap of port {p['portnumber']} is {p['gap']:g} instead of "
                    f"{before[p['portnumber']]:g} as drawn, to fit the mesh. The line is cut back by the difference, the "
                    "reference plane stays")


# ------------------------------------------------------------------------------------------------------ the device

def _cells (start, stop, cell):
    """equal cells between two lines, about as large as given"""
    return np.linspace(start, stop, max(1, int(round((stop - start) / cell))) + 1)


def _grown (start, first, stop, largest, growth=GROWTH):
    """lines behind start, with cells that grow from the first one, up to stop at most"""
    lines, cell = [], first
    while start + cell <= stop + SAME:
        start += cell
        lines.append(start)
        cell = min(cell * growth, largest)
    return lines


def near_wall (gaps, D, cellsize, max_cellsize, first_shape):
    """The grid lines at a port wall, from the wall on: the cells in the gaps, then growing cells up to D / 2 or to the
    first shape of the layout that is not the straight feed.

    Args:
        gaps: lengths of the gaps of the ports, some can be equal
        first_shape: distance of the first polygon corner behind the gaps, None if there is none
    """
    ends = sorted(set(gaps))
    lines = [0.0]
    for end in ends:
        lines.extend(_cells(lines[-1], end, cellsize)[1:])
    stop = D / 2 if first_shape is None else min(D / 2, first_shape - 0.8 * cellsize)
    largest = max(min(max_cellsize, D / 6), cellsize)
    cell = min(cellsize, GROWTH * (lines[-1] - lines[-2]))
    return np.array(lines + _grown(lines[-1], cell, stop, largest))


def with_wall (lines, side, wall, near):
    """The lines of one axis with the given ones at a wall, and those of the mesher farther away.

    Args:
        lines: of the axis, in layout coordinates
        near: from near_wall()
    """
    u = from_wall(lines, side, wall)
    cell = near[-1] - near[-2]
    keep = u[u > near[-1] + 0.5 * cell]
    return to_layout(np.concatenate((near, keep)), side, wall)


def first_shape_behind (allpolygons, side, wall, gap, skip=()):
    """Distance from the wall of the first polygon corner behind the gap, None if there is none. skip: layer numbers"""
    nearest = None
    for poly in allpolygons.polygons:
        if int(poly.layernum) in skip:
            continue
        u = from_wall(poly.pts_x if axis_of(side) == 'x' else poly.pts_y, side, wall)
        u = u[u > gap + SAME]
        if len(u) and (nearest is None or u[0] < nearest):
            nearest = float(u[0])
    return nearest


def fix_walls (mesh, port_walls, allpolygons, cellsize, max_cellsize):
    """Put the port walls and the gaps on the grid of a device, after the mesher is through.

    Args:
        mesh: CSXCAD grid, changed
        port_walls: from core.port_walls.prepare(), with gaps from fit_gaps()
        allpolygons: the layout with the gaps
    """
    for axis in ('x', 'y'):
        groups = [group for group in port_walls['groups'] if axis_of(group['side']) == axis]
        if not groups:
            continue
        lines = np.asarray(mesh.GetLines(axis, do_sort=True), dtype=float)
        for group in groups:
            wall, side = wall_position(group), group['side']
            gaps = [p['gap'] for p in group['port_details']]
            others = [abs(g['wall'] - group['wall']) for g in groups if g is not group]
            shape = first_shape_behind(allpolygons, side, wall, max(gaps))
            near = near_wall(gaps, group['D'], cellsize, max_cellsize, shape)
            if others:      # a port wall on the other side: each has the lines of its half
                near = near[(near <= 0.45 * others[0]) | (near <= max(gaps) + SAME)]
            lines = with_wall(lines, side, wall, near)
        mesh.SetLines(axis, lines)
        mesh.SmoothMeshLines(axis, max_cellsize, SMOOTH_GROWTH)
    check_walls(mesh, port_walls)


def check_walls (mesh, port_walls):
    """Raise an error if a port wall or a gap is not on the grid: the calibration would give wrong results."""
    for group in port_walls['groups']:
        side = group['side']
        u = from_wall(mesh.GetLines(axis_of(side), do_sort=True), side, wall_position(group))
        if abs(u[0]) > SAME:
            raise PortWallError(f"port wall {side}: the mesh starts {u[0]:g} from the wall. This is a problem of the program")
        for p in group['port_details']:
            if np.min(np.abs(u - p['gap'])) > SAME:
                raise PortWallError(f"port wall {side}: no mesh line at the end of the gap of port {p['portnumber']}. This is "
                                    "a problem of the program")


# --------------------------------------------------------------------------------------------- the calibration lines

class FeedGrid:
    """The part of the grid of a device that its calibration lines at one port wall need."""

    def __init__ (self, mesh, group):
        side = group['side']
        self.D = group['D']
        u = from_wall(mesh.GetLines(axis_of(side), do_sort=True), side, wall_position(group))
        gap = max(p['gap'] for p in group['port_details'])
        # up to D / 2, and at least two cells behind the gap
        count = max(int(np.searchsorted(u, self.D / 2 + SAME)), int(np.searchsorted(u, gap + SAME)) + 2)
        self.near = np.concatenate(([0.0], u[1:count]))
        self.across = np.sort(np.asarray(mesh.GetLines(across(side)), dtype=float))
        self.z = np.sort(np.asarray(mesh.GetLines('z'), dtype=float))

    def same_as (self, other):
        return all(len(a) == len(b) and np.allclose(a, b, rtol=0, atol=SAME)
                   for a, b in ((self.near, other.near), (self.across, other.across), (self.z, other.z)))

    def along (self, length, max_cellsize):
        """The grid lines along a calibration line of this length: the same at both ends, with growing cells between."""
        half = length / 2
        near = self.near[self.near <= half - (self.near[-1] - self.near[-2]) / 2]
        cell = near[-1] - near[-2]
        largest = max(min(max_cellsize, self.D / 6), cell)
        rest = np.array(_grown(near[-1], min(cell * GROWTH, largest), half, largest))
        # the last line is at the middle: one cell more if the rest is large, and then all a little smaller
        if len(rest) == 0:
            rest = np.array([half])
        elif half - rest[-1] > 0.3 * min(largest, cell):
            rest = np.append(rest, rest[-1] + min((rest[-1] - (rest[-2] if len(rest) > 1 else near[-1])) * GROWTH, largest))
        rest = near[-1] + (rest - near[-1]) * (half - near[-1]) / (rest[-1] - near[-1])
        first = np.concatenate((near, rest))
        return np.concatenate((first, (length - first)[::-1][1:]))


def share_lines (port_walls, grids, same_standards):
    """Which port walls can use the calibration lines of an earlier one: same cross-section and box (same_standards), and
    the same grid. Returns {side: side of the earlier wall}, and the sides where only the grid is different."""
    shared, only_grid = {}, []
    own = []
    for group in port_walls['groups']:
        side = group['side']
        alike = [other for other in own if same_standards(other, group)]
        found = next((other for other in alike if grids[other['side']].same_as(grids[side])), None)
        if found is not None:
            shared[side] = found['side']
            continue
        if alike:
            only_grid.append(side)
        own.append(group)
    return shared, only_grid
