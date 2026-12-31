"""The simulators: a program uses them through one interface, and the functions of model scripts are short callers."""
import importlib
import importlib.util
import inspect
import os
import subprocess
import sys

import pytest

from gds2sim import run, simulators
from gds2sim.core import messages, settings as util_settings, utilities
from gds2sim.core.messages import ModelError
from gds2sim.simulators import elmer_files as util_elmer
from small_model import TM2, create, inputs

NAMES = ["palace", "elmer", "elmer_thermal"]       # with a gmsh mesh. openEMS: test_openems_simulator.py


@pytest.fixture
def no_elmergrid(monkeypatch):
    """The mesh is not converted: ElmerGrid is not on every computer."""
    converted = []
    monkeypatch.setattr(util_elmer, "convert_mesh_to_elmer", lambda *args: converted.append(args))
    return converted


@pytest.fixture
def window(monkeypatch):
    import gmsh
    opened = []
    monkeypatch.setattr(gmsh.fltk, "run", lambda: opened.append(1))
    return opened


def line(tmp_path, name, **settings):
    return inputs(tmp_path, thermal=simulators.get(name).physics == "thermal", **settings)


# ------------------------------------------------------------------------------------------------------- the list

def test_the_list_of_simulators():
    assert simulators.names() == NAMES + ["openems", "mom25d"] == list(util_settings.SIMULATORS)
    assert [s.label for s in simulators.SIMULATORS] == ["AWS Palace", "Elmer EM", "Elmer thermal", "openEMS", "MoM 2.5D"]
    assert [s.physics for s in simulators.SIMULATORS] == ["em", "em", "thermal", "em", "em"]
    assert [s.mesh_request is not None for s in simulators.SIMULATORS] == [True, True, True, False, False]
    with pytest.raises(ValueError, match="unknown simulator 'ansys', use one of palace, elmer, elmer_thermal, openems"):
        simulators.get("ansys")


def test_an_experimental_simulator_is_not_in_the_list_for_other_programs():
    """Other programs get the list without it (as_data). setupSim offers it, and says that it is experimental."""
    from gds2sim.scripting import simulator_offer
    assert [s.name for s in simulators.SIMULATORS if s.experimental] == ["mom25d"]
    assert [entry["name"] for entry in simulators.as_data()["simulators"]] == NAMES + ["openems"]
    assert simulator_offer.OFFERED == {"em": ("palace", "elmer", "openems", "mom25d"), "thermal": ("elmer_thermal",)}
    assert simulator_offer.from_config({"simulator": "mom25d", "elmer_mode": False}).name == "mom25d"
    assert simulator_offer.config_entry(simulators.get("mom25d")) == {"elmer_mode": False, "simulator": "mom25d"}
    # only a simulator with a Python environment of its own has a module for it
    assert [s.name for s in simulators.SIMULATORS if s.own_environment is not None] == ["mom25d"]


