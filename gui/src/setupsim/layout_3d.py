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
"""The 3D view of the Layout Preview: every layer as a solid between its heights in the stackup, and ports, heat
sources and fixed temperatures where the model has them.

    parts = [layer_part(...), marker_part(...), ...]        # what to draw: numbers only, no 3D package needed
    ok, why_not = works()                                   # once: does 3D drawing work on this computer?
    view = View3D(parent)                                   # the widget, loads pyvista
    view.show_parts(parts)

pyvista and pyvistaqt are loaded when the first View3D is made, never before: the Layout Preview in 2D doesn't
need them. A computer without working OpenGL can end the program in the 3D package and not with an error, so
works() draws one picture in a process of its own first.

A port is drawn as the model has it (mesh/gmsh/build.py, add_ports()): a port in the plane is a sheet at the
bottom of its layer, a via port a vertical sheet between its two layers, or the four side walls of its shape
(a tube). Metal in front hides a port as it hides everything else; only its label is always in view.

A port wall is a see-through plane, and with_port_walls() changes the parts to what the model has there
(core/port_walls.py, apply_port_walls()): the gap that is cut into the line at the wall, and the port across it.

An empty height that would be large against the layout, as between the layers and a fixed temperature at the bottom
of the substrate, is shown shortened (z_breaks()), with two wavy lines and the real height written next to them.
"""

import os
import subprocess
import sys

import numpy as np

from PySide6.QtGui import QImage
from PySide6.QtWidgets import QVBoxLayout, QWidget

BACKGROUND = ("#2b2b2b", "#404040")     # bottom and top: the dark canvas of the 2D view
HIGHLIGHT_COLOR = "#ffffff"
Z_SCALES = (1, 2, 5, 10, 20)            # the metal stack is some 15 um high, a layout hundreds of um wide
DEFAULT_Z_SCALE = 5
LARGEST_BY_ITSELF = 5                   # more makes walls of the lines: only when the designer chooses it
STACK_SHARE = 0.2                       # how high the stretched layers may be, against the size of the layout
WHOLE_SHARE = 0.6                       # and everything, with a fixed temperature at the bottom of the substrate
MARKER_OPACITY = 0.75
VIEW_ANGLE = 30.0                       # of the camera, in degrees
FILL = 0.9                              # of the picture, after Fit and Top
EDGE_LIMIT = 300000                     # faces of a layer up to which its edges are drawn as dark lines
LEAST_ARROW = 0.08                      # of the layout: the arrow of a port in the plane is never shorter
LARGEST_GAP = 0.2                       # of the layout: an empty height is not shown higher, but as a break
BREAK_COLOR = "#e8e8e8"
WALL_OVER = 0.3                         # a port wall is drawn this much of the layers' height below and above them
CUT_OVER = 0.0005                       # a gap is cut this much wider than its line, as the model does it

LAYER, PORT, SOURCE, BOUNDARY, WALL, PLANE = "layer", "port", "source", "boundary", "wall", "plane"
SEE_THROUGH = {WALL: (0.22, 1), PLANE: (0.08, 2)}     # opacity, and the width of the outline


class Part:
    """One row of the legend in 3D.

    solids: [(outlines, z0, z1)], each outline an (n, 2) array: extruded from z0 to z1, flat if they are equal.
    quads: [four (x, y, z) corners]: sheets, also vertical ones. label at anchor, arrow from its start to its end.
    heading, of a port in the plane: (its direction as a vector, the top of its layer). The arrow of a port that is
    too short to be seen is drawn that way with a least length, on top of the layer."""

    def __init__(self, key, kind, color):
        self.key, self.kind, self.color = key, kind, color
        self.solids, self.quads = [], []
        self.label, self.anchor, self.arrow, self.heading = "", None, None, None


def outline(poly):
    """The corners of a polygon of the GDSII reader as an (n, 2) array, without the repeated first point"""
    points = np.column_stack([np.asarray(poly.pts_x, dtype=float), np.asarray(poly.pts_y, dtype=float)])
    if len(points) > 1 and np.array_equal(points[0], points[-1]):
        points = points[:-1]
    return points


def layer_part(key, color, polys, zmin, zmax):
    part = Part(key, LAYER, color)
    part.solids.append(([outline(poly) for poly in polys], float(zmin), float(zmax)))
    return part


def _bands(levels):
    """The heights where something is drawn, [(from, to)] from the bottom, of the (from, to) of all that is drawn"""
    bands = []
    for low, high in sorted((min(level), max(level)) for level in levels):
        if bands and low <= bands[-1][1]:
            bands[-1][1] = max(bands[-1][1], high)
        else:
            bands.append([low, high])
    return bands


