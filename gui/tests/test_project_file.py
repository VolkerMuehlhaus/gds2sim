# The project file (*.simproj, file format 2.0) in the window: one layout, several analyses (project_file.py).
# The tabs show one analysis; the menu Analysis shows another one, in the window of its kind. A project is written
# only when the designer asks for it: a settings file (*.simcfg, *.tsimcfg) stays what it is.
#
# Run from the folder gui:   python -m pytest tests

import json
import os
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))

from PySide6.QtCore import QMimeData, QUrl  # noqa: E402
from PySide6.QtWidgets import QFileDialog, QInputDialog, QMessageBox  # noqa: E402

from setupsim import cli_common, one_window, project_file, script_writer, setup_common, setupEM, setupThermal  # noqa: E402
from test_one_window import (PORT, SOURCE, STACKUP, heat_sources, layout, ports, program as started,  # noqa: E402,F401
                             same, settings_file)


@pytest.fixture
def program(started):       # noqa: F811
    """The program of test_one_window, with no project open before and after."""
    project_file.close()
    yield started
    project_file.close()


def content(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def analysis_menu(window):
    return [(action.text(), action.isChecked(), action.isEnabled()) for action in window.analysis_menu.actions()]


def em_with_port(program, folder, **arguments):
    em = program("-gdsfile", layout(folder), "-xmlfile", STACKUP, **arguments)
    em.ports_tab.update_port_from_import([PORT])
    em.frequencies_tab.stop_edit.setText("77")
    return em


def em_and_thermal(program, folder):
    """A project file with an EM and a thermal analysis of one layout; the thermal window is open."""
    em = em_with_port(program, folder)
    em.choose_simulator("elmer_thermal")
    thermal = one_window.current(em)
    thermal.thermal_tab.update_thermalobjects_from_JSON([SOURCE])
    path = os.path.join(str(folder), "chip.simproj")
    assert project_file.save_as(thermal, path)
    return thermal, path


# ---------------------------------------------------------------- written on request

def test_a_model_is_saved_as_a_project(program, tmp_path):
    em = em_with_port(program, tmp_path)
    assert not project_file.is_open()
    assert analysis_menu(em) == [("No project is open (File > Save Project As ...)", False, False)]
    path = str(tmp_path / "chip.simproj")
    assert project_file.save_as(em, path)

    data = content(path)
    assert (data["application"], data["data_format"], data["current"]) == ("setupSim", "2.0", "em")
    assert data["layout"]["GdsFile"] == "chip.gds", "inside the folder of the project: relative"
    assert same(data["layout"]["SubstrateFile"], STACKUP)
    [analysis] = data["analyses"]
    assert (analysis["name"], analysis["simulator"]) == ("em", "palace")
    assert float(analysis["settings"]["fstop"]) == 77 and "GdsFile" not in analysis["settings"]
    assert [port["source_layernum"] for port in analysis["ports"]] == [201]
    assert "elmer_mode" not in analysis, "the simulator has its name now"

    # the window works on the project from now on
    assert project_file.is_open() and same(project_file.path(), path)
    assert em.windowTitle().endswith(" - chip.simproj: em")
    assert em.save_script_action.text() == "Save chip.simproj"
    assert analysis_menu(em)[0] == ("em   (Palace)", True, True)
    assert [same(recent, path) for recent in program.recent[setup_common.RECENT_PROJECT_KEY]] == [True]
    assert "Project saved to" in em.create_model_tab.log_area.toPlainText()
    assert not em.config_has_unsaved_changes() and not program.boxes


def test_the_file_name_gets_its_ending_and_the_dialog_starts_at_the_layout(program, monkeypatch, tmp_path):
    em = em_with_port(program, tmp_path)
    asked = []
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(
        lambda parent, title, start, filter="": (asked.append((start, filter)), (str(tmp_path / "coil"), ""))[1]))
    em.save_project_action.trigger()
    assert same(asked[0][0], tmp_path / "chip.simproj") and asked[0][1] == "setupSim project (*.simproj)"
    assert same(project_file.path(), tmp_path / "coil.simproj") and os.path.isfile(tmp_path / "coil.simproj")


