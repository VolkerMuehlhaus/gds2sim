"""The preview of a MoM 2.5D model: the solver meshes the conductors without solving (the mesh mode of the runner),
and mesh_file.py makes a file of it that gmsh shows. Without mom25d and without a window, except the last test: it
runs only where GDS2SIM_TEST_MOM25D_PYTHON names the python of a mom25d environment."""
import json
import os
import sys
import types

import numpy as np
import pytest

from gds2sim import simulators
from gds2sim.core.messages import ModelError
from gds2sim.scripting import util_simulation_setup as simulation_setup
from gds2sim.simulators.base import GMSH_WINDOW
from gds2sim.simulators.mom25d import mesh_file, run, runner, this_computer

from test_mom25d import line, number, via, with_a_gap

UM = 1e-6


def a_mesh():
    """A mesh as mom25d returns it, with what the preview reads of it (runner.MESH): a strip of two cells on the
    two sheets of "Top", one cell of a plane "Low" below, a via between the two, a joint of the sheets, and a
    barrel to the ground that is port 1."""
    strip = [[0, 0], [10, 0], [20, 0], [0, 4], [10, 4], [20, 4]]
    nodes = np.array(strip + strip + [[0, 0], [20, 0], [0, 4]], float) * UM
    cells = [[0, 1, 4], [0, 4, 3], [1, 2, 5], [1, 5, 4]]       # two quadrilaterals as four triangles
    tris = np.array(cells + [[p + 6 for p in cell] for cell in cells] + [[12, 13, 14]])
    barrel = types.SimpleNamespace
    mesh = types.SimpleNamespace(
        nodes=nodes, tris=tris, tri_layer=np.array([0] * 4 + [1] * 4 + [2]), layer_names=["Top.0", "Top.1", "Low.0"],
        cell=np.array([0, 0, 1, 1, 2, 2, 3, 3, 4]), n_unknowns=11,
        vias=[barrel(xy=(5 * UM, 2 * UM), drill=1 * UM, top="Top.1", bottom="Low.0"),
              barrel(xy=(15 * UM, 2 * UM), drill=1 * UM, top="Top.1", bottom="Top.0"),
              barrel(xy=(1 * UM, 1 * UM), drill=2 * UM, top="Low.0", bottom="gnd")],
        via_segments=[{"via": 0}, {"via": 1}, {"via": 2}],
        sources=[types.SimpleNamespace(name="P1", segments=[2])])
    metal = types.SimpleNamespace
    structure = types.SimpleNamespace(metals={
        "Top": metal(levels=["Top.0", "Top.1"], heights=[10 * UM, 12 * UM]),
        "Low": metal(levels=["Low.0"], heights=[5 * UM]),
        "Unused": metal(levels=["Unused.0"], heights=[1 * UM])})
    return structure, mesh


def a_record():
    return {"format": mesh_file.FORMAT, "name": "strip", "cells": 5, "unknowns": 11, **runner.mesh_data(*a_mesh())}


# ------------------------------------------------------------------------------------------------- the mesh record

def test_the_runner_writes_the_mesh_as_plain_data():
    record = runner.mesh_data(*a_mesh())
    json.dumps(record)      # plain data
    assert len(record["points"]) == 15 and record["points"][1] == pytest.approx([10 * UM, 0])
    sheets = record["sheets"]
    assert [(sheet["name"], sheet["metal"], sheet["sheet"], sheet["of"]) for sheet in sheets] == [
        ("Low.0", "Low", 1, 1), ("Top.0", "Top", 1, 2), ("Top.1", "Top", 2, 2)], "from bottom to top"
    assert [sheet["z"] for sheet in sheets] == pytest.approx([5 * UM, 10 * UM, 12 * UM])
    assert sheets[2]["triangles"][0] == [6, 7, 10] and sheets[2]["cells"] == [2, 2, 3, 3]
    assert [(barrel["lower"], barrel["upper"]) for barrel in record["barrels"]] == [
        ("Low", "Top"), ("Top", "Top"), ("GROUND", "Low")]
    assert record["barrels"][0]["z_lower"] == pytest.approx(5 * UM)
    assert record["barrels"][2]["z_lower"] == 0 and record["barrels"][2]["x"] == pytest.approx(1 * UM)
    assert record["ports"] == {"P1": [2]}


