"""openEMS as a simulator: the same interface as the others, on top of the functions of gds2openEMS.

    python -m pytest tests/test_openems_simulator.py

Reading and checking a model needs no openEMS. The tests that build one are skipped without its Python modules.
"""
import json
import os
import re
import subprocess
import sys

import pytest

from gds2sim import simulators
from gds2sim.core import ports as core_ports
from gds2sim.core.messages import ModelError
from small_model import openems_inputs

openems = simulators.get("openems")
TESTS = os.path.dirname(os.path.abspath(__file__))


@pytest.fixture
def setup():
    """The code of gds2openEMS. Skips the test where openEMS is not installed."""
    pytest.importorskip("CSXCAD")
    pytest.importorskip("openEMS")
    from gds2sim.simulators.openems import util_simulation_setup
    return util_simulation_setup


RUN_SCRIPT = "run_openems.bat" if os.name == "nt" else "run_openems"


def model_files(folder):
    """{name: text} of the files of a model. CSXCAD gives each material a random colour, which is left out."""
    found = {}
    for base, _, names in os.walk(folder):
        for name in names:
            with open(os.path.join(base, name), encoding="utf-8") as f:
                text = re.sub(r"<(Fill|Edge)Color [^>]*>", "", f.read())
            found[os.path.relpath(os.path.join(base, name), folder).replace(os.sep, "/")] = text
    return found


# ---------------------------------------------------------------------------------------- without openEMS installed

def test_reading_and_checking_a_model_loads_no_openems(tmp_path):
    code = ("import sys; sys.path.insert(0, sys.argv[1]); from small_model import openems_inputs; "
            "from gds2sim import simulators; s = simulators.get('openems'); m = s.read(openems_inputs(sys.argv[2])); "
            "print(s.check(m), m.max_cellsize > 0, sorted({'CSXCAD', 'openEMS'} & sys.modules.keys()))")
    done = subprocess.run([sys.executable, "-c", code, TESTS, str(tmp_path)], capture_output=True, text=True)
    assert done.stdout.strip().splitlines()[-1] == "[] True []", done.stderr


def test_what_is_missing_on_this_computer(tmp_path, monkeypatch):
    import importlib.util
    monkeypatch.setattr(importlib.util, "find_spec", lambda name: None)
    missing = openems.installed()
    assert [m.level for m in missing] == ["error", "error"]
    assert "The Python module CSXCAD is not installed" in missing[0].text and "openEMS" in missing[1].text
    with pytest.raises(ModelError, match="The Python module CSXCAD is not installed"):
        openems.build(openems.read(openems_inputs(tmp_path)))


def test_the_layout_is_read_as_drawn():
    from gds2sim.simulators.openems import util_gds_reader
    import inspect
    assert openems.repair_polygons is False
    assert "repair_for_gmsh" in inspect.getsource(util_gds_reader.read_gds)


def test_read_fills_in_the_defaults_and_changes_nothing(tmp_path):
    settings = openems_inputs(tmp_path, NUMTHREADS=4)       # capitals in names don't count
    given = dict(settings)
    model = openems.read(settings)
    assert settings == given
    assert model.simulator == "openems" and model.sim_path == settings["sim_path"] and model.unit == 1e-6
    assert model.settings["numThreads"] == 4 and model.settings["numfreq"] == 401 and model.settings["air_around"] == 0
    assert [str(m) for m in model.messages] == ["Note: settings['NUMTHREADS'] is used as settings['numThreads']"]
    # 50 GHz, 20 cells per wavelength in the material with the highest permittivity
    assert model.max_cellsize == pytest.approx(3e8 / 50e9 / 1e-6 / 20 / settings["materials_list"].eps_max ** 0.5)
    assert openems.check(model) == []


@pytest.mark.parametrize("settings, setting, text", [
    (dict(fstop=None), "fstop", "settings['fstop'] is missing"),
    (dict(energy_limit=None), "energy_limit", "settings['energy_limit'] is missing"),
    (dict(Boundaries=None), "Boundaries", "settings['Boundaries'] is missing"),
    (dict(Boundaries=["PEC"] * 4), "Boundaries", "6 values [xmin, xmax, ymin, ymax, zmin, zmax]"),
    (dict(fstart=60e9), "fstop", "must be above settings['fstart']"),
    (dict(cells_per_wavelength=None), "cells_per_wavelength", "or settings['max_cellsize']"),
    (dict(margin=[1, 2]), "margin", "one value or 4 values"),
    (dict(air_around=[1, 2]), "air_around", "one value or 6 values"),
    (dict(energy_limit=3), "energy_limit", "a number below 0"),
])
def test_settings_that_stop_a_model(tmp_path, settings, setting, text):
    with pytest.raises(ModelError) as error:
        openems.read(openems_inputs(tmp_path, **settings))
    assert text in str(error.value) and error.value.message.setting == setting


