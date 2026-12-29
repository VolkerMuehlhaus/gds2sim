# The 3D view of the Layout Preview (layout_3d.py): where a port, a heat source and a fixed temperature are drawn,
# the stretch of the heights, the view itself, and the window that changes between 2D and 3D. The 2D view must work
# as before on a computer that can't draw in 3D.
#
# Run from the repo root:   python -m pytest tests

import os
import subprocess
import sys

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))
sys.path.insert(0, HERE)

from setupsim import layout_3d  # noqa: E402
from test_port_walls import app, close_window, gssg_gds, messages, open_window  # noqa: E402, F401


class Poly:
    def __init__(self, x0, y0, x1, y1):
        self.pts_x, self.pts_y = [x0, x1, x1, x0, x0], [y0, y0, y1, y1, y0]
        self.xmin, self.xmax, self.ymin, self.ymax = x0, x1, y0, y1


class Layer:
    def __init__(self, zmin, zmax):
        self.zmin, self.zmax = zmin, zmax


class Layers:
    """Metal1 0.4..0.9, TopMetal1 5..7, TopMetal2 10..13"""
    layers = {"Metal1": Layer(0.4, 0.9), "TopMetal1": Layer(5.0, 7.0), "TopMetal2": Layer(10.0, 13.0)}

    def getbylayername(self, name):
        return self.layers.get(name)


def port(**values):
    return dict({"kind": "port"}, **values)


def heights(quad):
    return sorted({corner[2] for corner in quad})


# ---------- what is drawn where ----------

def test_a_layer_is_a_solid_between_its_heights():
    part = layout_3d.layer_part("TopMetal2", "#ff8000", [Poly(0, 0, 10, 5)], 10, 13)
    (outlines, z0, z1), = part.solids
    assert (z0, z1) == (10.0, 13.0) and part.kind == layout_3d.LAYER and part.key == "TopMetal2"
    assert outlines[0].tolist() == [[0, 0], [10, 0], [10, 5], [0, 5]]       # without the repeated first point


@pytest.mark.parametrize("direction, start, end", [("Z", 0.9, 10.0), ("-Z", 10.0, 0.9)])
def test_a_via_port_is_a_sheet_between_its_two_layers(direction, start, end):
    """from the top of the lower layer to the bottom of the upper one, whichever of the two is named first"""
    marker = port(from_layername="TopMetal2", to_layername="Metal1", direction=direction)
    part = layout_3d.marker_part("Port 1", marker, "#ff33ff", "P1", [Poly(2, 0, 2, 6)], Layers())
    quad, = part.quads
    assert heights(quad) == [0.9, 10.0]
    assert {corner[0] for corner in quad} == {2} and {corner[1] for corner in quad} == {0, 6}
    assert part.arrow[0][2] == start and part.arrow[1][2] == end
    assert part.anchor == [2, 3, 5.45] and part.label == "P1"


def test_a_via_port_with_area_is_a_sheet_on_its_low_edge_or_a_tube():
    marker = port(from_layername="Metal1", to_layername="TopMetal1", direction="Z")
    wide, = layout_3d.marker_part("p", marker, "#ff33ff", "P1", [Poly(0, 0, 8, 2)], Layers(),
                                  is_tube=lambda x, y: False).quads
    assert {corner[1] for corner in wide} == {0} and {corner[0] for corner in wide} == {0, 8}       # along x, at ymin
    high, = layout_3d.marker_part("p", marker, "#ff33ff", "P1", [Poly(0, 0, 2, 8)], Layers(),
                                  is_tube=lambda x, y: False).quads
    assert {corner[0] for corner in high} == {0} and {corner[1] for corner in high} == {0, 8}       # along y, at xmin
    tube = layout_3d.marker_part("p", marker, "#ff33ff", "P1", [Poly(0, 0, 8, 8)], Layers(),
                                 is_tube=lambda x, y: True).quads
    assert len(tube) == 4 and all(heights(quad) == [0.9, 5.0] for quad in tube)


def test_a_port_in_the_plane_is_a_sheet_at_the_bottom_of_its_layer():
    marker = port(target_layername="TopMetal2", direction="-X")
    part = layout_3d.marker_part("p", marker, "#ff33ff", "P2", [Poly(0, 0, 4, 10)], Layers())
    quad, = part.quads
    assert heights(quad) == [10.0]
    assert part.arrow == ([4, 5, 10.0], [0, 5, 10.0])       # against x, across the whole port


def test_a_port_drawn_as_a_line_still_has_a_direction():
    """a port at the layout edge is often a line on that edge: its arrow gets a least length in the view"""
    marker = port(target_layername="TopMetal2", direction="X")
    part = layout_3d.marker_part("p", marker, "#ff33ff", "P1", [Poly(0, 3, 0, 7)], Layers())
    assert part.arrow == ([0, 5, 10.0], [0, 5, 10.0]) and part.heading == ([1.0, 0.0, 0.0], 13.0)
    via = layout_3d.marker_part("v", port(from_layername="Metal1", to_layername="TopMetal2", direction="Z"),
                                "#ff33ff", "P2", [Poly(0, 0, 0, 4)], Layers())
    assert via.heading is None                  # the arrow of a via port shows where it starts and ends


def wall_parts():
    """a line and a ground plane beside it on TopMetal2, both from the layout edge at x = 0, Metal1 below, and port 1
    as a line on the edge"""
    metal = layout_3d.layer_part("TopMetal2", "#ff8000", [Poly(0, 10, 100, 14), Poly(0, 30, 100, 60)], 10, 13)
    ground = layout_3d.layer_part("Metal1", "#0080ff", [Poly(0, 0, 100, 60)], 0.4, 0.9)
    drawn = layout_3d.marker_part("Port 1", port(target_layername="TopMetal2", direction="X"), "#ff33ff", "P1",
                                  [Poly(0, 10, 0, 14)], Layers())
    return [ground, metal, drawn]


def wall(side="xmin", at=0.0, edge=0.0, span=(0.0, 60.0), feed=(), **port_values):
    checked = dict({"key": "Port 1", "layer": "TopMetal2", "gap": 0.5, "line": (10.0, 14.0),
                    "cut": [("TopMetal2", 10.0, 14.0)]}, **port_values)
    return {side: {"key": f"Port wall {side}", "color": "#ffffff", "at": at, "edge": edge, "span": span,
                   "ports": [checked], "feed": feed}}


