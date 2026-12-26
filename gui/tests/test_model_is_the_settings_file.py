# A settings file (*.simcfg, *.tsimcfg) is a model: it is what you open, change and save, also with Create Model. The
# script is what Create Model makes of it. Covers: what opens, the bar for a script that was changed by hand, the
# questions before something is overwritten, a new model by a new name, and copies of a settings file.
#
# Run from the folder gui:   python -m pytest tests

import json
import os
import shutil

import pytest
from PySide6.QtWidgets import QFileDialog, QMessageBox

from setupsim import setupEM, setupThermal
from setupsim.config_update import EDITED, file_checksum
from test_one_window import PORT, STACKUP, layout, program, settings_file  # noqa: F401  (fixture)


@pytest.fixture
def start(program, monkeypatch, tmp_path):  # noqa: F811
    """Opens files without building a model; start.asked: the questions, start.answer: the answer to them."""
    def open_window(*arguments, module=setupEM):
        window = program(*arguments, module=module)
        monkeypatch.setattr(type(window.create_model_tab.process), "start", lambda *a, **k: None, raising=False)
        return window
    open_window.asked, open_window.answer, open_window.boxes = [], QMessageBox.Yes, program.boxes
    monkeypatch.setattr(QMessageBox, "question", staticmethod(
        lambda parent, title, text, *a, **k: open_window.asked.append(text) or open_window.answer))
    return open_window