def test_what_the_model_scripts_of_a_simulator_do():
    """For programs that write or read model scripts (setupSim): the folder of the models, next to the script, what
    a script imports, the function that it calls to build a model, and how it starts the solver itself."""
    assert [(s.name, s.model_folder, s.script_package, s.script_function) for s in simulators.SIMULATORS] == [
        ("palace", "palace_model", "gds2sim.palace", "create_palace"),
        ("elmer", "elmer_model", "gds2sim.palace", "create_elmer"),
        ("elmer_thermal", "elmer_model", "gds2sim.palace", "create_elmer_thermal"),
        ("openems", "output", "gds2sim.openems", "create_openems"),
        ("mom25d", "mom25d_model", "gds2sim.palace", "create_mom25d")]
    for simulator in simulators.SIMULATORS:
        if simulator.name == "openems" and importlib.util.find_spec("CSXCAD") is None:
            continue        # its modules for scripts need openEMS
        # the script function is where "from <package> import *" puts it: simulation_setup
        for_scripts = importlib.import_module(simulator.script_package).simulation_setup
        assert callable(getattr(for_scripts, simulator.script_function)), simulator.name
        assert callable(for_scripts.create_model), "what a program replaces when it runs a script"
        start = simulator.script_start
        assert start.made and callable(for_scripts.run_simulation), simulator.name
        assert bool(start.run_script) == bool(start.run_script_call)
    assert [s.script_start.run_script for s in simulators.SIMULATORS] == ["run_sim", "run_elmer", "run_elmer", "", ""]
    assert [s.mesh_kind for s in simulators.SIMULATORS] == ["gmsh", "gmsh", "gmsh", "grid", "planar"]
    assert [s.viewer for s in simulators.SIMULATORS] == ["gmsh", "gmsh", "gmsh", "AppCSXCAD", "gmsh"]
    assert [s.preview_needs_solver for s in simulators.SIMULATORS] == [False, False, False, False, True]
    assert [s.mesh_is_a_step for s in simulators.SIMULATORS] == [True, True, True, False, False]
    assert [s.reuses_results for s in simulators.SIMULATORS] == [False, False, False, True, False]
    # a script that names no folder gets the one of Palace
    folder = inspect.signature(utilities.create_sim_path).parameters["dirname"].default
    assert folder == simulators.get("palace").model_folder
    # ... and an openEMS script the one of openEMS (the files are read: loading them needs the modules of openEMS)
    openems = os.path.join(os.path.dirname(simulators.__file__), "openems")
    with open(os.path.join(openems, "util_utilities.py"), encoding="utf-8") as file:
        assert "def create_sim_path (script_path, model_basename, dirname='output'):" in file.read()
    with open(os.path.join(openems, "util_simulation_setup.py"), encoding="utf-8") as file:
        assert "\ndef setupSimulation (" in file.read().replace("\r\n", "\n")


def test_the_simulators_load_without_gmsh():
    code = ("import sys; from gds2sim import simulators; [s.settings for s in simulators.SIMULATORS]; "
            "print(sorted({'gmsh', 'CSXCAD', 'openEMS', 'PySide6'} & sys.modules.keys()))")
    assert subprocess.run([sys.executable, "-c", code], capture_output=True, text=True).stdout.strip() == "[]"


@pytest.mark.parametrize("name", NAMES + ["openems"])
def test_capabilities_agree_with_the_settings(name):
    simulator = simulators.get(name)
    can, settings = simulator.capabilities, simulator.settings
    assert settings == util_settings.describe(name)
    assert can.ports == (simulator.physics == "em") and can.heat_sources == (simulator.physics == "thermal")
    assert can.fem_orders == (settings["order"].choices if "order" in settings else ())
    assert can.conductor_models == (settings["conductor_model"].choices if "conductor_model" in settings else ())
    assert can.adaptive_mesh_refinement == ("adaptive_mesh_iterations" in settings)
    assert can.adaptive_frequency_sweep == ("adaptive_sweep" in settings)
    boundary = settings.get("boundary") or settings.get("Boundaries")
    boundaries = boundary.choices if boundary else ()
    assert can.port_walls == ("PORTWALL" in boundaries)
    assert {*can.open_boundaries, *can.wall_boundaries} == set(boundaries) - {"PORTWALL"}
    if simulator.mesh_request is not None:
        assert simulator.mesh_request.markers == ("ports" if can.ports else "heat sources")


def test_what_is_missing_on_this_computer(monkeypatch):
    monkeypatch.setattr(simulators.Palace, "_find_program", staticmethod(lambda program: None))
    assert [str(m) for m in simulators.get("palace").installed()] == ["Note: palace was not found on this computer."]
    monkeypatch.setattr(simulators.Palace, "_find_program", staticmethod(lambda program: "/usr/bin/" + program))
    assert simulators.get("palace").installed() == []