def test_a_port_wall_is_a_plane_and_its_port_the_gap_of_the_model():
    parts = wall_parts()
    ground, metal, port_1, plane = layout_3d.with_port_walls(parts, wall())
    assert plane.kind == layout_3d.WALL and plane.key == "Port wall xmin"
    quad = np.array(plane.quads[0])
    assert set(quad[:, 0]) == {0.0} and (quad[:, 1].min(), quad[:, 1].max()) == (0.0, 60.0)
    # a little below the lowest and above the highest layer, not the height of the box
    over = layout_3d.WALL_OVER * (13 - 0.4)
    assert (quad[:, 2].min(), quad[:, 2].max()) == pytest.approx((0.4 - over, 13 + over))

    # the port is the sheet across the gap, from the wall to the end of the line, at the bottom of its layer
    sheet = np.array(port_1.quads[0])
    assert (sheet[:, 0].min(), sheet[:, 0].max()) == (0.0, 0.5) and (sheet[:, 1].min(), sheet[:, 1].max()) == (10, 14)
    assert set(sheet[:, 2]) == {10.0} and port_1.label == "P1" and port_1.anchor == [0.25, 12.0, 10.0]
    assert port_1.arrow == ([0.0, 12.0, 10.0], [0.5, 12.0, 10.0]) and port_1.heading == ([1.0, 0.0, 0.0], 13.0)
    # the gap is cut into the line, not into the ground plane next to it or the layer below
    line, plane_beside = metal.solids[0][0]
    assert (line[:, 0].min(), line[:, 0].max()) == (0.5, 100.0) and plane_beside[:, 0].min() == 0.0
    assert ground is parts[0]
    # what was given is as before
    assert parts[1].solids[0][0][0][:, 0].min() == 0.0 and parts[2].quads[0][0][0] == 0


@pytest.mark.parametrize("side, at, sheet_x, sheet_y, heading", [
    ("xmax", 100.0, (99.5, 100.0), (10.0, 14.0), [-1.0, 0.0, 0.0]),
    ("ymin", 0.0, (10.0, 14.0), (0.0, 0.5), [0.0, 1.0, 0.0]),
    ("ymax", 60.0, (10.0, 14.0), (59.5, 60.0), [0.0, -1.0, 0.0]),
])
def test_a_port_wall_on_each_side_points_into_the_layout(side, at, sheet_x, sheet_y, heading):
    parts = wall_parts()
    _ground, _metal, port_1, plane = layout_3d.with_port_walls(parts, wall(side, at=at, edge=at, cut=[]))
    sheet = np.array(port_1.quads[0])
    assert (sheet[:, 0].min(), sheet[:, 0].max()) == sheet_x and (sheet[:, 1].min(), sheet[:, 1].max()) == sheet_y
    assert port_1.heading[0] == heading
    axis = 0 if side.startswith("x") else 1
    assert set(np.array(plane.quads[0])[:, axis]) == {at}


def test_port_walls_without_a_check_and_moved_walls():
    parts = wall_parts()
    # not checked: the wall is there, the port stays as it is drawn
    unchecked = wall()
    unchecked["xmin"]["ports"] = []
    result = layout_3d.with_port_walls(parts, unchecked)
    assert result[:3] == parts and result[3].kind == layout_3d.WALL
    # a wall moved out: the port is out there, and the line is not cut at the layout edge
    _ground, metal, port_1, plane = layout_3d.with_port_walls(parts, wall(at=-20.0, cut=[]))
    assert set(np.array(plane.quads[0])[:, 0]) == {-20.0}
    assert sorted({corner[0] for corner in port_1.quads[0]}) == [-20.0, -19.5] and metal is parts[1]
    # with the metal that the model adds between the wall and the layout: the line from its gap, the ground from the wall
    feed = [("TopMetal2", 0.5, 20.0, 10.0, 14.0), ("TopMetal2", 0.0, 20.0, 30.0, 60.0), ("Metal9", 0.0, 20.0, 0.0, 60.0)]
    _ground, metal, _port_1, _plane = layout_3d.with_port_walls(parts, wall(at=-20.0, cut=[], feed=feed))
    (outlines, z0, z1), = metal.solids
    assert (z0, z1) == (10.0, 13.0) and len(outlines) == 4 and len(parts[1].solids[0][0]) == 2
    assert outlines[2].tolist() == [[-19.5, 10.0], [0.0, 10.0], [0.0, 14.0], [-19.5, 14.0]]
    assert outlines[3].tolist() == [[-20.0, 30.0], [0.0, 30.0], [0.0, 60.0], [-20.0, 60.0]]
    # a port or a layer that is not drawn changes nothing; nor do walls without layers
    assert layout_3d.with_port_walls(parts, wall(key="Port 9"))[2] is parts[2]
    assert layout_3d.with_port_walls(parts, wall(layer="Metal9"))[2] is parts[2]
    assert layout_3d.with_port_walls(parts[2:], wall()) == parts[2:]
    assert layout_3d.with_port_walls(parts, {}) == parts
    # a plane with a hole (one outline with a slit) can't be cut: it stays, and is drawn to the wall
    frame = np.array([[0, 0], [0, 60], [100, 60], [100, 30], [80, 30], [80, 50], [20, 50], [20, 10], [80, 10],
                      [80, 30], [100, 30], [100, 0]], dtype=float)
    holed = layout_3d.Part("TopMetal2", layout_3d.LAYER, "#ff8000")
    holed.solids.append(([frame], 10.0, 13.0))
    kept = layout_3d.with_port_walls([holed, parts[2]], wall())[0]
    assert kept.solids[0][0][0] is frame


