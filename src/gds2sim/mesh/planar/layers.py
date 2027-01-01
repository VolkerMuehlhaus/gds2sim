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
"""A model as flat layers: plain data that a solver for planar structures can be given, and what of a model does
not fit into it.

    planar = layers.describe(model)     # model: mesh/planar/model.py
    planar.messages                     # errors: the model can't be described this way; warnings and notes
    planar.data                         # dict, see below; None with an error

The data, all in SI units (m, S/m, ohm, Hz), heights from the lower face of the lowest dielectric:

    {"format": 1, "name": ...,
     "bottom": "open" or "ground",      # ground: an ideal ground plane without an end at height 0, named GROUND below
     "slabs": [{"name", "thickness", "eps_r", "tand", "sigma"}, ...],          from bottom to top, air above
     "metals": [{"name", "z", "thickness", "sigma", "plane", "polygons"}, ...] z: lower face. sigma None: ideal
     "vias": [{"name", "lower", "upper", "sigma", "polygons"}, ...]            lower, upper: names of metals
     "ports": [{"number", "z0", "plus", "minus", "line", "minus_line"}, ...]}

A polygon is {"outer": [[x, y], ...], "holes": [[[x, y], ...], ...]}; the polygons of a layer don't overlap. A port
is between two metals at a line, the end of a conductor (minus_line None), or between two lines on one metal.
The voltage of a port counts from plus to minus, and the field of a port points along its direction: plus is the
lower metal for Z and the upper one for -Z; line is the edge at the low coordinate for X and Y, the other for -X, -Y.

What a solver is told about its mesh and its sweep is not in here: the simulator adds it.

Nothing is approximated without a message. What these solvers can't have at all is an error here: a dielectric
with an outline (drawn in the layout, or made from another layer by the stackup), a layer with a sheet resistance,
a port of several shapes.
"""

import dataclasses

from ...core import messages, port_shapes, utilities

FORMAT = 1
GROUND = "GROUND"           # the name of the ideal ground plane at the bottom, in ports and vias
# A conductor without a thickness in the stackup (a sheet of ideal metal) gets this one, below its height: these
# solvers know metals with a thickness only. In drawing units of 1 um
SHEET_THICKNESS = 0.02
AIR_ABOVE = 1.0             # air above the highest metal, if it stands out of the dielectrics of the stackup
SAME_HEIGHT = 1e-6          # in drawing units
THIN_FILMS = ("MIM_DK", "MIM", "TFR")       # layers of the IHP stackups that the stackups for MoM have as conductors


@dataclasses.dataclass
class Planar:
    data: dict              # None if the messages have an error
    messages: list


def describe (model):
    """The model as flat layers.

    Args:
        model: mesh/planar/model.py, or any model with the same stackup, layout and ports

    Returns:
        Planar
    """
    found = []
    unit = model.unit
    polygons = _by_layer(model)
    slabs, top = _slabs(model, found)
    levels, vias, bottom = _conductors(model, polygons, found)
    if slabs and levels:
        highest = max(level["top"] for level in levels)
        if highest > top - SAME_HEIGHT:
            # a metal that stands out of the dielectrics, as with a passivation that is cut away around it
            slabs.append({"name": "air", "thickness": highest - top + AIR_ABOVE, "eps_r": 1.0, "tand": 0.0,
                          "sigma": 0.0})
    if not levels:
        found.append(messages.error("The model has no conductor: no layer of the stackup has shapes in the layout."))
    ports = _ports(model, levels, bottom, found)
    if messages.has_errors(found):
        return Planar(None, found)
    data = {
        "format": FORMAT, "name": model.model_basename, "bottom": bottom,
        "slabs": [{**slab, "thickness": slab["thickness"] * unit} for slab in slabs],
        "metals": [{"name": level["name"], "z": level["bottom"] * unit,
                    "thickness": (level["top"] - level["bottom"]) * unit, "sigma": level["sigma"],
                    "plane": level["plane"], "polygons": _shapes(level["polygons"], unit)} for level in levels],
        "vias": [{"name": via["name"], "lower": via["lower"], "upper": via["upper"], "sigma": via["sigma"],
                  "polygons": _shapes(via["polygons"], unit)} for via in vias],
        "ports": [{**port, "line": _scaled(port["line"], unit), "minus_line": _scaled(port["minus_line"], unit)}
                  for port in ports]}
    return Planar(data, found)


