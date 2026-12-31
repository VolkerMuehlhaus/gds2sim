"""The tools of the server, called as functions: each one passes on what the library says.

Run: python -m pytest mcp_server/tests
"""
import json
import os
import re
import sys
import time

import pytest

import gds2sim
import gds2sim_mcp
from gds2sim import run
from gds2sim.core import settings as settings_description
from gds2sim_mcp import tools
from gds2sim_mcp.tools import ToolProblem

# a model script as setupSim writes it, with a layout drawn in the script: a line over a plane, a via port at each end
SCRIPT = """
import os
from gds2sim.palace import *

settings = {}
settings['SubstrateFile'] = 'SG13G2_FEM_FDTD_300um.xml'
settings['unit'] = 1e-6
settings['margin'] = 50
settings['air_around'] = 50
settings['refined_cellsize'] = 5
settings['meshsize_max'] = 70
settings['fstart'] = 0
settings['fstop'] = 50e9
settings['fstep'] = 10e9
settings['no_gui'] = True
EXTRA

materials_list, dielectrics_list, metals_list = stackup_reader.read_substrate(
    utilities.get_stackup_path(settings['SubstrateFile']))
allpolygons = gds_reader.all_polygons_list()
allpolygons.add_rectangle(0, -10, 200, 10, 134)
allpolygons.add_rectangle(-20, -40, 220, 40, 8)
allpolygons.add_rectangle(0, -10, 0, 10, 201)
allpolygons.add_rectangle(200, -10, 200, 10, 202)
LINES
simulation_ports = simulation_setup.all_simulation_ports()
for number in (1, 2):
    simulation_ports.add_port(simulation_setup.simulation_port(portnumber=number, voltage=1, port_Z0=50,
        source_layernum=200 + number, from_layername='Metal1', to_layername='TopMetal2', direction='z'))
settings.update(simulation_ports=simulation_ports, materials_list=materials_list, dielectrics_list=dielectrics_list,
                metals_list=metals_list, allpolygons=allpolygons, model_basename='line',
                sim_path=os.path.join(os.path.dirname(os.path.abspath(__file__)), 'palace_model', 'line_data'))
BUILD
"""
COUPLED = "allpolygons.add_rectangle(0, 30, 200, 34, 134)\nallpolygons.add_rectangle(0, 36, 200, 40, 134)\n"


def script(tmp_path, build="simulation_setup.create_palace(simulation_ports.all_active_excitations(), settings)",
           lines="", extra=""):
    path = tmp_path / "line.py"
    path.write_text(SCRIPT.replace("BUILD", build).replace("LINES", lines).replace("EXTRA", extra), encoding="utf-8")
    return str(path)


def model_folder(tmp_path, code="print('solved')", simulator="palace", name="model"):
    """The folder of a model that only needs Python to be 'solved': a run plan with one step."""
    folder = tmp_path / name
    folder.mkdir()
    run.write_plan(str(folder), [run.Step("Solver", "python", ("-c", code), str(folder))], simulator)
    return str(folder)


def wait_for(folder, states=("finished", "failed", "stopped"), seconds=60):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        status = tools.simulation_status(folder)
        if status["state"] in states:
            return status
        time.sleep(0.2)
    raise AssertionError(f"still {status['state']} after {seconds} s")


# ------------------------------------------------------------------------------------------------------ the table

def test_the_tools_have_no_simulator_in_their_names():
    """The simulator is an argument: a new simulator needs no new tool, and no prompt of a user breaks."""
    names = [tool.__name__ for tool in tools.TOOLS]
    assert len(names) == len(set(names))
    words = set(settings_description.SIMULATORS) | {"gmsh", "fem", "fdtd"}
    for name in names:
        assert re.fullmatch(r"[a-z]+(_[a-z]+)+", name), name
        assert not words & set(name.split("_")), f"{name} names a simulator"


def test_every_tool_says_what_it_does():
    for tool in tools.TOOLS:
        assert tool.__doc__ and len(tool.__doc__.strip()) > 60, tool.__name__
        assert tool.__annotations__.get("return") is dict, tool.__name__


def test_the_version_is_the_one_of_the_library():
    assert gds2sim_mcp.__version__ == gds2sim.__version__


# -------------------------------------------------------------------------------------------------- what there is

def test_list_simulators():
    data = tools.list_simulators()
    assert [entry["name"] for entry in data["simulators"]] == ["palace", "elmer", "elmer_thermal", "openems"]
    palace = data["simulators"][0]
    assert palace["mesh_kind"] == "gmsh" and palace["capabilities"]["ports"] is True
    assert isinstance(palace["missing_here"], list)
    assert data["versions"]["gds2sim"] == gds2sim.__version__ == data["versions"]["gds2sim_mcp"]
    json.dumps(data)


def test_describe_settings():
    data = tools.describe_settings("openems")
    assert "refined_cellsize" in json.dumps(data)
    with pytest.raises(ToolProblem, match="There is no simulator 'hfss'"):
        tools.describe_settings("hfss")


# ------------------------------------------------------------------------------------------------ a model script

def test_check_model_reads_a_script_without_building_it(tmp_path):
    found = tools.check_model(script(tmp_path))
    assert found["simulator"] == "palace" and found["errors"] == 0
    assert found["model"]["name"] == "line" and found["model"]["ports"] == 2
    assert not os.path.exists(os.path.join(found["model"]["folder"], "line.msh")), "nothing is meshed"


def settings_file_model(tmp_path, name="line.simcfg", **values):
    """A settings file as a layout tool writes it, with its layout: the line of SCRIPT. values: more settings."""
    import gdstk
    cell = gdstk.Cell("line")
    for (x1, y1, x2, y2), layer in (((0, -10, 200, 10), 134), ((-20, -40, 220, 40), 8), ((0, -10, 2, 10), 201),
                                    ((198, -10, 200, 10), 202)):
        cell.add(gdstk.rectangle((x1, y1), (x2, y2), layer=layer))
    library = gdstk.Library()
    library.add(cell)
    library.write_gds(str(tmp_path / "line.gds"))
    ports = [{"portnumber": number, "source_layernum": 200 + number, "target_layername": None,
              "from_layername": "Metal1", "to_layername": "TopMetal2", "direction": "Z", "port_Z0": 50.0,
              "voltage": 1.0} for number in (1, 2)]
    saved = {"unit": 1e-06, "purpose": [0], "GdsFile": "line.gds", "SubstrateFile": "SG13G2_FEM_FDTD_300um.xml",
             "cellname": "", **values}
    path = tmp_path / name
    path.write_text(json.dumps({"application": "setupEM", "data_format": "1.0", "saved_values": saved,
                                "ports": ports, "elmer_mode": False}), encoding="utf-8")
    return str(path)


