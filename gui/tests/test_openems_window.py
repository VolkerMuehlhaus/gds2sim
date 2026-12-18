# openEMS in the window of setupSim (step 6, item 7): the tabs show the settings of openEMS, the script is the short
# form that ends with create_openems(), the settings file names the simulator, Create Mesh builds the model files and
# the run plan. The designer chooses the stackup: setupSim only says when its name is for the other kind of simulator.
#
# Run from the folder gui:   python -m pytest tests

import importlib.util
import json
import os
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))

from PySide6.QtWidgets import QApplication, QComboBox  # noqa: E402

import gds2sim  # noqa: E402
from gds2sim import run  # noqa: E402
from gds2sim.core import settings as described  # noqa: E402
from setupsim import (one_window, run_with_overrides, script_model, script_probe, script_writer,  # noqa: E402
                      settings_form, simulator_choice, setupEM)
from test_one_window import PORT, STACKUP, layout, ports, program  # noqa: E402,F401

FDTD_STACKUP = os.path.join(os.path.dirname(gds2sim.__file__), "simulators", "openems", "stackups",
                            "SG13G2_FDTD_300um.xml").replace("\\", "/")
OPENEMS = simulator_choice.get("openems")


def shown(widget):
    return not widget.isHidden()


def settings_file(folder, gds, name="line.simcfg", simulator="openems", stackup=FDTD_STACKUP, **values):
    data = {"application": "setupEM", "data_format": "1.0", "elmer_mode": False,
            "saved_values": dict({"GdsFile": gds, "SubstrateFile": stackup, "purpose": "0"}, **values),
            "ports": [PORT]}
    if simulator:
        data["simulator"] = simulator
    path = os.path.join(str(folder), name)
    with open(path, "w") as f:
        json.dump(data, f)
    return path


def script_text(window, export=False):
    window.save_all_tabs()
    window.modeleditor_tab.create_model_text(forExport=export)
    return window.modeleditor_tab.model_edit.toPlainText()


# ---------------------------------------------------------------- the tabs

def test_the_tabs_show_what_openems_has(program):  # noqa: F811
    window = program("--simulator", "openems")
    assert window.windowTitle() == "setupSim openEMS" and window.simulator_actions["openems"].isChecked()
    frequencies, mesh = window.frequencies_tab, window.mesh_tab
    # a frequency range and the number of points: no step, no single frequencies, no field output from the window
    assert frequencies.sweep_group.title() == "Frequency range"
    assert shown(frequencies.start_edit) and shown(frequencies.stop_edit)
    assert not shown(frequencies.step_edit) and not shown(frequencies.discrete_group)
    assert not shown(frequencies.dump_group)
    assert list(frequencies.more_form.fields) == ["numfreq"] and frequencies.more_form.fields["numfreq"].value() == 401
    # mesh, solver and box come from the description of the settings
    fields = mesh.form.fields
    for key in ("refined_cellsize", "cells_per_wavelength", "energy_limit", "numThreads", "margin", "air_around",
                "Boundaries"):
        assert key in fields, key
    for key in ("order", "meshsize_max", "adaptive_mesh_iterations", "conductor_model", "boundary", "iterative"):
        assert key not in fields, key
    assert mesh.mesh_order_box is None and mesh.AMR_iterations_edit is None
    assert not shown(mesh.boundary_box) and not shown(mesh.margins_edit), "the box fields of Palace and Elmer"
    # the box of openEMS is in the same group as theirs
    assert fields["Boundaries"].row.parentWidget() is mesh.mesh_group
    # the start values are the ones of the example scripts of gds2openEMS
    window.save_all_tabs()
    saved = setupEM.saved_values
    assert {key: saved[key] for key in ("refined_cellsize", "cells_per_wavelength", "energy_limit", "margin",
                                        "Boundaries", "numfreq")} == \
        {"refined_cellsize": 1.0, "cells_per_wavelength": 20.0, "energy_limit": -40.0, "margin": 50,
         "Boundaries": ["PEC"] * 6, "numfreq": 401}
    # what the window had for Palace before stays in the settings, for the way back, and is not in the script
    text = script_text(window)
    assert "settings['boundary']" not in text and "settings['order']" not in text and "fstep" not in text