def z_breaks(levels, factor, size):
    """The empty heights [(from, to)] that are shown shortened with this stretch of the heights and this size of
    the layout: those that would be higher than LARGEST_GAP of the layout. From the bottom."""
    bands = _bands(levels)
    return [(below[1], above[0]) for below, above in zip(bands, bands[1:])
            if (above[0] - below[1]) * factor > LARGEST_GAP * size]


def _shown_height(levels, factor, size):
    """How high all of this is in the picture, with the empty heights shortened"""
    bands = _bands(levels)
    filled = sum(high - low for low, high in bands) * factor
    return filled + sum(min((above[0] - below[1]) * factor, LARGEST_GAP * size) for below, above in zip(bands, bands[1:]))


def z_scale_for(parts):
    """The stretch of the heights that suits these parts: the largest one, up to LARGEST_BY_ITSELF, that leaves the
    layers flatter than STACK_SHARE of the layout, and all parts flatter than WHOLE_SHARE of it."""
    low, high, heights, levels = [], [], [], []
    for part in parts:
        for outlines, z0, z1 in part.solids:
            levels.append((z0, z1))
            points = [points for points in outlines if len(points)]
            if part.kind == LAYER and points:
                xy = np.vstack(points)
                low.append(xy.min(axis=0))
                high.append(xy.max(axis=0))
                heights += [z0, z1]
        if part.quads:
            levels.append([corner[2] for quad in part.quads for corner in quad])
    if not heights:
        return DEFAULT_Z_SCALE
    size = float(np.max(np.max(high, axis=0) - np.min(low, axis=0)))
    height = max(heights) - min(heights)
    fitting = [factor for factor in Z_SCALES if factor <= LARGEST_BY_ITSELF and height * factor <= STACK_SHARE * size
               and _shown_height(levels, factor, size) <= WHOLE_SHARE * size]
    return max(fitting) if fitting else Z_SCALES[0]


def _direction(text):
    """'-X' -> (axis 0, -1), 'Z' -> (axis 2, 1); None if the text names no axis"""
    text = str(text or "").strip().upper()
    sign = -1.0 if text.startswith("-") else 1.0
    axis = "XYZ".find(text.lstrip("+-"))
    return (axis, sign) if axis >= 0 and len(text.lstrip("+-")) == 1 else None


def _box(poly):
    return float(poly.xmin), float(poly.xmax), float(poly.ymin), float(poly.ymax)


def _port_quads(marker, polys, metals_list, is_tube):
    """The surfaces of a port as a gmsh model has them: from the description that the port check uses too"""
    import types
    from gds2sim.core import port_shapes
    port = types.SimpleNamespace(portnumber=0, source_layernum=None, direction=marker.get("direction"),
                                 target_layername=marker.get("target_layername") or None,
                                 from_layername=marker.get("from_layername"), to_layername=marker.get("to_layername"))
    elements = port_shapes.of_port(port, [_box(poly) for poly in polys], metals_list, port_shapes.SHEETS,
                                   tubes=is_tube or False)
    return [element.corners for element in elements]


def marker_part(key, marker, color, label, polys, metals_list, is_tube=None):
    """A port, heat source or fixed temperature, where the model has it. None if its layers are not in the
    stackup: the 2D view still shows the drawn shape."""
    kind = marker["kind"]
    part = Part(key, kind, color)
    part.label = label
    if not polys:
        return None
    xmin, xmax = min(p.xmin for p in polys), max(p.xmax for p in polys)
    ymin, ymax = min(p.ymin for p in polys), max(p.ymax for p in polys)
    middle = [(xmin + xmax) / 2, (ymin + ymax) / 2]
    target = metals_list.getbylayername(marker["target_layername"]) if marker.get("target_layername") else None

    if kind == PORT and target is None and not marker.get("target_layername"):
        # via port: between the two layers, as a sheet along the long side of the drawn shape or as a tube
        first = metals_list.getbylayername(marker.get("from_layername"))
        second = metals_list.getbylayername(marker.get("to_layername"))
        if first is None or second is None:
            return None
        lower, upper = (first, second) if first.zmin < second.zmin else (second, first)
        z0, z1 = float(lower.zmax), float(upper.zmin)
        part.quads += _port_quads(marker, polys, metals_list, is_tube)
        part.anchor = middle + [(z0 + z1) / 2]
        way = _direction(marker.get("direction"))
        if way is not None and way[0] == 2 and z1 != z0:
            ends = (z0, z1) if way[1] > 0 else (z1, z0)
            part.arrow = (middle + [ends[0]], middle + [ends[1]])
        return part

    if target is None:
        return None
    z0, z1 = float(target.zmin), float(target.zmax)
    if kind == PORT:
        # port in the plane: a sheet at the bottom of its layer
        part.quads += _port_quads(marker, polys, metals_list, is_tube)
        part.anchor = middle + [z0]
        way = _direction(marker.get("direction"))
        if way is not None and way[0] < 2:
            start, end = list(part.anchor), list(part.anchor)
            low, high = (xmin, xmax) if way[0] == 0 else (ymin, ymax)
            start[way[0]], end[way[0]] = (low, high) if way[1] > 0 else (high, low)
            part.arrow = (start, end)
            part.heading = ([way[1] if axis == way[0] else 0.0 for axis in range(3)], z1)
    elif kind == SOURCE:
        # a heat source is the box of its shape, as high as its layer
        boxes = [np.array([(x0, y0), (x1, y0), (x1, y1), (x0, y1)]) for x0, x1, y0, y1 in map(_box, polys)]
        part.solids.append((boxes, z0, z1))
        part.anchor = middle + [z1]
    else:
        # a fixed temperature is on the bottom and the top face of its layer
        outlines = [outline(poly) for poly in polys]
        part.solids.append((outlines, z0, z0))
        if z1 != z0:
            part.solids.append((outlines, z1, z1))
        part.anchor = middle + [z1]
    return part