def test_results_of_an_earlier_run(tmp_path):
    """what a program asks about before a new run; setupSim's tests have the cases of Palace and Elmer"""
    from gds2sim import run
    folder = str(tmp_path)
    palace = simulators.get("palace")
    assert palace.earlier_results(folder) == [], "no plan: nothing is known to be a result"
    run.write_plan(folder, [run.Step("Palace", "run_palace", ("config.json",), folder, needs=("config.json", "m.msh"),
                                     results=("output/m",))], "palace")
    for name in ("config.json", "m.msh", "output/m/port-S.csv", "output/m/m.s2p", "elsewhere/n.s2p"):
        os.makedirs(os.path.dirname(os.path.join(folder, name)), exist_ok=True)
        open(os.path.join(folder, name), "w").close()
    found = palace.earlier_results(folder)
    assert [os.path.relpath(path, folder).replace(os.sep, "/") for path in found] == ["output/m", "elsewhere/n.s2p"]
    assert simulators.get("openems").earlier_results(folder) == [], "it removes its old results by itself"
    simulators.remove_results(found)
    assert palace.earlier_results(folder) == [] and os.path.isfile(os.path.join(folder, "m.msh"))


def test_the_command_that_shows_a_model(tmp_path):
    """for a program that starts the viewer as a process of its own, such as the MCP server"""
    palace = simulators.get("palace")
    with pytest.raises(ModelError, match="no mesh file"):
        palace.viewer_command(str(tmp_path))
    (tmp_path / "line.msh").write_text("")
    command = palace.viewer_command(str(tmp_path))
    assert command[0] == sys.executable and command[-1] == str(tmp_path / "line.msh")
    assert "gmsh.initialize" in command[2] and "run=True" in command[2], "the window of gmsh, as its command opens it"
    # openEMS: the model of the first port; the calibration lines of port walls are not it
    (tmp_path / "cal_left_L" / "sub-1").mkdir(parents=True)
    (tmp_path / "cal_left_L" / "sub-1" / "line.xml").write_text("")
    with pytest.raises(ModelError, match="no model file of openEMS"):
        simulators.get("openems").viewer_command(str(tmp_path))
    for port in (2, 1):
        (tmp_path / f"sub-{port}").mkdir()
        (tmp_path / f"sub-{port}" / "line.xml").write_text("")
    try:
        import CSXCAD   # noqa: F401
    except ImportError:
        with pytest.raises(ModelError, match="CSXCAD"):
            simulators.get("openems").viewer_command(str(tmp_path))
    else:
        assert simulators.get("openems").viewer_command(str(tmp_path))[-1] == str(tmp_path / "sub-1" / "line.xml")


# ----------------------------------------------------------------------------------------- one model, each simulator

@pytest.mark.parametrize("name, input_files", [("palace", {"config": "config.json", "port_information": "port_information.json"}),
                                               ("elmer", {"case": "case.sif", "port_information": "port_information.json"}),
                                               ("elmer_thermal", {"case": "case.sif", "heat_sources": "thermal_sources.json"})])
def test_build_one_model_through_the_interface(tmp_path, no_elmergrid, window, name, input_files):
    simulator = simulators.get(name)
    settings = line(tmp_path, name, preview_only=False, no_gui=False, refined_cellsize=20)
    given = dict(settings)

    model = simulator.read(settings)
    assert settings == given, "the settings of the caller are not changed"
    assert model.simulator == name and model.request is simulator.mesh_request
    assert simulator.check(model) == []

    built = simulator.build(model)
    assert window == [], "build() opens no window, whatever the settings say"
    folder = settings["sim_path"]
    assert built.simulator == name and built.folder == folder and built.standards == []
    assert built.files == {**{key: os.path.join(folder, file) for key, file in input_files.items()},
                           "mesh": os.path.join(folder, "line.msh")}
    assert all(os.path.getsize(path) > 0 for path in built.files.values())
    assert built.excite_ports == ([] if name == "elmer_thermal" else [[1], [2]])
    assert len(no_elmergrid) == (0 if name == "palace" else 1)

    steps = simulator.run_plan(built)
    assert all(step.folder == folder for step in steps)
    # the build left the plan in the folder, for a program that did not build the model
    plan = run.read_plan(folder)
    assert plan == steps and plan.simulator == name
    if name == "palace":
        assert [(s.program, s.arguments, s.makes) for s in steps] == [
            ("palace", ("config.json",), ("output/line/port-S.csv",)),
            ("python", ("-m", "gds2sim.scripts.combine_extend_snp", "."), ())]
    else:
        assert (steps[0].program, steps[0].arguments, steps[0].processes) == ("ElmerSolver", ("case.sif",), 1)
        assert len(steps) == (2 if name == "elmer" else 1)
    assert simulator.results(folder) == []