def test_both_kinds_of_a_layout_go_into_one_project(program, tmp_path):
    thermal, path = em_and_thermal(program, tmp_path)
    data = content(path)
    assert [(a["name"], a["simulator"]) for a in data["analyses"]] == [("em", "palace"), ("thermal", "elmer_thermal")]
    assert data["current"] == "thermal"
    assert [port["source_layernum"] for port in data["analyses"][0]["ports"]] == [201]
    assert [source["source_layernum"] for source in data["analyses"][1]["thermal"]] == [202]
    assert set(data["analyses"][0]["settings"]) & set(data["layout"]) == set()
    assert analysis_menu(thermal)[:2] == [("em   (Palace)", False, True), ("thermal   (Elmer thermal)", True, True)]
    assert "Its analyses: em, thermal" in thermal.create_model_tab.log_area.toPlainText()


def test_a_settings_file_stays_a_settings_file(program, tmp_path):
    path = settings_file(tmp_path, "chip.simcfg", layout(tmp_path), fstop="33")
    em = program("-simcfg", path)
    em.frequencies_tab.stop_edit.setText("44")
    assert em.save_current_file()                               # File > Save
    data = content(path)
    assert (data["application"], data["data_format"]) == ("setupEM", "1.0")
    assert float(data["saved_values"]["fstop"]) == 44
    assert not project_file.is_open() and " - " not in em.windowTitle()


def test_a_script_edited_in_place_is_not_a_project(program):
    em = program()
    em.edit_py_model(os.path.join(HERE, "fixtures", "generated_setupEM_palace.py"))
    assert not project_file.save_as(em, "never.simproj")
    assert [title for title, text in program.boxes] == ["Save Project As"] and not project_file.is_open()
    assert "edited in place" in program.boxes[0][1]


# ---------------------------------------------------------------- opening

def test_a_project_opens_with_the_analysis_that_was_open_last(program, tmp_path):
    _thermal, path = em_and_thermal(program, tmp_path)
    project_file.close()
    one_window._left.clear()
    for module in (setupEM, setupThermal):
        module.saved_values.clear()

    window = program("-simcfg", path)                           # setupSim chip.simproj
    assert isinstance(window, setupThermal.MainWindow) and window.isVisible()
    assert project_file.is_open() and project_file.current() == "thermal"
    assert same(window.file_tab.gds_file_edit.text(), tmp_path / "chip.gds")
    assert [source["source_layernum"] for source in heat_sources(window)] == [202]
    assert window.windowTitle() == "setupSim Elmer thermal - chip.simproj: thermal"
    assert window.config_file is None and not window.config_has_unsaved_changes()
    log = window.create_model_tab.log_area.toPlainText()
    assert "Project loaded from" in log and "Analyses: em, thermal. Shown: 'thermal' (menu Analysis)" in log

    window.analysis_actions["em"].trigger()                     # menu Analysis
    em = one_window.current(window)
    assert isinstance(em, setupEM.MainWindow) and project_file.current() == "em"
    assert [port["source_layernum"] for port in ports(em)] == [201]
    assert float(em.frequencies_tab.stop_edit.text()) == 77
    assert em.windowTitle() == "setupSim Palace - chip.simproj: em"
    assert analysis_menu(em)[:2] == [("em   (Palace)", True, True), ("thermal   (Elmer thermal)", False, True)]
    assert not em.config_has_unsaved_changes(), "looking at another analysis changes nothing"
    assert not program.boxes


def test_the_model_script_of_an_analysis_is_the_one_of_its_settings_file(program, tmp_path):
    gds = layout(tmp_path)
    em_file = settings_file(tmp_path, "chip.simcfg", gds, fstop="33", refined_cellsize=3.0, model_basename="chip_em")
    thermal_file = settings_file(tmp_path, "chip.tsimcfg", gds, refined_cellsize=2.0, model_basename="chip_th")

    def scripts(window):
        window.save_all_tabs()
        if isinstance(window, setupEM.MainWindow):
            return script_writer.em_script_text(setupEM.saved_values, setupEM.simulation_ports, window.simulator)
        return script_writer.thermal_script_text(setupThermal.saved_values, setupThermal.thermal_objects)

    em = program("-simcfg", em_file)
    em_script = scripts(em)
    em.open_file(thermal_file)
    thermal = one_window.current(em)
    thermal_script = scripts(thermal)
    path = str(tmp_path / "chip.simproj")
    assert project_file.save_as(thermal, path) and content(path)["current"] == "thermal"
    assert content(em_file)["data_format"] == "1.0" and content(thermal_file)["data_format"] == "1.0"

    project_file.close()
    window = program("-simcfg", path)
    # the thermal script has its settings in the order of the file, and a project has the layout first: the same
    # lines, cell and stackup variables at another place
    assert sorted(scripts(window).splitlines()) == sorted(thermal_script.splitlines())
    assert scripts(window) != thermal_script
    window = project_file.switch(window, "em")
    assert scripts(window) == em_script
    assert setupEM.saved_values["model_basename"] == "chip_em"


