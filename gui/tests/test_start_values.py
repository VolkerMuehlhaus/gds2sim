# The start values of a new model in the Preferences window (step 6): one tab per simulator, made from the
# description of the settings, and stored for each simulator. What was stored once for all simulators is taken over
# for Palace and Elmer.
#
# Run from the folder gui:   python -m pytest tests

import os
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QMessageBox  # noqa: E402

from setupsim import setup_common, setupEM, setupThermal, simulator_choice, start_values  # noqa: E402
from setupsim.setup_common import get_preference, set_preference  # noqa: E402
from test_one_window import program  # noqa: E402,F401

EM, THERMAL = "setupEM", "setupThermal"
STORED = setup_common.get_preference      # the fixture program replaces it by one that has nothing stored
TEST_STORE = "muehlhaus.com-setupSim-tests"


@pytest.fixture
def store(program, monkeypatch):  # noqa: F811
    """The program with a store of preferences of its own, empty at the start. Not the one of the user."""
    monkeypatch.setattr(setup_common, "RECENT_FILES_ORG", TEST_STORE)
    for module in (setupEM, setupThermal, setup_common):
        monkeypatch.setattr(module, "get_preference", STORED)
    for name in (EM, THERMAL):
        QSettings(TEST_STORE, name).clear()
    yield program
    for name in (EM, THERMAL):
        QSettings(TEST_STORE, name).clear()


def again(store, *arguments, module=setupEM):
    """the program started once more: nothing is left of the model before"""
    for each in (setupEM, setupThermal):
        each.saved_values.clear()
    return store(*arguments, module=module)


def dialog_of(window):
    module = setupEM if window.PHYSICS == "em" else setupThermal
    return module.PreferencesDialog(window)


def tab_of(dialog, name):
    return next(tab for tab in dialog.start_tabs if tab.simulator.name == name)


def stored(app=EM):
    settings = QSettings(TEST_STORE, app)
    settings.beginGroup("preferences")
    return {key: settings.value(key) for key in settings.allKeys()}


def test_one_tab_of_start_values_per_simulator(store):
    window = store()
    dialog = dialog_of(window)
    titles = [dialog.tabs.tabText(index) for index in range(dialog.tabs.count())]
    assert titles == ["Files", "Ports", "Frequencies", "AWS Palace", "Elmer EM", "openEMS", "MoM 2.5D", "Run",
                      "Viewer", "Units", "Simplify GDS"]
    palace, elmer, openems = (tab_of(dialog, name) for name in ("palace", "elmer", "openems"))
    # every row of the Mesh tab, also the advanced ones, and the solver settings that are preferences
    mesh_rows = set(window.mesh_tab.form.fields)
    assert mesh_rows <= set(palace.form.fields)
    assert {"solver_maxits", "solver_tol", "margin", "air_around", "amr_tol"} <= set(palace.form.fields)
    assert "amr_tol" not in elmer.form.fields and "ELMER_MPI_THREADS" in elmer.form.fields
    assert {"energy_limit", "numfreq", "engine", "margin"} <= set(openems.form.fields)
    for tab in dialog.start_tabs:
        assert not {"fstart", "fstop", "purpose", "merge_polygon_size", "preview_only", "boundary", "Boundaries",
                    "refined_cellsize_override"} & set(tab.form.fields), tab.simulator.name
        assert not any(field.row.isHidden() for field in tab.form.fields.values())
        assert all(field.row.isEnabled() for field in tab.form.fields.values()), "no row waits for another one"
    # they show the built-in start values
    assert palace.form.fields["refined_cellsize"].widget.text() == "5"
    assert openems.form.fields["refined_cellsize"].widget.text() == "1"
    assert palace.form.fields["margin"].widget.text() == "200" and openems.form.fields["margin"].widget.text() == "50"
    # one boundary for all sides, with the boundaries of the simulator
    boxes = {tab.simulator.name: tab.boundary_box for tab in dialog.start_tabs}
    assert [boxes["palace"].itemText(i) for i in range(boxes["palace"].count())] == ["Absorbing", "PEC", "PMC"]
    assert boxes["palace"].currentData() == "ABC" and boxes["openems"].currentData() == "PEC"
    assert boxes["openems"].itemText(2) == "Absorbing (MUR)"
    dialog.reject()