# ---------------------------------------------------------------------------------------------- port walls

def _from_wall(side, at, u, v):
    """(x, y) of the point u into the layout from the wall at this place, and v along the wall"""
    return {"xmin": (at + u, v), "xmax": (at - u, v), "ymin": (v, at + u), "ymax": (v, at - u)}[side]


def _without(outlines, x0, x1, y0, y1):
    """The outlines without what lies in this box. One that can't be cut stays as it is: it touches itself (a
    plane with a hole), or the rest has a hole."""
    import shapely
    cutter = shapely.box(x0, y0, x1, y1)
    rest = []
    for points in outlines:
        if (len(points) < 3 or points[:, 0].max() <= x0 or points[:, 0].min() >= x1
                or points[:, 1].max() <= y0 or points[:, 1].min() >= y1):
            rest.append(points)
            continue
        shape = shapely.Polygon(points)
        left = shape.difference(cutter) if shape.is_valid else None
        pieces = [] if left is None else [piece for piece in getattr(left, "geoms", [left])
                                          if piece.geom_type == "Polygon" and not piece.is_empty]
        if left is None or any(len(piece.interiors) for piece in pieces):
            rest.append(points)
        else:
            rest += [np.asarray(piece.exterior.coords)[:-1, :2] for piece in pieces]
    return rest