def content(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def create(window):
    """The button for creating the model, without building it."""
    window.create_model_tab.create_mesh()


def export(folder, name="coil_em", **values):
    """What a layout tool writes: the layout file and a settings file of the same name, without a model name."""
    return settings_file(folder, name + ".simcfg", layout(folder, name + ".gds"), **values)


def set_model_name(window, name, folder=None):
    """As typed on the Create Model tab."""
    tab = window.create_model_tab
    for edit, text in ((tab.targetdir_edit, folder and str(folder)), (tab.modelname_edit, name)):
        if text:
            edit.setText(text)
            edit.textEdited.emit(text)


def bar(window):
    return "" if window.info_bar.isHidden() else window.info_bar_label.text()


def files(folder):
    return sorted(name for name in os.listdir(folder) if not name.endswith(".gds"))


# ---------------------------------------------------------------- the settings file is the model

def test_create_model_saves_the_open_settings_file_and_it_opens_again(start, tmp_path):
    path = export(tmp_path)
    data = content(path)
    data["key_of_the_layout_tool"] = 5
    with open(path, "w") as f:
        json.dump(data, f)
    window = start("-simcfg", path)
    window.frequencies_tab.stop_edit.setText("77")
    create(window)
    assert files(tmp_path) == ["coil_em.py", "coil_em.simcfg"] and not start.asked
    data = content(path)
    assert data["saved_values"]["fstop"] == 77 and data["key_of_the_layout_tool"] == 5
    assert data["written_with"] == "coil_em.py" and data["script_state"] == file_checksum(tmp_path / "coil_em.py")
    assert "preview_only" not in data["saved_values"] and not window.config_has_unsaved_changes()

    window.load_configuration_from_file(path)           # the model, not its script
    assert window.script_model is None and not bar(window)
    window.written_scripts.clear()                      # as after a new start of the program
    window.load_configuration_from_file(path)
    window.frequencies_tab.stop_edit.setText("78")
    create(window)
    assert not start.asked, "the script is still as Create Model wrote it"


def test_a_model_without_a_settings_file_gets_one(start, tmp_path):
    window = start("-gdsfile", layout(tmp_path, "line.gds"), "-xmlfile", STACKUP)
    window.ports_tab.update_port_from_import([PORT])
    window.frequencies_tab.stop_edit.setText("40")
    create(window)
    assert files(tmp_path) == ["line.py", "line.simcfg"]
    assert window._current_config_file() and window.save_script_action.text() == "Save line.simcfg"
    assert content(tmp_path / "line.simcfg")["saved_values"]["fstop"] == 40


def test_preview_leaves_no_unsaved_changes(start, tmp_path):
    path = export(tmp_path)
    window = start("-simcfg", path)
    window.create_model_tab.preview_model()
    assert not window.config_has_unsaved_changes() and "preview_only" not in content(path)["saved_values"]


# ---------------------------------------------------------------- a new model by a new name

def test_another_model_name_is_a_new_model(start, tmp_path):
    path = export(tmp_path, fstop=50)
    window = start("-simcfg", path)
    create(window)
    first = open(path).read()
    set_model_name(window, "fine")
    window.frequencies_tab.stop_edit.setText("99")
    create(window)
    assert files(tmp_path) == ["coil_em.py", "coil_em.simcfg", "fine.py", "fine.simcfg"] and not start.asked
    assert open(path).read() == first, "the first model stays as it was saved"
    assert content(tmp_path / "fine.simcfg")["saved_values"]["fstop"] == 99
    assert window.save_script_action.text() == "Save fine.simcfg"
    assert "coil_em.simcfg stays as it was last saved" in window.create_model_tab.log_area.toPlainText()
    # the name of a model that exists already
    set_model_name(window, "coil_em")
    start.answer = QMessageBox.No
    create(window)
    assert len(start.asked) == 1 and "coil_em.simcfg" in start.asked[0] and open(path).read() == first


def test_a_new_model_in_another_folder(start, tmp_path):
    """The settings file goes with the script if the target folder was changed too, else it stays with the other one."""
    path = export(tmp_path)
    for folder in ("models", "others"):
        (tmp_path / folder).mkdir()
    window = start("-simcfg", path)
    set_model_name(window, "coil_em", tmp_path / "models")
    create(window)                                      # the same model, written to another folder
    assert files(tmp_path / "models") == ["coil_em.py"] and content(path)["written_with"] == "coil_em.py"
    window.load_configuration_from_file(path)
    assert not bar(window), "the script is found there"
    set_model_name(window, "fine")
    create(window)
    assert (tmp_path / "models" / "fine.py").is_file() and (tmp_path / "fine.simcfg").is_file()
    set_model_name(window, "finer", tmp_path / "others")
    create(window)
    assert files(tmp_path / "others") == ["finer.py", "finer.simcfg"]


def test_save_config_under_a_new_name_is_a_new_model(start, tmp_path, monkeypatch):
    path = export(tmp_path)
    window = start("-simcfg", path)
    create(window)
    script = open(tmp_path / "coil_em.py").read()
    proposed = []
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(
        lambda parent, title, default, **k: proposed.append(default) or (str(tmp_path / "fine.simcfg"), "")))
    window.save_ask_filenamefile()
    assert os.path.normpath(proposed[0]) == os.path.normpath(path)
    data = content(tmp_path / "fine.simcfg")
    assert data["saved_values"]["model_basename"] == "fine" and "written_with" not in data
    window.frequencies_tab.stop_edit.setText("99")
    create(window)
    assert (tmp_path / "fine.py").is_file() and open(tmp_path / "coil_em.py").read() == script


def test_a_copied_settings_file_is_a_model_of_its_own(start, tmp_path):
    """Copied in the file manager, as the start of a variant: with the model name in it, and as a new export is."""
    path = export(tmp_path)
    fresh = shutil.copy(path, tmp_path / "fresh.simcfg")
    window = start("-simcfg", path)
    create(window)
    script = open(tmp_path / "coil_em.py").read()
    copy = shutil.copy(path, tmp_path / "fine.simcfg")
    for name, file in (("fine", copy), ("fresh", fresh)):
        window.load_configuration_from_file(str(file))
        assert window.create_model_tab.modelname_edit.text() == name and not bar(window)
        assert f"The model name is {name} now" in window.create_model_tab.log_area.toPlainText()
        assert not window.config_has_unsaved_changes()
        window.frequencies_tab.stop_edit.setText("99")
        create(window)
        assert content(file)["written_with"] == name + ".py"
    assert open(tmp_path / "coil_em.py").read() == script and not start.asked