def test_preview_shows_the_geometry_and_makes_no_mesh(tmp_path, window):
    simulator = simulators.get("palace")
    built = simulator.preview(simulator.read(line(tmp_path, "palace", preview_only=False)))
    assert window == [1]
    assert sorted(built.files) == ["config", "port_information"] and not list(tmp_path.rglob("*.msh"))
    assert not list(tmp_path.rglob("gds2sim_run")), "a preview can't be solved: no run plan"


@pytest.mark.parametrize("name", ["elmer", "elmer_thermal"])
def test_a_preview_does_not_convert_the_mesh(tmp_path, no_elmergrid, window, name):
    simulator = simulators.get(name)
    simulator.build(simulator.read(line(tmp_path, name, preview_only=True)))
    simulator.preview(simulator.read(line(tmp_path / "2", name, preview_only=False)))
    assert not list(tmp_path.rglob("gds2sim_run"))
    assert no_elmergrid == []


def test_the_number_of_elmer_processes_is_in_the_plan(tmp_path, no_elmergrid):
    simulator = simulators.get("elmer")
    built = simulator.build(simulator.read(line(tmp_path, "elmer", ELMER_MPI_THREADS=4, preview_only=False,
                                                refined_cellsize=20)))
    assert simulator.run_plan(built)[0].processes == 4 and no_elmergrid[0][1] == 4


def test_only_some_ports(tmp_path):
    import json
    simulator = simulators.get("palace")
    built = simulator.build(simulator.read(line(tmp_path, "palace")), excite_ports=[[2]])
    with open(built.files["config"]) as f:
        ports = json.load(f)["Boundaries"]["LumpedPort"]
    assert built.excite_ports == [[2]] and [bool(port.get("Excitation")) for port in ports] == [False, True]


# ---------------------------------------------------------------------------------------------------------- errors

def test_a_bad_setting_is_an_error_with_its_name_not_the_end_of_the_program(tmp_path):
    with pytest.raises(ModelError) as error:
        simulators.get("palace").read(line(tmp_path, "palace", conductor_model="thick"))
    message = error.value.message
    assert message.level == messages.ERROR and message.setting == "conductor_model"
    assert str(message) == ("ERROR: settings['conductor_model'] must be 'surface', 'hybrid', 'solve_inside' or "
                            "'solve_inside_skin', not 'thick'.")


def test_model_scripts_print_the_error_and_stop(tmp_path, capsys):
    with pytest.raises(SystemExit) as stopped:
        create(tmp_path, conductor_model="thick")
    assert stopped.value.code == 1
    assert "ERROR: settings['conductor_model'] must be 'surface'" in capsys.readouterr().out


def test_a_thermal_setup_error_is_a_model_error_and_the_value_error_it_was(tmp_path):
    from gds2sim.core.thermal.objects import _thermal_setup_error
    error = _thermal_setup_error("no such layer")
    assert isinstance(error, ModelError) and isinstance(error, ValueError)
    assert error.message.text == "no such layer" and "THERMAL MODEL ERROR: no such layer" in str(error)


def sheet_layer(settings):
    return next(metal for metal in settings["metals_list"].metals if metal.is_sheet and metal.material != "PEC")