def test_a_model_from_a_layout(tmp_path):
    settings_file_model(tmp_path)       # for its layout, line.gds
    from gds2sim.core import utilities
    layout, stackup = str(tmp_path / "line.gds"), utilities.stackup_path("SG13G2_FEM_FDTD_300um.xml")
    seen = tools.inspect_layout(layout, stackup)
    assert [shape["layer"] for shape in seen["port_shapes"]] == [201, 202]
    path = str(tmp_path / "new.simcfg")
    new = tools.new_settings_file(path, layout, stackup, "palace")
    assert new["simulator"] == "palace" and new["ports"] == [] and "fstop" in new["start_values"]
    with pytest.raises(ToolProblem, match="exists already"):
        tools.new_settings_file(path, layout, stackup)
    ports = [{"portnumber": number, "source_layernum": 200 + number, "from_layername": "Metal1",
              "to_layername": "TopMetal2", "direction": "Z"} for number in (1, 2)]
    assert len(tools.set_ports(path, ports)["ports"]) == 2
    with pytest.raises(ToolProblem, match="the stackup has no layer 'Gold'"):
        tools.set_ports(path, [{**ports[0], "to_layername": "Gold"}])
    with pytest.raises(ToolProblem, match="is not a file"):
        tools.set_ports(str(tmp_path / "none.simcfg"), ports)
    found = tools.check_model(path)
    assert found["errors"] == 0 and found["model"]["ports"] == 2
    with pytest.raises(ToolProblem, match="is not a file"):
        tools.inspect_layout(str(tmp_path / "none.gds"))


def test_ports_drawn_into_a_copy_of_the_layout(tmp_path):
    """The layout of settings_file_model without its port shapes gets them again, in a copy, and the model of the
    copy has ports that are connected. A port beside the line is warned about by check_model."""
    import gdstk
    from gds2sim.core import utilities
    settings_file_model(tmp_path)
    stackup = utilities.stackup_path("SG13G2_FEM_FDTD_300um.xml")
    library = gdstk.read_gds(str(tmp_path / "line.gds"))
    cell = library.top_level()[0]
    drawn = {polygon.layer: polygon.bounding_box() for polygon in cell.polygons if polygon.layer in (201, 202)}
    cell.filter([(201, 0), (202, 0)], True)
    bare = str(tmp_path / "bare.gds")
    library.write_gds(bare)
    before = os.path.getmtime(bare)
    assert tools.inspect_layout(bare, stackup)["port_shapes"] == []

    def box(layer):
        (x0, y0), (x1, y1) = drawn[layer]
        return [x0, y0, x1, y1]

    made = tools.add_ports(bare, [{"layer": 201, "box": box(201)}, {"layer": 202, "box": box(202)}],
                           stackup_file=stackup)
    assert made["output_file"] == str(tmp_path / "bare_ports.gds") and os.path.getmtime(bare) == before
    assert [shape["kind"] for shape in made["shapes"]] == ["area", "area"]
    assert tools.add_ports(bare, [{"layer": 203, "box": [0, -5, 0, 5]}], str(tmp_path / "l.gds"))["shapes"][0]["kind"] == "line"
    assert [shape["bbox"] for shape in tools.inspect_layout(made["output_file"], stackup)["port_shapes"]] == [box(201), box(202)]
    path = str(tmp_path / "bare.simcfg")
    tools.new_settings_file(path, made["output_file"], stackup, "palace")
    ports = [{"portnumber": number, "source_layernum": 200 + number, "from_layername": "Metal1",
              "to_layername": "TopMetal2", "direction": "Z"} for number in (1, 2)]
    tools.set_ports(path, ports)
    found = tools.check_model(path)
    assert found["errors"] == 0 and not [m for m in found["messages"] if "Port" in m["text"]]
    # the same port shape 300 um away: the model is still built, with a warning
    x0, y0, x1, y1 = box(202)
    away = tools.add_ports(bare, [{"layer": 201, "box": box(201)}, {"layer": 202, "box": [x0 + 300, y0, x1 + 300, y1]}],
                           str(tmp_path / "away.gds"))
    path = str(tmp_path / "away.simcfg")
    tools.new_settings_file(path, away["output_file"], stackup, "palace")
    tools.set_ports(path, ports)
    found = tools.check_model(path)
    warned = [m for m in found["messages"] if "Port 2" in m["text"]]
    assert found["errors"] == 0 and warned and all(m["level"] == "warning" for m in warned)
    assert "no conductor at its" in warned[0]["text"]

    for shapes, words in (([{"layer": 8, "box": [0, 0, 0, 5]}], "port shapes go on layers 201 to 299"),
                          ([{"layer": 201, "box": [0, 0, 0, 0]}], "with a length"),
                          ([{"layer": 201}], "A shape is"), ([], "No shapes given")):
        with pytest.raises(ToolProblem, match=words):
            tools.add_ports(bare, shapes)
    with pytest.raises(ToolProblem, match="has shapes in the layout already"):
        tools.add_ports(made["output_file"], [{"layer": 201, "box": [0, 0, 0, 5]}])
    with pytest.raises(ToolProblem, match="never changed"):
        tools.add_ports(bare, [{"layer": 201, "box": [0, 0, 0, 5]}], output_file=bare)


def test_a_settings_file_in_place_of_a_script(tmp_path):
    path = settings_file_model(tmp_path, fstart=0.0, fstop=40.0, refined_cellsize=5.0)
    found = tools.check_model(path)
    assert found["simulator"] == "palace" and found["errors"] == 0 and found["model"]["ports"] == 2
    assert found["script"] == str(tmp_path / "line.py") and os.path.isfile(found["script"])
    assert found["settings_file"]["state"] == "written"
    filled = found["settings_file"]["start_values"]
    assert "margin" in filled and "fstop" not in filled and "refined_cellsize" not in filled
    assert tools.check_model(path)["settings_file"]["state"] == "unchanged"
    assert tools.suggest_mesh_size(path)["refined_cellsize_now"] == 5.0
    # what a layout tool wrote: the assistant learns which settings are start values
    assert "fstop" in tools.check_model(settings_file_model(tmp_path, "bare.simcfg"))["settings_file"]["start_values"]
    (tmp_path / "wrong.simcfg").write_text("{}", encoding="utf-8")
    with pytest.raises(ToolProblem, match="no saved_values"):
        tools.check_model(str(tmp_path / "wrong.simcfg"))