def test_boundary_conditions_are_one_list_per_side(program):  # noqa: F811
    window = program("--simulator", "openems")
    field = window.mesh_tab.form.fields["Boundaries"]
    sides = field.widget
    assert isinstance(sides, settings_form.SideChoices) and len(sides.boxes) == 6
    assert [box.accessibleName().split()[-1] for box in sides.boxes] == list(described.SIDES)
    choices = list(OPENEMS.settings["Boundaries"].choices)
    assert all([box.itemData(i) for i in range(box.count())] == choices and isinstance(box, QComboBox)
               for box in sides.boxes)
    sides.boxes[2].setCurrentIndex(choices.index("MUR"))
    sides.boxes[5].setCurrentIndex(choices.index("PML_8"))
    assert field.value() == ["PEC", "PEC", "MUR", "PEC", "PEC", "PML_8"]
    window.save_all_tabs()
    assert setupEM.saved_values["Boundaries"] == ["PEC", "PEC", "MUR", "PEC", "PEC", "PML_8"]
    assert "settings['Boundaries'] = ['PEC', 'PEC', 'MUR', 'PEC', 'PEC', 'PML_8']" in script_text(window)
    # a value that the lists don't have (a settings file written by hand): the start value
    field.set_value(["PEC", "PEC", "ABC", "PEC", "PEC", "PEC"])
    assert field.value() == ["PEC"] * 6
    field.set_value(["MUR"] * 5)
    assert field.value() == ["PEC"] * 6
    # the text of a text field, and one word for all sides
    assert field.set_raw("['PMC', 'PMC', 'PEC', 'PEC', 'MUR', 'MUR']")
    assert field.value() == ["PMC", "PMC", "PEC", "PEC", "MUR", "MUR"]
    assert field.set_raw("MUR") and field.value() == ["MUR"] * 6
    assert not field.set_raw("no list") and field.value() == ["MUR"] * 6
    changes = []
    field.on_change(lambda: changes.append(1))
    sides.boxes[0].setCurrentIndex(0)
    assert changes


def test_mesh_values_are_not_carried_to_the_other_kind_of_mesh(program):  # noqa: F811
    """A cell size for tetrahedra is no cell size for a grid. Between Palace and Elmer the values are kept
    (test_settings_form.py)."""
    window = program()
    mesh = window.mesh_tab
    mesh.refinement_edit.setText("7")
    mesh.cells_lambda_edit.setText("12")
    mesh.margins_edit.setText("300")
    window.set_simulator("openems")
    fields = mesh.form.fields
    assert fields["refined_cellsize"].value() == 1 and fields["cells_per_wavelength"].value() == 20
    assert fields["margin"].value() == 50
    fields["refined_cellsize"].widget.setText("0.5")
    fields["energy_limit"].widget.setText("-50")
    window.set_simulator("elmer")
    assert mesh.refinement_edit.text() == "7" and mesh.cells_lambda_edit.text() == "12"
    assert mesh.margins_edit.text() == "300"
    window.set_simulator("openems")
    fields = mesh.form.fields
    assert fields["refined_cellsize"].value() == 0.5 and fields["energy_limit"].value() == -50
    # the frequency range is the same for all
    window.frequencies_tab.stop_edit.setText("77")
    window.set_simulator("palace")
    assert window.frequencies_tab.stop_edit.text() == "77" and shown(window.frequencies_tab.step_edit)
    assert window.frequencies_tab.sweep_group.title() == "Adaptive frequency sweep"


