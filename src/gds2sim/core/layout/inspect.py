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

"""A GDSII layout as plain data, for a program that tells someone what is in it, optionally against a stackup: per
layer the number of shapes, the extent, the smallest side and gap, and what the stackup reads the layer as. The
shapes on layers that the stackup doesn't use and that are in the range of port layers are listed one by one:
they are what ports and heat sources are made from.

    from gds2sim.core.layout import inspect
    data = inspect.describe("coil.gds", "SG13G2_FEM_FDTD_300um.xml")

It is inspect_gds of gds2palace_mcp (layout.py), so a fix goes into both. Coordinates are in the user unit of the
file (um for the layouts of the IHP PDKs).
"""

import os

import numpy as np

from ..messages import ModelError
from .gds_reader import select_design_cell

MAX_SHAPES_FOR_GAPS = 20000     # merging and the search for gaps get slow on dummy fill: only counts and extents above
PORT_LAYERS = range(201, 300)   # where port and heat source layers are by convention
MAX_PORT_SHAPES = 200           # of the shapes that are listed one by one


def _gap_and_width (polygons):
    """Smallest gap between separate merged shapes, and smallest bounding box side of the drawn shapes."""
    import shapely
    from shapely.geometry import Polygon
    from shapely.strtree import STRtree

    smallest_side = min(float(np.min(p.max(axis=0) - p.min(axis=0))) for p in polygons)
    if len(polygons) > MAX_SHAPES_FOR_GAPS:
        return smallest_side, None, f"more than {MAX_SHAPES_FOR_GAPS} shapes, gap not computed"
    shapes = [Polygon(p).buffer(0) for p in polygons if len(p) >= 3]
    merged = shapely.unary_union(shapes)
    parts = [part for part in (list(merged.geoms) if hasattr(merged, "geoms") else [merged]) if not part.is_empty]
    if len(parts) < 2:
        return smallest_side, None, "one connected shape, no gap"
    _, distances = STRtree(parts).query_nearest(parts, exclusive=True, return_distance=True, all_matches=False)
    return smallest_side, float(np.min(distances)), None


def _roles (stackup_file, variable_overrides):
    """{GDS layer, or (layer, datatype) for a stackup layer with a Datatype: [what the stackup reads it as]}"""
    from simstackup import StackupError, reader
    try:
        _, dielectrics, metals = reader.read_substrate(stackup_file, variable_overrides)
    except (StackupError, reader.ExpressionError, reader.UndefinedVariableError) as error:
        raise ModelError(str(error)) from None
    roles = {}

    def key (layer):
        number, datatype = reader.split_layer_id(layer)
        return number if datatype is None else (number, datatype)

    for layer in metals.metals:
        roles.setdefault(key(layer.layernum), []).append(f"{layer.type.lower()} {layer.name}")
    for layer in dielectrics.get_boundary_layers():
        roles.setdefault(key(layer), []).append("dielectric boundary")
    for derived in metals.derived_layers.derived_layers:
        for operand in derived.operands:
            roles.setdefault(key(operand), []).append(f"operand of derived layer {derived.name} ({derived.layernum})")
    return roles


def describe (gds_file, stackup_file="", cellname="", variable_overrides=None):
    """What a layout holds.

    Args:
        gds_file: the GDSII file
        stackup_file: with it, each layer says what the stackup reads it as
        cellname: the cell; default: the design cell, as a model takes it
        variable_overrides (dict): for the variables of the stackup

    Returns:
        dict: gds_file, cell, top_level_cells, unit_m, bbox [xmin, ymin, xmax, ymax], layers (layer, datatype,
        shapes, bbox, smallest_shape_side, smallest_gap, stackup_role), port_shapes (layer, bbox, kind 'line' or
        'area', for layers in PORT_LAYERS that the stackup doesn't use), stackup_layers_without_shapes, notes

    Raises ModelError for a file that can't be read.
    """
    import gdstk
    gds_file = os.path.abspath(gds_file)
    if not os.path.isfile(gds_file):
        raise ModelError(f"{gds_file} is not a file.")
    try:
        library = gdstk.read_gds(gds_file)
    except Exception as error:      # noqa: BLE001 - gdstk raises several kinds for a file that is no GDSII
        raise ModelError(f"{gds_file} can't be read as a GDSII file: {error}") from None
    if not library.cells:
        raise ModelError(f"{gds_file} has no cells.")
    cell = select_design_cell(library, cellname)
    notes = []
    if cellname and cell.name != cellname:
        notes.append(f"Cell '{cellname}' not found, used the design cell '{cell.name}' (the largest top-level cell).")
    by_spec = {}
    for polygon in cell.get_polygons(include_paths=True):      # hierarchy flattened, paths as polygons
        by_spec.setdefault((polygon.layer, polygon.datatype), []).append(polygon.points)
    roles = _roles(os.path.abspath(stackup_file), variable_overrides) if stackup_file else {}

    def read_as (layer, datatype):
        return roles.get((int(layer), int(datatype))) or roles.get(int(layer))

    layers, port_shapes, all_points = [], [], []
    for (layer, datatype), polygons in sorted(by_spec.items()):
        points = np.vstack(polygons)
        all_points.append(points)
        low, high = points.min(axis=0), points.max(axis=0)
        smallest_side, gap, gap_note = _gap_and_width(polygons)
        entry = {"layer": int(layer), "datatype": int(datatype), "shapes": len(polygons),
                 "bbox": [round(float(value), 4) for value in (*low, *high)],
                 "smallest_shape_side": round(smallest_side, 4),
                 "smallest_gap": None if gap is None else round(gap, 4)}
        if gap_note:
            entry["gap_note"] = gap_note
        role = read_as(layer, datatype)
        if stackup_file:
            others = sorted(key[1] for key in roles if isinstance(key, tuple) and key[0] == int(layer))
            if role:
                entry["stackup_role"] = role
            elif others:
                entry["stackup_role"] = ["not read: the stackup reads this layer number from "
                                         + ", ".join(f"{layer}/{other}" for other in others)]
            elif layer in PORT_LAYERS:
                entry["stackup_role"] = ["not in the stackup: in the range of port and heat source layers"]
            else:
                entry["stackup_role"] = ["not in the stackup: not a part of a model"]
        if layer in PORT_LAYERS and not role:
            for polygon in polygons:
                low, high = polygon.min(axis=0), polygon.max(axis=0)
                port_shapes.append({"layer": int(layer), "datatype": int(datatype),
                                    "bbox": [round(float(value), 4) for value in (*low, *high)],
                                    "kind": "line" if float(np.min(high - low)) == 0 else "area"})
        layers.append(entry)
    if len(port_shapes) > MAX_PORT_SHAPES:
        notes.append(f"{len(port_shapes)} shapes on port layers: only the first {MAX_PORT_SHAPES} are listed.")
    result = {"gds_file": gds_file, "cell": cell.name, "top_level_cells": [top.name for top in library.top_level()],
              "unit_m": library.unit, "bbox": None, "layers": layers, "port_shapes": port_shapes[:MAX_PORT_SHAPES],
              "notes": notes}
    if all_points:
        points = np.vstack(all_points)
        result["bbox"] = [round(float(value), 4) for value in (*points.min(axis=0), *points.max(axis=0))]
    if stackup_file:
        drawn = {entry["layer"] for entry in layers}
        result["stackup_file"] = os.path.abspath(stackup_file)
        result["stackup_layers_without_shapes"] = sorted(
            {key if isinstance(key, int) else key[0] for key in roles} - drawn)
    return result