def test_the_reference_plane_of_a_port_wall_is_a_part_of_its_own():
    parts = wall_parts()
    walls = wall(at=-20.0, cut=[])
    assert not [part for part in layout_3d.with_port_walls(parts, walls) if part.kind == layout_3d.PLANE]
    # a wall moved 20 um out, and the reference plane shifted 5 um into the layout: 25 um from the wall
    walls["xmin"]["plane"] = {"key": "Reference plane xmin", "color": "#ff33ff", "label": "ref. plane +5 µm",
                              "into": 25.0}
    result = layout_3d.with_port_walls(parts, walls)
    wall_plane, reference = result[-2:]
    assert (wall_plane.kind, reference.kind, reference.key) == (layout_3d.WALL, layout_3d.PLANE, "Reference plane xmin")
    quad, of_wall = np.array(reference.quads[0]), np.array(wall_plane.quads[0])
    # as wide and as high as the wall, a hair behind where it is, so that a plane at the wall doesn't lie in the wall
    assert quad[:, 1:].tolist() == of_wall[:, 1:].tolist()
    assert len(set(quad[:, 0])) == 1 and 5.0 < quad[0, 0] < 5.0 + 0.01 * 60
    assert reference.label == "ref. plane +5 µm" and reference.anchor == [quad[0, 0], 0.0, quad[:, 2].max()]
    # on the other side it is counted the other way
    walls = wall("xmax", at=100.0, edge=100.0, cut=[])
    walls["xmax"]["plane"] = {"key": "Reference plane xmax", "color": "#ff33ff", "label": "ref. plane", "into": 0.0}
    reference = layout_3d.with_port_walls(parts, walls)[-1]
    x = np.array(reference.quads[0])[0, 0]
    assert 100.0 - 0.01 * 60 < x < 100.0 and reference.anchor[:2] == [x, 60.0]


def test_heat_source_and_fixed_temperature():
    source = layout_3d.marker_part("s", {"kind": "source", "target_layername": "Metal1"}, "#ff0000", "650 mW",
                                   [Poly(0, 0, 4, 2)], Layers())
    (boxes, z0, z1), = source.solids
    assert (z0, z1) == (0.4, 0.9) and boxes[0].tolist() == [[0, 0], [4, 0], [4, 2], [0, 2]]
    fixed = layout_3d.marker_part("b", {"kind": "boundary", "target_layername": "TopMetal1"}, "#00aaff", "298 K",
                                  [Poly(0, 0, 4, 2)], Layers())
    assert [(z0, z1) for _outlines, z0, z1 in fixed.solids] == [(5.0, 5.0), (7.0, 7.0)]     # bottom and top face


def test_a_marker_on_a_layer_that_the_stackup_does_not_have_is_left_out():
    assert layout_3d.marker_part("p", port(target_layername="Metal9", direction="X"), "#ff33ff", "P1",
                                 [Poly(0, 0, 1, 1)], Layers()) is None
    assert layout_3d.marker_part("p", port(from_layername="Metal1", to_layername="Metal9", direction="Z"),
                                 "#ff33ff", "P1", [Poly(0, 0, 1, 1)], Layers()) is None
    assert layout_3d.marker_part("p", port(target_layername="Metal1", direction="X"), "#ff33ff", "P1", [],
                                 Layers()) is None


def test_the_heights_are_stretched_to_suit_the_layout():
    def layers(size):
        return [layout_3d.layer_part("Metal1", "#ff0000", [Poly(0, 0, size, size)], 0, 1),
                layout_3d.layer_part("TopMetal2", "#ff8000", [Poly(0, 0, size, size / 2)], 12, 15)]
    assert layout_3d.z_scale_for(layers(40)) == 1               # a small device: as it is
    assert layout_3d.z_scale_for(layers(160)) == 2
    assert layout_3d.z_scale_for(layers(2000)) == 5             # more only when the designer chooses it
    # something 300 um high below the layers must stay in the picture
    substrate = type("L", (), {"getbylayername": lambda self, name: Layer(-300.0, 0.0)})()
    heater = layout_3d.marker_part("s", {"kind": "source", "target_layername": "Substrate"}, "#ff0000", "1 W",
                                   [Poly(0, 0, 2000, 2000)], substrate)
    assert layout_3d.z_scale_for(layers(2000) + [heater]) == 2
    # a fixed temperature 300 um below them does not count: the empty height between is shown shortened
    bottom = layout_3d.marker_part("b", {"kind": "boundary", "target_layername": "Substrate"}, "#00aaff", "298 K",
                                   [Poly(0, 0, 2000, 2000)], substrate)
    assert layout_3d.z_scale_for(layers(2000) + [bottom]) == 5
    assert layout_3d.z_scale_for([]) == layout_3d.DEFAULT_Z_SCALE


def test_an_empty_height_that_is_large_against_the_layout_is_shortened():
    """a fixed temperature at the bottom of the substrate, 300 um below the layers of a small layout"""
    levels = [(-300.0, -300.0), (0.4, 0.9), (0.9, 5.0), (10.0, 13.0)]
    share = layout_3d.LARGEST_GAP
    assert layout_3d.z_breaks(levels, 1, 100) == [(-300.0, 0.4)]
    assert layout_3d.z_breaks(levels, 1, 300.4 / share) == []                   # just small enough for this layout
    assert layout_3d.z_breaks(levels, 2, 300.4 / share) == [(-300.0, 0.4)]      # not with the heights stretched
    assert layout_3d.z_breaks(levels, 5, 100) == [(-300.0, 0.4), (5.0, 10.0)]   # each empty height by itself
    assert layout_3d.z_breaks(levels[1:3], 20, 1) == [] and layout_3d.z_breaks([], 1, 100) == []
    # something that reaches through an empty height fills it: a via port, a port wall
    assert layout_3d.z_breaks(levels + [(-300.0, 0.4)], 5, 100) == [(5.0, 10.0)]


def area(mesh):
    return float(mesh.compute_cell_sizes(length=False, volume=False)["Area"].sum())


def test_a_plane_with_a_hole_is_filled_right():
    """GDSII draws it as one outline with a slit to the hole; the 3D package alone fills that wrongly or not at all"""
    import gdstk
    import pyvista as pv
    frame = np.array([[0, -357], [0, 303], [260, 303], [260, -44], [226, -44], [226, 268.69], [34, 268.69],
                      [34, -322.69], [226, -322.69], [226, -44], [260, -44], [260, -357]], dtype=float)
    assert area(layout_3d._faces([frame], 1.0, pv)) == pytest.approx(260 * 660 - 192 * 591.38)
    holes = [gdstk.rectangle((10 * i + 2, 10 * j + 2), (10 * i + 8, 10 * j + 8)) for i in range(6) for j in range(6)]
    plane, = gdstk.boolean(gdstk.rectangle((0, 0), (60, 60)), holes, "not")
    ring, = gdstk.boolean(gdstk.ellipse((200, 0), 30, tolerance=0.01), gdstk.ellipse((200, 0), 20, tolerance=0.01),
                          "not")
    square = np.array([[100, 0], [110, 0], [110, 10], [100, 10]], dtype=float)
    # together with polygons that need no help, in one mesh
    mesh = layout_3d._faces([square, np.array(plane.points), square + 20, np.array(ring.points)], 2.0, pv)
    assert area(mesh) == pytest.approx(100 + (3600 - 36 * 36) + 100 + ring.area())
    assert set(np.asarray(mesh.points)[:, 2]) == {2.0} and not mesh.cell_data.keys()
    solid = mesh.extrude((0, 0, 3), capping=True)
    assert solid.bounds[4:] == (2.0, 5.0)