def test_no_field_viewer_button_and_the_via_correction_for_openems(program):  # noqa: F811
    window = program()
    window.frequencies_tab.fdump_edit.setText("10")
    window.save_all_tabs()
    assert shown(window.create_model_tab.viewer_btn)
    window.set_simulator("openems")
    assert not shown(window.create_model_tab.viewer_btn), "fdump is a setting of Palace"
    window.save_all_tabs()
    assert not shown(window.create_model_tab.viewer_btn)
    assert shown(window.file_tab.fill_factor_box)
    assert "settings['fill_factor_correction'] = True" in script_text(window)
    assert "fdump" not in script_text(window)


def test_check_solver_installation_says_what_openems_misses(program, monkeypatch):  # noqa: F811
    window = program("--simulator", "openems")
    started = []
    monkeypatch.setattr(type(window), "check_solver_installation", lambda self, *a, **k: started.append(a))
    window.check_solver_action.trigger()
    assert not started, "no test models of gds2palace for openEMS"
    title, text = program.boxes[-1]
    assert title == "Check Solver Installation" and "openEMS" in text
    missing = [module for module in ("CSXCAD", "openEMS") if importlib.util.find_spec(module) is None]
    assert all(module in text for module in missing)
    if not missing:
        assert "No test model was solved" in text
    window.set_simulator("palace")
    window.check_solver_action.trigger()
    assert started == [("Palace",)]


# ---------------------------------------------------------------- the settings file

def test_a_settings_file_names_openems(program, tmp_path):  # noqa: F811
    path = settings_file(tmp_path, layout(tmp_path), fstop=30, Boundaries=["MUR"] * 6, energy_limit=-45)
    window = program("-simcfg", path)
    assert window.simulator.name == "openems" and not program.boxes
    assert window.mesh_tab.form.fields["Boundaries"].value() == ["MUR"] * 6
    assert window.mesh_tab.form.fields["energy_limit"].value() == -45
    assert window.frequencies_tab.stop_edit.text() in ("30", "30.0")
    assert [port["portnumber"] for port in ports(window)] == [1]
    window.mesh_tab.form.fields["energy_limit"].widget.setText("-55")
    assert window.save_current_file()
    with open(path) as f:
        written = json.load(f)
    assert written["simulator"] == "openems" and written["elmer_mode"] is False
    assert written["application"] == "setupEM" and written["data_format"] == "1.0"
    assert written["saved_values"]["energy_limit"] == -55 and written["saved_values"]["Boundaries"] == ["MUR"] * 6
    # a file for Palace or Elmer stays as setupEM writes it
    window.set_simulator("palace")
    other = str(tmp_path / "palace.simcfg")
    window.save_user_inputs_to_file(other)
    with open(other) as f:
        assert "simulator" not in json.load(f)


# ---------------------------------------------------------------- the stackup: the designer chooses

@pytest.mark.parametrize("simulator, stackup, word", [
    ("openems", "D:/x/SG13G2_FEM_300um.xml", "FEM"), ("palace", "SG13G2_FDTD_300um.xml", "FDTD"),
    ("elmer", "sg13g2_fdtd.xml", "FDTD"), ("elmer_thermal", "IntM4TM2_FDTD_300um.xml", "FDTD"),
    ("openems", "SG13G2_FDTD_300um.xml", None), ("palace", "SG13G2_FEM_300um_passi3D.xml", None),
    ("openems", "SG13G2_nosub.xml", None), ("palace", "my_stack.xml", None), ("openems", "FEMTO_process.xml", None),
    ("openems", "", None), ("openems", None, None),
])
def test_only_the_name_of_the_stackup_file_is_looked_at(simulator, stackup, word):
    note = simulator_choice.stackup_note(simulator_choice.get(simulator), stackup)
    if word is None:
        assert note == ""
    else:
        assert f"({word})" in note and os.path.basename(stackup) in note
        assert simulator_choice.get(simulator).label in note