def test_open_dialog_drop_and_recent_files_take_a_project(program, monkeypatch, tmp_path):
    _thermal, path = em_and_thermal(program, tmp_path)
    project_file.close()
    em = program()
    filters = []
    monkeypatch.setattr(QFileDialog, "getOpenFileName",
                        staticmethod(lambda parent, title, folder, filter="": (filters.append(filter), (path, ""))[1]))
    em.load_configuration_dialog()
    assert filters == ["*.simcfg *.tsimcfg *.simproj;;Python model code *.py"]
    window = one_window.current(em)
    assert project_file.is_open() and isinstance(window, setupThermal.MainWindow)

    class Drop:
        def mimeData(self):
            data = QMimeData()
            data.setUrls([QUrl.fromLocalFile(path)])
            return data

    assert same(window._droppable_file_from_drop(Drop()), path)
    assert setup_common.MainWindowBase.RECENT_SECTIONS[0] == (setup_common.RECENT_PROJECT_KEY, "Projects")
    assert same(program.recent[setup_common.RECENT_PROJECT_KEY][0], path)


def test_a_project_folder_can_be_moved(program, tmp_path):
    first = tmp_path / "first"
    first.mkdir()
    em = em_with_port(program, first)
    em.create_model_tab.save_values()
    path = str(first / "chip.simproj")
    assert project_file.save_as(em, path)
    project_file.close()
    moved = tmp_path / "moved"
    first.rename(moved)

    window = program("-simcfg", str(moved / "chip.simproj"))
    assert same(window.file_tab.gds_file_edit.text(), moved / "chip.gds")
    assert not program.boxes


def test_a_file_that_is_no_project_is_named(program, tmp_path):
    path = tmp_path / "chip.simproj"
    path.write_text(json.dumps({"application": "setupSim", "data_format": "3.0"}))
    em = program()
    em.open_file(str(path))
    assert [title for title, text in program.boxes] == ["Project file"] and "has the format 3.0" in program.boxes[0][1]
    assert not project_file.is_open() and one_window.current(em) is em
    # and at the start of the program, before a window opens
    assert "has the format 3.0" in cli_common.start_file_errors("setupEM", simcfg=str(path))[0]
    assert cli_common.start_file_errors("setupEM", simcfg=str(tmp_path / "none.simproj")) == \
        [f"file not found: {tmp_path / 'none.simproj'}"]


def test_an_analysis_for_a_simulator_without_window_is_kept(program, tmp_path):
    thermal, path = em_and_thermal(program, tmp_path)
    data = content(path)
    data["analyses"].append(dict(data["analyses"][0], name="mom", simulator="planar_mom", notes="from next year"))
    data["klayout_em_export"] = {"region": [0, 0, 100, 10]}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f)
    project_file.close()

    window = program("-simcfg", path)
    assert analysis_menu(window)[2] == ("mom   (planar_mom)", False, False)
    window.thermal_tab.update_thermalobjects_from_JSON([SOURCE, dict(SOURCE, source_layernum=201, power=0.2)])
    assert window.save_current_file()
    written = content(path)
    assert written["analyses"][2] == data["analyses"][2] and written["klayout_em_export"] == {"region": [0, 0, 100, 10]}
    assert len(written["analyses"][1]["thermal"]) == 2
    assert project_file.show(window, "mom") is None
    assert program.boxes[-1][0] == "Analysis" and "for planar_mom" in program.boxes[-1][1]


# ---------------------------------------------------------------- saving