def test_change_settings_writes_into_the_settings_file(tmp_path):
    path = settings_file_model(tmp_path)
    assert "fstop" in tools.check_model(path)["settings_file"]["start_values"]
    done = tools.change_settings(path, {"fstart": 1e9, "fstop": 30e9, "refined_cellsize": 4.0})
    assert done["simulator"] == "palace"
    assert done["changed"]["fstop"] == {"before": None, "now": 30e9}
    found = tools.check_model(path)
    assert found["settings_file"]["state"] == "written" and "fstop" not in found["settings_file"]["start_values"]
    assert tools.suggest_mesh_size(path)["refined_cellsize_now"] == 4.0
    with pytest.raises(ToolProblem, match="Did you mean 'fstop'"):
        tools.change_settings(path, {"fstopp": 1})
    assert tools.change_settings(path, simulator="openems")["simulator_label"] == "openEMS"
    # (not read with check_model: that needs the Python modules of openEMS)
    with open(path, encoding="utf-8") as f:
        assert json.load(f)["simulator"] == "openems"
    with pytest.raises(ToolProblem, match="is not a file"):
        tools.change_settings(str(tmp_path / "none.simcfg"), {"fstop": 1e9})


# ------------------------------------------------------------------------------------------------ setupSim

class Started:
    """in place of subprocess.Popen: no window opens in a test"""
    calls = []
    code = None         # None: it keeps running

    def __init__(self, command, **how):
        Started.calls.append((command, how))

    def wait(self, timeout):
        if Started.code is None:
            raise tools.subprocess.TimeoutExpired("setupSim", timeout)
        return Started.code


@pytest.fixture
def no_window(monkeypatch):
    Started.calls, Started.code = [], None
    monkeypatch.setattr(tools.subprocess, "Popen", Started)
    monkeypatch.setattr(tools, "_has_a_screen", lambda: True)
    monkeypatch.setattr(tools, "_setupsim_command", lambda path: ["python", "-m", "setupsim", path])
    monkeypatch.setattr(tools, "_viewer_command", lambda module: ["python", "-m", "setupsim." + module])
    monkeypatch.setattr(tools, "SETUPSIM_START", 0)
    monkeypatch.setattr(tools, "VIEWER_START", 0)
    return Started


def test_a_model_opens_in_setupsim(tmp_path, no_window):
    path = settings_file_model(tmp_path)
    assert tools.open_in_setupsim(path) == {"opened": path, "in": "setupSim"}
    command, how = no_window.calls[0]
    assert command[-1] == path and how["cwd"] == str(tmp_path)
    assert how["stdin"] == how["stdout"] == tools.subprocess.DEVNULL, "it is no part of the server's own protocol"
    assert how.get("start_new_session") or how.get("creationflags"), "it stays open when the server ends"
    no_window.code = 1
    with pytest.raises(ToolProblem, match="ended at once"):
        tools.open_in_setupsim(path)


def test_what_setupsim_can_not_open(tmp_path, no_window, monkeypatch):
    with pytest.raises(ToolProblem, match="is not a file"):
        tools.open_in_setupsim(str(tmp_path / "none.simcfg"))
    (tmp_path / "line.gds").write_bytes(b"")
    with pytest.raises(ToolProblem, match="neither a settings file"):
        tools.open_in_setupsim(str(tmp_path / "line.gds"))
    path = settings_file_model(tmp_path)
    monkeypatch.setattr(tools, "_has_a_screen", lambda: False)
    with pytest.raises(ToolProblem, match="no screen"):
        tools.open_in_setupsim(path)
    monkeypatch.setattr(tools, "_setupsim_command", lambda path: None)
    with pytest.raises(ToolProblem, match="setupSim is not installed"):
        tools.open_in_setupsim(path)
    assert no_window.calls == []


def test_the_command_for_setupsim(tmp_path, monkeypatch):
    import importlib.util
    monkeypatch.setattr(importlib.util, "find_spec", lambda name: object())
    assert tools._setupsim_command("coil.tsimcfg")[1:] == ["-m", "setupsim", "coil.tsimcfg"]
    assert tools._setupsim_command("coil.py")[1:] == ["-m", "setupsim", "-simcfg", "coil.py"], "a script"
    monkeypatch.setattr(importlib.util, "find_spec", lambda name: None)
    assert tools._setupsim_command("coil.simcfg") is None


def solved_with_fields(tmp_path):
    """the folder of a Palace model with the field files of two ports, both empty"""
    folder = model_folder(tmp_path)
    files = []
    for port in (1, 2):
        path = os.path.join(folder, "output", "model", "paraview", "driven", f"excitation_{port}")
        os.makedirs(path)
        files.append(os.path.join(path, f"excitation_{port}.pvd"))
        open(files[-1], "w").close()
    return folder, files


def test_fields_open_in_the_field_viewer(tmp_path, no_window, monkeypatch):
    folder, files = solved_with_fields(tmp_path)
    assert tools.show_fields(folder)["opened"] == files
    command, how = no_window.calls[0]
    assert command[:-2] == ["python", "-m", "setupsim.field_viewer", *files, "--simulator", "palace"]
    assert command[-2] == "--ready-file", "the viewer says when its window is there: it reads the result first"
    assert how["cwd"] == folder and how["stdout"] == tools.subprocess.DEVNULL
    assert how.get("start_new_session") or how.get("creationflags"), "it stays open when the server ends"
    tools.show_fields(folder, field="E_real", frequency_number=2, range_db=40, view="z+")
    assert no_window.calls[1][0][3:-2] == [
        *files, "--simulator", "palace", "--array", "E_real", "--cycle", "2", "--log-range-db", "40",
        "--view-axis", "Z+"]
    for wrong, said in ((dict(view="top"), "view is one of"),
                        (dict(frequency_number=0), "counts from 1"), (dict(range_db=-40), "positive"),
                        (dict(zoom=2), "for a picture"), (dict(center_um=[0, 0, 0]), "for a picture")):
        with pytest.raises(ToolProblem, match=said):
            tools.show_fields(folder, **wrong)
    monkeypatch.setattr(tools, "_has_a_screen", lambda: False)
    with pytest.raises(ToolProblem, match="no screen"):
        tools.show_fields(folder)
    with pytest.raises(ToolProblem, match="has no fields"):
        tools.show_fields(model_folder(tmp_path, name="without"))
    assert len(no_window.calls) == 2