# ---------------------------------------------------------------- a script that was changed by hand

def test_a_script_changed_by_hand_is_said_and_not_lost(start, tmp_path):
    path = export(tmp_path)
    window = start("-simcfg", path)
    create(window)
    script = tmp_path / "coil_em.py"
    with open(script, "a") as f:
        f.write("\n# my own line\n")
    # in the same session
    start.answer = QMessageBox.No
    create(window)
    assert len(start.asked) == 1 and "coil_em.py was changed after Create Model wrote it" in start.asked[0]
    assert "# my own line" in script.read_text()
    # opened again
    window.load_configuration_from_file(path)
    assert "coil_em.py was changed after Create Model wrote it" in bar(window)
    assert window.info_bar_button.text() == "Open the script" and window.script_model is None
    window.info_bar_button.click()
    assert window.script_model is not None and "# my own line" in window.script_model.text
    # written again from the settings file: a copy is kept
    window.new_configuration()
    window.load_configuration_from_file(path)
    start.answer = QMessageBox.Yes
    create(window)
    assert "# my own line" not in script.read_text()
    backups = [name for name in os.listdir(tmp_path) if name.startswith("coil_em_backup_")]
    assert len(backups) == 1 and "# my own line" in (tmp_path / backups[0]).read_text()
    window.load_configuration_from_file(path)
    assert not bar(window)


def test_a_script_edited_in_place_is_said(start, tmp_path):
    path = export(tmp_path)
    window = start("-simcfg", path)
    window.edit_generated_script()
    assert window.script_model is not None
    create(window)                                      # the script is the model now, the settings file a copy
    assert content(path)["script_state"] == EDITED
    window.new_configuration()
    window.load_configuration_from_file(path)
    assert window.script_model is None and "coil_em.py was changed" in bar(window)


def turn_port(window):
    window.ports_tab.portslist.selectRow(0)
    window.ports_tab.direction_box.setCurrentText("-X")
    window.ports_tab.apply_port_values_to_table()


def direction(path):
    return [port["direction"].upper() for port in content(path)["ports"]]


def test_save_of_a_script_in_another_folder(start, tmp_path):
    """The settings file is next to the layout, the script in another folder: Save writes the settings file that the
    script was made from, and Create Model makes no second one next to the script."""
    path = export(tmp_path)
    (tmp_path / "models").mkdir()
    window = start("-simcfg", path)
    set_model_name(window, "coil_em", tmp_path / "models")
    window.edit_generated_script()
    script = str(tmp_path / "models" / "coil_em.py")
    # also if the script is opened itself, after a new start of the program
    for step in (0, 1):
        if step:
            window.new_configuration()
            window.user_inputs_file = None
            window.edit_py_model(script)
        assert window.script_model is not None and not bar(window)
        window.frequencies_tab.stop_edit.setText(str(70 + step))
        assert window.save_current_file()
        assert content(path)["saved_values"]["fstop"] == 70 + step and content(path)["script_state"] == EDITED
    turn_port(window)
    create(window)
    assert files(tmp_path / "models") == ["coil_em.py"] and direction(path) == ["-X"] and not start.asked


def test_save_of_a_script_leaves_other_models_alone(start, tmp_path):
    """A copy of the settings file and another model of the same layout, although one of them was open before."""
    path = export(tmp_path)
    window = start("-simcfg", path)
    create(window)
    copy = str(shutil.copy(path, tmp_path / "copy.simcfg"))
    set_model_name(window, "fine")
    create(window)
    before = [open(name).read() for name in (path, copy)]
    window.load_configuration_from_file(copy)
    window.edit_py_model(str(tmp_path / "fine.py"))
    turn_port(window)
    assert window.save_current_file()
    assert direction(tmp_path / "fine.simcfg") == ["-X"]
    assert [open(name).read() for name in (path, copy)] == before
    window.new_configuration()
    window.load_configuration_from_file(copy)
    window.edit_py_model(str(tmp_path / "coil_em.py"))
    turn_port(window)
    assert window.save_current_file()
    assert direction(path) == ["-X"] and open(copy).read() == before[1]


