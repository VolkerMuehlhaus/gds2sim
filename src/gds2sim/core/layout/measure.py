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

"""What a layout has that decides the mesh size: the widths of its lines, the gaps between coupled lines, and the
smallest side of a shape.

Only geometry: which mesh size follows from a width or a gap is a rule of each simulator (suggest_mesh_size()).
The measuring is the one of suggest_mesh_size in gds2palace_mcp (meshsize.py): a fix goes into both.

Lengths are in drawing units, as in the layout. shapely is loaded when something is measured.
"""

import dataclasses
import math

import numpy as np

RELEVANT_FRACTION = 0.20       # a line or a coupled section counts from this share of the larger side of the layout
TRACE_ASPECT = 10.0            # a line is at least this many times longer than wide
COUPLING_GAP_FACTOR = 2.0      # coupled lines: the gap is at most this many times the width of the narrower line
MAX_DISTANCE_FRACTION = 0.25   # widths and gaps are searched up to this share of the larger side of the layout
PARALLEL_TOL_DEG = 1.0
MIN_OVERLAP = 0.1e-6           # in m: shorter facing edges are not looked at


@dataclasses.dataclass
class Line:
    """Metal of one width, with the length that it has in the layout."""
    layer: str          # name of the stackup layer
    width: float
    length: float
    at: tuple           # a point in the middle of its longest piece

    def as_dict (self):
        return dataclasses.asdict(self)


@dataclasses.dataclass
class CoupledLines:
    """Two lines side by side."""
    layer: str
    gap: float
    widths: tuple       # of the two lines
    length: float       # over which they run in parallel
    at: tuple           # a point in the middle of the gap

    def as_dict (self):
        return dataclasses.asdict(self)


@dataclasses.dataclass
class Measured:
    """The lines and coupled lines of some layers of a layout."""
    layers: list            # (name, number of shapes) of each layer that was measured
    size: float             # the larger side of the layout
    relevant_length: float  # shorter lines and coupled sections are left out
    lines: list             # of Line, the narrowest first
    coupled: list           # of CoupledLines, the smallest gap first

    @property
    def smallest (self):
        """The smallest width or gap, None if the layers have neither lines nor coupled lines."""
        found = [line.width for line in self.lines]
        for pair in self.coupled:
            found.extend([pair.gap, *pair.widths])
        return min(found) if found else None

    def smallest_on (self, layer):
        found = [line.width for line in self.lines if line.layer == layer]
        for pair in self.coupled:
            if pair.layer == layer:
                found.extend([pair.gap, *pair.widths])
        return min(found) if found else None

    def as_dict (self, most=20):
        return {"layers": [list(layer) for layer in self.layers], "size": self.size,
                "relevant_length": self.relevant_length, "smallest": self.smallest,
                "lines": [line.as_dict() for line in self.lines[:most]],
                "coupled": [pair.as_dict() for pair in self.coupled[:most]]}


def _edges (geometry):
    """(start, unit direction, length, inward normal) of every boundary edge; the metal is on the left."""
    from shapely.geometry.polygon import orient
    parts = list(geometry.geoms) if hasattr(geometry, "geoms") else [geometry]
    edges = []
    for poly in parts:
        if poly.is_empty or poly.geom_type != "Polygon":
            continue
        poly = orient(poly.simplify(1e-6, preserve_topology=True), sign=1.0)   # outline counterclockwise, holes clockwise
        for ring in [poly.exterior, *poly.interiors]:
            pts = np.asarray(ring.coords)
            for p0, p1 in zip(pts[:-1], pts[1:]):
                v = p1 - p0
                length = float(np.hypot(*v))
                if length <= 0:
                    continue
                d = v / length
                edges.append((p0, d, length, np.array([-d[1], d[0]])))
    return edges


def _facing_pairs (geometry, edges, max_dist, min_overlap):
    """Pairs of antiparallel edges that face each other: ('strip', width) through metal or ('gap', gap) through
    free space, with the length over which they are parallel."""
    from shapely.geometry import LineString
    from shapely.prepared import prep
    from shapely.strtree import STRtree

    lines = [LineString([e[0], e[0] + e[1] * e[2]]) for e in edges]
    tree = STRtree(lines)
    prepared = prep(geometry)
    cos_tol = math.cos(math.radians(PARALLEL_TOL_DEG))
    pairs = []
    for i, (p0, d, length, n) in enumerate(edges):
        for j in tree.query(lines[i], predicate="dwithin", distance=max_dist):
            j = int(j)
            if j <= i:
                continue
            q0, e, qlen, m = edges[j]
            if float(np.dot(d, e)) > -cos_tol:
                continue                                  # not antiparallel
            dist = float(np.dot(q0 - p0, n))              # with sign: > 0 means that B lies on the metal side of A
            t = sorted([float(np.dot(q0 - p0, d)), float(np.dot(q0 + e * qlen - p0, d))])
            lo, hi = max(0.0, t[0]), min(length, t[1])
            overlap = hi - lo
            if overlap < min_overlap or abs(dist) < 1e-9 or abs(dist) > max_dist:
                continue
            back = float(np.dot(p0 - q0, m))
            if dist > 0 and back > 0:
                kind = "strip"
            elif dist < 0 and back < 0:
                kind = "gap"
            else:
                continue
            # between the two edges there must be only metal (strip) or only free space (gap)
            mid = p0 + d * (lo + hi) / 2
            link = LineString([mid + n * dist * 0.02, mid + n * dist * 0.98])
            if kind == "strip" and not prepared.contains(link):
                continue
            if kind == "gap" and prepared.intersects(link):
                continue
            pairs.append((kind, abs(dist), overlap, i, j, mid, mid + n * dist))
    return pairs


