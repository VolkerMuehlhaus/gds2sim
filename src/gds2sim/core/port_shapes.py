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

"""What a simulator makes of the shapes on a port layer, as plain boxes: the one description of it outside the
code that builds a model. The port check (port_check.py) and the 3D view of setupSim use it. No simulator is
named here: a simulator passes how it makes its ports (STYLES), and tests compare the boxes with what its
models have (port_information.json), so the two can't drift apart.

    sheets (gmsh models):  a via port is a vertical sheet at the low edge of its shape, along the long side,
                           from the top of the lower layer to the bottom of the upper one; a shape with an area
                           (ports.via_port_is_tube) gives the four side walls of its bounding box, where the
                           simulator has such ports. A port in the plane is a flat rectangle at the bottom of
                           its layer. Each shape on the port layer is one element.
    boxes (grid models):   a via port is the box over its shape between the two layers, a port in the plane the
                           box over its shape as high as its layer. Shapes that touch are one element. The
                           layer name GND is the bottom of the simulation box.
"""

import dataclasses

from .ports import via_port_is_tube

SHEETS, BOXES = "sheets", "boxes"
STYLES = (SHEETS, BOXES)
BOX_BOTTOM = "GND"      # in a grid model: a via port can start at the bottom of the simulation box


@dataclasses.dataclass(frozen=True)
class Element:
    """One piece of a port, a box with sides along the axes. A sheet has no size in one direction."""
    portnumber: int
    layernum: object        # the port layer of the shape
    kind: str               # 'via' or 'in-plane'
    shape: str              # 'sheet', 'tube wall', 'box' or 'rectangle'
    x0: float
    x1: float
    y0: float
    y1: float
    z0: float
    z1: float
    direction: str          # of the port, as in its definition, upper case
    layer_z: tuple = None   # in-plane: (zmin, zmax) of its layer

    @property
    def corners (self):
        """The four corners of a sheet or rectangle, in the order that the gmsh model has them. None for a box."""
        x0, x1, y0, y1, z0, z1 = self.x0, self.x1, self.y0, self.y1, self.z0, self.z1
        if self.kind == "in-plane" and z0 == z1:
            return [(x0, y0, z0), (x0, y1, z0), (x1, y1, z0), (x1, y0, z0)]
        if self.kind == "via" and x0 == x1:
            return [(x0, y0, z0), (x0, y1, z0), (x0, y1, z1), (x0, y0, z1)]
        if self.kind == "via" and y0 == y1:
            return [(x0, y0, z0), (x0, y0, z1), (x1, y0, z1), (x1, y0, z0)]
        return None


def layer_heights (port, metals_list, style=SHEETS):
    """(z0, z1, layer_z) of a port: where it starts and ends in z, and for a port in the plane the height of its
    layer. None if one of its layers is not in the stackup."""
    def layer (name):
        return None if name is None else metals_list.getbylayername(name)

    if port.target_layername is not None:
        target = layer(port.target_layername)
        if target is None:
            return None
        low, high = float(target.zmin), float(target.zmax)
        return (low, low, (low, high)) if style == SHEETS else (low, high, (low, high))
    ends = []
    for name in (port.from_layername, port.to_layername):
        if style == BOXES and name == BOX_BOTTOM:
            ends.append((0.0, 0.0))
            continue
        metal = layer(name)
        if metal is None:
            return None
        ends.append((float(metal.zmin), float(metal.zmax)))
    lower, upper = sorted(ends)
    return lower[1], upper[0], None


def touching_groups (boxes):
    """Lists of indices of the boxes (xmin, xmax, ymin, ymax): boxes that touch or overlap, also through others,
    are one list. In the order of the first box of each."""
    parent = list(range(len(boxes)))

    def root (i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, (ax0, ax1, ay0, ay1) in enumerate(boxes):
        for j in range(i + 1, len(boxes)):
            bx0, bx1, by0, by1 = boxes[j]
            if ax0 <= bx1 and bx0 <= ax1 and ay0 <= by1 and by0 <= ay1:
                parent[root(j)] = root(i)
    groups = {}
    for i in range(len(boxes)):
        groups.setdefault(root(i), []).append(i)
    return sorted(groups.values(), key=lambda members: members[0])


def of_port (port, boxes, metals_list, style=SHEETS, tubes=True):
    """The elements of one port definition.

    Args:
        port: with portnumber, source_layernum, target_layername, from_layername, to_layername, direction
        boxes: (xmin, xmax, ymin, ymax) of each shape on its port layer
        metals_list: of the stackup
        style: SHEETS or BOXES, see the top of this module
        tubes: SHEETS only: False makes a sheet of every via port shape. Or a function of the size in x and y
            that says whether a shape is a tube, in place of ports.via_port_is_tube

    Returns:
        list of Element. Empty if a layer of the port is not in the stackup.
    """
    heights = layer_heights(port, metals_list, style)
    if heights is None:
        return []
    z0, z1, layer_z = heights
    in_plane = port.target_layername is not None
    direction = str(port.direction or "").upper()
    boxes = [tuple(float(value) for value in box) for box in boxes]

    def element (shape, x0, x1, y0, y1):
        return Element(port.portnumber, port.source_layernum, "in-plane" if in_plane else "via", shape,
                       x0, x1, y0, y1, z0, z1, direction, layer_z)

    if style == BOXES:
        joined = [(min(boxes[m][0] for m in members), max(boxes[m][1] for m in members),
                   min(boxes[m][2] for m in members), max(boxes[m][3] for m in members))
                  for members in touching_groups(boxes)]
        return [element("box", *box) for box in joined]
    if in_plane:
        return [element("rectangle", *box) for box in boxes]
    found = []
    for x0, x1, y0, y1 in boxes:
        if tubes and (tubes if callable(tubes) else via_port_is_tube)(x1 - x0, y1 - y0):
            found += [element("tube wall", x0, x0, y0, y1), element("tube wall", x1, x1, y0, y1),
                      element("tube wall", x0, x1, y0, y0), element("tube wall", x0, x1, y1, y1)]
        elif (y1 - y0) > (x1 - x0):
            found.append(element("sheet", x0, x0, y0, y1))
        else:
            found.append(element("sheet", x0, x1, y0, y0))
    return found


def of_model (polygons, metals_list, simulation_ports, style=SHEETS, tubes=True):
    """The elements of all ports of a model, in the order of the polygons.

    Args:
        polygons: of the layout, as the reader returns them (allpolygons.polygons)
        simulation_ports: all_simulation_ports
    """
    shapes = {}
    for polygon in polygons:
        if metals_list.getbylayernumber(polygon.layernum) is None:
            shapes.setdefault(polygon.layernum, []).append((polygon.xmin, polygon.xmax, polygon.ymin, polygon.ymax))
    found = []
    for layernum, boxes in shapes.items():
        port = simulation_ports.get_port_by_layernumber(layernum)
        if port is not None:
            found += of_port(port, boxes, metals_list, style, tubes)
    return found
