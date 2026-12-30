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

"""Does a port sit where it can work? A check of the elements of the ports (port_shapes.py) against the conductors
of the layout, by geometry only, so it is the same for every simulator:

    - each end of a port touches a conductor: a via port at the heights where it starts and ends, a port in the
      plane with its two edges across the direction of the current
    - no conductor connects the two ends: a via or metal inside a via port, metal under a port in the plane

It only warns, and never stops a model: a port that looks wrong here can be meant that way. Ports at a port wall
are left to core/port_walls.py. Needs shapely, loaded when used.
"""

from . import messages

ENOUGH = 0.99       # share of a port end that must lie on a conductor
NOTHING = 0.005     # less than this share: the end touches the conductor at a corner only
BRIDGED = 0.01      # share of a port that a conductor may cover between its ends
Z_TOLERANCE = 1e-6  # in the unit of the stackup


def _conductors (polygons, metals_list):
    """(polygon, its layer) for all shapes on metal, via and sheet layers of an EM model"""
    found = []
    for polygon in polygons:
        layer = metals_list.getbylayernumber(polygon.layernum)
        if layer is None or getattr(layer, "is_dielectric", False) or getattr(layer, "is_thermal", False):
            continue
        if layer.zmin is None or layer.zmax is None:
            continue
        found.append((polygon, layer))
    return found


class _Layout:
    """The conductors near a place, as shapes"""

    def __init__ (self, polygons, metals_list):
        self.conductors = _conductors(polygons, metals_list)
        self._shapes = {}

    def _shape (self, polygon):
        import shapely
        key = id(polygon)
        if key not in self._shapes:
            shape = shapely.Polygon(list(zip(polygon.pts_x, polygon.pts_y))) if len(polygon.pts_x) >= 3 else None
            if shape is not None and not shape.is_valid:
                shape = shape.buffer(0)
            self._shapes[key] = shape
        return self._shapes[key]

    def near (self, x0, x1, y0, y1, wanted, tolerance):
        """{layer name: union of the shapes} of the conductors whose layer `wanted(layer)` accepts and whose
        bounding box reaches the box"""
        import shapely
        by_layer = {}
        for polygon, layer in self.conductors:
            if (polygon.xmax < x0 - tolerance or polygon.xmin > x1 + tolerance or polygon.ymax < y0 - tolerance
                    or polygon.ymin > y1 + tolerance or not wanted(layer)):
                continue
            shape = self._shape(polygon)
            if shape is not None and not shape.is_empty:
                by_layer.setdefault(layer.name, []).append(shape)
        return {name: shapely.unary_union(shapes) for name, shapes in by_layer.items()}


def _share (part, metal, tolerance):
    """How much of a line or an area lies on the metal, 0 to 1"""
    size = part.area if part.area > 0 else part.length
    if metal is None or size == 0:
        return 0.0
    on_metal = part.intersection(metal.buffer(tolerance))
    return min(1.0, (on_metal.area if part.area > 0 else on_metal.length) / size)


def _footprint (element):
    """The element seen from above: a line, or an area for a box"""
    import shapely
    if element.x0 == element.x1 or element.y0 == element.y1:
        return shapely.LineString([(element.x0, element.y0), (element.x1, element.y1)])
    return shapely.box(element.x0, element.y0, element.x1, element.y1)


def _all (shapes):
    import shapely
    return shapely.unary_union(list(shapes.values())) if shapes else None


def _name (element, count):
    more = [f"shape on layer {element.layernum}"] if count > 1 else []
    if element.shape == "tube wall":
        more.append("drawn with an area: a tube port, the four side walls of its shape")
    return f"Port {element.portnumber}" + (f" ({', '.join(more)})" if more else "")


def _check_via (element, layout, name, tolerance, bottom_is_metal):
    found = []
    footprint = _footprint(element)
    if footprint.length == 0:
        return [messages.warning(f"{name}: its shape has no size, so the port has no width.",
                                 setting="simulation_ports")]
    box = (element.x0, element.x1, element.y0, element.y1)
    for end, z in (("lower", element.z0), ("upper", element.z1)):
        if bottom_is_metal and end == "lower" and abs(z) <= Z_TOLERANCE:
            continue        # the bottom of the simulation box
        at = layout.near(*box, lambda layer: layer.zmin - Z_TOLERANCE <= z <= layer.zmax + Z_TOLERANCE, tolerance)
        share = _share(footprint, _all(at), tolerance)
        if share < NOTHING:
            found.append(messages.warning(
                f"{name}: no conductor at its {end} end (z = {z:g}), so the port is not connected there. Is the "
                "port shape at the right place, and are these the right two layers?", setting="simulation_ports"))
        elif share < ENOUGH:
            found.append(messages.warning(
                f"{name}: only {share:.0%} of its {end} end (z = {z:g}) lies on a conductor "
                f"({', '.join(sorted(at))}).", setting="simulation_ports"))
    inside = layout.near(*box, lambda layer: layer.zmin < element.z1 - Z_TOLERANCE
                         and layer.zmax > element.z0 + Z_TOLERANCE, tolerance)
    for layer_name, metal in sorted(inside.items()):
        share = _share(footprint, metal, tolerance)
        if share > BRIDGED:
            found.append(messages.warning(
                f"{name}: {layer_name} lies between its two ends, on {share:.0%} of the port. A conductor that "
                "connects the two ends shorts the port.", setting="simulation_ports", layer=layer_name))
    return found