def layout_size (allpolygons, layernums=None):
    """The larger side of the box around the shapes, of all layers or of some. 0 without shapes."""
    boxes = [(poly.xmin, poly.ymin, poly.xmax, poly.ymax) for poly in allpolygons.polygons
             if layernums is None or poly.layernum in layernums]
    if not boxes:
        return 0.0
    boxes = np.array(boxes)
    return float(max(boxes[:, 2].max() - boxes[:, 0].min(), boxes[:, 3].max() - boxes[:, 1].min()))


def lines_and_gaps (allpolygons, layers, unit=1e-6, size=None):
    """The lines and coupled lines on some layers.

    A line: metal between two parallel edges, at least TRACE_ASPECT times longer than wide, and RELEVANT_FRACTION
    of the larger side of the layout long (all pieces of one width together). Coupled lines: two edges across a gap
    of at most COUPLING_GAP_FACTOR times the width of the narrower line, parallel over that length.

    Args:
        allpolygons: the layout, as read_layout() returns it
        layers: [(layer number as the polygons have it, name)] of the layers to measure
        unit: drawing unit in m
        size: the larger side of the layout. Default: of the shapes on all layers

    Returns:
        Measured
    """
    import shapely
    from shapely.geometry import Polygon

    if size is None:
        size = layout_size(allpolygons)
    relevant = RELEVANT_FRACTION * size
    lines, coupled, measured_layers = [], [], []
    for layernum, name in layers:
        polys = [Polygon(np.column_stack((poly.pts_x, poly.pts_y))).buffer(0) for poly in allpolygons.polygons
                 if poly.layernum == layernum and len(poly.pts_x) >= 3]
        measured_layers.append((name, len(polys)))
        if not polys:
            continue
        geometry = shapely.unary_union(polys)
        edges = _edges(geometry)
        pairs = _facing_pairs(geometry, edges, MAX_DISTANCE_FRACTION * size, MIN_OVERLAP / unit)

        # lines: strips through metal, the pieces of one width together (to 1/100 of a drawing unit)
        width_of_edge = {}
        groups = {}
        for kind, dist, overlap, i, j, a, b in pairs:
            if kind != "strip":
                continue
            for k in (i, j):
                width_of_edge[k] = min(width_of_edge.get(k, dist), dist)
            group = groups.setdefault(round(dist, 2), {"length": 0.0, "longest": 0.0, "at": None})
            group["length"] += overlap
            if overlap > group["longest"]:
                group["longest"], group["at"] = overlap, (a + b) / 2
        for width, group in sorted(groups.items()):
            if group["length"] >= TRACE_ASPECT * width and group["length"] >= relevant:
                lines.append(Line(name, width, round(group["length"], 1),
                                  tuple(round(float(c), 2) for c in group["at"])))

        # coupled lines: a gap between two edges of metal that is not much wider than the gap
        for kind, dist, overlap, i, j, a, b in pairs:
            if kind != "gap" or overlap < relevant:
                continue
            widths = [width_of_edge.get(k) for k in (i, j)]
            if None in widths:
                continue
            if dist <= COUPLING_GAP_FACTOR * min(widths):
                coupled.append(CoupledLines(name, round(dist, 3), tuple(round(w, 3) for w in widths),
                                            round(overlap, 1), tuple(round(float(c), 2) for c in (a + b) / 2)))
    lines.sort(key=lambda line: line.width)
    coupled.sort(key=lambda pair: (pair.gap, -pair.length))
    return Measured(measured_layers, size, relevant, lines, coupled)


def smallest_sides (allpolygons, layernums):
    """{layer number: the shorter side of the box around each shape on that layer, the smallest of them}. A layer
    without shapes is left out."""
    sides = {}
    for poly in allpolygons.polygons:
        if poly.layernum in layernums:
            side = float(min(poly.xmax - poly.xmin, poly.ymax - poly.ymin))
            if side > 0:
                sides[poly.layernum] = min(sides.get(poly.layernum, side), side)
    return sides


def top_conductors (allpolygons, metals_list, count=2):
    """[(layer number, name)] of the highest conductor layers of the stackup that have shapes in the layout."""
    drawn = {poly.layernum for poly in allpolygons.polygons}
    conductors = sorted(((metal.zmax, metal.layernum, metal.name) for metal in metals_list.metals
                         if metal.is_metal and not getattr(metal, "is_thermal", False)),
                        key=lambda item: item[0], reverse=True)
    top, seen = [], set()
    for _, layernum, name in conductors:
        if layernum not in seen and layernum in drawn:
            seen.add(layernum)
            top.append((layernum, name))
        if len(top) == count:
            break
    return top