class Painted:
    """in place of subprocess.run: writes the picture that the command asks for, or says why not"""
    def __init__(self, error="", said=""):
        self.error, self.said, self.commands = error, said, []

    def __call__(self, command, **how):
        self.commands.append(command)
        if not self.error:
            with open(command[command.index("--screenshot") + 1], "wb") as file:
                file.write(b"png")
        return tools.subprocess.CompletedProcess(command, 1 if self.error else 0, self.said.encode(),
                                                 self.error.encode())


def test_a_picture_of_fields(tmp_path, no_window, monkeypatch):
    folder, files = solved_with_fields(tmp_path)
    picture = str(tmp_path / "fields.png")
    painted = Painted()
    monkeypatch.setattr(tools.subprocess, "run", painted)
    monkeypatch.setattr(tools, "_has_a_screen", lambda: False)      # a picture needs none
    assert tools.show_fields(folder, picture_file=picture, zoom=3, center_um=[1, 2, 3]) == {
        "picture": picture, "of": files[0]}
    assert painted.commands[0][3:] == [*files, "--simulator", "palace", "--zoom", "3", "--focus", "1.0", "2.0",
                                       "3.0", "--screenshot", picture]
    # the viewer takes the file that has the field, and says which
    monkeypatch.setattr(tools.subprocess, "run", Painted(said=f"Result file: {files[1]}\nSaved screenshot to x\n"))
    assert tools.show_fields(folder, field="J_s_real", picture_file=picture)["of"] == files[1]
    assert no_window.calls == []
    with pytest.raises(ToolProblem, match=".png file"):
        tools.show_fields(folder, picture_file=str(tmp_path / "fields.jpg"))
    with pytest.raises(ToolProblem, match="is not a folder"):
        tools.show_fields(folder, picture_file=str(tmp_path / "none" / "fields.png"))
    # what the viewer says reaches the assistant: the names of the fields
    monkeypatch.setattr(tools.subprocess, "run", Painted("Error: --array 'J' not found. Available arrays: E_real"))
    with pytest.raises(ToolProblem, match="wrote no picture: Error.*Available arrays: E_real"):
        tools.show_fields(folder, field="J", picture_file=picture)


def test_a_viewer_that_ends_with_an_error_after_reading_its_file(tmp_path, monkeypatch):
    """The field viewer reads the result before it can say that a field is not there: longer than "at once"."""
    monkeypatch.setattr(tools, "SETUPSIM_START", 0)
    monkeypatch.setattr(tools, "_has_a_screen", lambda: True)
    late = "import sys, time; time.sleep(1.5); sys.exit('Error: --array is in none of the files')"
    with pytest.raises(ToolProblem, match="ended at once.*in none of the files"):
        tools._open_window([sys.executable, "-c", late], str(tmp_path), "The field viewer",
                           ready_file=str(tmp_path / "shown"))
    shown = str(tmp_path / "shown")
    stays = f"import time; open({shown!r}, 'w').close(); time.sleep(20)"
    start = time.monotonic()
    tools._open_window([sys.executable, "-c", stays], str(tmp_path), "The field viewer", ready_file=shown)
    assert time.monotonic() - start < 15, "the window is there: no reason to wait longer"


def test_sparameters_open_in_the_result_viewer(tmp_path, no_window, monkeypatch):
    folder = model_folder(tmp_path)
    assert tools.show_sparameters(folder)["opened"] == folder
    assert no_window.calls[0][0] == ["python", "-m", "setupsim.result_viewer", folder]
    no_window.code = 1
    with pytest.raises(ToolProblem, match="The result viewer ended at once"):
        tools.show_sparameters(folder)
    monkeypatch.setattr(tools, "_has_a_screen", lambda: False)
    with pytest.raises(ToolProblem, match="no screen"):
        tools.show_sparameters(folder)
    with pytest.raises(ToolProblem, match="is not a folder"):
        tools.show_sparameters(str(tmp_path / "none"))


def test_a_model_opens_in_the_viewer_of_its_simulator(tmp_path, no_window):
    folder = model_folder(tmp_path)
    with pytest.raises(ToolProblem, match="no mesh file"):
        tools.show_model(folder)
    mesh = os.path.join(folder, "model.msh")
    open(mesh, "w").close()
    assert tools.show_model(folder) == {"opened": mesh, "in": "gmsh, on the screen of this computer"}
    command, how = no_window.calls[0]
    assert command[1] == "-c" and "gmsh" in command[2] and command[3] == mesh and how["cwd"] == folder
    # openEMS: the model of the first port in its own viewer
    grid = model_folder(tmp_path, simulator="openems", name="grid")
    with pytest.raises(ToolProblem, match="no model file of openEMS"):
        tools.show_model(grid)


def test_a_model_without_a_gmsh_mesh_shows_the_mesh_of_its_solver(tmp_path, no_window, monkeypatch):
    """MoM 2.5D: the solver meshes the conductors, and the tool lets it do that before the window opens. So a
    model that it refuses is a problem for the assistant, and not a window that never comes."""
    from gds2sim.simulators.mom25d import run as mom25d_run, this_computer
    folder = model_folder(tmp_path, simulator="mom25d", name="planar")
    with pytest.raises(ToolProblem, match="has no model of this simulator"):
        tools.show_model(folder)
    with open(os.path.join(folder, mom25d_run.MODEL_FILE), "w") as f:
        json.dump({"vias": [], "ports": []}, f)
    with pytest.raises(ToolProblem, match="the Python environment of mom25d is not known on this computer"):
        tools.show_model(folder)

    this_computer.store(python=sys.executable)
    monkeypatch.setattr(mom25d_run, "_start_runner", lambda python, folder, *more: 2)
    with pytest.raises(ToolProblem, match="the solver made no mesh of this model"):
        tools.show_model(folder)
    assert no_window.calls == []

    def meshed(python, folder, *more):
        with open(os.path.join(folder, more[1]), "w") as f:
            json.dump({"format": 1, "name": "planar", "cells": 1, "unknowns": 3, "points": [[0, 0], [1e-6, 0], [0, 1e-6]],
                       "sheets": [{"name": "Top.0", "metal": "Top", "sheet": 1, "of": 1, "z": 1e-6,
                                   "triangles": [[0, 1, 2]], "cells": [0]}], "barrels": [], "ports": {}}, f)
        return 0

    monkeypatch.setattr(mom25d_run, "_start_runner", meshed)
    mesh = os.path.join(folder, "planar.msh")
    assert tools.show_model(folder) == {"opened": mesh, "in": "gmsh, on the screen of this computer"}
    command, how = no_window.calls[0]
    assert command[1] == "-c" and "gmsh" in command[2] and command[-1] == mesh and os.path.isfile(mesh)
    os.remove(this_computer.choice_path())