def test_a_model_without_layout_stops(tmp_path):
    settings = openems_inputs(tmp_path)
    del settings["allpolygons"]
    with pytest.raises(ModelError, match=r"settings\['allpolygons'\] is missing"):
        openems.read(settings)


def test_max_cellsize_in_place_of_cells_per_wavelength(tmp_path):
    assert openems.read(openems_inputs(tmp_path, cells_per_wavelength=None, max_cellsize=33)).max_cellsize == 33


@pytest.mark.parametrize("numbers, right", [((1, 2), True), ((2, 1), True), ((1, 3), False), ((1, 1), False)])
def test_check_finds_port_numbers_that_give_no_s_parameter_file(tmp_path, numbers, right):
    settings = openems_inputs(tmp_path)
    for port, number in zip(settings["simulation_ports"].ports, numbers):
        port.portnumber = number
    found = openems.check(openems.read(settings))
    assert [m.level for m in found] == ([] if right else ["error"])
    if not right:
        assert "must be numbered 1 to 2" in found[0].text and found[0].setting == "simulation_ports"


def test_the_ports_of_a_script_are_found_by_their_number(setup):
    ports = setup.all_simulation_ports()
    for number in (2, 1):
        ports.add_port(setup.simulation_port(number, 1, 50, 200 + number, from_layername="Metal1",
                                             to_layername="TopMetal2", direction="z"))
    assert [ports.get_port_by_number(number).source_layernum for number in (1, 2)] == [201, 202]
    with pytest.raises(ValueError, match="There is no port 3"):
        ports.get_port_by_number(3)


def test_check_finds_a_port_on_a_layer_that_is_not_in_the_stackup(tmp_path):
    settings = openems_inputs(tmp_path)
    settings["simulation_ports"].ports[1].to_layername = "TopMetal9"
    model = openems.read(settings)
    found = openems.check(model)
    assert [(m.level, m.layer) for m in found] == [("error", "TopMetal9")] and "Port 2" in found[0].text
    with pytest.raises(ModelError, match="Port 2: the layer TopMetal9 is not in the stackup"):
        openems.build(model)
    assert not os.listdir(settings["sim_path"]), "nothing is written"


def test_check_says_that_the_loss_tangent_is_left_out(tmp_path):
    settings = openems_inputs(tmp_path)
    used = {d.material for d in settings["dielectrics_list"].dielectrics}
    material = next(m for m in settings["materials_list"].materials if m.name in used)
    material.tand = 0.01
    found = openems.check(openems.read(settings))
    assert [m.level for m in found] == ["note"] and material.name in found[0].text


# ------------------------------------------------------------------------------------------------- building a model

def as_a_script(setup, settings):
    """What a model script of gds2openEMS does up to the model files, without the viewer and without running."""
    import numpy as np
    from gds2sim.simulators.openems import util_utilities as utilities
    FDTD = setup.openEMS(EndCriteria=np.exp(settings['energy_limit'] / 10 * np.log(10)))
    FDTD.SetGaussExcite((settings['fstart'] + settings['fstop']) / 2, (settings['fstop'] - settings['fstart']) / 2)
    FDTD.SetBoundaryCond(settings['Boundaries'])
    for excitation in settings['simulation_ports'].all_active_excitations():
        settings['excite_portnumbers'] = excitation
        setup.setupSimulation(FDTD=FDTD, settings=settings)
        folder = utilities.get_excitation_path(settings['sim_path'], excitation)
        setup._write_model_xml(FDTD, FDTD.GetCSX(), os.path.join(folder, settings['model_basename'] + '.xml'), folder,
                               {'numThreads': 0, 'verbose': 1})
    setup.all_port_information_struct['name'] = settings['model_basename']
    with open(os.path.join(settings['sim_path'], 'port_information.json'), 'w', encoding='utf-8') as f:
        json.dump(setup.all_port_information_struct, f, ensure_ascii=False, indent=4)
    return settings['sim_path']