def test_the_stackup_is_never_changed_for_the_designer(program, tmp_path):  # noqa: F811
    path = settings_file(tmp_path, layout(tmp_path), simulator=None, stackup=STACKUP)
    window = program("-simcfg", path)
    assert window.simulator.name == "palace"
    window.set_simulator("openems")
    window.save_all_tabs()
    assert os.path.normcase(setupEM.saved_values["SubstrateFile"]) == os.path.normcase(STACKUP)
    assert not program.boxes, "no question, no message box"
    assert os.path.basename(STACKUP) in script_text(window)


# ---------------------------------------------------------------- the model script

def test_the_script_is_the_short_form(program, tmp_path):  # noqa: F811
    window = program("-simcfg", settings_file(tmp_path, layout(tmp_path), fstop=30))
    text = script_text(window, export=True)
    assert "from gds2openEMS import *" in text and "gds2palace" not in text
    assert "config_name, data_dir = simulation_setup.create_openems (excite_ports, settings)" in text
    assert "settings['fstop'] = 30.0e9" in text and "settings['numfreq'] = 401" in text
    assert "setupSimulation" not in text and "runSimulation" not in text and "from openEMS" not in text
    assert "simulation_ports.add_port(simulation_setup.simulation_port(portnumber=1," in text
    model = script_model.ScriptModel(text)
    assert model.tool == "openems" and not model.sets_up_openems_itself
    assert simulator_choice.of_script(text).name == "openems"


def write_script(window, folder, name="line_model.py"):
    path = os.path.join(str(folder), name)
    with open(path, "w", encoding="utf-8") as f:
        f.write(script_text(window, export=True))
    return path


def test_the_script_of_setupsim_is_read_back_and_edited_in_place(program, tmp_path):  # noqa: F811
    window = program("-simcfg", settings_file(tmp_path, layout(tmp_path), fstop=30, energy_limit=-45,
                                              Boundaries=["PEC", "PEC", "MUR", "MUR", "PEC", "PEC"]))
    path = write_script(window, tmp_path)
    # the import runs the script with the slow steps replaced, also in the modules of gds2openEMS
    probe = script_probe.probe_script(path)
    assert probe.ok, probe.error
    assert probe.create_call == "create_openems" and [p["portnumber"] for p in probe.ports] == [1]
    assert probe.values["energy_limit"] == -45 and probe.values["fstop"] == 30e9
    assert not os.path.exists(tmp_path / "output"), "no folder is made"

    window.new_configuration() if hasattr(window, "new_configuration") else None
    window = one_window.current(window)
    window.set_simulator("palace")
    assert window._in_place_problem(path) == ""
    window.load_configuration_from_file(path, in_place=True)
    window = one_window.current(window)
    assert window.simulator.name == "openems" and window.script_model is not None
    assert window.mesh_tab.form.fields["energy_limit"].value() == -45
    assert window.mesh_tab.form.fields["Boundaries"].value() == ["PEC", "PEC", "MUR", "MUR", "PEC", "PEC"]
    assert window.frequencies_tab.stop_edit.text() in ("30", "30.0")
    assert [port["portnumber"] for port in ports(window)] == [1]
    window.mesh_tab.form.fields["energy_limit"].widget.setText("-60")
    assert window.save_current_file()
    with open(path, encoding="utf-8") as f:
        text = f.read()
    assert "settings['energy_limit'] = -60" in text and "create_openems (excite_ports, settings)" in text