# ------------------------------------------------------------------------------------------------------- dielectrics

def _slabs (model, found):
    """The dielectrics from bottom to top, in drawing units, without the air on top, and the height of their top."""
    dielectrics = sorted(model.dielectrics_list.dielectrics, key=lambda dielectric: dielectric.zmin)
    slabs = []
    if not dielectrics:
        found.append(messages.error("The stackup has no dielectrics."))
        return slabs, 0.0
    if abs(dielectrics[0].zmin) > SAME_HEIGHT:
        found.append(messages.error(f"The lowest dielectric of the stackup, {dielectrics[0].name}, starts at height "
                                    f"{dielectrics[0].zmin:g}, not at 0."))
    height = dielectrics[0].zmin
    for number, dielectric in enumerate(dielectrics):
        if dielectric.gdsboundary is not None:
            found.append(messages.error(f"The dielectric {dielectric.name} of the stackup ends at an outline that is "
                                        "drawn in the layout. This simulator has dielectric layers without an end "
                                        "only.", layer=dielectric.name))
        if abs(dielectric.zmin - height) > SAME_HEIGHT:
            found.append(messages.error(f"The dielectrics of the stackup don't lie on each other at {dielectric.name}: "
                                        f"it starts at {dielectric.zmin:g}, the one below ends at {height:g}.",
                                        layer=dielectric.name))
        height = dielectric.zmax
        material = model.materials_list.get_by_name(dielectric.material)
        if material is None:
            found.append(messages.error(f"The material {dielectric.material} of the dielectric {dielectric.name} is "
                                        "not in the stackup.", layer=dielectric.name))
            continue
        air = material.eps == 1 and not material.tand and not material.sigma
        if number == len(dielectrics) - 1 and air and len(dielectrics) > 1:
            return slabs, dielectric.zmin       # the air above everything has no end
        slabs.append({"name": dielectric.name, "thickness": dielectric.zmax - dielectric.zmin,
                      "eps_r": float(material.eps), "tand": float(material.tand or 0), "sigma": float(material.sigma or 0)})
    return slabs, height


# -------------------------------------------------------------------------------------------------------- conductors

def _by_layer (model):
    """{layer number: polygons of the layout}"""
    found = {}
    for polygon in model.allpolygons.polygons:
        found.setdefault(polygon.layernum, []).append(polygon)
    return found