@pytest.mark.parametrize("ports", ["of the other simulators", "of gds2openEMS"])
def test_build_writes_the_files_of_a_model_script(tmp_path, setup, ports):
    module = core_ports if ports == "of the other simulators" else setup
    settings = openems_inputs(tmp_path / "simulator", module)
    model = openems.read(settings)
    built = openems.build(model)
    folder = settings["sim_path"]
    assert built.simulator == "openems" and built.folder == folder and built.basename == "line" and built.model is model
    assert built.excite_ports == [[1], [2]] and built.standards == []
    assert built.files == {"model_1": os.path.join(folder, "sub-1", "line.xml"),
                           "model_2": os.path.join(folder, "sub-2", "line.xml"),
                           "port_information": os.path.join(folder, "port_information.json"),
                           "run": os.path.join(folder, "openems_run.json"),
                           "run_script": os.path.join(folder, RUN_SCRIPT)}
    assert all(port.CSXport is None for port in settings["simulation_ports"].ports), "the ports of the caller stay as given"

    script = as_a_script(setup, openems_inputs(tmp_path / "script", setup))
    files = model_files(folder)
    assert files.pop("openems_run.json"), "only the simulator writes it, for its run plan"
    assert "gds2sim.simulators.openems.run" in files.pop(RUN_SCRIPT)
    assert '"simulator": "openems"' in files.pop("gds2sim_run/plan.json"), "the run plan itself, which every build leaves"
    assert files == model_files(script)
    assert sorted(files) == ["port_information.json", "sub-1/line.xml", "sub-2/line.xml"]
    assert "<Excitation" in model_files(folder)["sub-1/line.xml"], "the complete model, which the program openEMS runs"


def test_build_for_one_port_only(tmp_path, setup):
    built = openems.build(openems.read(openems_inputs(tmp_path)), [2])
    assert built.excite_ports == [[2]] and sorted(built.files) == ["model_2", "port_information", "run", "run_script"]
    assert not os.path.exists(os.path.join(built.folder, "sub-1"))


def test_each_build_has_its_messages(tmp_path, setup, capsys):
    """gds2openEMS prints some lines once per script. A program that builds twice gets them twice."""
    for number in (1, 2):
        model = openems.read(openems_inputs(tmp_path / str(number), fill_factor_correction=True))
        built = openems.build(model, [1])
        assert [(m.level, m.setting) for m in model.messages] == []
        assert [m.level for m in built.messages] == ["note"] and "fill_factor_correction" in built.messages[0].text
        assert "Mesh cells by axis" in capsys.readouterr().out


def test_an_error_of_the_model_ends_a_script_and_is_raised_for_a_program(tmp_path, setup, capsys):
    settings = openems_inputs(tmp_path, setup, excite_portnumbers=[1])
    with pytest.raises(SystemExit):
        setup.setupSimulation(FDTD=None, settings=settings)
    assert capsys.readouterr().out.strip().splitlines()[-1].startswith("ERROR: FDTD must be passed to setupSimulation")
    with setup.raising():
        with pytest.raises(ModelError, match="FDTD must be passed"):
            setup.setupSimulation(FDTD=None, settings=settings)
    with pytest.raises(SystemExit):
        setup.setupSimulation(FDTD=None, settings=settings)


def test_preview_builds_the_first_port_and_opens_the_viewer(tmp_path, setup, monkeypatch, capsys):
    started = []
    monkeypatch.setattr(subprocess, "run", lambda command, **options: started.append(command))
    built = openems.preview(openems.read(openems_inputs(tmp_path)))
    assert built.excite_ports == [[1]]
    assert len(started) == 1 and started[0][1] == built.files["model_1"] and "AppCSXCAD" in started[0][0]
    assert "Starting the viewer AppCSXCAD" in capsys.readouterr().out, "it can take a minute until its window opens"


# ------------------------------------------------------------------- the short script form: create_openems()

def test_create_openems_builds_the_model_and_its_run_plan_like_the_class(tmp_path, setup):
    """A script in the short form ends with create_openems(), as a Palace script ends with create_palace()."""
    import gds2openEMS
    from gds2sim import run
    assert gds2openEMS.simulation_setup.create_openems is setup.create_openems
    by_class = openems.build(openems.read(openems_inputs(tmp_path / "class")))
    settings = openems_inputs(tmp_path / "script")
    run_name, data_dir = setup.create_openems(settings["simulation_ports"].all_active_excitations(), settings)
    assert data_dir == settings["sim_path"] and run_name == os.path.join(data_dir, "openems_run.json")
    assert model_files(data_dir) == model_files(by_class.folder)
    plan = run.read_plan(data_dir)
    assert [(step.label, step.program) for step in plan] == [("openEMS", "python")]
    assert tuple(plan[0].arguments[-3:]) == ("-m", "gds2sim.simulators.openems.run", ".")


