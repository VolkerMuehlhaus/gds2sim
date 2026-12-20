"""Port walls in openEMS models: what is cut and moved, the grid of the device and of its calibration lines, the files,
and one model that is solved (a line of 100 um over a plane, half a minute; skipped without openEMS)."""
import json
import os
import re

import numpy as np
import pytest

from gds2sim import simulators
from gds2sim.core.messages import ModelError
from gds2sim.mesh.grid import port_walls as grid
from gds2sim.mesh.grid.model import GridLines
from gds2sim.simulators.openems import calibration_lines, run as run_command
from small_model import M1, TM2, openems_inputs

openems = simulators.get("openems")
WALLS_X = ["PORTWALL", "PORTWALL", "PEC", "PEC", "PEC", "PEC"]
WALLS_Y = ["PEC", "PEC", "PORTWALL", "PORTWALL", "PEC", "PEC"]


def line (folder, axis="x", length=100, strips=((-5, 5),), gap=0, device=None, ports=None, plane=True, **settings):
    """Settings of one or more TopMetal2 lines over a Metal1 plane, from one port wall to the other"""
    from gds2sim.core import ports as core_ports
    from gds2sim.simulators.openems.util_gds_reader import all_polygons_list
    ports = ports or core_ports
    given = openems_inputs(folder, refined_cellsize=2, fstop=100e9, numfreq=101, Boundaries=WALLS_X if axis == "x" else WALLS_Y)
    layout = all_polygons_list()

    def add (u0, v0, u1, v1, layer):
        layout.add_rectangle(*((u0, v0, u1, v1) if axis == "x" else (v0, u0, v1, u1)), layer)

    if plane:
        add(0, -60, length, 60, M1)
    all_ports = ports.all_simulation_ports()
    for k, (v0, v1) in enumerate(strips):
        add(0, v0, length, v1, TM2)
        for far in (0, 1):
            number = k + 1 + far * len(strips)
            add(*((length - gap, v0, length, v1) if far else (0, v0, gap, v1)), 200 + number)
            all_ports.add_port(ports.simulation_port(number, 1, 50, 200 + number, "TopMetal2",
                                                     direction=("-" if far else "") + axis))
    if device:
        add(*device, TM2)
    return {**given, "allpolygons": layout, "simulation_ports": all_ports, **settings}


def lines_of (path, axis):
    with open(path, encoding="utf-8") as f:
        return np.array([float(x) for x in re.search(f"<{axis}Lines[^>]*>([^<]*)<", f.read())[1].split(",")])


@pytest.fixture
def installed ():
    pytest.importorskip("CSXCAD")
    pytest.importorskip("openEMS")


# --------------------------------------------------------------------------------------------------- reading a model

def test_the_settings_of_the_designer_stay_as_they_are(tmp_path):
    given = line(tmp_path, margin=30, air_around=10)
    polygons = len(given["allpolygons"].polygons)
    model = openems.read(given)
    assert given["Boundaries"] == WALLS_X and given["margin"] == 30 and len(given["allpolygons"].polygons) == polygons
    assert given["simulation_ports"].ports[1].direction == "-x"
    assert model.settings["Boundaries"] == ["PEC"] * 6
    assert model.settings["margin"] == [0, 0, 30, 30] and model.settings["air_around"] == [0, 0, 10, 10, 10, 10]
    metal = [p for p in model.allpolygons.polygons if p.layernum == TM2]
    assert (min(p.xmin for p in metal), max(p.xmax for p in metal)) == (2, 98)      # one cell of 2 um at each end
    # used again, with the same result
    assert openems.read(given).port_walls == model.port_walls


def test_ports_of_openems_scripts(tmp_path, installed):
    """Their sign is in a field of its own. The second port gets '-x' at the wall xmax, whatever the script says."""
    from gds2sim.simulators.openems import util_simulation_setup as setup
    model = openems.read(line(tmp_path, ports=setup))
    assert [port.direction for port in model.simulation_ports.ports] == ["x", "-x"]


def test_a_model_without_port_walls_has_nothing_of_it(tmp_path):
    given = openems_inputs(tmp_path)
    model = openems.read(given)
    assert model.port_walls is None
    assert model.allpolygons is given["allpolygons"] and model.simulation_ports is given["simulation_ports"]