def test_the_sections_on_choosing_settings_are_short_and_say_what_a_choice_costs():
    """An assistant that works with a settings file never reads the whole guide (try of 2026-12-30: it took the
    most accurate conductor model unasked, three times the unknowns). These sections it is told to read."""
    from gds2sim.core import settings
    text = tools.choosing_settings()
    assert text.startswith("## 9. Choosing settings") and "## 10. Ask the user" in text and "## 11." not in text
    assert len(text.split()) <= 500 < len(tools.agents_guide().split())
    assert "conductor_model" in text and "memory" in text and "ask" in text
    for simulator in ("palace", "elmer"):
        assert "much larger" in settings.describe(simulator)["conductor_model"].help


def test_the_texts_for_the_assistant_stay_short():
    """An assistant carries the descriptions of all tools and the instructions in every session. A tool says
    what it does, what its arguments are and what to ask the designer; the rest belongs in the guide. An
    option of a viewer that the designer can set in its window is no argument of a tool."""
    import inspect
    from gds2sim_mcp import server
    words = {tool.__name__: len(inspect.getdoc(tool).split()) for tool in tools.TOOLS}
    assert max(words.values()) <= 180, max(words, key=words.get)
    assert sum(words.values()) <= 75 * len(tools.TOOLS), "on average 75 words for a tool"
    assert len(server.INSTRUCTIONS.split()) <= 330
    arguments = {tool.__name__: len(inspect.signature(tool).parameters) for tool in tools.TOOLS}
    assert max(arguments.values()) <= 9, max(arguments, key=arguments.get)


def test_a_cut_at_a_layer(tmp_path, no_window):
    folder, files = solved_with_fields(tmp_path)
    tools.show_fields(folder, field="J_s_real", cut_layer="TopMetal2", view="Z+")
    assert no_window.calls[0][0][-8:-2] == ["--array", "J_s_real", "--clip-layer", "TopMetal2", "--view-axis", "Z+"]


def test_a_stackup_in_numbers(tmp_path):
    names = [entry["name"] for entry in tools.list_stackups()["stackups"]]
    assert "SG13G2_FEM_FDTD_300um.xml" in names
    path = tools.list_stackups()["stackups"][names.index("SG13G2_FEM_FDTD_300um.xml")]["path"]
    data = tools.describe_stackup(path)
    top = [layer for layer in data["layers_bottom_to_top"] if layer["name"] == "TopMetal2"][0]
    assert (top["gds_layer"], top["zmin"], top["zmax"]) == (134, 295.1, 298.1)
    json.dumps(data)        # plain data
    thin = tools.describe_stackup(path, {"total_thickness": 200})
    assert [layer for layer in thin["layers_bottom_to_top"] if layer["name"] == "TopMetal2"][0]["zmax"] == 198.1
    with pytest.raises(ToolProblem, match="below its minimum"):
        tools.describe_stackup(path, {"total_thickness": 5})
    with pytest.raises(ToolProblem, match="is not a file"):
        tools.describe_stackup(str(tmp_path / "none.xml"))


def test_a_stackup_opens_in_the_stackup_editor(tmp_path, no_window, monkeypatch):
    path = tmp_path / "stack.xml"
    path.write_text("<Stackup/>")
    assert tools.show_stackup(str(path))["opened"] == str(path)
    assert no_window.calls[0][0] == ["python", "-m", "setupsim.stackupEditor", str(path)]
    with pytest.raises(ToolProblem, match="is not a file"):
        tools.show_stackup(str(tmp_path / "none.xml"))
    monkeypatch.setattr(tools, "_has_a_screen", lambda: False)
    with pytest.raises(ToolProblem, match="no screen"):
        tools.show_stackup(str(path))


def test_the_viewers_need_setupsim(monkeypatch):
    import importlib.util
    monkeypatch.setattr(importlib.util, "find_spec", lambda name: None)
    with pytest.raises(ToolProblem, match="setupSim, which has the viewers, is not installed"):
        tools._viewer_command("field_viewer")
    monkeypatch.setattr(importlib.util, "find_spec", lambda name: object())
    assert tools._viewer_command("field_viewer")[1:] == ["-m", "setupsim.field_viewer"]


def test_the_guide_for_assistants():
    text = tools.agents_guide()
    assert text.startswith("# AGENTS.md") and "create_palace" in text and "create_openems" in text


def test_check_model_says_what_is_wrong(tmp_path):
    found = tools.check_model(script(tmp_path), settings={"conductor_model": "gold"})
    assert found["errors"] == 1 and found["model"] is None
    wrong = [message for message in found["messages"] if message["level"] == "error"]
    assert [message["setting"] for message in wrong] == ["conductor_model"]
    assert "must be 'surface'" in wrong[0]["text"]
    # a value that the library replaces is a warning, and the model can be built
    found = tools.check_model(script(tmp_path), settings={"order": 7})
    assert found["errors"] == 0 and any("order" in message["text"] for message in found["messages"])


def test_a_script_that_builds_no_model(tmp_path):
    with pytest.raises(ToolProblem, match="ended without building a model"):
        tools.check_model(script(tmp_path, build="print('nothing')"))
    with pytest.raises(ToolProblem, match="is not a file"):
        tools.check_model(str(tmp_path / "none.py"))
    with pytest.raises(ToolProblem, match="NameError"):
        tools.check_model(script(tmp_path, build="undefined_name"))


def wait_for_build(folder, seconds=300):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        status = tools.build_status(folder)
        if status["state"] not in ("waiting", "running"):
            return status
        time.sleep(0.5)
    raise AssertionError(f"the build did not end: {status}")


