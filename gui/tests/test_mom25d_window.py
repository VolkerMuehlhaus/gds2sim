# MoM 2.5D in the window of setupSim: it is in the list of simulators as experimental, the tabs show what it has, the
# preview is the mesh of the conductors in gmsh, the script calls create_mom25d(), Start Simulation and the preview
# need mom25d, and the check window installs it. The mom25d of an earlier setupSim is offered for replacement once.
# The last test solves a model through the window: it runs only where GDS2SIM_TEST_MOM25D_PYTHON names the python of
# a mom25d environment.
#
# Run from the folder gui:   python -m pytest tests

import json
import os
import shutil
import sys
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))

from PySide6.QtCore import QProcess  # noqa: E402
from PySide6.QtWidgets import QApplication, QFileDialog  # noqa: E402

from gds2sim.results.touchstone import read_touchstone  # noqa: E402
from gds2sim.simulators.mom25d import environment, this_computer  # noqa: E402
from gds2sim.simulators.mom25d import run as mom25d_run  # noqa: E402
from setupsim import cli_common, example_files, one_window, setupEM, simulator_choice, step_rail, update  # noqa: E402
from test_one_window import STACKUP, layout, program  # noqa: E402,F401
from test_openems_window import FDTD_STACKUP, script_text, settings_file, shown  # noqa: E402

MOM = simulator_choice.get("mom25d")


def log(window):
    return window.create_model_tab.log_area.toPlainText()


def wait_for_check(dialog, seconds=60):
    end = time.time() + seconds
    while dialog.process.state() != QProcess.NotRunning or dialog.exit_code is None:
        QApplication.processEvents()
        assert time.time() < end, "the check did not finish"
        time.sleep(0.02)
    QApplication.processEvents()


# ---------------------------------------------------------------- the list of simulators

def test_it_is_in_the_list_as_experimental(program):  # noqa: F811
    window = program()
    texts = [action.text() for action in window.simulator_menu.actions()]
    assert texts[:4] == ["AWS Palace", "Elmer EM", "openEMS", "MoM 2.5D (experimental)"]
    action = window.simulator_actions["mom25d"]
    assert action.toolTip().startswith("MoM 2.5D is experimental: its results were compared with another solver")
    assert window.simulator_actions["palace"].toolTip() in ("", "AWS Palace"), "nothing to say about the others"
    assert simulator_choice.menu_label(simulator_choice.get("palace")) == "AWS Palace"
    assert "mom25d" in one_window.simulator_names()
    # the settings files of the window are for the simulators that it offers
    assert cli_common.APP_SIMULATORS["setupEM"] == simulator_choice.OFFERED["em"]

    action.trigger()
    assert window.simulator is MOM and window.windowTitle() == "setupSim MoM 2.5D"
    assert window.check_solver_action.text() == "Check MoM 2.5D Installation..."
    assert action.toolTip().startswith("MoM 2.5D is experimental"), "also after the menu was set up again"


# ---------------------------------------------------------------- the tabs

def test_the_tabs_show_what_it_has(program):  # noqa: F811
    window = program("--simulator", "mom25d")
    assert window.simulator is MOM
    frequencies, mesh, files = window.frequencies_tab, window.mesh_tab, window.file_tab
    # a frequency range with a number of points, no step, no single frequencies, no field output
    assert frequencies.sweep_group.title() == "Frequency range"
    assert shown(frequencies.start_edit) and shown(frequencies.stop_edit)
    assert not shown(frequencies.step_edit) and not shown(frequencies.discrete_group) and not shown(frequencies.dump_group)
    assert set(frequencies.more_form.fields) == {"numfreq", "sweep_accuracy"}
    assert frequencies.start_edit.text() == "0.1", "a new model starts above 0"
    # the mesh: cells at the edges and inside, sheets of thick metal, ground planes; no box
    assert set(mesh.form.fields) == {"refined_cellsize", "inner_cellsize", "thick_metal_sheets", "ground_plane_layers",
                                     "temperature", "numThreads"}
    assert not shown(mesh.mesh_group) and not shown(mesh.boundary_box), "no simulation box"
    # the vias are taken as drawn
    assert not shown(files.viamerge_edit) and not shown(files.viamerge_label1) and not shown(files.fill_factor_box)

    window.choose_simulator("palace")
    assert shown(mesh.mesh_group) and shown(mesh.boundary_box) and shown(files.viamerge_edit)
    window.choose_simulator("mom25d")
    assert not shown(mesh.mesh_group) and not shown(files.viamerge_edit)