def _conductors (model, polygons, found):
    """The metals and vias that have shapes in the layout, and what is at the bottom.

    Returns:
        (levels, vias, bottom). A level: {"name", "bottom", "top", "sigma", "plane", "polygons"} in drawing units,
        from bottom to top
    """
    levels, via_layers, bottom = [], [], "open"
    planes = {str(name) for name in model.settings.get("ground_plane_layers") or []}
    known = {layer.name for layer in model.metals_list.metals}
    for name in sorted(planes - known):
        found.append(messages.error(f"settings['ground_plane_layers']: the layer {name} is not in the stackup.",
                                    setting="ground_plane_layers", layer=name))
    lowest = min((dielectric.zmin for dielectric in model.dielectrics_list.dielectrics), default=0.0)
    better = utilities.mom_stackup(known)

    def other_stackup (layer):
        """The sentence that names the stackup for this layer, at the first such layer of the model only."""
        nonlocal better
        if layer.name not in THIN_FILMS or not better:
            return ""
        name, better = better, None
        return (f" The stackup {name} has the MIM capacitor as two plates" +
                (", and the thin film resistor as a conductor" if "TFR" in known else "") + ": use it for this model.")

    for layer in model.metals_list.metals:
        shapes = polygons.get(layer.layernum)
        if not shapes or getattr(layer, "is_thermal", False):
            continue
        material = model.materials_list.get_by_name(layer.material)
        if layer.is_dielectric:
            found.append(messages.error(f"The model has shapes on {layer.name}, a dielectric with an outline: drawn "
                                        "in the layout, or made from another layer by the stackup. This simulator "
                                        "has dielectric layers without an end only, so it can't solve this model."
                                        + other_stackup(layer),
                                        layer=layer.name))
            continue
        if material is not None and getattr(material, "Rs", 0):
            found.append(messages.error(f"The model has shapes on {layer.name}, a layer with a sheet resistance: a "
                                        "resistor, or a thin plate such as the top of a MIM capacitor. This "
                                        "simulator has not been tested with such layers, so it doesn't take them."
                                        + other_stackup(layer),
                                        layer=layer.name))
            continue
        sigma = None if material is None else float(material.sigma)     # no material: ideal metal (PEC)
        if material is not None and not sigma > 0:
            found.append(messages.error(f"The material {layer.material} of the layer {layer.name} has no "
                                        "conductivity.", layer=layer.name))
            continue
        if layer.is_via:
            via_layers.append((layer, sigma, shapes))
            continue
        if layer.is_sheet and abs(layer.zmin - lowest) < SAME_HEIGHT and sigma is None:
            bottom = "ground"
            found.append(messages.note(f"{layer.name} is an ideal ground plane at the bottom of the stackup. In "
                                       "this simulator it has no end, whatever its shape in the layout is.",
                                       layer=layer.name))
            continue
        if layer.is_sheet and sigma is not None:
            found.append(messages.error(f"The layer {layer.name} is a conductor without a thickness, of the "
                                        f"material {layer.material}. This simulator takes such a layer only of "
                                        "ideal metal.", layer=layer.name))
            continue
        low = layer.zmax - SHEET_THICKNESS if layer.is_sheet else layer.zmin
        levels.append({"name": layer.name, "bottom": float(low), "top": float(layer.zmax), "sigma": sigma,
                       "plane": layer.is_sheet or layer.name in planes, "polygons": shapes})
    levels.sort(key=lambda level: level["bottom"])
    # Two metals that touch or overlap in height are two metals for these solvers only where their shapes stay
    # apart in the plane, as a reference sheet for device ports at the top face of Activ, next to substrate contacts
    for number, lower in enumerate(levels):
        for upper in levels[number + 1:]:
            if upper["bottom"] < lower["top"] + SAME_HEIGHT and _outline(lower).intersects(_outline(upper)):
                found.append(messages.error(f"The layers {lower['name']} and {upper['name']} touch or overlap in "
                                            "height, and their shapes lie on each other in the layout. This "
                                            "simulator needs a distance between two metals.", layer=upper["name"]))
    vias = []
    for layer, sigma, shapes in via_layers:
        ends = {}
        for end, height in (("lower", layer.zmin), ("upper", layer.zmax)):
            if end == "lower" and bottom == "ground" and abs(height - lowest) < SAME_HEIGHT:
                ends[end] = [GROUND]
            at = [level for level in levels
                  if abs((level["top"] if end == "lower" else level["bottom"]) - height) < SAME_HEIGHT]
            if at:
                ends[end] = at
        if len(ends) < 2:
            # a via that ends on a layer without shapes carries no current
            missing = " and ".join(end for end in ("lower", "upper") if end not in ends)
            found.append(messages.note(f"The vias on {layer.name} are left out: there is no metal in the layout at "
                                       f"their {missing} end.", layer=layer.name))
            continue
        if sigma is None:
            found.append(messages.error(f"The via layer {layer.name} has no material with a conductivity.",
                                        layer=layer.name))
            continue
        if any(abs(getattr(polygon, "fill_factor", 1.0) - 1.0) > 1e-9 for polygon in shapes):
            found.append(messages.warning(f"The vias on {layer.name} were joined to blocks (merge_polygon_size). "
                                          "This simulator joins via arrays itself, with the resistance of the "
                                          "single vias: the blocks are taken as solid metal. Leave "
                                          "merge_polygon_size at 0 for it.", setting="merge_polygon_size",
                                          layer=layer.name))
        # several metals can end at the height of a via layer: each via belongs to the one that lies at it
        groups = {}
        for polygon in shapes:
            pair = tuple(_metal_at(polygon, ends[end]) for end in ("lower", "upper"))
            groups.setdefault(pair, []).append(polygon)
        for (lower, upper), group in groups.items():
            name = layer.name if len(groups) == 1 else f"{layer.name}_{lower}_{upper}"
            vias.append({"name": name, "lower": lower, "upper": upper, "sigma": sigma, "polygons": group})
    return levels, vias, bottom