def test_a_model_is_built_from_its_script_and_can_be_solved_then(tmp_path):
    started = tools.build_model(script(tmp_path), settings={"refined_cellsize": 8})
    folder = started["model_folder"]
    assert started["simulator"] == "palace" and started["state"] in ("waiting", "running", "finished")
    assert folder == str(tmp_path / "palace_model" / "line_data")
    status = wait_for_build(folder)
    assert status["state"] == "finished", status["log_end"]
    assert "[gds2sim] Model built: " + folder in status["log_end"]
    assert status["simulator"] == "palace" and status["estimate"]["size"] > 0
    assert "unknowns, about" in status["estimate"]["text"]
    # the other tools take the folder now, and the build is not a run of the model
    assert tools.estimate_model(folder)["size"] == status["estimate"]["size"]
    assert tools.check_target(model_folder=folder)["model_folder"] == folder
    with pytest.raises(ToolProblem, match="No run was started"):
        tools.simulation_status(folder)
    assert tools.list_runs() == {"runs": []}


def test_a_model_with_an_error_is_not_built(tmp_path):
    with pytest.raises(ToolProblem, match="has errors and was not built:\n.*must be 'surface'"):
        tools.build_model(script(tmp_path), settings={"conductor_model": "gold"})
    assert not os.path.exists(tmp_path / "palace_model")
    with pytest.raises(ToolProblem, match="ended without building a model"):
        tools.build_model(script(tmp_path, build="print('nothing')"))
    with pytest.raises(ToolProblem, match="No build was started"):
        tools.build_status(str(tmp_path))


def test_one_build_of_a_model_at_a_time_and_stop(tmp_path):
    # a mesh that takes minutes: fine cells in the whole box
    folder = tools.build_model(script(tmp_path), settings={"refined_cellsize": 0.3, "meshsize_max": 2})["model_folder"]
    try:
        with pytest.raises(ToolProblem, match="is being built already"):
            tools.build_model(script(tmp_path))
        assert tools.build_status(folder)["state"] in ("waiting", "running")
    finally:
        stopped = tools.stop_build(folder)
    assert stopped["state"] == "stopped"
    assert tools.build_status(folder)["state"] == "stopped"
    with pytest.raises(ToolProblem, match="has no run plan"):
        tools.estimate_model(folder)


def test_suggest_mesh_size(tmp_path):
    advice = tools.suggest_mesh_size(script(tmp_path, lines=COUPLED))
    assert advice["values"] == {"accurate": 1.0, "quick": 2.0}      # half the 2 um gap, and the gap
    assert advice["refined_cellsize_now"] == 5
    assert advice["measured"]["smallest"] == 2.0
    assert "mesh studies of gds2palace" in advice["basis"][0]
    assert advice["text"] == "refined_cellsize: 1 (accurate), 2 (quick)"


def test_suggest_mesh_size_is_the_rule_of_the_simulator_of_the_script(tmp_path):
    elmer = "simulation_setup.create_elmer(simulation_ports.all_active_excitations(), settings)"
    advice = tools.suggest_mesh_size(script(tmp_path, build=elmer, lines=COUPLED))
    assert advice["simulator"] == "elmer"
    assert any("not confirmed" in line for line in advice["basis"])


# ------------------------------------------------------------------------------------------ a model that is built

def test_estimate_model(tmp_path):
    folder = model_folder(tmp_path)
    mesh = ("$MeshFormat\n2.2 0 8\n$EndMeshFormat\n$Nodes\n5\n" + "".join(f"{n} 0 0 {n}\n" for n in range(1, 6))
            + "$EndNodes\n$Elements\n1000\n" + "".join(f"{n} 4 2 1 1 1 2 3 4\n" for n in range(1, 1001)) + "$EndElements\n")
    with open(os.path.join(folder, "line.msh"), "w") as f:
        f.write(mesh)
    with open(os.path.join(folder, "config.json"), "w") as f:
        json.dump({"Model": {"Mesh": "line.msh"}, "Solver": {"Order": 2}}, f)
    found = tools.estimate_model(folder)
    assert found["simulator"] == "palace" and found["counted"] == "unknowns" and found["size"] == 7000    # x 6.775, to thousands
    assert found["memory_gb"] and found["seconds"] is None, "no run time for Palace: not known, not made up"
    assert found["text"].startswith("7,000 unknowns")


def test_a_folder_without_a_model(tmp_path):
    with pytest.raises(ToolProblem, match="has no"):
        tools.estimate_model(str(tmp_path))
    with pytest.raises(ToolProblem, match="is not a folder"):
        tools.estimate_model(str(tmp_path / "none"))


def test_list_results(tmp_path):
    folder = model_folder(tmp_path)
    with open(os.path.join(folder, "line.s2p"), "w") as f:
        f.write("# Hz S RI R 50\n")
    found = tools.list_results(folder)
    assert [(result["kind"], os.path.basename(result["path"])) for result in found["results"]] == [("S-parameters", "line.s2p")]


TOUCHSTONE = "# GHz S RI R 50\n" + "".join(
    f"{f} 0.1 {0.01 * f} {0.9 - 0.01 * f} -0.1 {0.9 - 0.01 * f} -0.1 0.1 {0.01 * f}\n" for f in range(1, 11))


def test_the_results_in_numbers(tmp_path):
    folder = model_folder(tmp_path)
    with open(os.path.join(folder, "line.s2p"), "w") as f:
        f.write(TOUCHSTONE)
    with open(os.path.join(folder, "line_dc.s2p"), "w") as f:
        f.write("# GHz S RI R 50\n1 0.1\n")      # not finished
    found = {os.path.basename(entry["path"]): entry for entry in tools.summarize_results(folder)["results"]}
    line = found["line.s2p"]
    assert (line["kind"], line["ports"], line["points"]) == ("S-parameters", 2, 10)
    assert (line["f_start_hz"], line["f_stop_hz"], line["passive"]) == (1e9, 10e9, True)
    assert "don't fit 2 ports" in found["line_dc.s2p"]["problem"], "the other results are still read"
    json.dumps(found)       # plain data


def test_numbers_of_s_parameter_files(tmp_path):
    path = tmp_path / "line.s2p"
    path.write_text(TOUCHSTONE)
    found = tools.sparameter_summary([str(path)], ["S21"], [5.2e9])["files"][0]
    assert found["parameters"]["S21"]["at"][0]["hz"] == 5e9 and found["parameters"]["S21"]["db_max_at_hz"] == 1e9
    with pytest.raises(ToolProblem, match="no S31"):
        tools.sparameter_summary([str(path)], ["S31"])
    with pytest.raises(ToolProblem, match="is not a file"):
        tools.sparameter_summary([str(tmp_path / "none.s2p")])
    values = tools.passive_values(str(path), "inductor", "series", [5e9])
    assert values["connection"] == "series" and values["at"][0]["hz"] == 5e9
    json.dumps(values)
    with pytest.raises(ToolProblem, match="needs the connection"):
        tools.passive_values(str(path), "inductor")