# ---------- can this computer draw in 3D? ----------

def test_the_2d_preview_loads_no_3d_package():
    """the Layout Preview must open on a computer where the 3D package doesn't load"""
    code = ("import sys\n"
            "import setupsim.layout_preview\n"
            "print([name for name in ('pyvista', 'pyvistaqt', 'vtkmodules') if name in sys.modules])\n")
    env = dict(os.environ, PYTHONPATH=os.pathsep.join([os.path.join(HERE, "..", "src")] + sys.path))
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, timeout=120)
    assert done.stdout.strip() == "[]", done.stdout + done.stderr


@pytest.mark.parametrize("probe, reason", [
    ("import sys\nsys.exit(3)\n", "the test picture came out empty"),
    ("raise RuntimeError('no OpenGL here')\n", "RuntimeError: no OpenGL here"),
    ("import os\nos._exit(139)\n", "the test ended with code 139"),         # the 3D package ended its process
    ("import time\ntime.sleep(30)\n", "the test picture took more than 1 s"),
])
def test_a_computer_that_cannot_draw_says_why(monkeypatch, probe, reason):
    monkeypatch.setattr(layout_3d, "_works", None)
    monkeypatch.setattr(layout_3d, "_PROBE", probe)
    assert layout_3d.works(timeout=1) == (False, reason)
    monkeypatch.setattr(layout_3d, "_PROBE", "raise SystemExit(0)\n")
    assert layout_3d.works() == (False, reason)                             # asked once per program run


def test_a_computer_that_can_draw(monkeypatch):
    monkeypatch.setattr(layout_3d, "_works", None)
    monkeypatch.setattr(layout_3d, "_PROBE", "raise SystemExit(0)\n")
    assert layout_3d.works() == (True, "")


# ---------- the view ----------

@pytest.fixture
def drawing():
    """skips where 3D drawing doesn't work (a computer without OpenGL)"""
    works, why_not = layout_3d.works()
    if not works:
        pytest.skip(f"no 3D drawing here: {why_not}")


def some_parts():
    metal = layout_3d.layer_part("TopMetal2", "#ff8000", [Poly(0, 0, 100, 20), Poly(0, 40, 100, 60)], 10, 13)
    via = layout_3d.marker_part("Port 1", port(from_layername="Metal1", to_layername="TopMetal2", direction="Z"),
                                "#ff33ff", "P1", [Poly(50, 0, 50, 20)], Layers())
    return [metal, via]


def test_the_view_draws_the_parts(app, drawing):
    view = layout_3d.View3D(off_screen=True)
    try:
        view.show_parts(some_parts(), hidden={"Port 1"})
        assert view.keys() == ["TopMetal2", "Port 1"]
        assert all(actor.GetVisibility() for actor in view.actors("TopMetal2"))
        assert not any(actor.GetVisibility() for actor in view.actors("Port 1"))
        # the port has its sheet, its arrow and its label
        assert len(view.actors("Port 1")) == 4
        image = view.image()
        colours = {image.pixelColor(x, y).name() for x in range(0, image.width(), 20)
                   for y in range(0, image.height(), 20)}
        assert len(colours) > 5                                             # not an empty picture
        view.set_visible("Port 1", True)
        assert all(actor.GetVisibility() for actor in view.actors("Port 1"))

        view.set_layer_opacity(0.4)
        metal, sheet = view.actors("TopMetal2")[0], view.actors("Port 1")[0]
        assert metal.GetProperty().GetOpacity() == pytest.approx(0.4)
        assert sheet.GetProperty().GetOpacity() == layout_3d.MARKER_OPACITY     # a port keeps its own

        view.set_z_scale(10)
        assert metal.GetScale() == (1.0, 1.0, 10.0)
        assert np.array(metal.GetBounds())[4:].tolist() == [100.0, 130.0]
        # the label is made again at the stretched height, and stays visible
        assert len(view.actors("Port 1")) == 4 and all(actor.GetVisibility() for actor in view.actors("Port 1"))

        view.highlight("TopMetal2")
        assert len(view._highlight_actors) == 1
        view.highlight(None)
        assert view._highlight_actors == []

        # new parts in place of the old ones, seen as before
        camera = view.plotter.camera_position
        view.show_parts(some_parts()[:1], keep_camera=True)
        assert view.keys() == ["TopMetal2"]
        assert np.allclose(np.array(view.plotter.camera_position.to_list()), np.array(camera.to_list()))
    finally:
        view.shut()


def test_a_port_too_short_to_be_seen_gets_an_arrow_that_is_seen(app, drawing):
    view = layout_3d.View3D(off_screen=True)
    try:
        view.set_z_scale(2)
        view.show_parts(layout_3d.with_port_walls(wall_parts(), wall()))
        assert view.keys() == ["Metal1", "TopMetal2", "Port 1", "Port wall xmin"]
        plane = view.actors("Port wall xmin")[0]
        assert plane.GetProperty().GetOpacity() == layout_3d.SEE_THROUGH[layout_3d.WALL][0]
        view.set_layer_opacity(0.4)
        assert plane.GetProperty().GetOpacity() == layout_3d.SEE_THROUGH[layout_3d.WALL][0]          # a wall keeps its own
        # sheet, outline, arrow, label: the arrow starts at the wall, points into the layout and lies on the line
        arrow = np.array(view.actors("Port 1")[2].GetBounds())
        least = layout_3d.LEAST_ARROW * 100
        assert arrow[0] == pytest.approx(0.0, abs=1e-6) and arrow[1] == pytest.approx(least, rel=1e-3)
        assert arrow[4] >= 13 * 2 - 1e-6 and (arrow[2] + arrow[3]) / 2 == pytest.approx(12.0, abs=1e-3)
        # a port that is long enough keeps its arrow across the port, at the bottom of its layer
        long = layout_3d.marker_part("Port 2", port(target_layername="TopMetal2", direction="Y"), "#ff33ff", "P2",
                                     [Poly(50, 14, 54, 30)], Layers())
        view.show_parts(wall_parts()[:2] + [long])
        arrow = np.array(view.actors("Port 2")[2].GetBounds())
        assert (arrow[2], arrow[3]) == pytest.approx((14.0, 30.0), abs=1e-3) and arrow[5] < 13 * 2
        view.set_visible("Port 2", False)
        assert not any(actor.GetVisibility() for actor in view.actors("Port 2"))
    finally:
        view.shut()