def test_the_preview_is_the_conductor_mesh_in_gmsh(program):  # noqa: F811
    window = program("--simulator", "mom25d")
    tab = window.create_model_tab
    assert simulator_choice.has_preview(MOM)
    assert tab.preview_model_btn.isEnabled()
    assert tab.preview_model_btn.toolTip() == "Preview conductor mesh in gmsh"
    assert tab.preview_step.status_label.text() == "Conductor mesh in gmsh"
    assert tab.preview_step.mark.state == step_rail.IDLE
    assert tab.create_model_btn.toolTip() == "Create MoM 2.5D model files"

    window.choose_simulator("palace")
    assert tab.preview_model_btn.isEnabled() and tab.preview_model_btn.toolTip() == "Preview model geometry in gmsh"
    assert tab.preview_step.status_label.text() == "Model geometry in gmsh"


def test_the_step_says_what_the_last_preview_found(program, tmp_path):  # noqa: F811
    """The solver makes the mesh of the preview, so the preview knows the cells and unknowns of the model"""
    path = settings_file(tmp_path, layout(tmp_path), simulator="mom25d", stackup=STACKUP, fstart=1.0, fstop=30.0)
    window = program(path)
    tab = window.create_model_tab
    assert tab.preview_step.status_label.text() == "Conductor mesh in gmsh"
    folder = tab.model_folder()
    os.makedirs(folder)
    for name, text in ((mom25d_run.MODEL_FILE, "{}"), ("model.msh", "")):
        with open(os.path.join(folder, name), "w") as f:
            f.write(text)
    with open(os.path.join(folder, mom25d_run.MESH_RECORD), "w") as f:
        json.dump({"format": 1, "name": "model", "cells": 1744, "unknowns": 5129,
                   "model": mom25d_run.model_checksum(folder)}, f)
    tab.refresh_steps(reread=True)
    assert tab.preview_step.status_label.text() == "Conductor mesh in gmsh\nLast: 1744 cells, 5129 unknowns"
    assert tab.preview_step.mark.state == step_rail.IDLE
    # the model was built again with other settings: the numbers are not those of this model
    with open(os.path.join(folder, mom25d_run.MODEL_FILE), "w") as f:
        f.write('{"solve": {}}')
    tab.refresh_steps(reread=True)
    assert tab.preview_step.status_label.text() == "Conductor mesh in gmsh"
    # the other simulators count nothing in a preview
    window.choose_simulator("palace")
    assert tab.preview_step.status_label.text() == "Model geometry in gmsh"


def test_a_first_frequency_of_0_becomes_the_start_value(program, tmp_path):  # noqa: F811
    path = settings_file(tmp_path, layout(tmp_path), simulator=None, stackup=STACKUP, fstart=0.0, fstop=30.0)
    window = program(path)
    frequencies = window.frequencies_tab
    assert window.simulator.name == "palace" and frequencies.start_edit.text() == "0.0"
    window.choose_simulator("mom25d")
    assert frequencies.start_edit.text() == "0.1" and frequencies.stop_edit.text() == "30.0"
    assert "fstart was 0.0 GHz. MoM 2.5D needs a first frequency above 0: it is 0.1 GHz now" in log(window)
    assert frequencies.save_values() is not False and setupEM.saved_values["fstart"] == 0.1

    # typed in: the tab says it and doesn't take it
    frequencies.start_edit.setText("0")
    assert frequencies.save_values() is False
    assert program.boxes[-1] == ("Error", "fstart must be a number above 0 for MoM 2.5D.")
    assert frequencies.start_edit.text() == "0.1" and setupEM.saved_values["fstart"] == 0.1

    # Palace takes 0
    window.choose_simulator("palace")
    frequencies.start_edit.setText("0")
    assert frequencies.save_values() is not False and setupEM.saved_values["fstart"] == 0


def test_a_settings_file_with_0_opens_with_the_start_value(program, tmp_path):  # noqa: F811
    path = settings_file(tmp_path, layout(tmp_path), simulator="mom25d", stackup=STACKUP, fstart=0.0, fstop=30.0)
    window = program(path)
    assert window.simulator is MOM and window.frequencies_tab.start_edit.text() == "0.1"
    assert "MoM 2.5D needs a first frequency above 0" in log(window)


# ---------------------------------------------------------------- script and settings file

