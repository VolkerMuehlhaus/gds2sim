# The Models menu: the settings files in the folder of the model that is open, with their simulator. And what the
# Simulator menu does for a simulator of the other kind of model, if the folder has models of that kind.
#
# Run from the folder gui:   python -m pytest tests

import json

from PySide6.QtWidgets import QInputDialog, QMessageBox

from setupsim import one_window, setupEM, setupThermal
from test_one_window import layout, name, program, same, settings_file  # noqa: F401  (fixture)


def entries(window):
    """The menu as the designer sees it when it opens."""
    window.models_menu.aboutToShow.emit()
    return [action.text() + (" *" if action.isChecked() else "") for action in window.models_menu.actions()[1:]]


def click(window, file):
    window.models_menu.aboutToShow.emit()
    next(a for a in window.models_menu.actions() if a.text().startswith(file + " ")).trigger()
    return one_window.current(window)


def folder_with_models(folder):
    """What the layout tool exported (an EM and a thermal layout), a variant, and files that are no models."""
    em = settings_file(folder, "amp_em.simcfg", layout(folder, "amp_em.gds"))
    settings_file(folder, "amp_thermal.tsimcfg", layout(folder, "amp_thermal.gds"))
    with open(em) as f:
        data = json.load(f)
    (folder / "fine.simcfg").write_text(json.dumps(dict(data, simulator="openems")))
    (folder / "amp_em_P1.simcfg").write_text(json.dumps(dict(data, piece="P1", piece_of="amp_em.simcfg")))
    (folder / "broken.simcfg").write_text("{")
    (folder / "other.simcfg").write_text(json.dumps({"application": "something else"}))
    return em


def chosen(monkeypatch, pick):
    """Answers the list of models; returns what it offered."""
    offered = []

    def get_item(parent, title, text, labels, current, editable):
        offered.append(labels)
        return (labels[current if pick is True else labels.index(pick)], True) if pick else (labels[current], False)
    monkeypatch.setattr(QInputDialog, "getItem", staticmethod(get_item))
    return offered


def test_the_menu_lists_the_models_of_the_folder(program, tmp_path):  # noqa: F811
    em = program("-simcfg", folder_with_models(tmp_path))
    assert entries(em) == ["amp_em.simcfg   (AWS Palace) *", "amp_thermal.tsimcfg   (Elmer thermal)",
                           "fine.simcfg   (openEMS)"]
    window = click(em, "fine.simcfg")
    assert window is em and em.simulator.name == "openems" and name(em.config_file) == "fine.simcfg"
    assert entries(em)[2] == "fine.simcfg   (openEMS) *"
    window = click(em, "amp_thermal.tsimcfg")
    assert isinstance(window, setupThermal.MainWindow) and name(window.config_file) == "amp_thermal.tsimcfg"
    assert entries(window)[1] == "amp_thermal.tsimcfg   (Elmer thermal) *"
    settings_file(tmp_path, "new.simcfg", str(tmp_path / "amp_em.gds"))     # written while the program is open
    assert "new.simcfg   (AWS Palace)" in entries(window)


def test_the_menu_asks_about_unsaved_changes(program, tmp_path, monkeypatch):  # noqa: F811
    em = program("-simcfg", folder_with_models(tmp_path))
    em.frequencies_tab.stop_edit.setText("77")
    asked = []
    monkeypatch.setattr(QMessageBox, "question", staticmethod(
        lambda parent, title, text, *a: asked.append(text) or QMessageBox.Cancel))
    click(em, "fine.simcfg")
    assert asked == ["Save the changes to amp_em.simcfg?"] and name(em.config_file) == "amp_em.simcfg"
    click(em, "amp_em.simcfg")
    assert len(asked) == 1, "the model that is open: nothing to do"


def test_the_menu_opens_the_model_of_a_script_that_is_edited(program, tmp_path, monkeypatch):  # noqa: F811
    em = program("-simcfg", folder_with_models(tmp_path))
    monkeypatch.setattr(type(em), "_ask_update_script_from_config", lambda *a: 1 / 0)
    em.edit_generated_script()
    assert em.script_model is not None and not [text for text in entries(em) if text.endswith("*")]
    click(em, "amp_em.simcfg")
    assert em.script_model is None and name(em.config_file) == "amp_em.simcfg"


def test_the_menu_without_models(program, tmp_path):  # noqa: F811
    em = program()
    em.saved_values.clear()
    assert entries(em) == [] and em.models_menu.actions()[0].text() == "No model is open"
    em.file_tab.gds_file_edit.setText(layout(tmp_path))
    em.save_all_tabs()
    assert entries(em) == [] and em.models_menu.actions()[0].text().startswith("No settings files in ")


def test_a_simulator_of_the_other_kind_offers_the_models_of_the_folder(program, tmp_path, monkeypatch):  # noqa: F811
    em = program("-simcfg", folder_with_models(tmp_path))
    offered = chosen(monkeypatch, None)
    em.simulator_actions["elmer_thermal"].trigger()
    assert one_window.current(em) is em and em.simulator_actions["palace"].isChecked(), "cancelled"
    assert offered == [["amp_thermal.tsimcfg   (Elmer thermal)", one_window.NEW_MODEL]]

    chosen(monkeypatch, True)
    em.simulator_actions["elmer_thermal"].trigger()
    thermal = one_window.current(em)
    assert name(thermal.config_file) == "amp_thermal.tsimcfg" and "amp_thermal.gds" in thermal.saved_values["GdsFile"]
    # back: the EM model that was open comes first, with its ports and its own layout
    offered = chosen(monkeypatch, True)
    thermal.simulator_actions["openems"].trigger()
    em = one_window.current(thermal)
    assert offered[0][0] == "amp_em.simcfg   (AWS Palace)" and len(offered[0]) == 3
    assert em.simulator.name == "palace" and same(em.saved_values["GdsFile"], tmp_path / "amp_em.gds")
    assert em._config_struct()["ports"] and not em.config_has_unsaved_changes()


def test_a_new_model_of_the_other_kind(program, tmp_path, monkeypatch):  # noqa: F811
    em = program("-simcfg", folder_with_models(tmp_path))
    chosen(monkeypatch, one_window.NEW_MODEL)
    em.simulator_actions["elmer_thermal"].trigger()
    thermal = one_window.current(em)
    assert isinstance(thermal, setupThermal.MainWindow) and thermal._current_config_file() is None
    assert same(thermal.saved_values["GdsFile"], tmp_path / "amp_em.gds")
    # the same layout: back to the model that was open, without a question
    offered = chosen(monkeypatch, None)
    thermal.simulator_actions["palace"].trigger()
    assert not offered and name(one_window.current(thermal).config_file) == "amp_em.simcfg"


def test_the_command_line_asks_nothing(program, tmp_path, monkeypatch):  # noqa: F811
    folder_with_models(tmp_path)
    offered = chosen(monkeypatch, None)
    window = program("-gdsfile", str(tmp_path / "amp_em.gds"), "--simulator", "elmer_thermal", module=setupEM)
    assert isinstance(one_window.current(window), setupThermal.MainWindow) and not offered