def test_the_view_shortens_a_large_empty_height(app, drawing):
    metal = layout_3d.layer_part("TopMetal2", "#ff8000", [Poly(0, 0, 100, 60)], 10, 13)
    bottom = layout_3d.marker_part("Boundary", {"kind": "boundary", "target_layername": "Back"}, "#00aaff", "300 K",
                                   [Poly(0, 0, 100, 60)], type("L", (), {
                                       "getbylayername": lambda self, name: Layer(-300.0, -300.0)})())
    source = layout_3d.marker_part("Source", {"kind": "source", "target_layername": "TopMetal2"}, "#ff8800", "10 mW",
                                   [Poly(40, 20, 60, 40)], Layers())
    gap = layout_3d.LARGEST_GAP * 100
    view = layout_3d.View3D(off_screen=True)
    try:
        view.set_z_scale(1)
        view.show_parts([metal, bottom, source])
        assert view._breaks == [(-300.0, 10.0)]
        top, low = view.actors("TopMetal2")[0], view.actors("Boundary")[0]
        # the layers stay where they are, the fixed temperature comes up to the shortened height below them
        assert np.array(top.GetBounds())[4:].tolist() == [10.0, 13.0]
        assert np.array(low.GetBounds())[4:] == pytest.approx([10.0 - gap, 10.0 - gap])
        # two wavy lines around the layout and the real height, in the middle of what is left
        first, second, label = view._break_actors
        assert np.array(first.GetBounds())[:4].tolist() == [0.0, 100.0, 0.0, 60.0]
        heights = [np.array(line.GetBounds())[4:] for line in (first, second)]
        assert 10.0 - gap < heights[0][0] < heights[0][1] < heights[1][0] < heights[1][1] < 10.0
        assert view._lift(-300.0) == pytest.approx(310.0 - gap) and view._lift(11.0) == 0
        # nothing to see below the break: no lines
        view.set_visible("Boundary", False)
        assert view._break_actors == []
        view.set_visible("Boundary", True)
        assert len(view._break_actors) == 3

        # stretched: the same shortened height in the picture, below the stretched layers
        view.set_z_scale(5)
        assert view._breaks == [(-300.0, 10.0)]
        assert np.array(top.GetBounds())[4:].tolist() == [50.0, 65.0]
        assert np.array(low.GetBounds())[4:] == pytest.approx([50.0 - gap, 50.0 - gap])
        image = view.image()
        assert len({image.pixelColor(x, y).name() for x in range(0, image.width(), 20)
                    for y in range(0, image.height(), 20)}) > 5

        # a layout that is large against the height: to scale, without lines
        wide = layout_3d.layer_part("TopMetal2", "#ff8000", [Poly(0, 0, 4000, 4000)], 10, 13)
        view.set_z_scale(1)
        view.show_parts([wide, bottom])
        assert view._breaks == [] and view._break_actors == []
        assert np.array(view.actors("Boundary")[0].GetBounds())[4:].tolist() == [-300.0, -300.0]
    finally:
        view.shut()


# ---------- the window ----------

def test_a_switch_of_joined_buttons(app):
    from PySide6.QtWidgets import QDialog
    from setupsim import flat_buttons
    window = QDialog()
    switch = flat_buttons.Segments([("× 1", 1, "as it is"), ("× 2", 2, "twice"), ("× 5", 5, "five times")], window)
    clicks = []
    switch.chosen.connect(clicks.append)
    assert switch.data() == 1 and switch.button(2).toolTip() == "twice"
    switch.set_data(5)                                          # by the program: no signal
    assert switch.data() == 5 and clicks == []
    assert [switch.button(value).isChecked() for value in (1, 2, 5)] == [False, False, True]
    switch.button(2).click()
    assert switch.data() == 2 and clicks == [2]
    # Enter in a dialog must not press one of them
    assert not any(switch.button(value).autoDefault() for value in (1, 2, 5))
    window.close()


def open_preview(monkeypatch, tmp_path):
    from setupsim.layout_preview import LayoutPreviewWindow
    window, _module = open_window(monkeypatch, gssg_gds(tmp_path / "line.gds"))
    preview = LayoutPreviewWindow(window)
    preview.refresh()
    return window, preview


def test_the_preview_changes_to_3d_and_back(monkeypatch, app, messages, tmp_path, drawing):
    window, preview = open_preview(monkeypatch, tmp_path)
    assert not preview.shows_3d() and preview.view3d is None
    assert preview.view_2d_btn.isChecked() and preview.z_scale_switch.isHidden()

    preview.view_3d_btn.click()
    assert preview.shows_3d() and preview.view_3d_btn.isChecked() and not preview.z_scale_switch.isHidden()
    view = preview.view3d
    ports = [key for key in view.keys() if key.startswith("Port")]
    assert "TopMetal2" in view.keys() and len(ports) == 2
    # the heights are stretched to suit this layout, and the list shows it
    assert view.z_scale() == preview.z_scale_switch.data() == layout_3d.z_scale_for(preview._parts)

    # the legend, the opacity and the selection work on both views
    preview._checkboxes[0].setChecked(False)
    hidden, = preview._hidden_keys
    assert not any(actor.GetVisibility() for actor in view.actors(hidden))
    preview._checkboxes[0].setChecked(True)
    assert all(actor.GetVisibility() for actor in view.actors(hidden))
    preview.opacity_slider.setValue(30)
    assert view.actors("TopMetal2")[0].GetProperty().GetOpacity() == pytest.approx(0.3)
    preview.set_highlighted_layer("TopMetal2")
    assert view._highlight_actors
    preview.set_highlighted_layer(None)

    # a stretch that the designer chose stays after Refresh
    preview.z_scale_switch.button(10).click()
    assert view.z_scale() == 10
    preview.refresh()
    assert preview.shows_3d() and view.z_scale() == 10 and preview.z_scale_switch.data() == 10
    assert "TopMetal2" in view.keys()

    # distances are measured in 2D
    preview._set_measure_mode(True)
    assert not preview._measure_mode
    preview._copy_canvas_to_clipboard()
    assert not QApplication_clipboard_image().isNull()

    preview.view_2d_btn.click()
    assert not preview.shows_3d() and preview.view_2d_btn.isChecked() and preview.z_scale_switch.isHidden()
    assert preview.view_stack.currentWidget() is preview.canvas
    assert not messages
    preview.close()
    close_window(window)