def test_no_ground_at_the_wall_is_an_error(tmp_path):
    with pytest.raises(ModelError, match="no ground metal reaches the wall") as error:
        openems.read(line(tmp_path, plane=False))
    assert error.value.message.setting == "boundary"


@pytest.mark.parametrize("gap, cellsize, expected, note", [
    (0, 2, 2, False),           # set by the program: one cell
    (0, 1, 1, False),
    (0, 8, 2.954, False),       # not more than D / 10
    (0.5, 2, 2, True),          # drawn smaller than a cell
    (5, 2, 5, False)])          # drawn larger: as drawn
def test_gaps(tmp_path, gap, cellsize, expected, note):
    model = openems.read(line(tmp_path, gap=gap, refined_cellsize=cellsize))
    assert [p["gap"] for g in model.port_walls["groups"] for p in g["port_details"]] == pytest.approx([expected] * 2, abs=1e-3)
    assert any("instead of 0.5 as drawn" in message.text for message in model.messages) == note


def test_gaps_that_are_almost_the_same_become_the_same():
    def details (*gaps):
        return [{"portnumber": k, "gap": gap, "gap_origin": "drawing"} for k, gap in enumerate(gaps, 1)]
    walls = {"groups": [{"side": "xmin", "D": 50, "port_details": details(2, 3.1, 7)}], "notes": []}
    grid.fit_gaps(walls, 2)
    assert [p["gap"] for p in walls["groups"][0]["port_details"]] == [3.1, 3.1, 7]
    assert len(walls["notes"]) == 1 and "port 1 is 3.1 instead of 2" in walls["notes"][0]


# ------------------------------------------------------------------------------------------------------------ the grid

def test_cells_at_the_wall():
    near = grid.near_wall([2, 2], D=32, cellsize=1, max_cellsize=100, first_shape=None)
    assert near[:4].tolist() == [0, 1, 2, 3] and near[-1] <= 16
    cells = np.diff(near)
    assert np.all(cells[1:] / cells[:-1] <= 1.2501)
    # a shape close to the gap: the mesher's lines from there on
    assert grid.near_wall([2], 32, 1, 100, first_shape=2.5).tolist() == [0, 1, 2]
    assert grid.near_wall([1, 4], 32, 2, 100, None)[:4].tolist() == [0, 1, 2.5, 4]


@pytest.mark.parametrize("side, wall", [("xmin", -7.0), ("xmax", 120.0)])
def test_lines_of_the_mesher_behind_the_wall(side, wall):
    near = np.array([0, 2, 4, 6.5])
    mesher = grid.to_layout([0.4, 3, 5, 6.9, 9, 20, 60], side, wall)    # the wall was moved by 0.4
    u = grid.from_wall(grid.with_wall(mesher, side, wall, near), side, wall)
    np.testing.assert_allclose(u, [0, 2, 4, 6.5, 9, 20, 60], atol=1e-9)


@pytest.mark.parametrize("length", [70, 130.0, 131.7, 260])
def test_a_calibration_line_has_the_cells_of_the_device_at_both_ends(length):
    x = np.r_[0, 2, 4, 6.5, 9.6, 13.5, 18, 25, 40, 200]
    mesh = GridLines({"x": x, "y": np.linspace(-50, 50, 21), "z": np.linspace(0, 30, 11)})
    feed = grid.FeedGrid(mesh, {"side": "xmin", "wall": 0.0, "D": 32.5, "port_details": [{"gap": 2}]})
    assert feed.near.tolist() == [0, 2, 4, 6.5, 9.6, 13.5]
    along = feed.along(length, max_cellsize=50)
    np.testing.assert_allclose(along[:6], feed.near)
    np.testing.assert_allclose(along + along[::-1], length)         # symmetric
    cells = np.diff(along)
    assert cells.min() > 1.5 and cells.max() < 32.5 / 6 * 1.2
    assert np.all((cells[1:] / cells[:-1] < 1.6) & (cells[1:] / cells[:-1] > 1 / 1.6))