def test_the_script_calls_create_mom25d_and_reads_the_vias_as_drawn(program, tmp_path):  # noqa: F811
    path = settings_file(tmp_path, layout(tmp_path), simulator="mom25d", stackup=STACKUP, fstart=1.0, fstop=30.0,
                         merge_polygon_size=2.0, refined_cellsize=2.0)
    window = program(path)
    text = script_text(window)
    assert "simulation_setup.create_mom25d (excite_ports, settings)" in text
    assert "merge_polygon_size" not in text, "MoM 2.5D has no such setting: the script must not ask for it"
    assert "suggest_merging=False" in text, "and the reader must not suggest it: the solver joins via arrays itself"
    for line in ("settings['refined_cellsize'] = 2.0", "settings['fstart'] = 1.0e9", "settings['numfreq'] = 401"):
        assert line in text, line
    assert "settings['boundary']" not in text and "Boundaries" not in text
    compile(text, "model.py", "exec")

    window.choose_simulator("palace")
    assert "merge_polygon_size=settings['merge_polygon_size']" in script_text(window)
    assert "suggest_merging" not in script_text(window)


def test_a_settings_file_names_it(program, tmp_path):  # noqa: F811
    path = settings_file(tmp_path, layout(tmp_path), simulator=None, stackup=STACKUP, fstart=1.0, fstop=30.0)
    assert cli_common.named_other_simulator({"simulator": "mom25d"}, "setupEM") == ""
    window = program(path)
    window.choose_simulator("mom25d")
    assert window.save_current_file()
    with open(path) as f:
        data = json.load(f)
    assert data["simulator"] == "mom25d" and data["elmer_mode"] is False
    assert data["saved_values"]["merge_polygon_size"] == 2.0, "kept for the other simulators"

    again = program(path)
    assert again.simulator is MOM and again.windowTitle().startswith("setupSim MoM 2.5D")


def test_the_stackup_is_the_one_of_a_fem_model():
    assert simulator_choice.stackup_note(MOM, STACKUP) == "", "SG13G2_FEM_300um.xml"
    assert simulator_choice.stackup_note(MOM, "SG13G2_FEM_FDTD_300um.xml") == ""
    assert simulator_choice.stackup_note(MOM, "SG13G2_MoM_300um.xml") == ""
    note = simulator_choice.stackup_note(MOM, FDTD_STACKUP)
    assert "is named for openEMS (FDTD), and this is a model for MoM 2.5D" in note


# ---------------------------------------------------------------- the solver on this computer

def test_the_preview_needs_mom25d(program, tmp_path):  # noqa: F811
    """The solver makes the mesh that the preview shows"""
    assert not environment.ready(), "the tests have no mom25d stored (conftest.py)"
    path = settings_file(tmp_path, layout(tmp_path), simulator="mom25d", stackup=STACKUP, fstart=1.0, fstop=30.0)
    window = program(path)
    tab = window.create_model_tab
    tab.preview_model()
    assert '"Preview" was not started: mom25d, the solver of MoM 2.5D models, is not installed on this computer. ' \
           'The window "Check MoM 2.5D Installation" installs it.' in log(window)
    assert tab.process.state() == QProcess.NotRunning and not os.path.isdir(tmp_path / "mom25d_model")
    dialog = window.solver_check_window
    assert dialog.windowTitle() == "Check MoM 2.5D Installation"
    wait_for_check(dialog)
    dialog.close()


def environment_with(folder, url, version="0.3.0"):
    """A folder that looks like a Python environment with a mom25d from this address. Returns its python."""
    python = environment.python_of(str(folder))
    os.makedirs(os.path.dirname(python))
    open(python, "w").close()
    packages = ("Lib", "site-packages") if os.name == "nt" else ("lib", "python3.12", "site-packages")
    info = os.path.join(str(folder), *packages, f"mom25d-{version}.dist-info")
    os.makedirs(info)
    with open(os.path.join(info, "direct_url.json"), "w", encoding="utf-8") as f:
        json.dump({"url": url, "archive_info": {}, "subdirectory": "Engine"}, f)
    return python


EARLIER = environment.MIRROR + "/archive/36d820c0c65770ab2534469615027be0313c5501.zip"     # of gds2sim 0.1.0b13