def test_save_writes_the_project_with_the_tabs_of_every_analysis(program, monkeypatch, tmp_path):
    thermal, path = em_and_thermal(program, tmp_path)
    thermal.thermal_tab.update_thermalobjects_from_JSON([dict(SOURCE, power=0.3)])
    assert thermal.config_has_unsaved_changes()
    em = project_file.switch(thermal, "em")
    assert em.config_has_unsaved_changes(), "the change of the thermal analysis is not in the file yet"
    assert content(path)["analyses"][1]["thermal"][0]["power"] == 0.05
    em.frequencies_tab.stop_edit.setText("110")

    em.save_script_action.trigger()                             # File > Save
    data = content(path)
    assert data["current"] == "em" and float(data["analyses"][0]["settings"]["fstop"]) == 110
    assert data["analyses"][1]["thermal"][0]["power"] == 0.3
    assert not em.config_has_unsaved_changes()


def test_unsaved_changes_of_a_project_are_asked_for(program, monkeypatch, tmp_path):
    thermal, path = em_and_thermal(program, tmp_path)
    em = project_file.switch(thermal, "em")
    em.frequencies_tab.stop_edit.setText("110")
    asked = []
    answer = [QMessageBox.Cancel]
    monkeypatch.setattr(QMessageBox, "question",
                        staticmethod(lambda parent, title, text, *a, **k: (asked.append(text), answer[0])[1]))
    em.new_configuration()
    assert asked == ["Save the changes to chip.simproj?"] and project_file.is_open()
    assert float(content(path)["analyses"][0]["settings"]["fstop"]) == 77

    answer[0] = QMessageBox.Save
    em.new_configuration()
    assert float(content(path)["analyses"][0]["settings"]["fstop"]) == 110
    assert not project_file.is_open(), "File > New: the window has a new model, not the project"
    assert em.save_script_action.text() == "Save ..." and " - " not in em.windowTitle()
    assert analysis_menu(em) == [("No project is open (File > Save Project As ...)", False, False)]


def test_another_file_closes_the_project(program, tmp_path):
    thermal, path = em_and_thermal(program, tmp_path)
    other = settings_file(tmp_path, "other.simcfg", layout(tmp_path, "other.gds"))
    thermal.open_file(other)
    em = one_window.current(thermal)
    assert isinstance(em, setupEM.MainWindow) and em.config_file == other
    assert not project_file.is_open() and em.save_script_action.text() == "Save other.simcfg"
    assert em.save_action.text() == "Save Config ..."
    assert em.save_current_file() and content(other)["data_format"] == "1.0"
    assert content(path)["current"] == "thermal", "the project file is as it was saved"


def test_save_config_writes_a_copy_of_the_analysis_in_format_1(program, tmp_path):
    thermal, path = em_and_thermal(program, tmp_path)
    em = project_file.switch(thermal, "em")
    assert em.save_action.text() == "Save Config (copy of this analysis) ..."
    copy = str(tmp_path / "for_klayout.simcfg")
    em.save_user_inputs_to_file(copy)
    data = content(copy)
    assert (data["application"], data["data_format"], data["elmer_mode"]) == ("setupEM", "1.0", False)
    assert same(data["saved_values"]["GdsFile"], tmp_path / "chip.gds") and float(data["saved_values"]["fstop"]) == 77
    assert [port["source_layernum"] for port in data["ports"]] == [201]
    assert project_file.is_open() and em.config_file is None, "the window stays with the project"
    assert program.boxes[-1][0] == "Saved" and "stays with the project chip.simproj" in program.boxes[-1][1]

    # Create Model writes its settings copy next to the model script, as before
    written = em.write_model_config(str(tmp_path / "chip_model.py"))
    assert content(written)["written_with"] == "chip_model.py" and content(written)["application"] == "setupEM"
    assert project_file.is_open()


# ---------------------------------------------------------------- the list of analyses