@pytest.mark.parametrize("axis", ["x", "y"])
def test_the_files_of_a_model(tmp_path, installed, axis):
    built = openems.build(openems.read(line(tmp_path, axis)))
    with open(built.files["port_information"], encoding="utf-8") as f:
        information = json.load(f)
    first, second = information["port_walls"]
    side = axis + "min"
    assert second["shared_with"] == side        # one pair of lines for both walls: same cross-section, same mesh
    assert calibration_lines.line_names(information) == [f"cal_{side}_L", f"cal_{side}_2L"]
    with open(built.files["run"], encoding="utf-8") as f:
        assert json.load(f)["calibration_lines"] == [f"cal_{side}_L", f"cal_{side}_2L"]
    device = built.files["model_1"]
    u = lines_of(device, axis.upper())
    assert u[0] == 0 and 2 in u and 98 in u and u[-1] == 100
    for name, length in ((f"cal_{side}_L", first["L"]), (f"cal_{side}_2L", 2 * first["L"])):
        folder = os.path.join(built.folder, name)
        assert sorted(os.listdir(folder)) == ["openems_run.json", "port_information.json", "sub-1"]
        own = os.path.join(folder, "sub-1", name + ".xml")
        x = lines_of(own, "X")
        assert x[-1] == pytest.approx(length)
        count = np.searchsorted(u, first["D"] / 2)
        np.testing.assert_allclose(x[:count], u[:count], atol=1e-9)
        np.testing.assert_allclose(lines_of(own, "Y"), lines_of(device, "Y" if axis == "x" else "X"), atol=1e-9)
        np.testing.assert_allclose(lines_of(own, "Z"), lines_of(device, "Z"), atol=1e-9)
    assert "cal_" not in json.dumps([step.arguments if hasattr(step, "arguments") else str(step)
                                     for step in openems.run_plan(built)])


def test_walls_with_another_mesh_have_lines_of_their_own(tmp_path, installed):
    """A shape 6 um from one wall changes the mesh there, but not the cross-section next to the line."""
    built = openems.build(openems.read(line(tmp_path, device=(91, 45, 94, 55))))
    with open(built.files["port_information"], encoding="utf-8") as f:
        assert len(calibration_lines.line_names(json.load(f))) == 4
    assert any("lines of its own" in message.text for message in built.messages)


def test_a_preview_has_no_calibration_lines(tmp_path, installed):
    built = openems.build(openems.read(line(tmp_path)), mesh=False)
    assert not [name for name in os.listdir(built.folder) if name.startswith("cal_")]


def test_a_wall_moved_by_less_than_the_gap(tmp_path, installed):
    """The gap then reaches into the layout, and the line is cut there."""
    model = openems.read(line(tmp_path, port_wall_extension={"xmin": 0.5}))
    metal = [p for p in model.allpolygons.polygons if p.layernum == TM2]
    assert min(p.xmin for p in metal) == pytest.approx(1.5)
    port = next(p for p in model.allpolygons.polygons if p.layernum == 201)
    assert (port.xmin, port.xmax) == pytest.approx((-0.5, 1.5))
    openems.build(model)


# ------------------------------------------------------------------------------------------------------------- the run

def test_progress_names_the_calibration_line():
    from gds2sim.simulators.base import Progress
    state = Progress()
    run_command.read_progress("openEMS: port 1 (2 of 6), ends when the port signals are over, calibration line cal_xmin_2L", state)
    assert state.port == (2, 6) and state.phase == "calibration line cal_xmin_2L, port 1: starting"
    run_command.read_progress("The port signals are over after 85.3 ps, stopping openEMS", state)
    assert state.phase == "calibration line cal_xmin_2L, port 1: port signals are over"
    run_command.read_progress("FDTD simulation size: 38x63x43 --> 104139 FDTD cells", state)
    assert state.text().endswith(" · simulation 2/6 · 104,139 cells")
    # the model: "port 6/6" would be wrong for two ports, and it has another number of cells
    run_command.read_progress("openEMS: port 2 (6 of 6), ends when the port signals are over", state)
    assert state.text() == "port 2 excited: starting · simulation 6/6"