def with_port_walls(parts, walls):
    """The parts as the model has them at its port walls: each wall as a plane a little higher than the layers,
    each port that was checked there as the sheet across its gap, from the wall to the end of its line, and the
    layers without these gaps. A wall that is moved out has the metal between it and the layout, which the model
    adds. A port that was not checked stays as it is drawn. The parts given are not changed.

    walls: {side: {"key" and "color" of the wall, "at": where it is, "edge": where the layout ends on that side,
    "span": (from, to) along the wall, "ports": [{"key" of the part of the port, "layer": the key of its layer,
    "gap", "line": (from, to) along the wall, "cut": [(layer key, from, to)], the metal that the gap is cut
    into, at the layout edge}], "feed": [(layer key, from, to into the layout from the wall, from, to along it)],
    the metal between a moved wall and the layout, "plane": None or {"key", "color", "label", "into": how far from
    the wall into the layout}, the reference plane of its ports, which is a part of its own}}"""
    layers = {part.key: part for part in parts if part.kind == LAYER}
    heights = [z for part in layers.values() for _, z0, z1 in part.solids for z in (z0, z1)]
    if not walls or not heights:
        return list(parts)
    low, high = min(heights), max(heights)
    over = WALL_OVER * (high - low)
    drawn = {part.key: part for part in parts}
    added = []
    for side, wall in walls.items():
        at, (v0, v1) = wall["at"], wall["span"]
        plane = Part(wall["key"], WALL, wall["color"])
        plane.quads.append([(*_from_wall(side, at, 0.0, v), z) for v, z in
                            ((v0, low - over), (v1, low - over), (v1, high + over), (v0, high + over))])
        added.append(plane)
        if wall.get("plane"):
            # just inside the wall, if it is at the wall, so that the two see-through planes don't lie in each other
            plane, into = wall["plane"], wall["plane"]["into"] + 0.003 * abs(v1 - v0)
            reference = Part(plane["key"], PLANE, plane["color"])
            reference.quads.append([(*_from_wall(side, at, into, v), z) for v, z in
                                    ((v0, low - over), (v1, low - over), (v1, high + over), (v0, high + over))])
            # the label at a top corner, the one where it has room in the first view
            corner = v1 if side == "xmax" else v0
            reference.label, reference.anchor = plane["label"], [*_from_wall(side, at, into, corner), high + over]
            added.append(reference)
        for port in wall["ports"]:
            old, layer = drawn.get(port["key"]), layers.get(port["layer"])
            if old is None or layer is None or not layer.solids:
                continue
            z0, z1 = layer.solids[0][1:]
            (a, b), gap, middle = port["line"], port["gap"], sum(port["line"]) / 2
            new = Part(old.key, PORT, old.color)
            new.label = old.label
            new.quads.append([(*_from_wall(side, at, u, v), z0) for u, v in ((0.0, a), (0.0, b), (gap, b), (gap, a))])
            new.anchor = [*_from_wall(side, at, gap / 2, middle), z0]
            new.arrow = ([*_from_wall(side, at, 0.0, middle), z0], [*_from_wall(side, at, gap, middle), z0])
            inward = np.subtract(_from_wall(side, at, 1.0, middle), _from_wall(side, at, 0.0, middle))
            new.heading = ([float(inward[0]), float(inward[1]), 0.0], z1)
            drawn[old.key] = new
            for name, c0, c1 in port["cut"]:
                metal = drawn.get(name)
                if metal is None or metal.kind != LAYER:
                    continue
                corners = np.array([_from_wall(side, wall["edge"], -1.0, c0 - CUT_OVER),
                                    _from_wall(side, wall["edge"], gap, c1 + CUT_OVER)])
                (x0, y0), (x1, y1) = corners.min(axis=0), corners.max(axis=0)
                cut = Part(metal.key, LAYER, metal.color)
                cut.solids = [(_without(outlines, x0, x1, y0, y1), bottom, top) for outlines, bottom, top in metal.solids]
                drawn[name] = cut
        for name, u0, u1, f0, f1 in wall["feed"]:
            metal = drawn.get(name)
            if metal is None or metal.kind != LAYER or not metal.solids:
                continue
            corners = np.array([_from_wall(side, at, u0, f0), _from_wall(side, at, u1, f1)])
            (x0, y0), (x1, y1) = corners.min(axis=0), corners.max(axis=0)
            longer = Part(metal.key, LAYER, metal.color)
            outlines, bottom, top = metal.solids[0]
            longer.solids = [(outlines + [np.array([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])], bottom, top)]
            longer.solids += metal.solids[1:]
            drawn[name] = longer
    return [drawn[part.key] for part in parts] + added


# ------------------------------------------------------------------------------------- does it work here?

_PROBE = ("import sys\n"
          "import pyvista as pv\n"
          "p = pv.Plotter(off_screen=True, window_size=(64, 64))\n"
          "p.add_mesh(pv.Cube(), color='white')\n"
          "p.show(auto_close=False)\n"
          "picture = p.screenshot(return_img=True)\n"
          "p.close()\n"
          "sys.exit(0 if picture is not None and picture.std() > 0 else 3)\n")
_works = None


def works(timeout=90):
    """(True, "") if this computer can draw in 3D, else (False, why not). Tried once per program run, in a
    process of its own: without working OpenGL the 3D package can end its process."""
    global _works
    if _works is None:
        options = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
        try:
            done = subprocess.run([sys.executable, "-c", _PROBE], capture_output=True, text=True, timeout=timeout,
                                  stdin=subprocess.DEVNULL, **options)
            if done.returncode == 0:
                _works = (True, "")
            elif done.returncode == 3:
                _works = (False, "the test picture came out empty")
            else:
                lines = [line for line in (done.stderr or "").strip().splitlines() if line.strip()]
                _works = (False, lines[-1].strip() if lines else f"the test ended with code {done.returncode}")
        except subprocess.TimeoutExpired:
            _works = (False, f"the test picture took more than {timeout} s")
        except OSError as error:
            _works = (False, str(error))
    return _works


# ------------------------------------------------------------------------------------------------ the view