def _as_shape (polygon):
    import shapely
    from shapely.geometry import Polygon

    shape = Polygon(list(zip(polygon.pts_x, polygon.pts_y)))
    return shape if shape.is_valid else shapely.make_valid(shape)


def _outline (level):
    """The shapes of a metal joined, made once."""
    if "outline" not in level:
        from shapely.ops import unary_union
        level["outline"] = unary_union([_as_shape(polygon) for polygon in level["polygons"]])
    return level["outline"]


def _metal_at (polygon, metals):
    """The name of the one of metals (levels, or [GROUND]) that a via shape lies at: the one that has most of it. A
    via at none of them gets the first: the solver then says that it lies on no metal."""
    if len(metals) == 1:
        return GROUND if metals[0] == GROUND else metals[0]["name"]
    shape = _as_shape(polygon)
    best = max(metals, key=lambda level: shape.intersection(_outline(level)).area)
    if not shape.intersection(_outline(best)).area > 0:
        best = metals[0]
    return best["name"]


def _shapes (polygons, unit):
    """The polygons of a layer joined, as plain lists in m. A polygon of the layout can touch itself (a plane with a
    hole is drawn with a slit): the result has the holes as holes."""
    import shapely
    from shapely.geometry import Polygon
    from shapely.ops import unary_union

    parts = []
    for polygon in polygons:
        shape = Polygon(list(zip(polygon.pts_x, polygon.pts_y)))
        if not shape.is_valid:
            shape = shapely.make_valid(shape)
        parts.append(shape)
    joined = unary_union(parts)
    found = []
    for shape in getattr(joined, "geoms", [joined]):
        if shape.geom_type != "Polygon" or shape.area <= 0:
            continue        # make_valid can leave lines and points
        found.append({"outer": [[x * unit, y * unit] for x, y in shape.exterior.coords[:-1]],
                      "holes": [[[x * unit, y * unit] for x, y in ring.coords[:-1]] for ring in shape.interiors]})
    return found


def _scaled (line, unit):
    return None if line is None else [[x * unit, y * unit] for x, y in line]


# ------------------------------------------------------------------------------------------------------------- ports