LONG_FORM = """
import os
from gds2openEMS import *
from openEMS import openEMS
import numpy as np

settings = {}
settings['preview_only'] = True
gds_filename = "chip.gds"
XML_filename = "%s"
settings['unit'] = 1e-6
settings['margin'] = 70
settings['fstart'] = 0e9
settings['fstop'] = 110e9
settings['numfreq'] = 201
settings['refined_cellsize'] = 2
settings['Boundaries'] = ['PEC', 'PEC', 'PEC', 'PEC', 'PEC', 'MUR']
settings['cells_per_wavelength'] = 15
settings['energy_limit'] = -35
simulation_ports = simulation_setup.all_simulation_ports()
simulation_ports.add_port(simulation_setup.simulation_port(portnumber=1, voltage=1, port_Z0=50, source_layernum=201, target_layername='TopMetal2', direction='x'))
materials_list, dielectrics_list, metals_list = stackup_reader.read_substrate (XML_filename)
FDTD = openEMS(EndCriteria=np.exp(settings['energy_limit']/10 * np.log(10)))
simulation_setup.setupSimulation (FDTD=FDTD, settings=settings)
simulation_setup.runSimulation (FDTD=FDTD, settings=settings)
"""


def test_an_openems_script_in_the_long_form_gives_a_new_openems_model(program, tmp_path):  # noqa: F811
    layout(tmp_path)
    path = str(tmp_path / "run_line.py")
    with open(path, "w") as f:
        f.write(LONG_FORM % FDTD_STACKUP)
    before = open(path).read()
    window = program()
    assert "sets up the simulation itself" in window._in_place_problem(path)
    window.load_configuration_from_file(path)
    window = one_window.current(window)
    assert window.simulator.name == "openems"
    fields = window.mesh_tab.form.fields
    assert fields["margin"].value() == 70 and fields["refined_cellsize"].value() == 2
    assert fields["Boundaries"].value() == ["PEC"] * 5 + ["MUR"] and fields["energy_limit"].value() == -35
    assert fields["cells_per_wavelength"].value() == 15
    assert window.frequencies_tab.more_form.fields["numfreq"].value() == 201
    assert window.frequencies_tab.stop_edit.text() in ("110", "110.0")
    assert [port["portnumber"] for port in ports(window)] == [1]
    # the script is not written over: the new model gets its own name, and the short form
    assert setupEM.saved_values["model_basename"] == "run_line_new"
    assert os.path.normcase(window.protected_source_model_path) == os.path.normcase(path)
    log = window.create_model_tab.log_area.toPlainText()
    assert "sets up the simulation itself" in log and "run_line_new.py" in log
    assert "create_openems (excite_ports, settings)" in script_text(window)
    assert open(path).read() == before


def test_the_runner_of_scripts_knows_the_run_command_and_the_simulator(tmp_path):
    command = OPENEMS.script_start.run_command[0].split("=", 1)[1].strip()
    assert "gds2sim.simulators.openems.run" in command
    assert run_with_overrides._starts_solver(f'"{sys.executable}" -u -m gds2sim.simulators.openems.run .')
    assert run_with_overrides._starts_solver([sys.executable, "-m", "gds2sim.simulators.openems.run", "."])
    assert not run_with_overrides._starts_solver([sys.executable, "-m", "gds2sim.simulators.openems.running"])
    assert not run_with_overrides._starts_solver("python plot_results.py")
    # the module of the script says which simulator its create_model() builds for
    from gds2sim.simulators.openems import util_simulation_setup
    assert util_simulation_setup.SIMULATOR == "openems"
    record = str(tmp_path / "models.json")
    made = run_with_overrides._Run({}, record=record)
    run_with_overrides._record_model(made, {"sim_path": str(tmp_path), "model_basename": "m"}, ("x", "y"), "openems")
    run_with_overrides._record_model(made, {"sim_path": str(tmp_path), "model_basename": "n", "elmer": True}, None)
    with open(record) as f:
        assert [model["solver"] for model in json.load(f)] == ["openems", "elmer"]
    # the lists of script functions and packages know every simulator that is offered
    for names in simulator_choice.OFFERED.values():
        for simulator in map(simulator_choice.get, names):
            assert simulator.script_function in script_probe.CREATE_FUNCTIONS
            assert simulator.script_function in script_model.CREATE_CALLS
            assert simulator.script_package in script_probe.SCRIPT_PACKAGES
    assert script_writer.NO_VIEWER_EXPORT_LINE != script_writer.NO_GUI_EXPORT_LINE