def _faces(outlines, z, pv):
    """All outlines as flat faces at height z in one mesh, in triangles. None without a face."""
    outlines = [points for points in outlines if len(points) >= 3]
    if not outlines:
        return None
    sizes = np.array([len(points) for points in outlines])
    xy = np.vstack(outlines)
    points = np.column_stack([xy, np.full(len(xy), z)])
    # VTK's list of faces: n, then the n point numbers, for each face
    faces = np.empty(len(xy) + len(sizes), dtype=np.int64)
    starts = np.cumsum(sizes) - sizes
    counts = starts + np.arange(len(sizes))
    faces[counts] = sizes
    mask = np.ones(len(faces), dtype=bool)
    mask[counts] = False
    faces[mask] = np.arange(len(xy))
    mesh = pv.PolyData(points, faces)
    mesh.cell_data["polygon"] = np.arange(len(sizes))
    filled = mesh.triangulate()

    # VTK fills a polygon that touches itself wrongly or not at all, and GDSII draws every plane with a hole that
    # way: one outline, with a slit to the hole. The area of what was filled tells which polygons went wrong.
    numbers = np.asarray(filled.cell_data["polygon"]) if filled.n_cells else np.empty(0, dtype=int)
    corners = filled.faces.reshape(-1, 4)[:, 1:] if filled.n_cells else np.empty((0, 3), dtype=int)
    a, b, c = (xy[corners[:, k]] for k in range(3))
    triangles = 0.5 * np.abs((b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0]))
    drawn = np.bincount(numbers, weights=triangles, minlength=len(sizes))
    following = np.arange(len(xy)) + 1
    following[starts + sizes - 1] = starts
    true = 0.5 * np.abs(np.add.reduceat(xy[:, 0] * xy[following, 1] - xy[following, 0] * xy[:, 1], starts))
    wrong = np.flatnonzero(np.abs(drawn - true) > 1e-6 * np.maximum(true, 1e-12))
    if len(wrong):
        pieces = [filled.remove_cells(np.isin(numbers, wrong))] if filled.n_cells else []
        pieces += [_filled_with_holes(outlines[number], z, pv) for number in wrong]
        pieces = [piece for piece in pieces if piece is not None and piece.n_cells]
        if not pieces:
            return None
        filled = pieces[0] if len(pieces) == 1 else pv.merge(pieces, merge_points=False)
    filled.clear_data()
    return filled if filled.n_cells else None


def _filled_with_holes(points, z, pv):
    """One polygon that touches itself, filled right: shapely takes it apart into outlines and holes, and VTK fills
    between those. None if that fails: the polygon is then missing in 3D."""
    try:
        import shapely
        from vtkmodules.vtkFiltersGeneral import vtkContourTriangulator
        shape = shapely.Polygon(points).buffer(0)
        rings, lines, count = [], [], 0
        for one in getattr(shape, "geoms", [shape]):
            if one.is_empty:
                continue
            for ring in [one.exterior, *one.interiors]:
                xy = np.asarray(ring.coords)[:-1, :2]
                rings.append(xy)
                lines.append(np.r_[len(xy) + 1, count + np.arange(len(xy)), count])
                count += len(xy)
        if not rings:
            return None
        xy = np.vstack(rings)
        fill = vtkContourTriangulator()
        fill.SetInputData(pv.PolyData(np.column_stack([xy, np.full(len(xy), z)]), lines=np.concatenate(lines)))
        fill.Update()
        return pv.wrap(fill.GetOutput())
    except Exception:
        return None