def _check_in_plane (element, layout, name, tolerance):
    import shapely
    found = []
    x0, x1, y0, y1 = element.x0, element.x1, element.y0, element.y1
    along_x = "X" in element.direction
    length = (x1 - x0) if along_x else (y1 - y0)
    if x1 - x0 <= 0 or y1 - y0 <= 0:
        # a line across the current is the form of a port at a port wall: nothing to check without the wall
        if length <= 0:
            return found
        return [messages.warning(f"{name}: its shape is a line along its direction {element.direction}, so the "
                                 "port has no width.", setting="simulation_ports")]
    low, high = element.layer_z
    at = _all(layout.near(x0, x1, y0, y1, lambda layer: layer.zmin <= high + Z_TOLERANCE
                          and layer.zmax >= low - Z_TOLERANCE and (layer.zmax - layer.zmin == 0
                                                                   or min(layer.zmax, high) > max(layer.zmin, low)),
                          tolerance))
    if along_x:
        ends = (shapely.LineString([(x0, y0), (x0, y1)]), shapely.LineString([(x1, y0), (x1, y1)]))
        sides = ("xmin", "xmax")
    else:
        ends = (shapely.LineString([(x0, y0), (x1, y0)]), shapely.LineString([(x0, y1), (x1, y1)]))
        sides = ("ymin", "ymax")
    for side, edge in zip(sides, ends):
        share = _share(edge, at, tolerance)
        if share < NOTHING:
            found.append(messages.warning(
                f"{name}: its edge at {side} touches no conductor at the height of its layer, so the port is not "
                f"connected there. With direction {element.direction}, the current flows between the edges at "
                f"{sides[0]} and {sides[1]}.", setting="simulation_ports"))
        elif share < ENOUGH:
            found.append(messages.warning(f"{name}: only {share:.0%} of its edge at {side} touches a conductor.",
                                          setting="simulation_ports"))
    covered = _share(shapely.box(x0, y0, x1, y1), at, 0.0)
    if covered > BRIDGED:
        found.append(messages.warning(
            f"{name}: {covered:.0%} of the port lies on metal of its layer. A port in the plane fills a gap "
            "between two metal ends; metal under it shorts the port.", setting="simulation_ports"))
    return found


def check (elements, polygons, metals_list, skip_ports=(), bottom_is_metal=False):
    """Messages about ports that are not connected or shorted.

    Args:
        elements: of port_shapes.of_model()
        polygons: of the layout, as the model has them (after derived layers and via merging)
        metals_list: of the stackup
        skip_ports: port numbers that are not checked (ports at a port wall)
        bottom_is_metal: a via port that starts at z = 0 starts at the bottom of the simulation box

    Returns:
        list of Message, warnings only
    """
    elements = [element for element in elements if element.portnumber not in skip_ports]
    if not elements:
        return []
    layout = _Layout(polygons, metals_list)
    spans = [value for polygon, _ in layout.conductors for value in (polygon.xmax - polygon.xmin, polygon.ymax - polygon.ymin)]
    tolerance = 1e-6 * max(spans, default=1.0)      # of the layout size: shapes that meet at an edge touch
    layers = {}
    for element in elements:
        layers.setdefault(element.portnumber, set()).add(element.layernum)
    found, seen, places = [], set(), {}
    for element in elements:
        name = _name(element, len(layers[element.portnumber]))
        if element.kind == "via":
            new = _check_via(element, layout, name, tolerance, bottom_is_metal)
        else:
            new = _check_in_plane(element, layout, name, tolerance)
        for message in new:             # the four walls of a tube say the same thing
            if message.text not in seen:
                seen.add(message.text)
                found.append(message)
        place = (element.x0, element.x1, element.y0, element.y1, element.z0, element.z1)
        other = places.setdefault(place, element.portnumber)
        if other != element.portnumber:
            found.append(messages.warning(f"Port {element.portnumber} and port {other} are at the same place.",
                                          setting="simulation_ports"))
    return found