def test_the_mom25d_of_an_earlier_setupsim_is_offered_once(program, tmp_path, monkeypatch):  # noqa: F811
    """After an update of setupSim the solver is still the earlier one: the first Start or Preview opens the
    window that replaces it, the next one goes on, with whatever is there then"""
    monkeypatch.setenv(this_computer.CHOICE_ENV, str(tmp_path / "mom25d.json"))
    this_computer.store(python=environment_with(tmp_path / "env", EARLIER))
    path = settings_file(tmp_path, layout(tmp_path), simulator="mom25d", stackup=STACKUP, fstart=1.0, fstop=30.0)
    window = program(path)
    tab = window.create_model_tab
    tab.start_simulation()
    assert '"Start Simulation" was not started: mom25d, the solver of MoM 2.5D models, is the one of an earlier ' \
           'setupSim. The window "Check MoM 2.5D Installation" replaces it. Without that, "Start Simulation" uses ' \
           'the earlier one from now on. Help > Check for updates can replace it later.' in log(window)
    assert not os.path.isdir(tmp_path / "mom25d_model"), "nothing was built"
    dialog = window.solver_check_window
    assert dialog.windowTitle() == "Check MoM 2.5D Installation"
    assert dialog._other_mark == environment.OTHER_VERSION and dialog._other_install
    assert dialog._other_text.startswith("mom25d is ready, but it is the one of an earlier setupSim: ")
    assert str(tmp_path / "env") in dialog._other_text, "it is replaced where it is"
    assert dialog._install() == (sys.executable, ["-u", "-m", "gds2sim.simulators.mom25d.environment", "--install"])
    wait_for_check(dialog)
    dialog.close()
    window.solver_check_window = None

    # the designer closed the window: not asked again, for Start and for the preview
    assert window.solver_ready("Start Simulation") and window.solver_ready("Preview")
    assert window.solver_check_window is None
    assert log(window).count("is the one of an earlier setupSim") == 1
    # the menu entry still offers it
    window.check_selected_solver()
    assert window.solver_check_window._other_install
    wait_for_check(window.solver_check_window)
    window.solver_check_window.close()


def test_check_for_updates_lists_the_mom25d_that_setupsim_installed(program, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setenv(this_computer.CHOICE_ENV, str(tmp_path / "mom25d.json"))
    assert update.solvers() == [], "no mom25d"
    this_computer.store(python=environment_with(tmp_path / "own", "file:///D:/github/mom25d/Engine"))
    assert update.solvers() == [], "the one of the designer is not setupSim's to update"
    this_computer.store(python=environment_with(tmp_path / "env", EARLIER))
    (simulator, here), = update.solvers()
    assert simulator.name == "mom25d" and here["version"] == "0.3.0" and here["earlier"]

    # its button opens the check window of MoM 2.5D, also from a window with another simulator
    path = settings_file(tmp_path, layout(tmp_path), simulator="palace", stackup=STACKUP, fstart=1.0, fstop=30.0)
    window = program(path)
    assert window.simulator.name == "palace"
    window.check_own_environment(simulator)
    dialog = window.solver_check_window
    assert dialog.windowTitle() == "Check MoM 2.5D Installation" and dialog._other_install
    assert "what is new in MoM 2.5D models can be missing" in dialog._other_text
    wait_for_check(dialog)
    dialog.close()

    # a release that is newer than the one that is there, which is not an earlier one
    python = environment_with(tmp_path / "release", environment.release_address("v" + this_computer.TESTED))
    this_computer.store(python=python, installed=python)
    (_, here), = update.solvers()
    assert here == {"version": this_computer.TESTED, "earlier": False}
    monkeypatch.setattr(environment, "newest_release", lambda: "v99.0")
    assert update.newest_solver(simulator) == ("99.0", "newer")
    window.check_own_environment(simulator, newest="99.0")
    dialog = window.solver_check_window
    assert dialog._other_install and dialog._other_mark == environment.FOUND
    assert dialog._other_text.startswith("mom25d is ready. There is a newer release, 99.0: the button below installs it "
                                         f"in {tmp_path / 'release'}.")
    wait_for_check(dialog)
    dialog.close()


def test_a_mom25d_that_setupsim_did_not_install_stays(program, tmp_path, monkeypatch):  # noqa: F811
    """A designer who tries another mom25d in an environment of their own is never asked, and the check window
    has no button that would take setupSim away from it"""
    monkeypatch.setenv(this_computer.CHOICE_ENV, str(tmp_path / "mom25d.json"))
    this_computer.store(python=environment_with(tmp_path / "env", "file:///D:/github/mom25d/Engine"))
    path = settings_file(tmp_path, layout(tmp_path), simulator="mom25d", stackup=STACKUP, fstart=1.0, fstop=30.0)
    window = program(path)
    window.solver_check_window = None
    assert window.solver_ready("Start Simulation") and window.solver_check_window is None
    assert "earlier setupSim" not in log(window)
    window.check_selected_solver()
    dialog = window.solver_check_window
    assert dialog._other_mark == environment.OTHER_VERSION and not dialog._other_install
    assert dialog._other_text == ("mom25d is ready, but it is older than the one that this program was tested with: "
                                  "results can differ. setupSim did not install it, so it stays as it is.")
    wait_for_check(dialog)
    dialog.close()


def test_start_needs_mom25d_and_the_check_window_installs_it(program, tmp_path, monkeypatch):  # noqa: F811
    assert not environment.ready(), "the tests have no mom25d stored (conftest.py)"
    path = settings_file(tmp_path, layout(tmp_path), simulator="mom25d", stackup=STACKUP, fstart=1.0, fstop=30.0)
    window = program(path)
    tab = window.create_model_tab
    tab.start_simulation()
    assert '"Start Simulation" was not started: mom25d, the solver of MoM 2.5D models, is not installed on this ' \
           'computer. The window "Check MoM 2.5D Installation" installs it.' in log(window)
    assert not os.path.isdir(tmp_path / "mom25d_model"), "nothing was built"

    dialog = window.solver_check_window
    assert dialog.windowTitle() == "Check MoM 2.5D Installation"
    wait_for_check(dialog)
    assert dialog.exit_code == 2 and environment.NOT_READY in dialog.output.toPlainText()
    assert dialog.status.text().startswith("mom25d, the solver of MoM 2.5D models, is not installed on this computer. "
                                           '"Install mom25d" installs it from GitHub into a Python environment of '
                                           "its own (")
    assert environment.default_folder() in dialog.status.text()
    assert shown(dialog.install_button) and dialog.install_button.text() == "Install mom25d"
    assert dialog._install() == (sys.executable, ["-u", "-m", "gds2sim.simulators.mom25d.environment", "--install"])
    # for a mom25d that is there already: the python program of its environment
    assert shown(dialog.existing_button) and dialog.existing_button.text() == "Use an Existing mom25d..."
    assert dialog.status.text().endswith('If it is installed already, "Use an Existing mom25d..." asks for the '
                                         'python program of its environment.')
    assert "--use <the python of that environment>" in dialog.output.toPlainText()
    asked = []
    monkeypatch.setattr(QFileDialog, "getOpenFileName",
                        lambda *a, **k: (asked.append(a[1]) or "", ""))
    assert dialog._existing() is None and asked == ["The python program of the environment that has mom25d"]
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: ("D:/own/Scripts/python.exe", ""))
    assert dialog._existing() == (sys.executable, ["-u", "-m", "gds2sim.simulators.mom25d.environment", "--use",
                                                   "D:/own/Scripts/python.exe"])

    # the menu entry opens the same window
    window.check_selected_solver()
    assert window.solver_check_window is not dialog
    assert window.solver_check_window.windowTitle() == "Check MoM 2.5D Installation"
    wait_for_check(window.solver_check_window)
    window.solver_check_window.close()