def test_a_start_value_is_stored_for_its_simulator_only(store):
    window = store()
    dialog = dialog_of(window)
    palace, openems = tab_of(dialog, "palace"), tab_of(dialog, "openems")
    palace.form.fields["refined_cellsize"].widget.setText("3")
    palace.form.fields["solver_tol"].widget.setText("1e-8")
    palace.form.fields["margin"].widget.setText("150")
    palace.boundary_box.setCurrentIndex(palace.boundary_box.findData("PEC"))
    openems.form.fields["energy_limit"].widget.setText("-50")
    openems.form.fields["numfreq"].widget.setText("201")
    openems.boundary_box.setCurrentIndex(openems.boundary_box.findData("MUR"))
    dialog.accept()
    assert not store.boxes
    # only what differs from the built-in value is stored
    assert {key: value for key, value in stored().items() if "/" in key} == {
        "palace/refined_cellsize": "3.0", "palace/solver_tol": "1e-08", "palace/margin": "150",
        "palace/boundary": "PEC", "openems/energy_limit": "-50.0", "openems/numfreq": "201",
        "openems/Boundaries": "MUR"}
    window.close()

    # a new Palace model
    window = again(store)
    mesh = window.mesh_tab
    assert mesh.refinement_edit.text() in ("3", "3.0") and mesh.margins_edit.text() == "150"
    assert mesh.boundary_box.currentText() == "PEC"
    assert window.save_all_tabs()
    assert setupEM.saved_values["solver_tol"] == 1e-8 and setupEM.saved_values["boundary"] == ["PEC"] * 6
    window.close()
    # Elmer has its own start values, and so has openEMS. (Changing the simulator of an open model from Palace to
    # Elmer keeps what the fields have: test_settings_form.py)
    window = again(store, "--simulator", "elmer")
    assert window.mesh_tab.refinement_edit.text() in ("5", "5.0") and window.mesh_tab.margins_edit.text() == "200"
    assert window.mesh_tab.boundary_box.currentText() == "Absorbing"
    window.close()
    window = again(store, "--simulator", "openems")
    mesh = window.mesh_tab
    assert mesh.form.fields["refined_cellsize"].value() == 1 and mesh.form.fields["energy_limit"].value() == -50
    assert mesh.margins_edit.text() == "50" and mesh.boundary_box.currentText() == "Absorbing (MUR)"
    assert window.frequencies_tab.more_form.fields["numfreq"].value() == 201
    # the window shows them again
    dialog = dialog_of(window)
    assert tab_of(dialog, "palace").form.fields["refined_cellsize"].widget.text() in ("3", "3.0")
    assert tab_of(dialog, "palace").boundary_box.currentData() == "PEC"
    assert tab_of(dialog, "elmer").form.fields["refined_cellsize"].widget.text() == "5"
    # the built-in value again, or an empty row: nothing is stored
    tab_of(dialog, "palace").form.fields["refined_cellsize"].widget.setText("5")
    tab_of(dialog, "palace").form.fields["margin"].widget.setText("")
    tab_of(dialog, "openems").boundary_box.setCurrentIndex(0)
    dialog.accept()
    assert not {"palace/refined_cellsize", "palace/margin", "openems/Boundaries"} & set(stored())
    assert stored()["palace/solver_tol"] == "1e-08"


def test_a_value_that_the_setting_refuses_is_not_stored(store):
    window = store()
    dialog = dialog_of(window)
    tab_of(dialog, "openems").form.fields["cells_per_wavelength"].widget.setText("no number")
    tab_of(dialog, "palace").form.fields["refined_cellsize"].widget.setText("3")
    dialog.accept()
    assert len(store.boxes) == 1 and store.boxes[0][1].startswith("openEMS: Not a valid value for")
    assert dialog.tabs.currentWidget() is tab_of(dialog, "openems")
    assert not [key for key in stored() if "/" in key], "nothing of the window is stored"
    dialog.reject()


def test_reset_all_shows_the_built_in_values(store, monkeypatch):
    window = store()
    set_preference(EM, "openems/energy_limit", "-50")
    set_preference(EM, "openems/Boundaries", "MUR")
    dialog = dialog_of(window)
    openems = tab_of(dialog, "openems")
    assert openems.form.fields["energy_limit"].widget.text() == "-50.0" and openems.boundary_box.currentData() == "MUR"
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Yes))
    dialog._reset_to_defaults()
    assert openems.form.fields["energy_limit"].widget.text() == "-40" and openems.boundary_box.currentData() == "PEC"
    assert not [key for key in stored() if "/" in key]
    dialog.reject()


def test_what_was_stored_for_all_simulators_goes_to_palace_and_elmer(store):
    """setupEM and the first setupSim had one start value per setting. Taken over once."""
    for key, value in (("refined_cellsize", "7"), ("margin", "150"), ("amr_tol", "0.02"), ("air_around", ""),
                       ("fstop", "40"), ("purpose", "0"), ("palace_max_ram_gb", "64")):
        set_preference(EM, key, value)
    window = store()
    now = stored()
    assert now["palace/refined_cellsize"] == now["elmer/refined_cellsize"] == "7"
    assert now["palace/margin"] == now["elmer/margin"] == "150" and now["palace/amr_tol"] == "0.02"
    assert "elmer/amr_tol" not in now, "not a setting of Elmer"
    assert not [key for key in now if key.startswith("openems/")], "the values were entered for Palace"
    for key in ("refined_cellsize", "margin", "amr_tol"):
        assert key not in now
    # one for all simulators, as before
    assert now["fstop"] == "40" and now["purpose"] == "0" and now["palace_max_ram_gb"] == "64"
    assert window.mesh_tab.refinement_edit.text() in ("7", "7.0") and window.mesh_tab.margins_edit.text() == "150"
    assert window.frequencies_tab.stop_edit.text() == "40"
    window.set_simulator("openems")
    assert window.mesh_tab.form.fields["refined_cellsize"].value() == 1 and window.mesh_tab.margins_edit.text() == "50"
    window.close()
    # only once: a value under the old name is not read again
    set_preference(EM, "refined_cellsize", "9")
    window = again(store)
    assert window.mesh_tab.refinement_edit.text() in ("7", "7.0")