def test_a_mesh_of_another_mom25d_is_noticed():
    structure, mesh = a_mesh()
    del mesh.cell
    with pytest.raises(AttributeError):
        runner.mesh_data(structure, mesh)
    structure, mesh = a_mesh()
    mesh.layer_names[0] = "TopSheet0"       # sheets named differently than the metals say
    with pytest.raises(LookupError):
        runner.mesh_data(structure, mesh)
    structure, mesh = a_mesh()
    mesh.nodes = np.zeros((15, 3))
    with pytest.raises(ValueError):
        runner.mesh_data(structure, mesh)
    # which barrels are a port is only a name in the picture: without it, the rest is still there
    structure, mesh = a_mesh()
    del mesh.sources
    assert runner.mesh_data(structure, mesh)["ports"] == {}


def test_the_runner_says_that_a_mesh_cant_be_shown(tmp_path, monkeypatch, capsys):
    """The mesh mode with a mom25d whose mesh has no cells: exit code for another interface, and the message"""
    structure, mesh = a_mesh()
    del mesh.tri_layer
    data = {"name": "strip", "metals": [], "ports": [], "solve": {"edge_cell": 2 * UM, "cell": 6 * UM}}
    monkeypatch.setattr(runner, "start", lambda path: (data, None, {"version": "0"}))
    monkeypatch.setattr(runner, "make_mesh", lambda skeleton, data: (structure, mesh))
    target = str(tmp_path / "mesh.json")
    assert runner.main(["model.json", "--mesh", target]) == runner.OTHER_INTERFACE
    out = capsys.readouterr().out
    assert "ERROR: the mesh of this mom25d can't be read for the preview (AttributeError" in out
    assert "The model can be solved all the same." in out and not os.path.exists(target)

    monkeypatch.setattr(runner, "make_mesh", lambda skeleton, data: a_mesh())
    assert runner.main(["model.json", "--mesh", target]) == 0
    assert "Mesh: 5 cells, 11 unknowns" in capsys.readouterr().out
    record = mesh_file.read(target)
    assert record["format"] == runner.MESH_FORMAT == mesh_file.FORMAT
    assert (record["name"], record["cells"], record["unknowns"]) == ("strip", 5, 11)
    assert record["edge_cell"] == 2 * UM and record["warnings"] == []


# ------------------------------------------------------------------------------------------------ the file for gmsh

def test_two_triangles_of_a_cell_are_one_quadrilateral():
    sheet = {"triangles": [[0, 1, 4], [0, 4, 3], [1, 2, 5], [7, 8, 9]], "cells": [0, 0, 1, 2]}
    assert mesh_file.cells(sheet) == [[1, 4, 3, 0], [1, 2, 5], [7, 8, 9]]
    # two triangles of one cell that only share a point stay triangles
    assert mesh_file.cells({"triangles": [[0, 1, 2], [2, 3, 4]], "cells": [0, 0]}) == [[0, 1, 2], [2, 3, 4]]