def test_create_openems_for_a_preview_leaves_nothing_to_run(tmp_path, setup, monkeypatch):
    from gds2sim import run
    started = []
    monkeypatch.setattr(subprocess, "run", lambda command, **options: started.append(command))
    settings = openems_inputs(tmp_path, preview_only=True)
    _run_name, data_dir = setup.create_openems(None, settings)
    assert len(started) == 1 and "AppCSXCAD" in started[0][0], "the viewer, with the model of the first port"
    assert os.path.isfile(os.path.join(data_dir, "sub-1", "line.xml"))
    assert not os.path.exists(os.path.join(data_dir, "sub-2")) and run.read_plan(data_dir) is None

    # without a user: no window
    settings = openems_inputs(tmp_path / "quiet", preview_only=True, no_gui=True, no_preview=True)
    setup.create_openems(None, settings)
    assert len(started) == 1 and run.read_plan(settings["sim_path"]) is None


def test_create_openems_ends_a_script_with_the_message(tmp_path, setup, capsys):
    settings = openems_inputs(tmp_path, energy_limit=3)
    with pytest.raises(SystemExit):
        setup.create_openems(None, settings)
    assert capsys.readouterr().out.strip().splitlines()[-1].startswith("ERROR: settings['energy_limit']")
    with setup.raising():
        with pytest.raises(ModelError, match="energy_limit"):
            setup.create_openems(None, settings)


def test_a_program_that_runs_scripts_replaces_create_model(tmp_path, setup, monkeypatch):
    """setupSim sets its own values when it runs a script, as it does for create_model() of gds2palace."""
    seen = []
    monkeypatch.setattr(setup, "create_model", lambda excite_ports, settings: seen.append((excite_ports, settings)))
    settings = openems_inputs(tmp_path)
    setup.create_openems([[1]], settings)
    assert seen == [([[1]], settings)]


def test_results_are_the_touchstone_files(tmp_path):
    (tmp_path / "line.s2p").write_text("# Hz S RI R 50\n")
    assert [(r.kind, os.path.basename(r.path)) for r in openems.results(str(tmp_path))] == [("S-parameters", "line.s2p")]


# ---------------------------------------------------------------------------------------- easyMesh is not supported

EASYMESH = dict(easyMesh=True, mesh_resolution="high", boundary_distance=[None] * 6, use_circle_detection=True,
                handle_closely_placed_edges=False)
EASYMESH_WARNING = "settings['easyMesh'] is no longer supported, the model is built with the standard mesh."


def test_a_model_with_easymesh_is_read_with_one_warning(tmp_path):
    """The settings of the mesher are taken out, whatever their capitals. Only the switch gives a line."""
    model = openems.read(openems_inputs(tmp_path, **EASYMESH))
    assert [(m.level, m.text) for m in model.messages] == [("warning", EASYMESH_WARNING)]
    assert not set(EASYMESH) & set(model.settings)
    model = openems.read(openems_inputs(tmp_path, EasyMesh=True))
    assert EASYMESH_WARNING in [m.text for m in model.messages] and "easyMesh" not in model.settings
    # switched off, or only its other settings: nothing to say, the model is the same as before
    for settings in (dict(easyMesh=False), dict(mesh_resolution="medium", easyMesh=False), dict(mesh_resolution="low")):
        assert openems.read(openems_inputs(tmp_path, **settings)).messages == [], settings
    # no setting of openEMS any more, and no row in a program
    assert not set(EASYMESH) & set(openems.settings)
    # another simulator never had it: nothing is built differently there
    from gds2sim.core import settings as described
    lines = []
    described.resolve(dict(easyMesh=True, margin=50, refined_cellsize=5), lines.append, "palace")
    assert lines == []


def test_a_model_with_easymesh_gets_the_standard_mesh(tmp_path, setup, capsys):
    """Through the class and from a script in the form of gds2openEMS: the same model files as without the
    settings, and the warning once, also for several ports. The package easyMesh is not loaded."""
    plain = openems.build(openems.read(openems_inputs(tmp_path / "plain")))
    capsys.readouterr()
    built = openems.build(openems.read(openems_inputs(tmp_path / "class", **EASYMESH)))
    assert model_files(built.folder) == model_files(plain.folder)
    assert capsys.readouterr().out.count(EASYMESH_WARNING) == 1, "when the model is read, not again for each port"

    setup._printed_once.clear()
    script = as_a_script(setup, openems_inputs(tmp_path / "script", setup, **EASYMESH))
    assert capsys.readouterr().out.count("WARNING: " + EASYMESH_WARNING) == 1
    files = model_files(plain.folder)
    del files["openems_run.json"], files["gds2sim_run/plan.json"], files[RUN_SCRIPT]
    assert model_files(script) == files
    assert "easyMesh" not in sys.modules
    from gds2sim.mesh.grid import meshlines
    assert not hasattr(meshlines, "create_xy_using_easyMesh")