def QApplication_clipboard_image():
    from PySide6.QtWidgets import QApplication
    return QApplication.clipboard().image()


def test_esc_gives_the_3d_view_back(monkeypatch, app, messages, tmp_path, drawing):
    """Esc closes the window without a close event; the 3D package must be shut all the same"""
    window, preview = open_preview(monkeypatch, tmp_path)
    preview.set_view_3d(True)
    shut = []
    monkeypatch.setattr(preview.view3d, "shut", lambda: shut.append(1))
    preview.reject()
    assert shut == [1] and preview.view3d is None and not preview.shows_3d()
    assert preview.view_stack.count() == 1 and preview.view_2d_btn.isChecked()
    close_window(window)


def test_the_3d_view_gets_the_shapes_only_when_it_is_shown(monkeypatch, app, messages, tmp_path, drawing):
    """Refresh in 2D costs nothing for 3D; the 3D view then draws the newest shapes when it is shown again"""
    window, preview = open_preview(monkeypatch, tmp_path)
    preview.set_view_3d(True)
    preview.set_view_3d(False)
    drawn = []
    monkeypatch.setattr(preview.view3d, "show_parts", lambda *a, **k: drawn.append(1))
    preview.refresh()
    assert not drawn and not preview._parts_drawn
    preview.set_view_3d(True)
    assert drawn == [1]
    preview.close()
    close_window(window)


def test_without_3d_drawing_the_preview_stays_in_2d(monkeypatch, app, messages, tmp_path):
    window, preview = open_preview(monkeypatch, tmp_path)
    monkeypatch.setattr(layout_3d, "works", lambda: (False, "no OpenGL here"))
    preview.set_view_3d(True)
    assert not preview.shows_3d() and preview.view3d is None
    assert preview.view_2d_btn.isChecked() and not preview.view_3d_btn.isChecked()
    assert preview.view_stack.currentWidget() is preview.canvas
    (kind, text), = messages
    assert kind == "warning" and "no OpenGL here" in text and "2D view works as before" in text
    preview.refresh()                                                       # and 2D goes on working
    preview.close()
    close_window(window)


def test_a_layout_that_3d_cannot_draw_goes_back_to_2d(monkeypatch, app, messages, tmp_path, drawing):
    window, preview = open_preview(monkeypatch, tmp_path)
    preview.set_view_3d(True)

    def broken(*args, **kwargs):
        raise ValueError("cannot reshape array")
    monkeypatch.setattr(preview.view3d, "show_parts", broken)
    preview.refresh()                                                       # must come to its end
    assert not preview.shows_3d() and preview.view_stack.currentWidget() is preview.canvas
    assert preview._box_items                                               # the 2D drawing is complete
    (kind, text), = messages
    assert kind == "warning" and "cannot reshape array" in text and "2D view works as before" in text
    preview.close()
    close_window(window)


def test_a_3d_package_that_does_not_start_leaves_the_preview_in_2d(monkeypatch, app, messages, tmp_path):
    window, preview = open_preview(monkeypatch, tmp_path)
    monkeypatch.setattr(layout_3d, "works", lambda: (True, ""))

    def broken(*args, **kwargs):
        raise ImportError("No module named 'pyvista'")
    monkeypatch.setattr(layout_3d, "View3D", broken)
    preview.set_view_3d(True)
    assert not preview.shows_3d() and preview.view_2d_btn.isChecked()
    (kind, text), = messages
    assert kind == "warning" and "No module named 'pyvista'" in text
    preview.close()
    close_window(window)


# ---------- port walls ----------

def open_with_port_wall(monkeypatch, tmp_path):
    from setupsim.layout_preview import LayoutPreviewWindow
    window, _module = open_window(monkeypatch, gssg_gds(tmp_path / "line.gds"))
    window.mesh_tab.set_port_wall("xmin")
    monkeypatch.setattr(window, "open_box_sides_dialog", lambda: None)
    preview = LayoutPreviewWindow(window)
    window.layout_preview_window = preview              # as when the main window opens it: the check draws the box
    preview.refresh()
    return window, preview


def close_both(window, preview):
    preview.close()
    window.layout_preview_window = None
    close_window(window)