def test_the_picture_has_a_group_for_each_sheet_via_layer_and_port():
    model = {"vias": [{"name": "Via1", "lower": "Low", "upper": "Top"}],
             "ports": [{"number": 1, "plus": "Low", "minus": "GROUND", "line": [[0, 0], [0, 4 * UM]],
                        "minus_line": None},
                       {"number": 2, "plus": "Top", "minus": "Top", "line": [[18 * UM, 0], [18 * UM, 4 * UM]],
                        "minus_line": [[20 * UM, 0], [20 * UM, 4 * UM]]}]}
    points, groups = mesh_file.describe(a_record(), model)
    assert [(name, kind, len(elements)) for name, kind, elements, _ in groups] == [
        ("Low", mesh_file.TRIANGLE, 1), ("Top, sheet 1 of 2", mesh_file.QUADRILATERAL, 2),
        ("Top, sheet 2 of 2", mesh_file.QUADRILATERAL, 2), ("Via1", mesh_file.LINE, 1),
        ("Top, joints of its sheets", mesh_file.LINE, 1), ("Port 1", mesh_file.LINE, 1),
        ("Port 2", mesh_file.LINE, 2)]
    # in um, each point at the height of its sheet
    low, first, second = (groups[k][2] for k in (0, 1, 2))
    assert {points[p][2] for p in low[0]} == {5.0} and {points[p][2] for p in first[0]} == {10.0}
    assert sorted(points[p][:2] for p in second[1]) == [(10.0, 0.0), (10.0, 4.0), (20.0, 0.0), (20.0, 4.0)]
    # a via from the lowest sheet of the lower metal to the highest of the upper one; the port in the plane on top
    via_line, port_1, port_2 = groups[3][2][0], groups[5][2][0], groups[6][2]
    assert [points[p] for p in via_line] == [(5.0, 2.0, 5.0), (5.0, 2.0, 12.0)]
    assert [points[p] for p in port_1] == [(1.0, 1.0, 0.0), (1.0, 1.0, 5.0)]
    assert [points[p] for p in port_2[1]] == [(20.0, 0.0, 12.0), (20.0, 4.0, 12.0)]

    # without the model file: vias by their metals, no port within a layer
    names = [group[0] for group in mesh_file.describe(a_record())[1]]
    assert "Vertical current, Low to Top" in names and "Port 1" in names and "Port 2" not in names


def two_strips():
    """A record with one sheet of two strips that touch: the solver makes its sheets wider than the metal, so two
    conductors with a narrow gap between them can lie against each other, or overlap."""
    points = [[0, 0], [10, 0], [10, 2], [0, 2], [0, 2], [10, 2], [10, 4], [0, 4], [4, 6]]
    triangles = [[0, 1, 2], [0, 2, 3], [4, 5, 6], [4, 6, 7], [6, 7, 8]]
    return {"format": mesh_file.FORMAT, "name": "strips", "points": [[x * UM, y * UM] for x, y in points],
            "barrels": [], "sheets": [{"name": "Top", "metal": "Top", "sheet": 1, "of": 1, "z": 3 * UM,
                                       "triangles": triangles, "cells": [0, 0, 1, 1, 2]}]}


def test_each_conductor_of_a_metal_has_its_own_colour(tmp_path):
    """Conductors are what the cells connect, not what lies side by side. gmsh colours by entity, so each conductor
    of a sheet is an entity, and the sheet stays one group in the list of gmsh. A conductor has one colour on all
    sheets of its metal: gmsh takes the colour from the number of the entity modulo 20."""
    record = two_strips()
    assert mesh_file.conductors(record["sheets"][0]) == {0: 1, 1: 1, 2: 1, 3: 1, 4: 2, 5: 2, 6: 2, 7: 2, 8: 2}
    points, groups = mesh_file.describe(record)
    assert [(name, kind, len(elements), conductor) for name, kind, elements, conductor in groups] == [
        ("Top", mesh_file.QUADRILATERAL, 1, ("Top", 1)), ("Top", mesh_file.QUADRILATERAL, 1, ("Top", 2)),
        ("Top", mesh_file.TRIANGLE, 1, ("Top", 2))]
    assert mesh_file.VIEW["Mesh.ColorCarousel"] == 1 and mesh_file.COLOURS == 20, "by entity"

    def groups_and_entities(path):
        with open(path, encoding="utf-8") as f:
            lines = f.read().split("\n")
        elements = [line.split() for line in lines[lines.index("$Elements") + 2:lines.index("$EndElements")]]
        return [(int(line[3]), int(line[4])) for line in elements]

    path = str(tmp_path / "strips.msh")
    assert mesh_file.write(record, path) == ["Top"]
    assert groups_and_entities(path) == [(1, 1), (1, 2), (1, 2)]

    # two sheets of one metal and a sheet of another: the strips keep their colours on the second sheet
    def sheet(name, metal, number, of, first):
        return {"name": name, "metal": metal, "sheet": number, "of": of, "z": number * UM, "cells": [0, 0, 1, 1, 2],
                "triangles": [[point + first for point in triangle] for triangle in record["sheets"][0]["triangles"]]}

    stacked = {**record, "points": record["points"] * 3,
               "sheets": [sheet("Low", "Low", 1, 1, 0), sheet("Top.0", "Top", 1, 2, 9), sheet("Top.1", "Top", 2, 2, 18)]}
    path = str(tmp_path / "stacked.msh")
    assert mesh_file.write(stacked, path) == ["Low", "Top, sheet 1 of 2", "Top, sheet 2 of 2"]
    found = groups_and_entities(path)
    assert found == [(1, 1), (1, 2), (1, 2), (2, 3), (2, 4), (2, 4), (3, 23), (3, 24), (3, 24)]
    assert len({entity for _, entity in found}) == 6, "an entity for each conductor of each sheet"

    gmsh = pytest.importorskip("gmsh")
    gmsh.initialize()
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.open(path)
        surfaces = gmsh.model.getEntities(2)
        groups = [gmsh.model.getPhysicalName(*group) for group in gmsh.model.getPhysicalGroups()]
    finally:
        gmsh.finalize()
    assert len(surfaces) == 6 and groups == ["Low", "Top, sheet 1 of 2", "Top, sheet 2 of 2"]