@pytest.mark.parametrize("change", ["fstop", "port_Z0"])
def test_newer_settings_than_the_script_are_said(start, tmp_path, change):
    """Saved in the settings file after Create Model, and then the script is opened: its Save would replace them."""
    path = export(tmp_path)
    window = start("-simcfg", path)
    create(window)
    script = str(tmp_path / "coil_em.py")
    window.edit_py_model(script)
    assert not bar(window), "the settings are the same"
    data = content(path)
    if change == "fstop":
        data["saved_values"]["fstop"] = 33
    else:
        data["ports"][0]["port_Z0"] = 75
    with open(path, "w") as f:
        json.dump(data, f)
    window.edit_py_model(script)
    assert "coil_em.simcfg has newer settings than this script" in bar(window) and window.script_model is not None
    window.info_bar_button.click()
    assert window.script_model is None and window.save_script_action.text() == "Save coil_em.simcfg"
    assert not start.asked and content(path) == data


def test_a_script_of_setupem(start, tmp_path):
    """Saved by setupEM with its script, without a checksum: the program can't know whether it was edited."""
    path = export(tmp_path)
    window = start("-simcfg", path)
    create(window)
    data = content(path)
    del data["script_state"]
    with open(path, "w") as f:
        json.dump(data, f)
    window.written_scripts.clear()
    window.load_configuration_from_file(path)
    assert window.script_model is None and "If you changed coil_em.py by hand, open the script instead" in bar(window)
    start.answer = QMessageBox.No
    create(window)
    assert len(start.asked) == 1 and "This will overwrite the existing file:" in start.asked[0]
    start.answer = QMessageBox.Yes
    create(window)
    assert [name for name in os.listdir(tmp_path) if name.startswith("coil_em_backup_")], "a copy is kept"


def test_a_model_of_setupem_under_another_name(start, tmp_path):
    """setupEM wrote fine.py and fine.simcfg for a model opened from the export, and linked the export to the script."""
    path = export(tmp_path)
    window = start("-simcfg", path)
    set_model_name(window, "fine")
    create(window)
    data = content(path)
    data["model_script"] = "fine.py"
    with open(path, "w") as f:
        json.dump(data, f)
    window.load_configuration_from_file(path)
    assert "fine.py was made from this file, with the settings in fine.simcfg" in bar(window)
    assert window.info_bar_button.text() == "Open fine.simcfg"
    window.info_bar_button.click()
    assert window.save_script_action.text() == "Save fine.simcfg"
    os.remove(tmp_path / "fine.simcfg")
    window.load_configuration_from_file(path)
    assert "fine.py was made from this file and can have other settings" in bar(window)
    assert window.info_bar_button.text() == "Open the script"


# ---------------------------------------------------------------- other files

def test_an_em_and_a_thermal_model_of_one_layout_have_one_script_name(start, tmp_path):
    gds = layout(tmp_path)
    em = settings_file(tmp_path, "chip.simcfg", gds)
    thermal = settings_file(tmp_path, "chip.tsimcfg", gds)
    create(start("-simcfg", em))
    script = (tmp_path / "chip.py").read_text()
    start.answer = QMessageBox.No
    window = start("-simcfg", thermal, module=setupThermal)
    window.create_model_tab.preview_model()             # without a fixed temperature, only a preview is possible
    assert len(start.asked) == 1 and "It is the script of the model in chip.simcfg" in start.asked[0]
    assert (tmp_path / "chip.py").read_text() == script


def test_old_options_are_gone(capsys, tmp_path):
    for option in ("--continue-with-script", "--start-from-config"):
        with pytest.raises(SystemExit):
            setupEM.parse_arguments(["-simcfg", export(tmp_path), option])
    assert "unrecognized arguments" in capsys.readouterr().err