def test_a_port_wall_has_a_row_in_the_legend(monkeypatch, app, messages, tmp_path):
    """also without 3D: the row shows and hides the thick line of the wall on the box"""
    window, preview = open_with_port_wall(monkeypatch, tmp_path)
    rows = len(preview._checkboxes)
    assert list(preview._wall_rows) == ["xmin"]
    widgets, checkbox, group = preview._wall_rows["xmin"]
    assert group.items[0] in preview._box_items and group.items[0].isVisible()
    assert "Not checked yet" in widgets[0].toolTip() and checkbox in preview._checkboxes
    checkbox.setChecked(False)
    assert not group.items[0].isVisible() and preview._hidden_keys == {"Port wall xmin"}
    # the box is drawn again (a click on the label of a side, a new check): the row hides the new line too
    old = group.items[0]
    preview._draw_simulation_box()
    assert group.items[0] is not old and not group.items[0].isVisible() and list(preview._wall_rows) == ["xmin"]
    preview._set_all_checked(True)
    assert group.items[0].isVisible() and not preview._hidden_keys
    # the check of the Ports tab draws the box again: the row says what it found
    assert window.ports_tab.check_port_walls(ask=False), messages
    widgets, checkbox, group = preview._wall_rows["xmin"]
    assert "Port wall check: OK" in widgets[0].toolTip() and "Not checked" not in widgets[0].toolTip()
    assert group.items[0].isVisible()

    # and there is a row for the size of its ports, D, which starts unticked: an option
    D = window.ports_tab._port_wall_result["xmin"]["clusters"][0]["D"]
    size_widgets, size_box, size_group, size_text = preview._size_rows["xmin"]
    assert size_text == f"Port size D = {D:.4g} µm" and len(preview._checkboxes) == rows + 1
    assert "distance to the nearest ground" in size_widgets[0].toolTip()
    assert not size_box.isChecked() and "Port size D xmin" in preview._hidden_keys
    # D is the two lines (-15 to 15) and the distance to the ground strips (10) on both sides
    assert D == 50.0 and preview._size_spans["xmin"] == [(-25.0, 25.0)]
    mark, = size_group.items
    assert not mark.isVisible() and (mark.line().y1(), mark.line().y2()) == (25.0, -25.0) and mark.line().x1() == 0
    size_box.setChecked(True)
    assert size_group.items[0].isVisible() and "Port size D xmin" not in preview._hidden_keys
    # it stays ticked when the box is drawn again and after Refresh, where all other rows are ticked again
    preview._draw_simulation_box()
    assert preview._size_rows["xmin"][1] is size_box and preview._size_rows["xmin"][2].items[0].isVisible()
    preview.refresh()
    assert preview._size_rows["xmin"][1].isChecked() and preview._size_rows["xmin"][2].items[0].isVisible()
    preview._size_rows["xmin"][1].setChecked(False)
    preview.refresh()
    assert not preview._size_rows["xmin"][1].isChecked() and not preview._size_rows["xmin"][2].items[0].isVisible()

    # one more port wall: xmin keeps what it hides
    preview._wall_rows["xmin"][1].setChecked(False)
    window.mesh_tab.set_port_wall("xmax")
    preview._draw_simulation_box()
    assert list(preview._wall_rows) == ["xmin", "xmax"] and list(preview._size_rows) == ["xmin"]
    assert len(preview._checkboxes) == rows + 3         # the size of xmin, the wall xmax and its reference plane
    assert not preview._wall_rows["xmin"][1].isChecked() and preview._wall_rows["xmax"][1].isChecked()
    assert not preview._wall_rows["xmin"][2].items[0].isVisible() and preview._wall_rows["xmax"][2].items[0].isVisible()
    # no port wall any more: no rows
    window.mesh_tab._take_port_walls([])
    preview._draw_simulation_box()
    assert not preview._wall_rows and not preview._size_rows and len(preview._checkboxes) == rows - 2
    assert not preview._plane_rows and not preview._hidden_keys and not preview._walls
    # Refresh makes the rows again
    window.mesh_tab.set_port_wall("xmin")
    preview.refresh()
    assert list(preview._wall_rows) == ["xmin"] and len(preview._checkboxes) == rows + len(preview._size_rows)
    assert not messages
    close_both(window, preview)


def test_a_port_wall_has_a_row_for_its_reference_plane(monkeypatch, app, messages, tmp_path, drawing):
    window, preview = open_with_port_wall(monkeypatch, tmp_path)
    monkeypatch.setattr(window, "check_port_walls_for_preview", lambda: None)
    assert list(preview._plane_rows) == ["xmin"]
    widgets, checkbox, group = preview._plane_rows["xmin"]
    # at the wall: nothing of its own in 2D, where the wall is drawn
    assert checkbox.isChecked() and group.items == [] and "It is at the port wall." in widgets[0].toolTip()
    assert preview._walls["xmin"]["plane"] == {"key": "Reference plane xmin", "color": "#ff33ff",
                                               "label": "ref. plane", "into": 0.0}
    preview.set_view_3d(True)
    view = preview.view3d
    part = view._parts["Reference plane xmin"]["part"]
    wall_x, = set(np.array(view._parts["Port wall xmin"]["part"].quads[0])[:, 0])
    assert part.kind == layout_3d.PLANE and wall_x == 0.0 and 0.0 < part.quads[0][0][0] < 1.0
    assert len(view.actors("Reference plane xmin")) == 3        # plane, outline, label
    assert all(actor.GetVisibility() for actor in view.actors("Reference plane xmin"))
    assert view.actors("Reference plane xmin")[0].GetProperty().GetOpacity() == layout_3d.SEE_THROUGH[layout_3d.PLANE][0]

    # shifted into the layout: the dashed line and its label in 2D belong to the row, and the plane is there in 3D
    window.ports_tab._port_wall_shift["xmin"] = 30.0
    preview._draw_simulation_box()
    widgets, checkbox, group = preview._plane_rows["xmin"]
    line, label = group.items
    assert line in preview._box_items and line.line().x1() == 30.0 and label.text() == "xmin ref. plane +30 µm"
    assert "shifted 30 µm into the layout" in widgets[0].toolTip()
    part = view._parts["Reference plane xmin"]["part"]
    assert part.label == "ref. plane +30 µm" and 30.0 < part.quads[0][0][0] < 31.0
    checkbox.setChecked(False)
    assert not line.isVisible() and not label.isVisible() and "Reference plane xmin" in preview._hidden_keys
    assert not any(actor.GetVisibility() for actor in view.actors("Reference plane xmin"))
    assert all(actor.GetVisibility() for actor in view.actors("Port wall xmin"))
    # the box drawn again: the row hides the new line too
    preview._draw_simulation_box()
    assert preview._plane_rows["xmin"][1] is checkbox and group.items[0] is not line
    assert not any(item.isVisible() for item in group.items)
    checkbox.setChecked(True)
    assert all(item.isVisible() for item in group.items)

    # a wall that is moved out leaves the reference plane where it was, counted from the layout edge
    window.ports_tab._port_wall_extension["xmin"] = 10.0
    assert window.ports_tab.check_port_walls(ask=False), messages
    assert preview._walls["xmin"]["at"] == -10.0 and preview._walls["xmin"]["plane"]["into"] == 40.0
    assert 30.0 < view._parts["Reference plane xmin"]["part"].quads[0][0][0] < 31.0
    assert "counted from the layout edge: the wall is moved 10 µm out" in preview._plane_rows["xmin"][0][0].toolTip()
    window.ports_tab._port_wall_shift.pop("xmin")
    preview._draw_simulation_box()
    assert preview._walls["xmin"]["plane"]["into"] == 10.0 and preview._plane_rows["xmin"][2].items == []
    assert "the reference plane stays at the layout edge" in preview._plane_rows["xmin"][0][0].toolTip()
    assert 0.0 < view._parts["Reference plane xmin"]["part"].quads[0][0][0] < 1.0
    assert not messages
    close_both(window, preview)