def test_gmsh_reads_the_file(tmp_path):
    gmsh = pytest.importorskip("gmsh")
    path = str(tmp_path / "strip.msh")
    names = mesh_file.write(a_record(), path, {"vias": [{"name": "Via1", "lower": "Low", "upper": "Top"}]})
    assert names == ["Low", "Top, sheet 1 of 2", "Top, sheet 2 of 2", "Via1", "Top, joints of its sheets", "Port 1"]
    gmsh.initialize()
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.open(path)
        found = {gmsh.model.getPhysicalName(dimension, tag): dimension
                 for dimension, tag in gmsh.model.getPhysicalGroups()}
        kinds, tags, _ = gmsh.model.mesh.getElements()
        count = {int(kind): len(of_kind) for kind, of_kind in zip(kinds, tags)}
        low, high = gmsh.model.getBoundingBox(-1, -1)[:3], gmsh.model.getBoundingBox(-1, -1)[3:]
    finally:
        gmsh.finalize()
    assert found == {"Low": 2, "Top, sheet 1 of 2": 2, "Top, sheet 2 of 2": 2, "Via1": 1,
                     "Top, joints of its sheets": 1, "Port 1": 1}
    assert count == {mesh_file.LINE: 3, mesh_file.TRIANGLE: 1, mesh_file.QUADRILATERAL: 4}
    assert low == pytest.approx((0, 0, 0), abs=1e-6) and high == pytest.approx((20, 4, 12), abs=1e-6), "in um"


def test_a_file_that_is_no_mesh_record_is_refused(tmp_path):
    path = tmp_path / "mom25d_mesh.json"
    for text in ("{}", json.dumps({"format": 99}), "no JSON", json.dumps({"format": 1, "points": []})):
        path.write_text(text)
        with pytest.raises(ModelError, match="is not a mesh of a MoM 2.5D model that this version can read"):
            mesh_file.read(str(path))
    with pytest.raises(ModelError, match="is not what this version reads"):
        mesh_file.describe({"sheets": [{"z": 0, "triangles": [[0, 1, 2]], "cells": [0]}], "points": [], "barrels": []})


# ------------------------------------------------------------------------------------- the preview of the simulator

def runner_that_writes(record):
    """In place of the start of the runner: writes the mesh record as the mesh mode does"""
    started = []

    def start(python, folder, *more):
        started.append(more)
        if more:
            with open(os.path.join(folder, more[1]), "w", encoding="utf-8") as f:
                json.dump({**record, "name": "line"}, f)
        return 0

    start.started = started
    return start


def test_the_simulator_shows_the_conductor_mesh_in_gmsh():
    simulator = simulators.get("mom25d")
    assert simulator.viewer == "gmsh" and simulator.preview_shows == "conductor mesh"
    assert simulator.preview_needs_solver and not simulators.get("palace").preview_needs_solver