def test_a_port_that_was_not_excited_is_known_in_the_files_made_from_the_run(tmp_path):
    # only port 1 was excited: the file of the run has 0 dB (= 1) in the places of S12 and S22
    rows = "".join(f"{f} -20 10 -0.5 -30 0.0 0.0 0.0 0.0\n" for f in range(1, 6))
    (tmp_path / "line.s2p").write_text("# GHz S DB R 50\n" + rows)
    (tmp_path / "line_dc_deembedded.s2p").write_text("# GHz S DB R 50\n" + rows.replace("0.0 0.0 0.0 0.0", "-0.1 2 -0.2 3"))
    for name in ("line.s2p", "line_dc_deembedded.s2p"):
        found = tools.sparameter_summary([str(tmp_path / name)])["files"][0]
        assert found["ports_not_solved"] == [2] and found["passive"] is None, name
        assert list(found["parameters"]) == ["S11", "S21"]
        with pytest.raises(ToolProblem, match="not excited"):
            tools.passive_values(str(tmp_path / name), "inductor", "series")


def test_s_parameters_in_another_form_and_figures_of_merit(tmp_path):
    """The tools pass on what the library returns (its own tests have the maths), in Hz, as plain data."""
    path = tmp_path / "line.s2p"
    path.write_text(TOUCHSTONE)
    mixed = tools.transform_sparameters(str(path), "mixed_mode", pairs=[[1, 2]], frequencies_hz=[5e9])
    assert mixed["output_file"] == str(tmp_path / "line_mixedmode.s2p") and mixed["names"]["S11"] == "Sdd11"
    assert [port["z0_ohm"] for port in mixed["ports"]] == [100.0, 25.0]
    assert mixed["parameters"]["S11 (Sdd11)"]["at"][0]["hz"] == 5e9
    json.dumps(mixed)
    # the file that was written is one for the other tools, with its two reference impedances
    assert tools.sparameter_summary([mixed["output_file"]])["files"][0]["z0_ohm"] == [100.0, 25.0]
    one = tools.transform_sparameters(str(path), "terminate", terminations={"2": "short"})
    assert one["output_file"].endswith("line_terminated.s1p") and tools.passive_values(one["output_file"])["connection"] == "one_port"
    figures = tools.figures_of_merit(str(path), "line", length_um=500, frequencies_hz=[5e9], fmin_hz=2e9)
    assert figures["band_hz"][0] == 2e9 and figures["values"]["z0_real_ohm"]["at"][0]["hz"] == 5e9
    json.dumps(figures)
    with pytest.raises(ToolProblem, match="needs pairs"):
        tools.transform_sparameters(str(path), "mixed_mode")
    with pytest.raises(ToolProblem, match="A coupler needs a 4-port file"):
        tools.figures_of_merit(str(path), "coupler")
    with pytest.raises(ToolProblem, match="is not a file"):
        tools.figures_of_merit(str(tmp_path / "none.s2p"), "line", length_um=500)


def test_no_other_form_of_a_file_with_a_port_that_was_not_excited(tmp_path):
    rows = "".join(f"{f} -20 10 -0.5 -30 0.0 0.0 0.0 0.0\n" for f in range(1, 6))
    (tmp_path / "line.s2p").write_text("# GHz S DB R 50\n" + rows)
    with pytest.raises(ToolProblem, match="Port 2 of line.s2p was not solved"):
        tools.transform_sparameters(str(tmp_path / "line.s2p"), "renormalize", z0_ohm=75)
    with pytest.raises(ToolProblem, match="Port 2 of line.s2p was not solved"):
        tools.figures_of_merit(str(tmp_path / "line.s2p"), "transformer")
    assert not (tmp_path / "line_renormalized.s2p").exists()


# --------------------------------------------------------------------------------------------------------- running

def test_list_targets_without_a_targets_file():
    found = tools.list_targets()
    assert found["targets"][0] == {"name": "local", "type": "local", "description": "this computer", "host": ""}


def test_check_target_of_this_computer(tmp_path):
    state = tools.check_target("local")
    assert state["reachable"] and state["memory_total_gb"] > 0.5 and state["cores"] >= 1
    assert state["can_start"] == (not state["busy"])
    with pytest.raises(ToolProblem, match="No target 'moon'"):
        tools.check_target("moon")
    # with a model: its programs are looked for
    state = tools.check_target(model_folder=model_folder(tmp_path))
    assert state["target"] == "local" and state["model_folder"]


def test_a_run_from_start_to_end(tmp_path):
    folder = model_folder(tmp_path, "print('solving'); print('done')")
    started = tools.submit_simulation(folder)
    assert started["target"] == "local" and started["state"] in ("waiting", "running", "finished")
    status = wait_for(folder)
    assert status["state"] == "finished"
    assert [step["state"] for step in status["steps"]] == ["done"]
    assert "done" in status["log_end"]
    assert tools.list_runs() == {"runs": []}


def test_one_run_at_a_time_and_stop(tmp_path):
    first = model_folder(tmp_path, "import time; print('started', flush=True); time.sleep(120)", name="first")
    second = model_folder(tmp_path, name="second")
    tools.submit_simulation(first)
    try:
        assert [entry["model_folder"] for entry in tools.list_runs()["runs"]] == [first]
        with pytest.raises(ToolProblem, match="A run is going on on target 'local' already"):
            tools.submit_simulation(second)
        state = tools.check_target(model_folder=second)
        assert state["busy"] and not state["can_start"]
        assert [message["level"] for message in state["messages"]] == ["error"]
    finally:
        stopped = tools.stop_simulation(first)
    assert stopped["state"] == "stopped"
    assert tools.submit_simulation(second)["target"] == "local"
    assert wait_for(second)["state"] == "finished"