def test_the_3d_view_shows_a_port_wall_and_the_gaps_of_its_ports(monkeypatch, app, messages, tmp_path, drawing):
    window, preview = open_with_port_wall(monkeypatch, tmp_path)
    asked = []
    monkeypatch.setattr(window, "check_port_walls_for_preview", lambda: asked.append(1))
    app.processEvents()
    assert asked == []                                  # the 2D view asks for nothing
    preview.set_view_3d(True)
    view = preview.view3d
    assert "Port wall xmin" in view.keys()
    plane = np.array(view._parts["Port wall xmin"]["part"].quads[0])
    assert set(plane[:, 0]) == {0.0} and (plane[:, 1].min(), plane[:, 1].max()) == (-65.0, 65.0)

    def line_starts():
        """where the two lines and the two ground planes of TopMetal2 start, lowest y first"""
        outlines = view._parts["TopMetal2"]["part"].solids[0][0]
        return [float(points[:, 0].min()) for points in sorted(outlines, key=lambda points: points[:, 1].min())]

    # the wall was not checked: the lines are as drawn, and the check is asked for, once
    assert line_starts() == [0.0, 0.0, 0.0, 0.0]
    app.processEvents()
    preview._draw_simulation_box()
    app.processEvents()
    assert asked == [1]
    # the check: the gaps (here as deep as the ports are drawn) are cut into the two lines, not into the ground
    assert window.ports_tab.check_port_walls(ask=False), messages
    gap = window.ports_tab._port_wall_result["xmin"]["port_details"][0]["gap"]
    assert gap == 1.0 and line_starts() == [0.0, gap, gap, 0.0]
    sheet = np.array(view._parts[preview._port_keys[1]]["part"].quads[0])
    assert (sheet[:, 0].min(), sheet[:, 0].max()) == (0.0, gap) and view._parts[preview._port_keys[1]]["part"].heading
    assert len(view.actors(preview._port_keys[1])) == 4         # sheet, outline, arrow, label
    # the size of the ports, D, is for the 2D view only: nothing in 3D, and its row is not in the legend there
    assert "Port size D xmin" not in view.keys() and "size" not in preview._walls["xmin"]
    assert preview._size_rows["xmin"][0][0].isHidden() and not preview._plane_rows["xmin"][0][0].isHidden()
    preview.set_view_3d(False)
    assert not preview._size_rows["xmin"][0][0].isHidden()
    preview.set_view_3d(True)
    assert preview._size_rows["xmin"][0][0].isHidden() and preview.view3d is view

    preview._wall_rows["xmin"][1].setChecked(False)
    assert not any(actor.GetVisibility() for actor in view.actors("Port wall xmin"))
    assert all(actor.GetVisibility() for actor in view.actors("TopMetal2"))
    # the box drawn again with nothing new: the 3D view is not drawn again
    drawn, show_parts = [], view.show_parts
    monkeypatch.setattr(view, "show_parts", lambda *args, **kwargs: (drawn.append(1), show_parts(*args, **kwargs)))
    preview._draw_simulation_box()
    assert drawn == []

    # the side is no port wall any more: the layout as drawn, without the plane
    window.mesh_tab._take_port_walls([])
    preview._draw_simulation_box()
    assert drawn == [1] and "Port wall xmin" not in view.keys() and line_starts() == [0.0, 0.0, 0.0, 0.0]
    assert not messages
    close_both(window, preview)


def test_a_moved_port_wall_has_the_metal_that_the_model_adds(monkeypatch, app, messages, tmp_path, drawing):
    """the port is on the moved wall, and would hang in the air without the feed between the wall and the layout"""
    import gdstk
    from setupsim.layout_preview import LayoutPreviewWindow
    lib = gdstk.Library()
    cell = gdstk.Cell("line")
    lib.add(cell)
    for k, (y0, y1) in enumerate([(-15, -5), (5, 15)]):
        cell.add(gdstk.rectangle((0, y0), (20, y1), layer=134))
        cell.add(gdstk.rectangle((0, y0), (1, y1), layer=201 + k))
    cell.add(gdstk.rectangle((20, -40), (120, 40), layer=134))
    cell.add(gdstk.rectangle((0, -60), (120, 60), layer=8))
    lib.write_gds(str(tmp_path / "dev.gds"))
    window, _module = open_window(monkeypatch, str(tmp_path / "dev.gds"))
    window.mesh_tab.set_port_wall("xmin")
    window.ports_tab._port_wall_extension["xmin"] = 10.0
    monkeypatch.setattr(window, "open_box_sides_dialog", lambda: None)
    preview = LayoutPreviewWindow(window)
    window.layout_preview_window = preview
    preview.refresh()
    preview.set_view_3d(True)
    app.processEvents()                                 # the check that the view asked for
    assert window.ports_tab._port_wall_result["xmin"]["extension"] == 10.0, messages
    view = preview.view3d
    assert set(np.array(view._parts["Port wall xmin"]["part"].quads[0])[:, 0]) == {-10.0}
    sheet = np.array(view._parts[preview._port_keys[1]]["part"].quads[0])
    assert (sheet[:, 0].min(), sheet[:, 0].max()) == (-10.0, -9.0)
    # the lines from their gaps on the moved wall to the layout, uncut at the layout edge; the ground from the wall
    lines = view._parts["TopMetal2"]["part"].solids[0][0]
    assert sorted(float(points[:, 0].min()) for points in lines) == [-9.0, -9.0, 0.0, 0.0, 20.0]
    assert float(np.vstack(view._parts["Metal1"]["part"].solids[0][0])[:, 0].min()) == -10.0
    assert "moved 10 µm out" in preview._wall_rows["xmin"][0][0].toolTip()
    assert not messages
    close_both(window, preview)