def test_when_port_signals_are_over():
    t = np.arange(400) * 1.25e-12
    pulse = np.exp(-((t - 30e-12) / 8e-12) ** 2) * np.cos(2 * np.pi * 50e9 * (t - 30e-12))
    ring = np.where(t > 30e-12, np.exp(-(t - 30e-12) / 25e-12) * np.sin(2 * np.pi * 60e9 * t), 0)

    def over (n, ringing, rest=0.0):
        u1, u2 = pulse + ringing * ring, 0.4 * pulse + ringing * ring + rest
        signals = {(1, "u"): (t, u1), (1, "i"): (t, u1 / 60), (2, "u"): (t, u2), (2, "i"): (t, u2 / 60)}
        return run_command.signals_are_over(signals, n, t, pulse, 1, {1: 50, 2: 50})

    assert over(100, 0) and not over(30, 0)
    assert not over(100, 0.1) and over(400, 0.1)        # a resonance: later
    assert not over(400, 0, rest=1e-3)                  # something stays
    assert over(400, 0, rest=1e-7)
    assert not over(400, 0, rest=8e-5)
    slow = np.where(t > 30e-12, 0.01 * np.exp(-(t - 30e-12) / 75e-12), 0)       # a capacitor is being charged
    assert not over(300, 0, rest=slow)


def test_a_simulation_that_is_not_stable_is_seen():
    t = np.arange(400) * 1.25e-12
    pulse = np.exp(-((t - 30e-12) / 8e-12) ** 2) * np.cos(2 * np.pi * 50e9 * (t - 30e-12))

    def unstable (u):
        return run_command.is_unstable({(1, "u"): (t, u), (1, "i"): (t, u / 60)}, len(t), t, pulse)

    assert not unstable(pulse)
    assert not unstable(pulse + 0.5 * np.sin(2 * np.pi * 60e9 * t) * (t > 30e-12))      # a resonance that stays
    assert unstable(pulse + 1e-6 * np.exp(t / 20e-12))
    assert unstable(np.where(t > 400e-12, np.inf, pulse))


@pytest.fixture(scope="module")
def solved (tmp_path_factory):
    pytest.importorskip("CSXCAD")
    pytest.importorskip("openEMS")
    given = line(tmp_path_factory.mktemp("port_walls"), refined_cellsize=3, numfreq=51)
    built = openems.build(openems.read(given))
    assert run_command.solve(built.folder) == 0
    return built


def test_the_calibrated_line_is_the_line_of_the_standards(solved):
    """The device is a line like the calibration lines, but with another length: its de-embedded S-parameters must be
    those of the line that the calibration finds."""
    from gds2sim.results import port_calibration as calibration, read_touchstone
    with open(os.path.join(solved.folder, "port_information.json"), encoding="utf-8") as f:
        information = json.load(f)
    raw = read_touchstone(os.path.join(solved.folder, "line.s2p"))
    result = read_touchstone(os.path.join(solved.folder, "line_deembedded.s2p"))
    f = np.asarray(result.frequencies)
    group, cal = calibration_lines.calibrate(information, solved.folder, f, 0, 100e9)[0]
    A = calibration._interp_per_omega(cal["f"], cal["A"], f)
    expected = calibration.t2s(calibration.line_section(A, 100))
    use = f >= 2e9
    assert np.abs(np.asarray(raw.s) - expected)[use].max() > 0.015
    assert np.abs(np.asarray(result.s) - expected)[use].max() < 0.0015
    with open(os.path.join(solved.folder, "line_deembedding.json"), encoding="utf-8") as file:
        record = json.load(file)
    assert record["ports"][0] == "port 1: calibrated at port wall xmin, reference plane at the wall"
    wall = record["port_walls"][0]
    assert 0.2 < wall["port_C_fF"][-1][0][0] < 10 and 50 < wall["line"][0]["Z0_ohm"][-1] < 65
    assert wall["calibration_doubtful"] == []


def test_combine_writes_the_calibrated_file_again(solved, capsys):
    path = os.path.join(solved.folder, "line_deembedded.s2p")
    with open(path, encoding="utf-8") as f:
        before = f.read()
    assert before.startswith("! port 1: calibrated at port wall xmin")
    os.remove(path)
    assert run_command.solve(solved.folder, only_combine=True) == 0
    with open(path, encoding="utf-8") as f:
        assert f.read() == before
    # without the results of a calibration line there is only the raw file
    mark = os.path.join(solved.folder, "cal_xmin_L", "sub-1", run_command.HASH_FILE)
    with open(mark, "w") as f:
        f.write("another model")
    capsys.readouterr()
    assert run_command.solve(solved.folder, only_combine=True) == 0
    assert "cal_xmin_L: the results of port 1 are of an earlier version" in capsys.readouterr().out
    assert os.path.exists(os.path.join(solved.folder, "line.s2p")) and not os.path.exists(path)