def test_a_new_run_asks_about_the_results_of_an_earlier_one(tmp_path):
    folder = tmp_path / "model"
    folder.mkdir()
    code = "import os; os.makedirs('output/model', exist_ok=True); open('output/model/new.csv', 'w').close()"
    run.write_plan(str(folder), [run.Step("Solver", "python", ("-c", code), str(folder), needs=("config.json",),
                                          results=("output/model",))], "palace")
    (folder / "config.json").write_text("{}")
    folder = str(folder)
    assert tools.submit_simulation(folder)["earlier_results"] == "none"
    assert wait_for(folder)["state"] == "finished"
    result = os.path.join(folder, "output", "model")
    open(os.path.join(result, "old.csv"), "w").close()
    with pytest.raises(ToolProblem, match="has results of an earlier run.*output.model.*Ask the designer"):
        tools.submit_simulation(folder)
    with pytest.raises(ToolProblem, match="earlier_results is"):
        tools.submit_simulation(folder, earlier_results="yes")
    assert tools.submit_simulation(folder, earlier_results="keep")["earlier_results"] == "kept"
    assert wait_for(folder)["state"] == "finished"
    assert sorted(os.listdir(result)) == ["new.csv", "old.csv"]
    assert tools.submit_simulation(folder, earlier_results="delete")["earlier_results"] == "deleted"
    assert wait_for(folder)["state"] == "finished"
    assert os.listdir(result) == ["new.csv"] and os.path.isfile(os.path.join(folder, "config.json"))


def test_results_of_a_run_that_is_going_on_are_not_deleted(tmp_path):
    code = "import os, time; os.makedirs('output/model'); open('output/model/so_far.csv', 'w').close(); " \
           "print('started', flush=True); time.sleep(120)"
    folder = tmp_path / "model"
    folder.mkdir()
    run.write_plan(str(folder), [run.Step("Solver", "python", ("-c", code), str(folder),
                                          results=("output/model",))], "palace")
    folder = str(folder)
    tools.submit_simulation(folder)
    try:
        so_far = os.path.join(folder, "output", "model", "so_far.csv")
        for _ in range(100):
            if os.path.isfile(so_far):
                break
            time.sleep(0.2)
        with pytest.raises(ToolProblem, match="A run of this model is going on"):
            tools.submit_simulation(folder, earlier_results="delete")
        assert os.path.isfile(so_far)
        # waiting: the answer comes after the time that was asked for, while the run goes on
        start = time.monotonic()
        assert tools.simulation_status(folder, wait_seconds=1)["state"] == "running"
        assert 1 <= time.monotonic() - start < 30
    finally:
        tools.stop_simulation(folder)


def test_status_waits_for_the_end_of_a_run(tmp_path, monkeypatch):
    monkeypatch.setattr(tools, "LOOK_AGAIN", 0.1)
    folder = tmp_path / "model"
    folder.mkdir()
    code = "import time; time.sleep(1); print('Git changeset ID: v0.20.0'); print('done')"
    run.write_plan(str(folder), [run.Step("Solver", "python", ("-c", code), str(folder)),
                                 run.Step("S-parameter files", "python", ("-c", "pass"), str(folder))], "palace")
    folder = str(folder)
    tools.submit_simulation(folder)
    status = tools.simulation_status(folder, wait_seconds=60)
    assert status["state"] == "finished" and "done" in status["log_end"]
    assert status["solver_version"] == "0.20.0", "from the log of the solver, also after its step"
    assert tools.simulation_status(folder, wait_seconds=60)["state"] == "finished", "at once when it has ended"


def test_the_longest_wait(monkeypatch):
    class Going:
        def status(self):
            return {"state": "running"}
    monkeypatch.setattr(tools, "LONGEST_WAIT", 0.3)
    monkeypatch.setattr(tools, "LOOK_AGAIN", 0.1)
    start = time.monotonic()
    assert tools._wait(Going(), 3600) == {"state": "running"}
    assert time.monotonic() - start < 5


def test_status_without_a_run(tmp_path):
    with pytest.raises(ToolProblem, match="No run was started"):
        tools.simulation_status(model_folder(tmp_path))


# ------------------------------------------------------------------------------------------ equivalent circuits

@pytest.fixture
def snp2le(monkeypatch):
    """in place of the program snp2le: no fit runs in these tests (the library has one real fit)"""
    def fit(file, **values):
        return {"file": file, "netlist": ".SUBCKT line p1 p2\n.ENDS\n", "netlist_file": file[:-4] + ".cir", **values}

    monkeypatch.setattr(tools.result_circuit, "structures", lambda: [{"key": "inductor-pi", "description": "Inductor"}])
    monkeypatch.setattr(tools.result_circuit, "fit", fit)
    monkeypatch.setattr(tools.result_circuit, "plot_command", lambda file, **values: ["python", "-m", "snp2le", file])


def test_a_circuit_is_fitted_with_snp2le(tmp_path, snp2le, no_window):
    path = tmp_path / "line.s2p"
    path.write_text("# GHz S DB R 50\n1 -20 10 -0.1 -5 -0.1 -5 -20 10\n2 -18 20 -0.2 -9 -0.2 -9 -18 20\n")
    assert tools.fit_equivalent_circuit("", "?")["structures"][0]["key"] == "inductor-pi"
    result = tools.fit_equivalent_circuit(str(path), "inductor-pi", extraction_frequency_hz=1e9)
    assert result["structure"] == "inductor-pi" and result["extraction_hz"] == 1e9 and "plot" not in result
    assert not no_window.calls
    shown = tools.fit_equivalent_circuit(str(path), "inductor-pi", show_plot=True)
    assert "window" in shown["plot"] and no_window.calls[0][0][-1] == str(path)


def test_no_circuit_of_a_file_with_a_port_that_was_not_solved(tmp_path, snp2le):
    path = tmp_path / "line.s2p"
    path.write_text("# GHz S DB R 50\n1 -20 10 -0.1 -5 0.0 0.0 0.0 0.0\n2 -18 20 -0.2 -9 0.0 0.0 0.0 0.0\n")
    with pytest.raises(tools.ToolProblem, match="Port 2 of line.s2p was not solved"):
        tools.fit_equivalent_circuit(str(path), "inductor-pi")
    with pytest.raises(tools.ToolProblem, match="is not a file"):
        tools.fit_equivalent_circuit(str(tmp_path / "none.s2p"))


def test_a_problem_of_snp2le_is_passed_on(tmp_path, monkeypatch):
    path = tmp_path / "line.s2p"
    path.write_text("# GHz S DB R 50\n1 -20 10 -0.1 -5 -0.1 -5 -20 10\n2 -18 20 -0.2 -9 -0.2 -9 -18 20\n")
    monkeypatch.setattr(tools.result_circuit, "installed", lambda: False)
    with pytest.raises(tools.ToolProblem, match="pip install snp2le"):
        tools.fit_equivalent_circuit(str(path), "inductor-pi")