def _ports (model, levels, bottom, found):
    """The ports, in drawing units. Their numbers must be 1 to N: the result has one row and column for each."""
    ports = model.simulation_ports.ports
    if not ports:
        found.append(messages.error("The model has no ports.", setting="simulation_ports"))
        return []
    numbers = sorted(port.portnumber for port in ports)
    if numbers != list(range(1, len(numbers) + 1)):
        found.append(messages.error(f"The ports must be numbered 1 to {len(numbers)}, each number once. Port numbers "
                                    f"of this model: {', '.join(map(str, numbers))}.", setting="simulation_ports"))
        return []
    heights = {GROUND: float("-inf"), **{level["name"]: level["bottom"] for level in levels}}
    lowest = min((dielectric.zmin for dielectric in model.dielectrics_list.dielectrics), default=0.0)

    def metal (port, name):
        """The name of the metal of a port in the data, None with a message if the model has no such metal."""
        layer = model.metals_list.getbylayername(name)
        if layer is None:
            found.append(messages.error(f"Port {port.portnumber}: the layer {name} is not in the stackup.", layer=name))
            return None
        if bottom == "ground" and layer.is_sheet and abs(layer.zmin - lowest) < SAME_HEIGHT:
            return GROUND
        if name not in heights:
            found.append(messages.error(f"Port {port.portnumber}: the layer {name} has no shapes in the layout, or "
                                        "is no metal of this model.", layer=name))
            return None
        return name

    elements = {}
    for element in port_shapes.of_model(model.allpolygons.polygons, model.metals_list, model.simulation_ports,
                                        port_shapes.SHEETS, tubes=False):
        elements.setdefault(element.portnumber, []).append(element)
    described = []
    for port in sorted(ports, key=lambda port: port.portnumber):
        text = f"Port {port.portnumber}"
        shapes = elements.get(port.portnumber, [])
        direction = str(port.direction or "").upper()
        reverse = direction.startswith("-")
        axis = direction.lstrip("+-")
        if len(shapes) != 1:
            found.append(messages.error(
                f"{text}: " + ("no shape" if not shapes else f"{len(shapes)} shapes")
                + f" on its port layer {port.source_layernum}. This simulator needs one shape for a port.",
                setting="simulation_ports"))
            continue
        shape = shapes[0]
        if port.target_layername is None:
            ends = [metal(port, port.from_layername), metal(port, port.to_layername)]
            if None in ends:
                continue
            if ends[0] == ends[1]:
                found.append(messages.error(f"{text}: it is between {port.from_layername} and "
                                            f"{port.to_layername}, the same metal.", setting="simulation_ports"))
                continue
            if axis != "Z":
                found.append(messages.error(f"{text}: a port between two layers has the direction Z, not "
                                            f"{port.direction}.", setting="simulation_ports"))
                continue
            line = [[shape.x0, shape.y0], [shape.x1, shape.y1]]
            if line[0] == line[1]:
                found.append(messages.error(f"{text}: its shape has no size.", setting="simulation_ports"))
                continue
            # Direction Z: the field of the port points up, as in a volume mesh, whatever the order of the two layer
            # names is. So the lower metal is the plus end, as the low edge of a port in the plane (X, Y) below
            lower, upper = sorted(ends, key=heights.get)
            plus, minus = (upper, lower) if reverse else (lower, upper)
            described.append({"number": port.portnumber, "z0": float(port.port_Z0), "plus": plus, "minus": minus,
                              "line": line, "minus_line": None})
            continue
        name = metal(port, port.target_layername)
        if name is None:
            continue
        if name == GROUND or axis not in ("X", "Y"):
            found.append(messages.error(f"{text}: a port within the layer {port.target_layername} has the direction "
                                        f"X or Y, not {port.direction}.", setting="simulation_ports"))
            continue
        if shape.x0 == shape.x1 or shape.y0 == shape.y1:
            found.append(messages.error(f"{text}: its shape must be a rectangle that fills the gap between two "
                                        "conductor ends.", setting="simulation_ports"))
            continue
        # the two edges of the rectangle across the direction of the port are the two conductor ends
        if axis == "X":
            low, high = [[shape.x0, shape.y0], [shape.x0, shape.y1]], [[shape.x1, shape.y0], [shape.x1, shape.y1]]
        else:
            low, high = [[shape.x0, shape.y0], [shape.x1, shape.y0]], [[shape.x0, shape.y1], [shape.x1, shape.y1]]
        line, minus_line = (high, low) if reverse else (low, high)
        described.append({"number": port.portnumber, "z0": float(port.port_Z0), "plus": name, "minus": name,
                          "line": line, "minus_line": minus_line})
    return described