def test_a_model_is_solved_through_the_window(program, tmp_path):  # noqa: F811
    python = os.environ.get("GDS2SIM_TEST_MOM25D_PYTHON")
    if not python:
        pytest.skip("GDS2SIM_TEST_MOM25D_PYTHON doesn't name the python of a mom25d environment")
    before = this_computer.read_choice()
    this_computer.store(python=python)
    try:
        # the inductor with a ground frame of the examples, as a MoM 2.5D model
        source = os.path.join(example_files.FOLDER, "palace_inductor_frame")
        for name in os.listdir(source):
            shutil.copy(os.path.join(source, name), tmp_path)
        path = str(tmp_path / "palace_inductor_frame.simcfg")
        with open(path) as f:
            data = json.load(f)
        data["simulator"] = "mom25d"
        data["saved_values"].update(model_basename="frame", fstart=1.0, numfreq=21)
        with open(path, "w") as f:
            json.dump(data, f)

        window = program(path)
        tab = window.create_model_tab
        tab.start_simulation()
        end = time.time() + 300
        QApplication.processEvents()
        while (tab._running_step() or tab.process.state() != QProcess.NotRunning) and time.time() < end:
            QApplication.processEvents()
            time.sleep(0.05)
        for _ in range(20):
            QApplication.processEvents()
            time.sleep(0.05)
        text = log(window)
        assert "Step 1 of 1: MoM 2.5D" in text and "--- Simulation finished ---" in text, text
        assert "WARNING" not in text, text
        result = read_touchstone(str(tmp_path / "mom25d_model" / "frame_data" / "frame.s2p"))
        assert result.s.shape == (21, 2, 2)
        assert tab.simulation_step.status_label.text().startswith("Finished")

        # the S-parameter window finds the result
        window.open_result_viewer()
        QApplication.processEvents()
        viewer = window.result_viewer_window
        assert [os.path.basename(shown) for shown in viewer._master_files] == ["frame.s2p"]
        assert viewer._last_n == 2
        viewer.close()
    finally:
        os.remove(this_computer.choice_path())
        if before:
            this_computer.store(**before)