def test_an_analysis_is_added_renamed_and_removed(program, monkeypatch, tmp_path):
    em = em_with_port(program, tmp_path)
    path = str(tmp_path / "chip.simproj")
    assert project_file.save_as(em, path)
    model = content(path)["analyses"][0]["settings"]["model_basename"]
    assert model == "chip"

    monkeypatch.setattr(QInputDialog, "getText",
                        staticmethod(lambda parent, title, label, **k: (" fine ", True)))
    project_file.add_analysis(em)                               # Analysis > Add Analysis ...
    assert project_file.current() == "fine" and em.windowTitle().endswith("chip.simproj: fine")
    assert [text for text, _c, _e in analysis_menu(em)] == \
        ["em   (Palace)", "fine   (Palace)", "", "Add Analysis ...",
             "Add from Settings File ...", "Rename Analysis ...", "Remove Analysis ..."]
    assert [port["source_layernum"] for port in ports(em)] == [201] and float(em.frequencies_tab.stop_edit.text()) == 77
    em.create_model_tab.save_values()
    assert setupEM.saved_values["model_basename"] == model + "_fine", "its own model script"
    em.frequencies_tab.stop_edit.setText("220")
    em.choose_simulator("elmer")                                # the same kind: the simulator of this analysis
    assert em.config_has_unsaved_changes()

    assert project_file.add_analysis(em, "EM") is None          # the name is taken
    assert program.boxes[-1] == ("Add Analysis", "The project already has an analysis 'EM'.")
    assert project_file.rename_analysis(em, "wide band") and project_file.current() == "wide band"
    assert em.save_current_file()
    data = content(path)
    assert [(a["name"], a["simulator"], float(a["settings"]["fstop"])) for a in data["analyses"]] == \
        [("em", "palace", 77.0), ("wide band", "elmer", 220.0)]
    assert data["analyses"][1]["settings"]["model_basename"] == model + "_fine"
    assert not any("same model name" in line for line in em.create_model_tab.log_area.toPlainText().splitlines())

    window = project_file.switch(em, "em")
    assert window is em and em.simulator.name == "palace" and float(em.frequencies_tab.stop_edit.text()) == 77
    project_file.switch(em, "wide band")
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Yes))
    assert project_file.remove_analysis(em) is em               # Analysis > Remove Analysis ...
    assert project_file.current() == "em" and em.config_has_unsaved_changes()
    assert em.save_current_file() and [a["name"] for a in content(path)["analyses"]] == ["em"]
    assert project_file.remove_analysis(em) is None, "the last one stays"


def test_the_layout_is_the_one_of_all_analyses(program, tmp_path):
    thermal, path = em_and_thermal(program, tmp_path)
    other = layout(tmp_path, "other.gds")
    thermal.file_tab.gds_file_edit.setText(other)
    thermal.file_tab.save_values()
    em = project_file.switch(thermal, "em")
    assert same(em.file_tab.gds_file_edit.text(), other)
    assert em.save_current_file() and content(path)["layout"]["GdsFile"] == "other.gds"


def test_the_simulator_menu_goes_to_the_analysis_of_the_other_kind(program, tmp_path):
    em = em_with_port(program, tmp_path)
    path = str(tmp_path / "chip.simproj")
    assert project_file.save_as(em, path)

    em.simulator_actions["elmer_thermal"].trigger()             # no thermal analysis yet: a new one for the layout
    thermal = one_window.current(em)
    assert isinstance(thermal, setupThermal.MainWindow) and project_file.current() == "thermal"
    assert same(thermal.file_tab.gds_file_edit.text(), tmp_path / "chip.gds") and heat_sources(thermal) == []
    assert thermal.config_has_unsaved_changes() and "New analysis 'thermal'" in \
        thermal.create_model_tab.log_area.toPlainText()
    thermal.thermal_tab.update_thermalobjects_from_JSON([SOURCE])

    thermal.simulator_actions["elmer"].trigger()                # the EM analysis, now with Elmer
    em = one_window.current(thermal)
    assert project_file.current() == "em" and em.simulator.name == "elmer"
    assert [port["source_layernum"] for port in ports(em)] == [201]

    em.simulator_actions["elmer_thermal"].trigger()
    thermal = one_window.current(em)
    assert project_file.current() == "thermal" and [s["source_layernum"] for s in heat_sources(thermal)] == [202]
    assert thermal.save_current_file()
    assert [(a["name"], a["simulator"]) for a in content(path)["analyses"]] == \
        [("em", "elmer"), ("thermal", "elmer_thermal")]


def test_the_window_stays_when_the_other_kind_can_not_open(program, monkeypatch, tmp_path):
    from PySide6.QtCore import QProcess
    thermal, path = em_and_thermal(program, tmp_path)
    monkeypatch.setattr(thermal.create_model_tab.process, "state", lambda: QProcess.Running)
    thermal.analysis_actions["em"].trigger()
    assert one_window.current(thermal) is thermal and project_file.current() == "thermal"
    assert [title for title, text in program.boxes] == ["Model is being built"]
    assert analysis_menu(thermal)[:2] == [("em   (Palace)", False, True), ("thermal   (Elmer thermal)", True, True)]