def test_what_elmer_cannot_do_is_found_before_the_geometry_is_built(tmp_path, monkeypatch):
    from gds2sim.mesh.gmsh import build
    settings = line(tmp_path, "elmer")
    sheet = sheet_layer(settings)
    settings["allpolygons"].add_rectangle(30, 20, 60, 30, sheet.layernum)
    settings["allpolygons"].add_rectangle(0, 20, 0, 30, 201)        # a second shape of port 1
    settings["allpolygons"].add_rectangle(0, 20, 20, 30, TM2)

    palace = simulators.get("palace")
    assert palace.check(palace.read(settings)) == []

    elmer = simulators.get("elmer")
    assert [m.layer for m in elmer.check(elmer.read(settings))] == [None], "a sheet resistor is fine, the port is not"
    material = settings["materials_list"].get_by_name(sheet.material)
    monkeypatch.setattr(material, "Rs", 0)
    model = elmer.read(settings)
    found = elmer.check(model)
    assert [(m.level, m.layer) for m in found] == [("error", sheet.name), ("error", None)]
    assert found[0].text == (f"sheet layer {sheet.name}: material {material.name} has no sheet resistance Rs, which an "
                             "Elmer model needs")
    assert found[1].text.startswith("port 1 has several shapes on its port layer")

    monkeypatch.setattr(build, "build_gmsh_model", lambda *args: pytest.fail("nothing is built"))
    with pytest.raises(ModelError, match="has no sheet resistance Rs"):
        elmer.build(model)


def test_a_via_port_drawn_as_a_tube_has_four_elements(tmp_path):
    from gds2sim.mesh.gmsh.build import port_elements
    settings = line(tmp_path, "palace")
    assert port_elements(settings["allpolygons"], settings["simulation_ports"]) == {1: 1, 2: 1}
    settings["allpolygons"].add_rectangle(-10, 20, 0, 30, 201)
    assert port_elements(settings["allpolygons"], settings["simulation_ports"]) == {1: 5, 2: 1}


# --------------------------------------------------------------------------------------------------------- results

def test_results_are_found_by_their_files(tmp_path):
    def touch(*names):
        for name in names:
            path = tmp_path / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("x")

    def found(name):
        return [(r.kind, os.path.relpath(r.path, tmp_path).replace("\\", "/"), r.note) for r in simulators.get(name).results(str(tmp_path))]

    touch("output/line/line.s2p", "output/line/line_dc.s2p", "output/line/line_deembedded.s2p", "output/line/port-S.csv",
          "output/line/paraview/driven/driven.pvd", "output/line/paraview/driven/Cycle000001/data.pvtu")
    assert found("palace") == [("S-parameters", "output/line/line.s2p", ""),
                               ("S-parameters", "output/line/line_dc.s2p", "with DC point"),
                               ("S-parameters", "output/line/line_deembedded.s2p", "de-embedded"),
                               ("fields", "output/line/paraview/driven/driven.pvd", "")]
    touch("mesh/line.s12p", "mesh/fields_t0001.vtu", "mesh/fields_t0002.vtu")
    elmer = found("elmer")
    assert elmer[0] == ("S-parameters", "mesh/line.s12p", "")
    assert elmer[-2:] == [("fields", "mesh/fields_t0001.vtu", ""), ("fields", "mesh/fields_t0002.vtu", "")]
    touch("thermal_results_t0001.vtu", "thermal_results.dat", "thermal_sources.dat", "thermal_heatflow.dat")
    assert found("elmer_thermal") == [("temperatures", "thermal_results_t0001.vtu", ""),
                                      ("temperatures", "thermal_results.dat", "lowest and highest"),
                                      ("device temperatures", "thermal_sources.dat", ""),
                                      ("heat flow", "thermal_heatflow.dat", "")]


# ------------------------------------------------------------------------------------------------------ port walls