def test_the_thermal_program_has_the_tab_of_its_simulator(store):
    set_preference(THERMAL, "margin", "80")       # stored the old way
    window = store(module=setupThermal)
    assert stored(THERMAL)["elmer_thermal/margin"] == "80" and window.mesh_tab.margins_edit.text() == "80"
    dialog = dialog_of(window)
    titles = [dialog.tabs.tabText(index) for index in range(dialog.tabs.count())]
    assert "Mesh" not in titles and [tab.simulator.name for tab in dialog.start_tabs] == ["elmer_thermal"]
    assert titles[titles.index("Ports") + 1] == dialog.start_tabs[0].simulator.label
    tab = dialog.start_tabs[0]
    assert tab.boundary_box is None and tab.form.fields["margin"].widget.text() in ("80", "80.0")
    tab.form.fields["refined_cellsize"].widget.setText("2")
    tab.form.fields["margin"].widget.setText("60")
    dialog.accept()
    assert not store.boxes
    window.close()
    window = again(store, module=setupThermal)
    assert window.mesh_tab.refinement_edit.text() in ("2", "2.0") and window.mesh_tab.margins_edit.text() in ("60", "60.0")


def test_every_offered_simulator_gets_a_tab_without_a_list_of_its_settings():
    """a new simulator needs no work in the Preferences window: the module names no simulator and no setting"""
    with open(start_values.__file__, encoding="utf-8") as f:
        text = f.read()
    names = [simulator.name for group in simulator_choice.OFFERED.values() for simulator in map(simulator_choice.get, group)]
    for word in names + ["refined_cellsize", "amr_tol", "energy_limit"]:
        assert f'"{word}"' not in text and f"'{word}'" not in text, word


def test_a_script_shows_what_it_does_not_the_start_values(store, tmp_path):
    """A model script that doesn't set the engine runs with the engine of the computer. The tab says so, and not
    the start value of a new model: that one was shown but never written into the script (2026-12-21)."""
    from test_openems_window import layout, settings_file, write_script
    set_preference(EM, "openems/engine", "gpu")
    window = store("-simcfg", settings_file(tmp_path, layout(tmp_path), fstop=30))
    assert window.mesh_tab.form.fields["engine"].value() == "gpu"            # a new model starts with it
    path = write_script(window, tmp_path)
    window.saved_values.pop("engine", None)
    with open(path, encoding="utf-8") as f:
        text = f.read()
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(line for line in text.splitlines() if "'engine'" not in line))
    window.load_configuration_from_file(path, in_place=True)
    from setupsim import one_window
    window = one_window.current(window)
    field = window.mesh_tab.form.fields["engine"]
    assert field.value() is None and field.widget.currentText() == "the one chosen for this computer"
    field.set_value("gpu")
    assert window.save_current_file()
    with open(path, encoding="utf-8") as f:
        assert "settings['engine'] = 'gpu'" in f.read()


def test_an_imported_script_gets_the_start_values_of_this_computer(store, tmp_path):
    """Import makes a new model. What the script doesn't say about how the solver runs here (engine, threads) comes
    from the Preferences; what changes the result stays as the script has it: the default of the simulator."""
    from test_openems_window import layout, settings_file, write_script
    from setupsim import one_window, setupEM
    window = store("-simcfg", settings_file(tmp_path, layout(tmp_path), fstop=30))
    path = write_script(window, tmp_path)
    with open(path, encoding="utf-8") as f:
        text = "\n".join(line for line in f.read().splitlines()
                         if not any(f"'{key}'" in line for key in ("engine", "numThreads", "cells_per_wavelength")))
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    for key, value in (("engine", "gpu"), ("numThreads", "6"), ("cells_per_wavelength", "33")):
        set_preference(EM, "openems/" + key, value)

    def values():
        return {key: one_window.current(window).mesh_tab.form.fields[key].value()
                for key in ("engine", "numThreads", "cells_per_wavelength")}
    window.load_configuration_from_file(path)
    assert values() == {"engine": "gpu", "numThreads": 6, "cells_per_wavelength": None}
    current = one_window.current(window)
    current.save_all_tabs()
    assert setupEM.saved_values["engine"] == "gpu", "the new model has it"
    # an engine in the script counts
    with open(path, "w", encoding="utf-8") as f:
        f.write(text.replace("settings={}\n", "settings={}\nsettings['engine'] = 'cpu'\n", 1))
    current.load_configuration_from_file(path)
    assert values()["engine"] == "cpu"
    # edited in place: what the script does
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    one_window.current(window).load_configuration_from_file(path, in_place=True)
    assert values()["engine"] is None