class View3D(QWidget):
    """The 3D picture of the parts, with one set of actors for each part (key)."""

    def __init__(self, parent=None, off_screen=False):
        super().__init__(parent)
        import pyvista as pv
        self._pv = pv
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        if off_screen:
            # a widget that is never shown gets no OpenGL context from Qt: a plain plotter draws without one
            self.plotter = pv.Plotter(off_screen=True, window_size=(900, 650))
        else:
            from pyvistaqt import QtInteractor      # after PySide6, so that it uses PySide6
            self.plotter = QtInteractor(self)
            try:        # before anything is drawn: some graphics drivers on Linux give four harmless warnings
                if __package__ in (None, ""):
                    import vtk_warnings
                else:
                    from . import vtk_warnings
                vtk_warnings.hide_harmless(self.plotter.render_window)
            except Exception:
                pass
            box.addWidget(self.plotter)
            self.plotter.add_axes(color="#d0d0d0", line_width=2, viewport=(0, 0, 0.14, 0.18))
            # no keys of the 3D package: Q would end its view, W draw wires, 3 ask for 3D glasses. The keys of the
            # Layout Preview go on working.
            try:
                self.plotter.iren.clear_key_event_callbacks()
                self.plotter.iren.interactor.RemoveObservers("CharEvent")
            except Exception:
                pass
        self.plotter.set_background(BACKGROUND[0], top=BACKGROUND[1])
        try:
            self.plotter.enable_depth_peeling(number_of_peels=6)        # see-through layers in the right order
        except Exception:
            pass
        self._parts = {}            # key: {"part", "meshes", "scaled" actors, "fixed" actors, "opacity" actors}
        self._hidden = set()
        self._z_scale = DEFAULT_Z_SCALE
        self._layer_opacity = 1.0
        self._highlighted = None
        self._highlight_actors = []
        self._size = 1.0            # of the layout, for the smallest arrow
        self._box = (0.0, 1.0, 0.0, 1.0)    # of all parts in x and y, for the lines of a break
        self._levels = []           # (bottom, top) of each mesh
        self._breaks = []           # empty heights that are shown shortened: (from, to), see z_breaks()
        self._break_actors = []

    # ---- building

    def show_parts(self, parts, hidden=(), keep_camera=False):
        """Draw these parts in place of what is there, without the hidden ones (keys). keep_camera: look at the
        new parts as at the ones before, if there were any."""
        plotter = self.plotter
        camera = plotter.camera_position if keep_camera and self._parts else None
        plotter.clear_actors()
        self._parts, self._highlight_actors, self._break_actors = {}, [], []
        self._hidden = set(hidden)
        corners = []
        for part in parts:
            # levels: the height of the bottom of its mesh, for each actor in scaled
            entry = {"part": part, "meshes": [], "scaled": [], "levels": [], "fixed": [], "opacity": []}
            self._parts[part.key] = entry
            for outlines, z0, z1 in part.solids:
                mesh = _faces(outlines, z0, self._pv)
                if mesh is None:
                    continue
                if z1 > z0:
                    mesh = mesh.extrude((0, 0, z1 - z0), capping=True)
                entry["meshes"].append(mesh)
            if part.quads:
                points = np.array(part.quads, dtype=float).reshape(-1, 3)
                faces = np.column_stack([np.full(len(part.quads), 4),
                                         np.arange(len(points)).reshape(-1, 4)]).ravel()
                entry["meshes"].append(self._pv.PolyData(points, faces))
            for mesh in entry["meshes"]:
                corners.append(np.array(mesh.bounds).reshape(3, 2))
                self._add_mesh(entry, mesh)
                entry["levels"] += [corners[-1][2, 0]] * (len(entry["scaled"]) - len(entry["levels"]))
        if corners:
            low = np.min([c[:, 0] for c in corners], axis=0)
            high = np.max([c[:, 1] for c in corners], axis=0)
            self._size = float(max(high[0] - low[0], high[1] - low[1], 1e-6))
            self._box = (low[0], high[0], low[1], high[1])
        self._levels = [tuple(c[2]) for c in corners]
        self._place()
        self._apply_highlight()
        if camera is not None:
            plotter.camera_position = camera
            plotter.reset_camera_clipping_range()
        else:
            self.fit()
        plotter.render()

    def _add_mesh(self, entry, mesh):
        part, plotter = entry["part"], self.plotter
        if part.kind == LAYER:
            actor = plotter.add_mesh(mesh, color=part.color, opacity=self._layer_opacity, smooth_shading=False,
                                     ambient=0.3, diffuse=0.75, specular=0.1, render=False, reset_camera=False)
            entry["opacity"].append(actor)
            entry["scaled"].append(actor)
            if mesh.n_cells <= EDGE_LIMIT:
                edges = mesh.extract_feature_edges(feature_angle=30, boundary_edges=True, non_manifold_edges=False,
                                                   manifold_edges=False)
                if edges.n_cells:
                    entry["scaled"].append(plotter.add_mesh(edges, color="#101010", line_width=1, opacity=0.55,
                                                            lighting=False, render=False, reset_camera=False))
        elif part.kind in SEE_THROUGH:
            opacity, width = SEE_THROUGH[part.kind]
            entry["scaled"].append(plotter.add_mesh(mesh, color=part.color, opacity=opacity, lighting=False,
                                                    render=False, reset_camera=False))
            entry["scaled"].append(plotter.add_mesh(mesh.extract_all_edges(), color=part.color, line_width=width,
                                                    opacity=0.8, lighting=False, render=False, reset_camera=False))
        else:
            entry["scaled"].append(plotter.add_mesh(mesh, color=part.color, opacity=MARKER_OPACITY, lighting=False,
                                                    render=False, reset_camera=False))
            # the outline also shows a sheet that has no width (a port drawn as a line)
            edges = mesh.extract_feature_edges(feature_angle=30, boundary_edges=True, non_manifold_edges=True,
                                               manifold_edges=False)
            if not edges.n_cells:
                edges = mesh.extract_all_edges()
            entry["scaled"].append(plotter.add_mesh(edges, color=part.color, line_width=3, lighting=False,
                                                    render=False, reset_camera=False))

    # ---- heights: stretched, and an empty height that would be large is shown shortened

    def _lift(self, z):
        """How far something at this height is moved up in the picture: by what the breaks above it are shortened"""
        gap = LARGEST_GAP * self._size
        return sum((high - low) * self._z_scale - gap for low, high in self._breaks if z < (low + high) / 2)

    def _shown(self, point):
        """Where a point (x, y, z) is in the picture"""
        return np.array([point[0], point[1], point[2] * self._z_scale + self._lift(point[2])])

    def _place(self):
        """Put everything at its height in the picture, for the stretch of the heights that is set"""
        self._breaks = z_breaks(self._levels, self._z_scale, self._size)
        for entry in self._parts.values():
            for actor, level in zip(entry["scaled"], entry["levels"]):
                actor.SetScale(1.0, 1.0, self._z_scale)
                actor.SetPosition(0.0, 0.0, self._lift(level))
            self._add_label_and_arrow(entry)
            self._show(entry)
        self._mark_breaks()

    def _mark_breaks(self):
        """Two wavy lines around the layout in each shortened height, as the break lines of a drawing, and the
        real height. Only where something is seen below and above."""
        plotter, pv = self.plotter, self._pv
        for actor in self._break_actors:
            plotter.remove_actor(actor, render=False)
        self._break_actors = []
        seen = [level for entry in self._parts.values() if entry["part"].key not in self._hidden
                for level in entry["levels"]]
        x0, x1, y0, y1 = self._box
        gap = LARGEST_GAP * self._size
        corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
        for low, high in self._breaks:
            if not (any(level < (low + high) / 2 for level in seen) and any(level > (low + high) / 2 for level in seen)):
                continue
            middle = high * self._z_scale + self._lift(high) - gap / 2
            wave = []
            for (ax, ay), (bx, by) in zip(corners, corners[1:]):
                waves = max(2, int(round(np.hypot(bx - ax, by - ay) / (0.6 * gap))))
                t = np.linspace(0.0, 1.0, 16 * waves, endpoint=False)
                wave.append(np.column_stack([ax + (bx - ax) * t, ay + (by - ay) * t,
                                             0.05 * gap * np.sin(2 * np.pi * waves * t)]))
            wave = np.vstack(wave + [[(x0, y0, 0.0)]])
            for offset in (-0.12 * gap, 0.12 * gap):
                line = pv.lines_from_points(wave + [0.0, 0.0, middle + offset])
                self._break_actors.append(plotter.add_mesh(line, color=BREAK_COLOR, line_width=2, lighting=False,
                                                           render=False, reset_camera=False))
            self._break_actors.append(plotter.add_point_labels(
                np.array([[(x0 + x1) / 2, y0, middle]]), [f"{high - low:.4g} \u00b5m, not to scale"], font_size=12,
                text_color=BREAK_COLOR, shape="rounded_rect", shape_color="#202020", shape_opacity=0.6,
                show_points=False, always_visible=True, render=False, reset_camera=False))

    def _add_label_and_arrow(self, entry):
        """What must not be stretched with the heights: made again for each z scale."""
        part, plotter, pv = entry["part"], self.plotter, self._pv
        for actor in entry["fixed"]:
            plotter.remove_actor(actor, render=False)
        entry["fixed"] = []
        if part.arrow is not None:
            start, end = self._shown(part.arrow[0]), self._shown(part.arrow[1])
            length = float(np.linalg.norm(end - start))
            on_top = part.heading is not None and length < LEAST_ARROW * self._size
            if on_top:
                # a port too short to be seen, as the hair between a port wall and its line: an arrow of a length
                # that is seen, on top of the layer, because it reaches over the metal
                way, top = part.heading
                length = LEAST_ARROW * self._size
                start = self._shown([start[0], start[1], top])
                end = start + np.array(way) * length
            if length > 0:
                # as thick as a hair of the layout, and thinner if the port is short: the sizes are parts of the length
                radius = min(0.003 * self._size, 0.04 * length) / length
                if on_top:      # the tip lies on the metal
                    start, end = start + [0.0, 0.0, 3 * radius * length], end + [0.0, 0.0, 3 * radius * length]
                arrow = pv.Arrow(start=start, direction=end - start, scale=length, tip_length=min(0.4, 8 * radius),
                                 tip_radius=3 * radius, shaft_radius=radius)
                entry["fixed"].append(plotter.add_mesh(arrow, color=part.color, ambient=0.5, render=False,
                                                       reset_camera=False))
        if part.label and part.anchor is not None:
            entry["fixed"].append(plotter.add_point_labels(
                np.array([self._shown(part.anchor)]), [part.label], font_size=14, bold=True, text_color="#ffffff",
                shape="rounded_rect", shape_color="#202020", shape_opacity=0.6, show_points=False,
                always_visible=True, render=False, reset_camera=False))

    # ---- what the window sets

    def _show(self, entry):
        visible = entry["part"].key not in self._hidden
        for actor in entry["scaled"] + entry["fixed"]:
            actor.SetVisibility(visible)

    def set_visible(self, key, visible):
        (self._hidden.discard if visible else self._hidden.add)(key)
        if key in self._parts:
            self._show(self._parts[key])
            self._mark_breaks()
            self._apply_highlight()
            self.plotter.render()

    def set_layer_opacity(self, opacity):
        """0..1 for the layers. Ports, heat sources and fixed temperatures keep theirs."""
        self._layer_opacity = float(opacity)
        for entry in self._parts.values():
            for actor in entry["opacity"]:
                actor.GetProperty().SetOpacity(self._layer_opacity)
        self.plotter.render()

    def z_scale(self):
        return self._z_scale

    def set_z_scale(self, factor):
        """Stretch the heights. The camera keeps looking the same way at the middle of the stack; with a shortened
        height in the picture it shows all of it again, from where it looks."""
        old, self._z_scale = self._z_scale, float(factor)
        if self._z_scale == old:
            return
        broken = bool(self._breaks)
        self._place()
        self._apply_highlight()
        if broken or self._breaks:
            self._fill()
        else:
            camera = self.plotter.camera
            focal, position = np.array(camera.focal_point), np.array(camera.position)
            shift = focal[2] * (self._z_scale / old - 1.0)
            camera.focal_point = tuple(focal + [0, 0, shift])
            camera.position = tuple(position + [0, 0, shift])
            self.plotter.reset_camera_clipping_range()
        self.plotter.render()

    def highlight(self, key):
        """White edges around this part, None for no part."""
        self._highlighted = key
        self._apply_highlight()
        self.plotter.render()

    def _apply_highlight(self):
        for actor in self._highlight_actors:
            self.plotter.remove_actor(actor, render=False)
        self._highlight_actors = []
        entry = self._parts.get(self._highlighted)
        if entry is None or self._highlighted in self._hidden:
            return
        for mesh in entry["meshes"]:
            edges = mesh.extract_feature_edges(feature_angle=30, boundary_edges=True, non_manifold_edges=True,
                                               manifold_edges=False)
            if not edges.n_cells:
                continue
            actor = self.plotter.add_mesh(edges, color=HIGHLIGHT_COLOR, line_width=3, lighting=False, render=False,
                                          reset_camera=False)
            actor.SetScale(1.0, 1.0, self._z_scale)
            actor.SetPosition(0.0, 0.0, self._lift(mesh.bounds[4]))
            self._highlight_actors.append(actor)

    def fit(self):
        """The whole layout from the front and from above: x to the right and y to the back, as the 2D view laid
        flat"""
        self.plotter.disable_parallel_projection()
        self.plotter.camera.view_angle = VIEW_ANGLE
        self.plotter.view_vector((-0.45, -1.0, 0.75), viewup=(0, 0, 1))
        self._fill()

    def top_view(self):
        """From above with x to the right and y up, as the 2D view: without perspective, so that a via port is
        seen as it is drawn"""
        self.plotter.enable_parallel_projection()
        self.plotter.view_xy()
        self._fill()

    def _fill(self):
        """Zoom so that the parts fill the picture. VTK alone fits a ball around them, which leaves a flat layout
        small."""
        self.plotter.reset_camera()
        renderer = self.plotter.renderer
        bounds = renderer.ComputeVisiblePropBounds()
        if bounds[0] > bounds[1]:
            return                                      # nothing to see
        reach = 0.0
        for x in bounds[0:2]:
            for y in bounds[2:4]:
                for z in bounds[4:6]:
                    renderer.SetWorldPoint(x, y, z, 1.0)
                    renderer.WorldToView()
                    reach = max(reach, abs(renderer.GetViewPoint()[0]), abs(renderer.GetViewPoint()[1]))
        if reach > 0:
            self.plotter.camera.zoom(FILL / reach)
        self.plotter.reset_camera_clipping_range()

    # ---- for the clipboard and the tests

    def keys(self):
        return list(self._parts)

    def actors(self, key):
        entry = self._parts[key]
        return entry["scaled"] + entry["fixed"]

    def image(self):
        """The picture as a QImage"""
        picture = np.ascontiguousarray(self.plotter.screenshot(return_img=True)[:, :, :3])
        height, width = picture.shape[:2]
        return QImage(picture.data, width, height, 3 * width, QImage.Format_RGB888).copy()

    def shut(self):
        """Give the 3D window back, before the widget goes"""
        try:
            self.plotter.close()
        except Exception:
            pass
