# openEMS in the window of setupSim (step 6, item 7): the tabs show the settings of openEMS, the script is the short
# form that ends with create_openems(), the settings file names the simulator, Create Mesh builds the model files and
# the run plan. The designer chooses the stackup: setupSim only says when its name is for the other kind of simulator.
#
# Run from the folder gui:   python -m pytest tests

import importlib.util
import json
import os
import sys
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))

from PySide6.QtWidgets import QApplication, QComboBox, QDialog  # noqa: E402

import gds2sim  # noqa: E402
from gds2sim import run  # noqa: E402
from gds2sim.core import settings as described  # noqa: E402
from setupsim import (one_window, run_with_overrides, script_model, script_probe, script_writer,  # noqa: E402
                      settings_form, setup_common, simulator_choice, setupEM)
from test_one_window import PORT, STACKUP, layout, ports, program  # noqa: E402,F401

FDTD_STACKUP = os.path.join(os.path.dirname(gds2sim.__file__), "XML_stackups", "legacy",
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


def box_sides(window):
    """the boundary of the six sides, the dielectric oversize and the air layer, as the Mesh tab saves them"""
    assert window.mesh_tab.save_values()
    saved = setupEM.saved_values
    return saved["Boundaries"], saved["margin"], saved["air_around"]


def script_text(window):
    window.save_all_tabs()
    window.modeleditor_tab.create_model_text()
    return window.modeleditor_tab.model_edit.toPlainText()


# ---------------------------------------------------------------- the tabs

def test_the_tabs_show_what_openems_has(program):  # noqa: F811
    window = program("--simulator", "openems")
    assert window.windowTitle() == "setupSim openEMS" and window.simulator_actions["openems"].isChecked()
    frequencies, mesh = window.frequencies_tab, window.mesh_tab
    # a frequency range and the number of points: no step, no single frequencies
    assert frequencies.sweep_group.title() == "Frequency range"
    assert shown(frequencies.start_edit) and shown(frequencies.stop_edit)
    assert not shown(frequencies.step_edit) and not shown(frequencies.discrete_group)
    assert set(frequencies.more_form.fields) == {"numfreq", "fdump_fields"}
    assert frequencies.more_form.fields["numfreq"].value() == 401
    # field output: fdump, and the fields as check boxes in its box, greyed out while fdump is empty
    assert shown(frequencies.dump_group) and shown(frequencies.fdump_edit)
    choice = frequencies.more_form.fields["fdump_fields"]
    assert frequencies.dump_group.isAncestorOf(choice.row) and not frequencies.sweep_group.isAncestorOf(choice.row)
    assert choice.value() == ["E"] and not choice.row.isEnabled()
    frequencies.fdump_edit.setText("20, 30")
    assert choice.row.isEnabled()
    choice.widget.boxes["J"].setChecked(True)
    assert frequencies.save_values() is not False
    assert setupEM.saved_values["fdump"] == [20, 30] and setupEM.saved_values["fdump_fields"] == ["E", "J"]
    assert "fdump_fields" not in mesh.form.fields, "not in the Mesh tab"
    # mesh and solver come from the description of the settings
    fields = mesh.form.fields
    for key in ("refined_cellsize", "cells_per_wavelength", "energy_limit", "numThreads"):
        assert key in fields, key
    for key in ("order", "meshsize_max", "adaptive_mesh_iterations", "conductor_model", "boundary", "iterative"):
        assert key not in fields, key
    assert mesh.mesh_order_box is None and mesh.AMR_iterations_edit is None
    # the sides of the box have the fields of Palace and Elmer, with the boundaries of openEMS: one for all six
    # sides, and no rows of their own
    for key in ("Boundaries", "margin", "air_around"):
        assert key not in fields, key
    assert shown(mesh.boundary_box) and shown(mesh.margins_edit) and shown(mesh.airaround_edit)
    assert shown(mesh.boundary_override_btn) and mesh.boundary_override_btn.text() == "Advanced..."
    assert [mesh.boundary_box.itemText(i) for i in range(mesh.boundary_box.count())] == \
        ["PEC", "PMC", "Absorbing (MUR)", "Absorbing (PML_8)"]
    # the start values are the ones of the example scripts of gds2openEMS
    assert mesh.boundary_box.currentText() == "PEC" and mesh.margins_edit.text() == "50"
    assert mesh.airaround_edit.text() == "0", "openEMS has no air around the stackup unless it is asked for"
    # for "set by the script"
    assert window.generated_setting_widgets("Boundaries") == (mesh, [mesh.boundary_box])
    window.save_all_tabs()
    saved = setupEM.saved_values
    assert {key: saved[key] for key in ("refined_cellsize", "cells_per_wavelength", "energy_limit", "margin",
                                        "air_around", "Boundaries", "numfreq")} == \
        {"refined_cellsize": 1.0, "cells_per_wavelength": 20.0, "energy_limit": -40.0, "margin": 50,
         "air_around": 0, "Boundaries": ["PEC"] * 6, "numfreq": 401}
    # what the window had for Palace before stays in the settings, for the way back, and is not in the script
    text = script_text(window)
    assert "settings['boundary']" not in text and "settings['order']" not in text and "fstep" not in text


def test_the_buttons_say_what_they_do_for_the_simulator(program):  # noqa: F811
    window = program("--simulator", "openems")
    tab = window.create_model_tab

    def texts(tab):
        """what the steps Preview and Mesh say: their tooltips, the status of the preview, the title of the second"""
        return [tab.preview_model_btn.toolTip(), tab.create_model_btn.toolTip(),
                tab.preview_step.status_label.text(), tab.mesh_step.title_label.text()]

    openems = ["Preview model and mesh in AppCSXCAD", "Create openEMS model files",
               "Model and mesh in AppCSXCAD", "Model files"]
    others = ["Preview model geometry in gmsh", "Create mesh and simulation settings file",
              "Model geometry in gmsh", "Mesh"]
    assert texts(tab) == openems and "from the current settings" in tab.create_run_btn.toolTip()
    window.set_simulator("palace")
    assert texts(tab) == others and "from the current settings" not in tab.create_run_btn.toolTip()
    window.set_simulator("openems")
    assert texts(tab) == openems
    assert texts(program("--simulator", "elmer_thermal").create_model_tab) == others


def test_one_boundary_for_all_sides_and_single_sides_in_their_window(program, monkeypatch):  # noqa: F811
    """as for Palace: one list sets all six sides, "Advanced..." opens the window for single sides"""
    window = program("--simulator", "openems")
    mesh = window.mesh_tab
    mesh.boundary_box.setCurrentText("Absorbing (MUR)")
    mesh.airaround_edit.setText("100")
    assert box_sides(window) == (["MUR"] * 6, 50, 100)
    assert "settings['Boundaries'] = ['MUR', 'MUR', 'MUR', 'MUR', 'MUR', 'MUR']" in script_text(window)

    # the window gets the boundaries of openEMS, and the port wall for the sides where a line can end
    captured = {}

    class Recorded(setupEM.BoxSidesOverrideDialog):
        def __init__(self, *args, **kwargs):
            captured.update(kwargs, args=args)
            super().__init__(*args, **kwargs)

        def exec(self):
            for side, value in (("zmin", "PEC"), ("zmax", "PML_8")):
                self._bc_boxes[side].setCurrentIndex(self._bc_boxes[side].findData(value))
            self._air_edits["zmin"].setText("0")
            self._margin_edits["xmax"].setText("20")
            self._on_ok()
            captured["choices"] = {side: [(box.itemText(i), box.itemData(i)) for i in range(box.count())]
                                   for side, box in self._bc_boxes.items()}
            return QDialog.Accepted

    monkeypatch.setattr(setupEM, "BoxSidesOverrideDialog", Recorded)
    mesh.open_box_sides_override_dialog()
    assert captured["allow_port_wall"] is True
    plain = [("default (Absorbing (MUR))", None), ("PEC", "PEC"), ("PMC", "PMC"), ("Absorbing (MUR)", "MUR"),
             ("Absorbing (PML_8)", "PML_8")]
    for side, choices in captured["choices"].items():
        assert choices == plain + ([] if side in ("zmin", "zmax") else [("Port wall", "PORTWALL")]), side
    assert mesh._box_side_overrides == {"xmax": {"margin": 20.0}, "zmin": {"bc": "PEC", "air": 0.0},
                                        "zmax": {"bc": "PML_8"}}
    assert mesh.boundary_override_btn.text() == "Advanced... (3)"
    assert "zmax (top): Absorbing (PML_8)" in mesh.boundary_override_btn.toolTip()
    assert box_sides(window) == (["MUR", "MUR", "MUR", "MUR", "PEC", "PML_8"], [50, 20, 50, 50],
                                 [100, 100, 100, 100, 0, 100])
    text = script_text(window)
    assert "settings['Boundaries'] = ['MUR', 'MUR', 'MUR', 'MUR', 'PEC', 'PML_8']" in text
    assert "settings['margin'] = [50.0, 20.0, 50.0, 50.0]" in text
    assert "settings['air_around'] = [100.0, 100.0, 100.0, 100.0, 0.0, 100.0]" in text
    # the box in the layout preview
    sides = window.box_sides_for_preview()
    assert sides["xmin"]["bc"] == "Absorbing (MUR)" and sides["zmin"]["bc"] == "PEC" and not sides["zmin"]["portwall"]
    assert sides["xmax"]["margin"] == 20 and sides["zmin"]["air"] == 0 and sides["zmax"]["air"] == 100


def test_the_boundaries_of_a_file_are_one_list_and_the_sides_that_differ(program, tmp_path):  # noqa: F811
    """the most common boundary is the one of the tab, the other sides are in the window for single sides"""
    path = settings_file(tmp_path, layout(tmp_path), Boundaries=["MUR", "MUR", "MUR", "MUR", "PEC", "PML_8"],
                         margin=[80, 80, 80, 30], air_around=[0, 0, 0, 0, 0, 400])
    mesh = program("-simcfg", path).mesh_tab
    assert mesh.boundary_box.currentText() == "Absorbing (MUR)"
    assert mesh.margins_edit.text() == "80" and mesh.airaround_edit.text() == "0"
    assert mesh._box_side_overrides == {"ymax": {"margin": 30.0}, "zmin": {"bc": "PEC"},
                                        "zmax": {"bc": "PML_8", "air": 400.0}}
    assert box_sides(one_window.current(mesh.MainWindow)) == \
        (["MUR", "MUR", "MUR", "MUR", "PEC", "PML_8"], [80, 80, 80, 30], [0, 0, 0, 0, 0, 400])
    # one word for all sides, in small letters, and a file without the settings: the start values
    for values, expected in ((dict(Boundaries="pmc"), ["PMC"] * 6), ({}, ["PEC"] * 6)):
        path = settings_file(tmp_path, layout(tmp_path), name="next.simcfg", **values)
        window = program("-simcfg", path)
        assert window.mesh_tab._box_side_overrides == {} and box_sides(window) == (expected, 50, 0)


def test_a_boundary_that_the_list_does_not_have_is_kept(program, tmp_path):  # noqa: F811
    """openEMS has PML of other thicknesses, which a script can name: the value gets an entry and is not replaced"""
    path = settings_file(tmp_path, layout(tmp_path), Boundaries=["PML_12"] * 4 + ["PEC", "PML_12"])
    window = program("-simcfg", path)
    mesh = window.mesh_tab
    assert mesh.boundary_box.currentText() == "PML_12" and mesh._box_side_overrides == {"zmin": {"bc": "PEC"}}
    assert box_sides(window)[0] == ["PML_12"] * 4 + ["PEC", "PML_12"]
    # also after a look at another simulator
    window.set_simulator("palace")
    assert mesh.boundary_box.findText("PML_12") == -1 and mesh.boundary_box.currentText() == "Absorbing"
    window.set_simulator("openems")
    assert mesh.boundary_box.currentText() == "PML_12" and box_sides(window)[0] == ["PML_12"] * 4 + ["PEC", "PML_12"]


def test_the_box_sides_of_palace_and_openems_are_kept_apart(program):  # noqa: F811
    """ABC is no boundary of openEMS and MUR none of Palace, and the box of a grid is another one: each simulator
    shows what it had in this window, a new one its start values"""
    window = program()
    mesh = window.mesh_tab
    mesh.boundary_box.setCurrentText("PMC")
    mesh.margins_edit.setText("300")
    mesh.airaround_edit.setText("250")
    mesh._box_side_overrides = {"zmin": {"bc": "PEC", "air": 0.0}}
    mesh._update_boundary_override_button_label()
    window.set_simulator("openems")
    assert [mesh.boundary_box.itemText(i) for i in range(mesh.boundary_box.count())][2:] == \
        ["Absorbing (MUR)", "Absorbing (PML_8)"]
    assert mesh.boundary_box.currentText() == "PEC" and mesh.margins_edit.text() == "50"
    assert mesh.airaround_edit.text() == "0" and mesh._box_side_overrides == {}
    assert mesh.boundary_override_btn.text() == "Advanced..."
    mesh.boundary_box.setCurrentText("Absorbing (MUR)")
    mesh._box_side_overrides = {"zmax": {"air": 500.0}}
    # Palace and Elmer have the same box
    window.set_simulator("elmer")
    assert [mesh.boundary_box.itemText(i) for i in range(mesh.boundary_box.count())] == ["Absorbing", "PEC", "PMC"]
    assert mesh.boundary_box.currentText() == "PMC" and mesh.margins_edit.text() == "300"
    assert mesh.airaround_edit.text() == "250" and mesh._box_side_overrides == {"zmin": {"bc": "PEC", "air": 0.0}}
    window.set_simulator("palace")
    assert mesh.boundary_box.currentText() == "PMC" and mesh._box_side_overrides == {"zmin": {"bc": "PEC", "air": 0.0}}
    window.save_all_tabs()
    assert setupEM.saved_values["boundary"] == ["PMC"] * 4 + ["PEC", "PMC"]
    window.set_simulator("openems")
    assert mesh.boundary_box.currentText() == "Absorbing (MUR)" and mesh._box_side_overrides == {"zmax": {"air": 500.0}}
    assert box_sides(window) == (["MUR"] * 6, 50, [0, 0, 0, 0, 0, 500])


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
    assert mesh.margins_edit.text() == "50"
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


def test_field_output_and_the_via_correction_for_openems(program):  # noqa: F811
    window = program()
    window.frequencies_tab.fdump_edit.setText("10")
    window.save_all_tabs()
    assert shown(window.create_model_tab.viewer_btn)
    window.set_simulator("openems")
    assert shown(window.create_model_tab.viewer_btn), "openEMS has field output at the frequencies of fdump too"
    window.save_all_tabs()
    assert shown(window.file_tab.fill_factor_box)
    assert "settings['fill_factor_correction'] = True" in script_text(window)
    assert "settings['fdump'] = [10e9]" in script_text(window) and "settings['fdump_fields'] = ['E']" in script_text(window)
    window.frequencies_tab.fdump_edit.setText("")
    assert "fdump" not in script_text(window), "which fields: only with field output"


def test_the_check_names_the_chosen_solver(program):  # noqa: F811
    window = program()
    for name, solver in (("elmer", "Elmer"), ("openems", "openEMS"), ("palace", "Palace")):
        window.set_simulator(name)
        assert window.check_solver_action.text() == f"Check {solver} Installation..."
    assert "engines" not in window.check_solver_action.toolTip()


def test_check_solver_installation_says_what_openems_misses(program, monkeypatch):  # noqa: F811
    window = program("--simulator", "openems")
    shown_engines = []
    monkeypatch.setattr(type(window), "choose_engine", lambda self, *a, **k: shown_engines.append(a))
    started = []
    monkeypatch.setattr(type(window), "check_solver_installation", lambda self, *a, **k: started.append(a))

    # the Python modules are missing: the window that installs them
    modules = window.simulator.python_modules
    dialogs = []
    monkeypatch.setattr(window._solver_check_module(), "SolverCheckDialog",
                        lambda *a, **k: dialogs.append(k) or QDialog(window))
    monkeypatch.setattr(modules, "missing", lambda: ["CSXCAD"])
    window.check_solver_action.trigger()
    assert len(dialogs) == 1 and dialogs[0]["solver"] == "openEMS" and not shown_engines and not program.boxes
    monkeypatch.setattr(modules, "missing", lambda: [])
    monkeypatch.setattr(modules, "load_error", lambda: "")

    monkeypatch.setattr(type(window.simulator), "installed", lambda self: ["The Python module CSXCAD is not installed"])
    window.check_solver_action.trigger()
    assert not started, "no test models of gds2palace for openEMS"
    title, text = program.boxes[-1]
    assert title == "Check openEMS Installation" and "openEMS" in text and "CSXCAD" in text and not shown_engines
    monkeypatch.setattr(type(window.simulator), "installed", lambda self: [])
    window.check_solver_action.trigger()
    assert len(shown_engines) == 1 and not started, "nothing is missing: the window with the engines"
    window.set_simulator("palace")
    window.check_solver_action.trigger()
    assert started == [("Palace",)]


def test_without_the_modules_no_script_is_started(program, tmp_path, monkeypatch):  # noqa: F811
    window = program("--simulator", "openems")
    tab, modules = window.create_model_tab, window.simulator.python_modules
    created, dialogs = [], []
    monkeypatch.setattr(type(tab), "create_model", lambda self: created.append(1))
    monkeypatch.setattr(window._solver_check_module(), "SolverCheckDialog",
                        lambda *a, **k: dialogs.append(k) or QDialog(window))
    monkeypatch.setattr(modules, "missing", lambda: ["CSXCAD", "openEMS"])
    files = dict(GdsFile=layout(tmp_path), SubstrateFile=FDTD_STACKUP)
    window.saved_values.update(files)
    for number, button in enumerate((tab.preview_model, tab.create_mesh, tab.start_simulation), 1):
        tab.log_area.clear()
        button()
        text = tab.log_area.toPlainText()
        assert len(dialogs) == number and not created
        assert "was not started" in text and "Check openEMS Installation" in text and len(text.strip().splitlines()) == 1

    # they are installed now: loaded once in a process of its own, then only looked for
    loaded = []
    monkeypatch.setattr(modules, "missing", lambda: [])
    monkeypatch.setattr(modules, "load_error", lambda: loaded.append(1) or "")
    tab.preview_model()
    tab.create_mesh()
    assert len(created) == 2 and len(loaded) == 1 and len(dialogs) == 3

    # Palace needs none of it
    monkeypatch.setattr(modules, "missing", lambda: ["CSXCAD", "openEMS"])
    window.set_simulator("palace")
    window.saved_values.update(files)
    tab.preview_model()
    assert len(created) == 3 and len(dialogs) == 3


def test_on_linux_the_button_builds_the_modules(program, monkeypatch):  # noqa: F811
    window = program("--simulator", "openems")
    modules, solver_check = window.simulator.python_modules, window._solver_check_module()
    monkeypatch.setattr(modules, "missing_tools", lambda: ["a C++ compiler (package g++)"])
    assert window._choose_openems_source() is None
    assert "g++" in program.boxes[-1][1], "said before the folders are asked for"
    monkeypatch.setattr(modules, "missing_tools", lambda: [])

    def choose(dialog):
        dialog.source, dialog.folder = "/code/openEMS-Project", "/opt/openEMS"
        return QDialog.Accepted
    monkeypatch.setattr(solver_check.OpenEMSFoldersDialog, "exec", choose)
    program_, arguments = window._choose_openems_source()
    assert program_ == sys.executable
    assert arguments[-4:] == ["--folder", "/opt/openEMS", "--source", "/code/openEMS-Project"]
    monkeypatch.setattr(solver_check.OpenEMSFoldersDialog, "exec", lambda dialog: QDialog.Rejected)
    assert window._choose_openems_source() is None


# ---------------------------------------------------------------- the settings file

def test_a_settings_file_names_openems(program, tmp_path):  # noqa: F811
    path = settings_file(tmp_path, layout(tmp_path), fstop=30, Boundaries=["MUR"] * 6, energy_limit=-45)
    window = program("-simcfg", path)
    assert window.simulator.name == "openems" and not program.boxes
    assert window.mesh_tab.boundary_box.currentText() == "Absorbing (MUR)" and not window.mesh_tab._box_side_overrides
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


@pytest.mark.parametrize("name", ["palace", "elmer"])
def test_a_file_saved_for_another_simulator_opens_with_it(program, tmp_path, name):  # noqa: F811
    """The file of an openEMS model that is saved for Palace or Elmer is a file for that simulator. The entries of a
    layout tool in it stay."""
    path = settings_file(tmp_path, layout(tmp_path))
    with open(path) as f:
        data = json.load(f)
    with open(path, "w") as f:
        json.dump(dict(data, layout_tool={"cell": "line"}), f)
    window = program("-simcfg", path)
    assert window.simulator.name == "openems"
    window.choose_simulator(name)
    assert window.save_current_file()
    with open(path) as f:
        written = json.load(f)
    assert "simulator" not in written and written["elmer_mode"] is (name == "elmer")
    assert written["layout_tool"] == {"cell": "line"}
    window.load_configuration_from_file(path)
    assert window.simulator.name == name
    # and back to openEMS
    window.choose_simulator("openems")
    assert window.save_current_file()
    with open(path) as f:
        assert json.load(f)["simulator"] == "openems"


def test_the_settings_file_next_to_a_script_gets_the_simulator_too(program, tmp_path):  # noqa: F811
    path = settings_file(tmp_path, layout(tmp_path))
    window = program("-simcfg", path)
    window.choose_simulator("palace")
    assert window.write_model_config(os.path.splitext(path)[0] + ".py")
    with open(path) as f:
        assert simulator_choice.from_config(json.load(f)).name == "palace"


def test_what_stays_in_a_settings_file():
    old = {"simulator": "openems", "elmer_mode": False, "pieces": [1]}
    assert simulator_choice.kept_entries(old, simulator_choice.config_entry(simulator_choice.get("palace"))) == \
        {"elmer_mode": False, "pieces": [1]}
    assert simulator_choice.kept_entries(old, {"thermal": {}}) == old       # a thermal file has no such choice


# ---------------------------------------------------------------- the stackup: the designer chooses

@pytest.mark.parametrize("simulator, stackup, word", [
    ("openems", "D:/x/SG13G2_FEM_300um.xml", "FEM"), ("palace", "SG13G2_FDTD_300um.xml", "FDTD"),
    ("elmer", "sg13g2_fdtd.xml", "FDTD"), ("elmer_thermal", "IntM4TM2_FDTD_300um.xml", "FDTD"),
    ("openems", "SG13G2_FDTD_300um.xml", None), ("palace", "SG13G2_FEM_300um_passi3D.xml", None),
    ("openems", "SG13G2_nosub.xml", None), ("palace", "my_stack.xml", None), ("openems", "FEMTO_process.xml", None),
    ("openems", "", None), ("openems", None, None),
    ("openems", "SG13G2_FEM_FDTD_300um.xml", None), ("palace", "SG13G2_FEM_FDTD_300um_passi3D.xml", None),
    ("elmer_thermal", "SG13G2_FEM_FDTD_300um_passicut.xml", None), ("openems", "SG13CMOS5L_FEM_FDTD_300um.xml", None),
    ("palace", "IntM4TM2_FEM_FDTD_300um.xml", None),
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
    text = script_text(window)
    # gds2openEMS from PyPI has no create_openems(): the script names the package that it needs
    assert "from gds2sim.openems import *" in text and "gds2palace" not in text and "gds2openEMS" not in text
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
        f.write(script_text(window))
    return path


NEEDS_OPENEMS = pytest.mark.skipif(any(importlib.util.find_spec(module) is None for module in ("CSXCAD", "openEMS")),
                                   reason="needs the Python modules of openEMS")


@NEEDS_OPENEMS
def test_a_script_with_the_old_name_is_read_the_same(program, tmp_path):  # noqa: F811
    """Until 2026-12-19, setupSim wrote "from gds2openEMS import *". The two names are the same modules here."""
    window = program("-simcfg", settings_file(tmp_path, layout(tmp_path), fstop=30, energy_limit=-45))
    path = write_script(window, tmp_path)
    with open(path, encoding="utf-8") as f:
        text = f.read()
    for old in (text.replace("gds2sim.openems import", "gds2openEMS import"), "# was: gds2openEMS\n" + text):
        with open(path, "w", encoding="utf-8") as f:
            f.write(old)
        probe = script_probe.probe_script(path)
        assert probe.ok and probe.create_call == "create_openems", probe.error
        assert [p["portnumber"] for p in probe.ports] == [1] and probe.values["energy_limit"] == -45
        assert window._in_place_problem(path) == ""


@NEEDS_OPENEMS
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
    assert box_sides(window)[0] == ["PEC", "PEC", "MUR", "MUR", "PEC", "PEC"]
    assert window.frequencies_tab.stop_edit.text() in ("30", "30.0")
    assert [port["portnumber"] for port in ports(window)] == [1]
    window.mesh_tab.form.fields["energy_limit"].widget.setText("-60")
    assert window.save_current_file()
    with open(path, encoding="utf-8") as f:
        text = f.read()
    assert "settings['energy_limit'] = -60" in text and "create_openems (excite_ports, settings)" in text


def test_an_openems_script_is_typed_in_the_code_tab(program, tmp_path):  # noqa: F811
    window = program("-simcfg", settings_file(tmp_path, layout(tmp_path), fstop=30, energy_limit=-45))
    path = write_script(window, tmp_path)
    window.load_configuration_from_file(path, in_place=True)
    window = one_window.current(window)
    editor = window.modeleditor_tab.model_edit
    window.tabs_widget.setCurrentWidget(window.modeleditor_tab)
    editor.setPlainText(editor.toPlainText().replace("settings['energy_limit'] = -45", "settings['energy_limit'] = -55  # x"))
    window.tabs_widget.setCurrentWidget(window.mesh_tab)
    assert window.simulator.name == "openems" and window.mesh_tab.form.fields["energy_limit"].value() == -55
    assert window.save_script_in_place()
    with open(path, encoding="utf-8") as f:
        assert "settings['energy_limit'] = -55  # x" in f.read()


def test_a_generated_openems_script_is_edited_in_place(program, tmp_path, monkeypatch):  # noqa: F811
    from PySide6.QtWidgets import QMessageBox
    asked = []
    monkeypatch.setattr(QMessageBox, "question", staticmethod(
        lambda parent, title, text, *a, **k: asked.append(text) or QMessageBox.Discard))
    opened = settings_file(tmp_path, layout(tmp_path), fstop=30, energy_limit=-45)
    before = open(opened).read()
    window = program("-simcfg", opened)
    window.saved_values.update(sim_path=str(tmp_path), model_basename="line_new")
    window.load_all_tabs()
    window.tabs_widget.setCurrentWidget(window.modeleditor_tab)
    window.modeleditor_tab.code_pane.edit_button.click()
    assert window.script_model is not None and window.simulator.name == "openems"
    assert (tmp_path / "line_new.py").is_file() and not window.script_has_unsaved_changes()
    # another model name: a new settings file, the one that was opened stays as it was
    assert not asked and (tmp_path / "line_new.simcfg").is_file() and open(opened).read() == before


def test_the_buttons_give_the_script_their_switches_when_they_start_it(program, tmp_path, monkeypatch):  # noqa: F811
    """One text for the Code tab, File > Export and the file of Create Model. What Preview and Create Mesh need comes
    with the command, so the file can be started outside setupSim, whatever button was used last."""
    window = program("-simcfg", settings_file(tmp_path, layout(tmp_path), fstop=30))
    tab, started = window.create_model_tab, []
    monkeypatch.setattr(tab.process, "start", lambda python, args: started.append(args))
    setupEM.saved_values.update(sim_path=str(tmp_path), model_basename="line_model")
    window.load_all_tabs()
    texts = []
    for button, switches in ((tab.preview_model, ["preview_only=True", "no_preview=False"]),
                             (tab.create_mesh, ["preview_only=False", "no_preview=True"])):
        button()
        args = started.pop()
        assert os.path.basename(args[0]) == "run_with_overrides.py" and os.path.basename(args[1]) == "line_model.py"
        assert "--no-solver" in args and [args[i + 1] for i, arg in enumerate(args) if arg == "--set"] == switches
        assert "--first-only" not in args and "--record" not in args     # those are for a script edited in place
        with open(args[1], encoding="utf-8") as f:
            texts.append(f.read())
    assert texts[0] == texts[1] == script_text(window).strip()
    assert "start_simulation = False" in texts[0] and "if start_simulation:" in texts[0]
    assert "preview_only" not in texts[0] and "no_preview" not in texts[0]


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
    assert window.mesh_tab.margins_edit.text() == "70" and fields["refined_cellsize"].value() == 2
    assert box_sides(window)[0] == ["PEC"] * 5 + ["MUR"] and fields["energy_limit"].value() == -35
    assert fields["cells_per_wavelength"].value() == 15
    assert window.frequencies_tab.more_form.fields["numfreq"].value() == 201
    assert window.frequencies_tab.stop_edit.text() in ("110", "110.0")
    assert [port["portnumber"] for port in ports(window)] == [1]
    # the script is not written over: the new model gets its own name, and the short form
    assert setupEM.saved_values["model_basename"] == "run_line_new"
    assert os.path.normcase(window.protected_source_model_path) == os.path.normcase(path)
    log = window.create_model_tab.log_area.toPlainText()
    assert "sets up the simulation itself" in log and "run_line_new.py" in log
    assert "is not run" in log and "is not taken over" in log
    assert "create_openems (excite_ports, settings)" in script_text(window)
    assert open(path).read() == before


def test_an_openems_script_that_simulates_is_never_run_by_the_import(program, tmp_path, monkeypatch):  # noqa: F811
    """runOpenEMS() needs no openEMS import in the script, and runs all ports. A quote in UTF-8 hid the import."""
    layout(tmp_path)
    monkeypatch.setattr(setup_common, "probe_script", lambda path: pytest.fail("the script was run"))
    short = LONG_FORM % FDTD_STACKUP
    short = short[:short.index("FDTD = openEMS")] + "simulation_setup.runOpenEMS ([1], settings)\n"
    short = "\n".join(line for line in short.split("\n") if "import openEMS" not in line and "CSXCAD" not in line)
    assert "import openEMS" not in short
    for number, text in enumerate((short, "# \u201cquoted\u201d\n" + LONG_FORM % FDTD_STACKUP)):
        path = tmp_path / f"line{number}.py"
        path.write_text(text, encoding="utf-8")
        window = program()
        assert "sets up the simulation itself" in window._in_place_problem(str(path))
        window.load_configuration_from_file(str(path))
        window = one_window.current(window)
        assert window.simulator.name == "openems"
        assert setupEM.saved_values["model_basename"] == f"line{number}_new"
        assert window.mesh_tab.form.fields["energy_limit"].value() == -35
    # a call in a comment doesn't count
    assert not simulator_choice.sets_up_openems_itself("# no runSimulation() here\nsimulation_setup.create_openems(p, s)")


@NEEDS_OPENEMS
def test_own_code_after_create_openems(program, tmp_path):  # noqa: F811
    """The import stops at create_openems(). The own code after it runs when the files are created."""
    window = program("-simcfg", settings_file(tmp_path, layout(tmp_path), fstop=30, refined_cellsize=2))
    path = write_script(window, tmp_path)
    with open(path, "a", encoding="utf-8") as f:
        f.write("\nopen('own_code.txt', 'w').close()\n")
    probe = script_probe.probe_script(path)
    assert probe.ok and not (tmp_path / "own_code.txt").exists()
    window.load_configuration_from_file(path, in_place=True)
    window = one_window.current(window)
    tab = window.create_model_tab
    tab.create_mesh()
    wait_for(tab)
    assert "Process finished with exit code 0" in tab.log_area.toPlainText(), tab.log_area.toPlainText()
    assert (tmp_path / "own_code.txt").exists()


@NEEDS_OPENEMS
def test_the_runner_of_scripts_knows_the_run_command_and_the_simulator(tmp_path):
    assert run_with_overrides._starts_solver(f'"{sys.executable}" -u -m gds2sim.simulators.openems.run .')
    assert run_with_overrides._starts_solver([sys.executable, "-m", "gds2sim.simulators.openems.run", "."])
    assert not run_with_overrides._starts_solver([sys.executable, "-m", "gds2sim.simulators.openems.running"])
    assert run_with_overrides._starts_solver(["run_openems.bat"]) and run_with_overrides._starts_solver("./run_openems --force")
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
    with open(tmp_path / "line.simcfg") as f:          # the settings file that is open
        saved = json.load(f)
    assert saved["simulator"] == "openems" and saved["written_with"] == "chip.py"


# ---------------------------------------------------------------- Start Simulation creates the files first

def built_here(tab):
    """Wait until the files are created, and until what comes after it is done."""
    wait_for(tab)
    for _ in range(3):
        QApplication.instance().processEvents()


@pytest.fixture
def small_model(program, tmp_path, monkeypatch):  # noqa: F811
    """A small openEMS model in the window. started: the plans that Start Simulation gives to the library; nothing is
    simulated."""
    window = program("-simcfg", settings_file(tmp_path, layout(tmp_path), fstop=30, refined_cellsize=2))
    tab = window.create_model_tab
    tab.started = []
    monkeypatch.setattr(tab.runner, "start", lambda plan, target, memory_limit_gb=None: tab.started.append(plan))
    return window


def test_the_preview_says_at_once_that_it_is_in_progress(small_model, tmp_path, monkeypatch):
    """The viewer can take a minute to open. Its first lines come while the script runs, not at its end, and a second
    click writes and starts nothing."""
    tab = small_model.create_model_tab
    script = "import time\nprint('from the script')\ntime.sleep(60)"
    monkeypatch.setattr(tab, "model_code", lambda path: script)
    log = tab.log_area.toPlainText
    tab.preview_model()
    assert "Preview in progress: building the model, then AppCSXCAD opens" in log()
    try:
        end = time.monotonic() + 20
        while "from the script" not in log() and time.monotonic() < end:
            QApplication.instance().processEvents()
        assert "from the script" in log() and tab.is_busy()
        monkeypatch.setattr(tab, "create_model", lambda: pytest.fail("a second process"))
        for number, button in enumerate((tab.preview_model, tab.create_mesh, tab.start_simulation,
                                         tab.open_model_fit), start=1):
            button()
            assert log().count("The preview is still in progress. Please wait for AppCSXCAD") == number
    finally:
        tab.terminate_run()
        built_here(tab)
    assert not tab.started


def test_no_simulation_while_the_files_are_created(small_model, monkeypatch):
    """Palace: Start Simulation during Create Mesh would run the model that was there before."""
    tab = small_model.create_model_tab
    small_model.set_simulator("palace")
    monkeypatch.setattr(tab, "model_code", lambda path: "import time; time.sleep(60)")
    monkeypatch.setattr(tab, "run_model", lambda: pytest.fail("runs the old model"))
    tab.create_mesh()
    try:
        assert tab.is_busy() and "Preview" not in tab.log_area.toPlainText()
        tab.start_simulation()
        assert "The model files are still being created." in tab.log_area.toPlainText()
    finally:
        tab.terminate_run()
        built_here(tab)


@NEEDS_OPENEMS
def test_start_simulation_uses_the_settings_of_the_window(small_model, tmp_path):
    """No click on the create button, and a setting that was changed after the first start."""
    tab = small_model.create_model_tab
    folder = tmp_path / "output" / "chip_data"
    for limit in (-30, -45):
        small_model.mesh_tab.form.fields["energy_limit"].widget.setText(str(limit))
        tab.started.clear()
        tab.start_simulation()
        assert tab.is_busy() and not tab.started, "the files come first"
        built_here(tab)
        log = tab.log_area.toPlainText()
        assert len(tab.started) == 1 and tab.started[0].simulator == "openems", log
        assert json.loads((folder / "openems_run.json").read_text(encoding="utf-8"))["energy_limit"] == limit
        assert "Process finished with exit code 0" in log, "what was said about the model stays in the log"
    # the create button only creates
    tab.started.clear()
    tab.create_mesh()
    built_here(tab)
    assert not tab.started


@NEEDS_OPENEMS
def test_no_simulation_of_an_old_model_when_the_files_can_not_be_created(small_model, tmp_path, monkeypatch):
    tab = small_model.create_model_tab
    tab.create_mesh()
    built_here(tab)
    assert run.read_plan(str(tmp_path / "output" / "chip_data")) is not None
    # a script that fails
    monkeypatch.setattr(tab, "model_code", lambda path: "raise SystemExit(3)")
    tab.start_simulation()
    built_here(tab)
    assert "The simulation was not started: the model files were not created." in tab.log_area.toPlainText()
    # nothing to run at all, e.g. the question about overwriting a file was answered with No
    monkeypatch.setattr(tab, "model_code", lambda path: None)
    tab.start_simulation()
    assert "The simulation was not started" in tab.log_area.toPlainText() and not tab.is_busy()
    # Terminate while the files are created
    monkeypatch.setattr(tab, "model_code", lambda path: "import time; time.sleep(60)")
    tab.start_simulation()
    assert tab.process.waitForStarted(10000)
    tab.terminate_run()
    built_here(tab)
    assert "the simulation is not started" in tab.log_area.toPlainText()
    assert not tab.started


def test_a_run_that_goes_on_is_followed_and_its_files_are_kept(small_model, monkeypatch):
    """The run of a window that was closed: its files must not be written again while the solver reads them."""
    tab = small_model.create_model_tab
    monkeypatch.setattr(tab, "_going_run", lambda folder: object())
    monkeypatch.setattr(tab, "_create_mesh_now", lambda: pytest.fail("writes the files of a running model"))
    followed = []
    monkeypatch.setattr(tab, "run_model", lambda: followed.append(True))
    tab.start_simulation()
    assert followed == [True]


def test_palace_and_elmer_run_the_model_that_was_created(small_model, monkeypatch):
    tab = small_model.create_model_tab
    monkeypatch.setattr(tab, "_create_mesh_now", lambda: pytest.fail("meshing can take long: only on request"))
    for name in ("palace", "elmer"):
        small_model.set_simulator(name)
        tab.log_area.clear()
        tab.start_simulation()
        assert "Click 'Create mesh and simulation settings file' first." in tab.log_area.toPlainText()


# ---------------------------------------------------------------- engine, layout preview

def test_the_engine_is_a_list_that_can_be_left_open(program):  # noqa: F811
    window = program("--simulator", "openems")
    field = window.mesh_tab.form.fields["engine"]
    box = field.widget
    assert isinstance(box, QComboBox)
    assert [(box.itemText(i), box.itemData(i)) for i in range(box.count())] == [
        ("the one chosen for this computer", None), ("cpu: the new CPU engine", "cpu"), ("gpu: the GPU engine", "gpu")]
    # left open: no setting in the file and in the script, so openEMS takes its own engine
    assert field.value() is None
    window.save_all_tabs()
    assert "engine" not in setupEM.saved_values and "settings['engine']" not in script_text(window)
    box.setCurrentIndex(2)
    window.save_all_tabs()
    assert setupEM.saved_values["engine"] == "gpu" and "settings['engine'] = 'gpu'" in script_text(window)
    field.set_value("cpu")
    assert field.value() == "cpu"
    field.set_value(None)
    assert field.value() is None and box.currentIndex() == 0
    # an engine that the list doesn't have (a file written by hand) is not kept by the window
    field.set_value("gpu")
    field.set_value("another")
    assert field.value() is None
    # a script can still name any engine of its openEMS: the library passes the value on
    assert OPENEMS.settings["engine"].on_invalid == ""


# ---------------------------------------------------------------- easyMesh is no longer supported

def test_no_row_for_easymesh_and_its_entries_are_dropped_when_a_file_is_opened(program, tmp_path):  # noqa: F811
    path = settings_file(tmp_path, layout(tmp_path), easyMesh=True, mesh_resolution="high", energy_limit=-45)
    window = program("-simcfg", path)
    assert not {"easyMesh", "mesh_resolution"} & set(window.mesh_tab.form.fields)
    assert not {"easyMesh", "mesh_resolution"} & set(setupEM.saved_values)
    log = window.create_model_tab.log_area.toPlainText()
    assert log.count("easyMesh switched on, which is no longer supported") == 1
    assert "Left out: easyMesh, mesh_resolution." in log and not program.boxes
    assert window.mesh_tab.form.fields["energy_limit"].value() == -45
    # nothing to save by this alone; the next save writes the file without the entries, and the script has none
    assert not window.config_has_unsaved_changes()
    assert "easyMesh" not in script_text(window) and "mesh_resolution" not in script_text(window)
    assert window.save_current_file()
    with open(path) as f:
        written = json.load(f)["saved_values"]
    assert "easyMesh" not in written and "mesh_resolution" not in written and written["energy_limit"] == -45
    # a file that had it switched off, as setupSim wrote it for a short time: no line
    quiet = settings_file(tmp_path, layout(tmp_path), name="off.simcfg", easyMesh=False, mesh_resolution="medium")
    window.load_configuration_from_file(quiet)
    window = one_window.current(window)
    assert "easyMesh" not in window.create_model_tab.log_area.toPlainText()
    assert "easyMesh" not in setupEM.saved_values and "mesh_resolution" not in setupEM.saved_values


def test_the_layout_preview_draws_the_box_of_openems(program, tmp_path):  # noqa: F811
    from setupsim.layout_preview import LayoutPreviewWindow, _ClickableBoxLabel
    path = settings_file(tmp_path, layout(tmp_path), Boundaries=["MUR", "PEC", "PMC", "PML_8", "PEC", "PEC"],
                         margin=[80, 80, 80, 30], air_around=100)
    window = program("-simcfg", path)
    preview = LayoutPreviewWindow(window)
    preview.refresh()
    labels = [item.text() for item in preview._box_items if isinstance(item, _ClickableBoxLabel)]
    for text in ("Absorbing (MUR), oversize 80", "PEC, oversize 80", "PMC, oversize 80",
                 "Absorbing (PML_8), oversize 30"):
        assert any(label.startswith(text) and label.endswith("air 100 µm") for label in labels), (text, labels)
    assert "port wall" not in labels
    preview.close()