# ---------------------------------------------------------------- Create Mesh, with the Python modules of openEMS

def wait_for(tab):
    app = QApplication.instance()
    while tab.process.state() != tab.process.ProcessState.NotRunning:
        app.processEvents()
        tab.process.waitForFinished(100)
    app.processEvents()


@pytest.mark.skipif(any(importlib.util.find_spec(module) is None for module in ("CSXCAD", "openEMS")),
                    reason="needs the Python modules of openEMS")
def test_create_mesh_builds_the_model_and_its_run_plan(program, tmp_path):  # noqa: F811
    """A few seconds: the script runs in a process of its own, as from the button. No viewer, no solver."""
    window = program("-simcfg", settings_file(tmp_path, layout(tmp_path), stackup=STACKUP, fstop=30,
                                              refined_cellsize=2))
    tab = window.create_model_tab
    tab.create_mesh()
    wait_for(tab)
    log = tab.log_area.toPlainText()
    assert "Process finished with exit code 0" in log, log
    # the designer chose a stackup for Palace and Elmer: one note, and the model is built with it
    assert log.count("is named for Palace and Elmer (FEM)") == 1
    assert not program.boxes
    script = tmp_path / "chip.py"
    assert "create_openems (excite_ports, settings)" in script.read_text(encoding="utf-8")
    folder = tmp_path / "output" / "chip_data"
    assert os.path.normcase(tab.model_folder()) == os.path.normcase(str(folder))
    plan = run.read_plan(str(folder))
    assert plan.simulator == "openems" and [step.label for step in plan] == ["openEMS"]
    assert (folder / "sub-1" / "chip.xml").is_file()
    with open(tmp_path / "chip.simcfg") as f:
        assert json.load(f)["simulator"] == "openems"


# ---------------------------------------------------------------- in a project

def test_an_openems_analysis_of_a_project_has_its_own_stackup(program, tmp_path):  # noqa: F811
    """The stackup of the project is the one for Palace and Elmer. An openEMS analysis keeps the one that the
    designer chose for it, and the other analyses keep theirs."""
    from setupsim import project_file
    project_file.close()
    em = program("-gdsfile", layout(tmp_path), "-xmlfile", STACKUP)
    em.ports_tab.update_port_from_import([PORT])
    path = str(tmp_path / "chip.simproj")
    assert project_file.save_as(em, path)
    try:
        window = project_file.add_analysis(em, "fdtd")
        window.choose_simulator("openems")
        window = one_window.current(window)
        assert window.simulator.name == "openems"
        window.file_tab.XML_file_edit.setText(FDTD_STACKUP)
        window.mesh_tab.form.fields["energy_limit"].widget.setText("-45")
        assert window.save_current_file()
        with open(path, encoding="utf-8") as f:
            written = json.load(f)
        fdtd = next(a for a in written["analyses"] if a["name"] == "fdtd")
        first = next(a for a in written["analyses"] if a["name"] != "fdtd")
        assert fdtd["simulator"] == "openems" and fdtd["settings"]["energy_limit"] == -45
        assert os.path.basename(fdtd["settings"]["SubstrateFile"]) == os.path.basename(FDTD_STACKUP)
        assert os.path.basename(written["layout"]["SubstrateFile"]) == os.path.basename(STACKUP)
        assert first["simulator"] == "palace" and "SubstrateFile" not in first["settings"]
        # each analysis shows its own stackup
        window = project_file.show(window, first["name"])
        assert window.simulator.name == "palace"
        assert os.path.basename(window.file_tab.XML_file_edit.text()) == os.path.basename(STACKUP)
        window = project_file.show(window, "fdtd")
        assert window.simulator.name == "openems"
        assert os.path.basename(window.file_tab.XML_file_edit.text()) == os.path.basename(FDTD_STACKUP)
        assert window.mesh_tab.form.fields["energy_limit"].value() == -45
    finally:
        project_file.close()