def test_the_viewer_command_makes_the_mesh_when_the_folder_has_none(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv(this_computer.CHOICE_ENV, str(tmp_path / "mom25d.json"))
    simulator = simulators.get("mom25d")
    with pytest.raises(ModelError, match="has no model of this simulator"):
        simulator.viewer_command(str(tmp_path))
    built = simulator.build(simulator.read(line(tmp_path)))
    with pytest.raises(ModelError, match="the Python environment of mom25d is not known on this computer"):
        simulator.viewer_command(built.folder)
    assert simulator.preview_numbers(built.folder) == ""

    this_computer.store(python=sys.executable)
    start = runner_that_writes(a_record())
    monkeypatch.setattr(run, "_start_runner", start)
    command = simulator.viewer_command(built.folder)
    mesh = os.path.join(built.folder, "line.msh")
    assert command[:3] == [sys.executable, "-c", GMSH_WINDOW] and command[-1] == mesh and os.path.isfile(mesh)
    assert command[3:-1] == mesh_file.view_arguments() and "Mesh.SurfaceFaces" in command
    assert start.started == [("--mesh", run.MESH_RECORD)]
    assert run.MESH_WRITTEN_LINE + mesh in capsys.readouterr().out
    assert simulator.preview_numbers(built.folder) == "5 cells, 11 unknowns"
    # the mesh of this model is there: not made again, also after the same model was built again (each Start does)
    assert simulator.viewer_command(built.folder) == command and len(start.started) == 1
    simulator.build(simulator.read(line(tmp_path)))
    assert simulator.preview_numbers(built.folder) == "5 cells, 11 unknowns"
    assert simulator.viewer_command(built.folder) == command and len(start.started) == 1
    # the results of a run are other files
    assert simulator.earlier_results(built.folder) == [] and len(run.mesh_files(built.folder)) == 2
    # another model in the folder: the mesh is not its mesh
    simulator.build(simulator.read(line(tmp_path, refined_cellsize=3)))
    assert run.current_mesh(built.folder) is None and simulator.preview_numbers(built.folder) == ""
    assert simulator.viewer_command(built.folder) == command and len(start.started) == 2
    assert simulator.preview_numbers(built.folder) == "5 cells, 11 unknowns"


def test_a_model_that_the_solver_refuses_has_no_mesh(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv(this_computer.CHOICE_ENV, str(tmp_path / "mom25d.json"))
    this_computer.store(python=sys.executable)
    simulator = simulators.get("mom25d")
    built = simulator.build(simulator.read(line(tmp_path)))
    monkeypatch.setattr(run, "_start_runner", lambda python, folder, *more: runner.REFUSED)
    with pytest.raises(ModelError, match="the solver made no mesh of this model"):
        run.mesh_for_preview(built.folder)
    assert run.main(["--mesh", built.folder]) == 1
    assert "ERROR: the solver made no mesh of this model" in capsys.readouterr().out
    assert run.main([built.folder, "--mesh", "more"]) == 1 and "python -m" in capsys.readouterr().out


def test_a_script_with_preview_only_gets_the_preview(tmp_path, monkeypatch):
    """create_mom25d() shows the preview for preview_only, and only writes the model file with no_gui"""
    simulator = simulators.get("mom25d")
    shown = []
    monkeypatch.setattr(type(simulator), "preview",
                        lambda self, model, excite_ports=None: shown.append(model.model_basename)
                        or self.build(model, excite_ports, mesh=False))
    settings = line(tmp_path, preview_only=True, no_gui=False)
    name, folder = simulation_setup.create_mom25d([1, 2], settings)
    assert shown == ["line"] and os.path.isfile(name)
    settings = line(tmp_path, preview_only=True, no_gui=True)
    simulation_setup.create_mom25d([1, 2], settings)
    settings = line(tmp_path)
    simulation_setup.create_mom25d([1, 2], settings)
    assert shown == ["line"], "no window without preview_only, and none with no_gui"


def test_the_preview_ends_without_a_window_where_there_is_no_screen(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv(this_computer.CHOICE_ENV, str(tmp_path / "mom25d.json"))
    this_computer.store(python=sys.executable)
    monkeypatch.setattr(run, "_start_runner", runner_that_writes(a_record()))
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    simulator = simulators.get("mom25d")
    built = simulator.preview(simulator.read(line(tmp_path)))
    assert built.files["mesh"].endswith("line.msh") and os.path.isfile(built.files["mesh"])
    assert "No display found: the mesh file is written, without the gmsh window." in capsys.readouterr().out
    # again, for the same model: its mesh is there
    simulator.preview(simulator.read(line(tmp_path)))
    assert "Mesh: 5 cells, 11 unknowns, as in the last preview of this model." in capsys.readouterr().out


def test_a_preview_with_the_mesh_of_the_last_one_repeats_its_warnings(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv(this_computer.CHOICE_ENV, str(tmp_path / "mom25d.json"))
    this_computer.store(python=sys.executable)
    told = ["WARNING: Top: a gap of 0.2 um at (1.00, 2.00) um is too narrow for this solver.",
            "Note: Top: a gap of 1 um is narrower than the metal is thick.", "cells up to 300 um long"]
    monkeypatch.setattr(run, "_start_runner", runner_that_writes({**a_record(), "warnings": told}))
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    simulator = simulators.get("mom25d")
    simulator.preview(simulator.read(line(tmp_path)))
    capsys.readouterr()         # the runner itself says them the first time
    simulator.preview(simulator.read(line(tmp_path)))
    out = capsys.readouterr().out.splitlines()
    start = out.index("Mesh: 5 cells, 11 unknowns, as in the last preview of this model.")
    assert out[start + 1:start + 4] == [told[0], told[1], "WARNING: mom25d: cells up to 300 um long"]


# ----------------------------------------------------------------------------------------------------- with mom25d

def test_the_solver_meshes_a_model_for_the_preview(tmp_path, monkeypatch, capfd):
    """The line with a gap, over a plane on TopMetal1, with a via between the two: port 1 between the two metals,
    port 2 in the gap. The mesh has the cells and unknowns that a run of the same model reports."""
    python = os.environ.get("GDS2SIM_TEST_MOM25D_PYTHON")
    if not python:
        pytest.skip("GDS2SIM_TEST_MOM25D_PYTHON doesn't name the python of a mom25d environment")
    monkeypatch.setenv(this_computer.CHOICE_ENV, str(tmp_path / "mom25d.json"))
    this_computer.store(python=python)
    simulator = simulators.get("mom25d")
    settings = with_a_gap(line(tmp_path, plane="TopMetal1", fstart=0.05e9, fstop=5e9, numfreq=3,
                               refined_cellsize=2.5, inner_cellsize=10, thick_metal_sheets=4))
    settings["simulation_ports"].ports[0] = via(1, 201, lower="TopMetal1")
    settings["allpolygons"].add_rectangle(180, -8, 198, 8, number(settings, "TopVia2"))
    built = simulator.build(simulator.read(settings))
    path = run.mesh_for_preview(built.folder)
    log = capfd.readouterr().out
    assert "WARNING" not in log and "ERROR" not in log, log
    record = mesh_file.read(os.path.join(built.folder, run.MESH_RECORD))
    assert f"Mesh: {record['cells']} cells, {record['unknowns']} unknowns" in log
    assert simulator.preview_numbers(built.folder) == f"{record['cells']} cells, {record['unknowns']} unknowns"
    assert [(sheet["metal"], sheet["sheet"], sheet["of"]) for sheet in record["sheets"]] == [
        ("TopMetal1", n, 4) for n in (1, 2, 3, 4)] + [("TopMetal2", n, 4) for n in (1, 2, 3, 4)]
    heights = [sheet["z"] for sheet in record["sheets"]]
    assert heights == sorted(heights) and len(set(heights)) == 8
    assert sum(len(set(sheet["cells"])) for sheet in record["sheets"]) == record["cells"]
    assert record["ports"].keys() == {"P1"} and record["warnings"] == []

    with open(os.path.join(built.folder, run.MODEL_FILE), encoding="utf-8") as f:
        model = json.load(f)
    points, groups = mesh_file.describe(record, model)
    names = {group[0] for group in groups}
    assert {"TopMetal2, sheet 4 of 4", "TopMetal1, sheet 1 of 4", "TopVia2", "TopMetal2, joints of its sheets",
            "Port 1", "Port 2"} <= names
    assert sum(len(elements) for _, kind, elements, _ in groups if kind != mesh_file.LINE) == record["cells"]
    # the mesh covers the layout: the line and the plane, in um
    xs, ys = [point[0] for point in points], [point[1] for point in points]
    assert min(xs) == pytest.approx(-20, abs=0.5) and max(xs) == pytest.approx(220, abs=0.5)
    assert min(ys) == pytest.approx(-40, abs=0.5) and max(ys) == pytest.approx(40, abs=0.5)
    assert os.path.isfile(path) and path == os.path.join(built.folder, "line.msh")

    # a run of the same model reports the same mesh
    assert run.solve(built.folder) == 0
    assert f"Mesh: {record['cells']} cells, {record['unknowns']} unknowns" in capfd.readouterr().out
    assert os.path.isfile(path), "the mesh of the preview stays"


def test_the_solver_gives_narrow_conductors_a_single_cell(tmp_path, monkeypatch, capfd):
    """What the note about single cells says of mom25d: a conductor gets edge cells if it is at least two of them
    wide, and never below runner.EDGE_CELLS_FROM. Three strips beside the line, 3, 1.29 and 1.31 um wide, and far
    from each other: at a narrow gap mom25d makes the edge cells smaller."""
    python = os.environ.get("GDS2SIM_TEST_MOM25D_PYTHON")
    if not python:
        pytest.skip("GDS2SIM_TEST_MOM25D_PYTHON doesn't name the python of a mom25d environment")
    monkeypatch.setenv(this_computer.CHOICE_ENV, str(tmp_path / "mom25d.json"))
    this_computer.store(python=python)
    simulator = simulators.get("mom25d")
    assert runner.EDGE_CELLS_FROM == 1.3
    strips = {3: 50, 1.29: 90, 1.31: 130}       # width: y of its lower edge

    def single(edge):
        """The log of the mesh, and for each strip the number of its cells that reach across it"""
        settings = line(tmp_path / f"{edge:g}", fstart=1e9, fstop=5e9, numfreq=2, refined_cellsize=edge)
        for width, y in strips.items():
            settings["allpolygons"].add_rectangle(0, y, 200, y + width, number(settings, "TopMetal2"))
        built = simulator.build(simulator.read(settings))
        run.mesh_for_preview(built.folder)
        record = mesh_file.read(os.path.join(built.folder, run.MESH_RECORD))
        sheet = next(sheet for sheet in record["sheets"] if sheet["metal"] == "TopMetal2" and sheet["sheet"] == 1)
        _, centres, _ = runner.single_cells(record["points"], sheet["triangles"], sheet["cells"])
        found = {width: int(np.sum((centres[:, 1] > y * UM) & (centres[:, 1] < (y + width) * UM)))
                 for width, y in strips.items()}
        return capfd.readouterr().out, found, record

    log, found, record = single(1.6)
    assert found[3] > 0 and found[1.29] > 0 and found[1.31] > 0
    (note,) = [text for text in log.splitlines() if "single cell" in text]
    assert note.startswith("Note: conductors with a single cell across: TopMetal2 1.31 to 3 um wide, e.g. at (")
    assert note.endswith("with a mesh size at the edges of 0.655 um or less (it is 1.6 um).")
    assert record["warnings"] == [note]
    log, found, _ = single(1.5)
    assert found[3] == 0 and found[1.31] > 0, "3 um is two edge cells of 1.5 um"
    assert "TopMetal2 1.31 um wide" in log
    log, found, _ = single(0.65)
    assert found == {3: 0, 1.29: found[1.29], 1.31: 0} and found[1.29] > 0
    assert "single cell" not in log, "below 1.3 um a smaller mesh size changes nothing"