def test_a_model_with_port_walls_is_built_with_its_calibration_standards(tmp_path):
    """Two lines between ground lines, cut at the layout edge xmin, which is a port wall."""
    from gds2sim import util_stackup_reader as stackup_reader
    from gds2sim.core import ports as simulation_setup
    from gds2sim.core import utilities
    from gds2sim.core.layout.gds_reader import all_polygons_list
    materials, dielectrics, metals = stackup_reader.read_substrate(utilities.get_stackup_path("SG13G2_FEM_200um.xml"))
    polygons = all_polygons_list()
    for number, (y0, y1) in enumerate([(-15, -5), (5, 15)], start=1):
        polygons.add_rectangle(0, y0, 300, y1, TM2)
        polygons.add_rectangle(0, y0, 0, y1, 200 + number)
    for y0, y1 in [(-65, -25), (25, 65)]:
        polygons.add_rectangle(0, y0, 300, y1, TM2)
    ports = simulation_setup.all_simulation_ports()
    for number in (1, 2):
        ports.add_port(simulation_setup.simulation_port(portnumber=number, voltage=1, port_Z0=50, source_layernum=200 + number,
                                                        target_layername="TopMetal2", direction="x"))
    folder = utilities.create_sim_path(str(tmp_path), "lines", dirname="palace_model")
    settings = dict(unit=1e-6, margin=50, boundary=["PORTWALL"] + ["ABC"] * 5, fstart=1e9, fstop=100e9, refined_cellsize=10,
                    meshsize_max=100, order=1, no_gui=True, simulation_ports=ports, materials_list=materials,
                    dielectrics_list=dielectrics, metals_list=metals, allpolygons=polygons, sim_path=folder,
                    model_basename="lines")

    elmer = simulators.get("elmer")
    with pytest.raises(ModelError, match="Port walls are for Palace and openEMS") as error:
        elmer.read(settings)
    assert error.value.message.setting == "boundary"

    palace = simulators.get("palace")

    # Reading cuts the port gaps into the lines and turns the ports into the layout, on copies: what the script has
    # read stays as it is, and the model can be read again
    def layout():
        return ([(poly.layernum, list(poly.pts_x), list(poly.pts_y)) for poly in polygons.polygons],
                polygons.get_bounding_box(), [(port.direction, port.target_layername) for port in ports.ports])
    before = layout()
    model = palace.read(settings)
    assert layout() == before
    assert model.allpolygons is not polygons and model.simulation_ports is not ports
    assert [p.xmin for p in model.allpolygons.polygons] != [p.xmin for p in polygons.polygons]
    again = palace.read(settings)
    assert layout() == before
    assert again.port_walls == model.port_walls
    assert [(p.layernum, list(p.pts_x), list(p.pts_y)) for p in again.allpolygons.polygons] == [
        (p.layernum, list(p.pts_x), list(p.pts_y)) for p in model.allpolygons.polygons]

    built = palace.build(model)
    names = [standard.record["name"] for standard in built.standards]
    assert len(names) == 2 and all(standard.folder == folder and standard.standards == [] for standard in built.standards)
    for standard in built.standards:
        assert os.path.isfile(standard.files["mesh"]) and os.path.isfile(standard.files["config"])
        assert os.path.isfile(os.path.join(folder, standard.record["key"]))

    steps = palace.run_plan(built)
    assert [step.arguments[0] for step in steps[:3]] == [f"config_{names[0]}.json", f"config_{names[1]}.json", "config.json"]
    assert [(step.key, step.result_of) for step in steps[:3]] == [
        (f"{names[0]}.key", f"output/lines_{names[0]}"), (f"{names[1]}.key", f"output/lines_{names[1]}"), (None, None)]
    assert steps[3].program == "python"
    assert run.read_plan(folder) == steps, "one plan in the folder: of the model, not of its last standard"

    # create_model() of a model script builds the standards through its own name and returns no Built: the plan
    # still has their steps
    os.remove(os.path.join(folder, "gds2sim_run", "plan.json"))
    by_script = palace.build(again, standard_builder=lambda ports, standard: palace.build(palace.read(standard), ports) and None)
    assert [standard.model for standard in by_script.standards] == [None, None]
    assert palace.run_plan(by_script) == steps and run.read_plan(folder) == steps

    # create_model() of model scripts reads in place, as gds2palace did: the script's layout has the port gaps then
    in_place = palace.read(settings, in_place=True)
    assert in_place.allpolygons is polygons and in_place.simulation_ports is ports and layout() != before
    assert [(p.layernum, list(p.pts_x), list(p.pts_y)) for p in polygons.polygons] == [
        (p.layernum, list(p.pts_x), list(p.pts_y)) for p in model.allpolygons.polygons]
