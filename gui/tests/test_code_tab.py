"""The text of a script that is edited in place: it can be another one than the text in the file, and the tabs show what
it says.

    python -m pytest tests/test_code_tab.py
"""
import os
import shutil

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = os.path.dirname(os.path.abspath(__file__))
EXAMPLE = os.path.join(HERE, "..", "src", "examples", "sg13_octagon_500pH_40GHz")
NAME = "inductor_500pH_2port.py"

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QTextCursor  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from setupsim.setup_common import FieldMark  # noqa: E402


@pytest.fixture
def boxes(monkeypatch):
    """No message box on the screen; what they say, and what is answered to a question."""
    class Boxes(list):
        answers = {"question": QMessageBox.Cancel}

    shown = Boxes()
    for kind in ("information", "warning", "critical", "question"):
        def box(*args, kind=kind, **kwargs):
            shown.append((kind, args[2]))
            return Boxes.answers.get(kind, QMessageBox.Ok)
        monkeypatch.setattr(QMessageBox, kind, staticmethod(box))
    return shown


@pytest.fixture
def window(boxes):
    app = QApplication.instance() or QApplication([])
    from setupsim.setupEM import MainWindow
    win = MainWindow()
    yield win
    win._stop_preserve_mode()
    win._config_baseline = None
    win.close()
    app.processEvents()


@pytest.fixture
def script(tmp_path):
    for name in os.listdir(EXAMPLE):
        shutil.copy(os.path.join(EXAMPLE, name), tmp_path)
    return str(tmp_path / NAME)


def read(path):
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


def test_the_tabs_show_another_text_of_the_script(window, script, boxes):
    window.edit_py_model(script)
    before = read(script)
    assert window.script_model.text == window.script_saved_text == before
    assert not window.script_has_unsaved_changes()
    changed = before.replace("settings['fstop']", "# my note\nsettings['fstop']", 1)
    line = next(line for line in changed.splitlines() if line.startswith("settings['fstop']"))
    changed = changed.replace(line, "settings['fstop'] = 77e9")
    window.read_script_text(changed)
    assert window.saved_values["fstop"] == 77.0
    assert float(window.frequencies_tab.stop_edit.text()) == 77.0
    assert window.script_has_unsaved_changes() and read(script) == before
    # a change in a tab goes into the new text, and both are saved
    window.frequencies_tab.stop_edit.setText("66")
    changed = changed.replace("settings['fstop'] = 77e9", "settings['fstop'] = 66e9")
    assert window.save_script_in_place()
    assert read(script) == changed == window.script_saved_text
    assert not window.script_has_unsaved_changes() and not boxes


def test_reading_the_same_text_changes_nothing(window, script, boxes):
    window.edit_py_model(script)
    before = read(script)
    values, ports = dict(window.saved_values), window.native_config_extra_struct()
    window.read_script_text(before)
    assert dict(window.saved_values) == values and window.native_config_extra_struct() == ports
    assert not window.script_has_unsaved_changes()
    assert window.modeleditor_tab.model_edit.toPlainText() == before.replace("\r\n", "\n")


def test_a_layout_is_read_again_only_after_a_change(window, script, monkeypatch):
    import gdstk
    window.edit_py_model(script)
    calls, real = [], gdstk.read_gds
    monkeypatch.setattr(gdstk, "read_gds", lambda *a, **k: calls.append(a) or real(*a, **k))
    cells = [window.file_tab.cellname_box.itemText(i) for i in range(window.file_tab.cellname_box.count())]
    window.file_tab.load_values()
    assert not calls and len(cells) > 1
    assert cells == [window.file_tab.cellname_box.itemText(i) for i in range(window.file_tab.cellname_box.count())]
    gds = window.saved_values["GdsFile"]
    os.utime(gds, (1, 1))
    window.file_tab.load_values()
    assert len(calls) == 1


# ---------- typing in the Code tab ----------

@pytest.fixture
def code(window, script):
    """The window with the script open for editing in place and the Code tab in front."""
    window.edit_py_model(script)
    window.tabs_widget.setCurrentWidget(window.modeleditor_tab)
    return Code(window, script)


class Code:
    def __init__(self, window, script):
        self.window, self.path, self.file = window, script, read(script)
        self.editor, self.pane = window.modeleditor_tab.model_edit, window.modeleditor_tab.code_pane

    def text(self):
        return self.editor.toPlainText()

    def type(self, old, new):
        """Replace a text in the editor, as typing does."""
        assert self.text().count(old) == 1, old
        cursor = self.editor.textCursor()
        cursor.setPosition(self.text().index(old))
        cursor.setPosition(cursor.position() + len(old), QTextCursor.KeepAnchor)
        cursor.insertText(new)

    def line(self, start):
        return next(line for line in self.text().split("\n") if line.startswith(start))

    def leave(self):
        self.window.tabs_widget.setCurrentWidget(self.window.frequencies_tab)
        return self.window.tabs_widget.currentWidget() is self.window.frequencies_tab


SYNTAX_ERROR = "settings['fstop'] = = 5"


def test_a_generated_script_stays_read_only(window, script):
    editor = window.modeleditor_tab.model_edit
    window.tabs_widget.setCurrentWidget(window.modeleditor_tab)
    assert editor.isReadOnly() and editor.toPlainText()
    window.edit_py_model(script)
    assert not editor.isReadOnly()
    window._stop_preserve_mode()
    assert editor.isReadOnly()


def test_typed_text_goes_into_the_tabs_and_back(code, boxes):
    window = code.window
    code.type(code.line("settings['fstop']"), "# 5G band\nsettings['fstop'] = 77e9   # new")
    assert window.windowTitle().endswith("*")
    assert code.leave() and window.frequencies_tab.stop_edit.text() in ("77", "77.0")
    window.frequencies_tab.stop_edit.setText("66")
    window.tabs_widget.setCurrentWidget(window.modeleditor_tab)
    assert "# 5G band\nsettings['fstop'] = 66e9   # new" in code.text()
    assert read(code.path) == code.file
    assert window.save_script_in_place() and "settings['fstop'] = 66e9   # new" in read(code.path)
    assert not window.windowTitle().endswith("*") and not boxes


def test_undo_goes_back_over_a_change_of_a_tab(code):
    window = code.window
    before = code.text()
    code.type(code.line("settings['fstop']"), "settings['fstop'] = 77e9")
    code.leave()
    window.frequencies_tab.stop_edit.setText("66")
    window.tabs_widget.setCurrentWidget(window.modeleditor_tab)
    code.editor.undo()
    assert "settings['fstop'] = 77e9" in code.text()
    code.editor.undo()
    assert code.text() == before
    assert code.leave() and not window.script_has_unsaved_changes()


def test_a_typed_port_is_in_the_ports_tab(code):
    window = code.window
    ports = len(window.native_config_extra_struct()["ports"])
    line = next(line for line in code.text().split("\n") if "add_port(" in line)
    code.type(line, line + "\n" + line.replace("portnumber=1", "portnumber=3").replace("201", "203"))
    assert code.leave()
    assert len(window.native_config_extra_struct()["ports"]) == ports + 1
    assert window.save_script_in_place() and read(code.path).count("add_port(") == ports + 1


def test_a_comment_is_an_unsaved_change(code, boxes):
    code.type(code.line("settings['fstop']"), code.line("settings['fstop']") + "  # note")
    assert code.window.script_has_unsaved_changes()
    boxes.answers["question"] = QMessageBox.Cancel
    assert not code.window.confirm_unsaved_script() and boxes[-1][0] == "question"
    boxes.answers["question"] = QMessageBox.Save
    assert code.window.confirm_unsaved_script()
    assert read(code.path).count("  # note") == 1
    boxes.answers["question"] = QMessageBox.Cancel


@pytest.mark.parametrize("typed, says, line", [
    (SYNTAX_ERROR, "not valid Python", True),
    ("settings['fstop'] = 1e9\ncreate_palace(settings)", "several models", False)])
def test_a_text_that_the_tabs_cannot_show_stays_in_the_code_tab(code, boxes, typed, says, line):
    window = code.window
    code.type(code.line("settings['fstop']"), typed)
    text = code.text()
    assert not code.leave() and window.tabs_widget.currentWidget() is window.modeleditor_tab
    assert says in code.pane.problem_label.text() and not code.pane.problem_bar.isHidden()
    assert code.pane.line_button.isHidden() is not line
    if line:
        assert code.editor.textCursor().block().text() == typed
    assert not window.save_script_in_place() and read(code.path) == code.file
    assert window.create_model_tab.model_code(code.path) is None
    assert window.script_has_unsaved_changes() and window.windowTitle().endswith("*")
    window.show_preserve_preview(code.editor)
    assert code.text() == text
    # the bar goes when the text is right again
    code.type(typed, "settings['fstop'] = 55e9")
    assert code.pane.problem_bar.isHidden() and not code.editor.extraSelections()
    assert code.leave() and window.saved_values["fstop"] == 55.0


def test_discard_goes_back_and_undo_brings_it_again(code):
    before = code.text()
    code.type(code.line("settings['fstop']"), SYNTAX_ERROR)
    assert not code.leave()
    code.pane.discard_button.click()
    assert code.text() == before and code.pane.problem_bar.isHidden()
    assert not code.window.windowTitle().endswith("*")
    code.editor.undo()
    assert SYNTAX_ERROR in code.text()


def test_a_tab_that_fails_on_a_value_loses_no_text(code, monkeypatch):
    window = code.window
    tab, real = window.frequencies_tab, window.frequencies_tab.load_values

    def load_values():
        if window.saved_values["fstop"] == 77.0:
            raise ValueError("no such frequency")
        real()
    monkeypatch.setattr(tab, "load_values", load_values)
    code.type(code.line("settings['fstop']"), "settings['fstop'] = 77e9")
    typed = code.text()
    assert not code.leave() and "no such frequency" in code.pane.problem_label.text()
    assert code.text() == typed and window.saved_values["fstop"] != 77.0
    assert window.script_has_unsaved_changes()
    code.pane.discard_button.click()
    assert code.leave() and not window.script_has_unsaved_changes()


def test_export_writes_the_text_as_typed(code, tmp_path, monkeypatch, boxes):
    from PySide6.QtWidgets import QFileDialog
    target = str(tmp_path / "copy.py")
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (target, "")))
    for typed in ("settings['fstop'] = 33e9", SYNTAX_ERROR):
        code.type(code.line("settings['fstop']"), typed)
        code.window.export_to_python()
        assert read(target).replace("\r\n", "\n") == code.text() and typed in read(target)
    assert read(code.path) == code.file


def test_preview_runs_the_typed_text(code):
    window = code.window
    code.type(code.line("settings['fstop']"), "settings['fstop'] = 33e9")
    window.saved_values["preview_only"] = True
    assert "settings['fstop'] = 33e9" in window.create_model_tab.model_code(code.path)
    assert read(code.path) == code.file


def test_revert_asks_before_typed_text_is_lost(code, boxes):
    code.type(code.line("settings['fstop']"), SYNTAX_ERROR)
    code.window.revert_script_in_place()
    assert boxes[-1][0] == "question" and SYNTAX_ERROR in code.text()
    boxes.answers["question"] = QMessageBox.Discard
    code.window.revert_script_in_place()
    boxes.answers["question"] = QMessageBox.Cancel
    assert code.text() == code.file.replace("\r\n", "\n") and code.pane.problem_bar.isHidden()


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_lines_that_were_not_typed_stay_as_they_are(window, script, newline, boxes):
    """Line ends, also a single other one, and characters that Qt shows as others."""
    text = read(script).replace("\r\n", "\n").replace("\n", newline)
    text = "# no-break\u00a0space 10\u00a0\u00b5m\n" + text + "# the end"
    with open(script, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    window.edit_py_model(script)
    window.tabs_widget.setCurrentWidget(window.modeleditor_tab)
    code = Code(window, script)
    assert not window.script_has_unsaved_changes()
    old = code.line("settings['fstop']")
    code.type(old, "settings['fstop'] = 33e9\n# two\n# more")
    assert window.save_script_in_place()
    assert read(script) == text.replace(old, newline.join(["settings['fstop'] = 33e9", "# two", "# more"]))


def test_typed_text_reaches_another_window_first(code, monkeypatch):
    """The Stackup Editor, the Layout Preview, ... read and change the tabs."""
    from PySide6.QtWidgets import QWidget
    window, other = code.window, QWidget()
    code.type(code.line("settings['fstop']"), "settings['fstop'] = 33e9")
    monkeypatch.setattr(QApplication, "activeWindow", staticmethod(lambda: window))
    window._after_code_focus(False)
    assert window.saved_values["fstop"] != 33.0         # a click in this window: nothing to do yet
    monkeypatch.setattr(QApplication, "activeWindow", staticmethod(lambda: other))
    window._after_code_focus(False)
    assert window.saved_values["fstop"] == 33.0
    window.frequencies_tab.stop_edit.setText("44")      # changed by the other window
    window._after_code_focus(True)
    assert "settings['fstop'] = 44e9" in code.text()


def test_another_simulator_in_the_script(code):
    window = code.window
    assert window.simulator.name == "palace"
    code.type("create_palace (", "create_elmer (")
    assert code.leave() and window.simulator.name != "palace"
    assert window.save_script_in_place() and "create_elmer (" in read(code.path)


def test_a_value_that_becomes_a_sweep_is_grey(code):
    """What a script computes itself can't be changed in the tabs, also when it was typed just now."""
    window, field = code.window, code.window.frequencies_tab.stop_edit
    line = code.line("settings['fstop']")
    assert field.isEnabled()
    code.type(line, "top = 2 * settings['fstart'] + 50e9\nsettings['fstop'] = top")
    assert code.leave() and not field.isEnabled()
    window.tabs_widget.setCurrentWidget(window.modeleditor_tab)
    code.type("settings['fstop'] = top", line)
    assert code.leave() and field.isEnabled()


def test_a_change_outside_is_asked_for_and_typed_text_stays(code, monkeypatch):
    outside = code.file + "# outside\r\n"
    with open(code.path, "w", encoding="utf-8", newline="") as f:
        f.write(outside)
    code.type(code.line("settings['fstop']"), "settings['fstop'] = 33e9")
    monkeypatch.setattr(QMessageBox, "exec", lambda box: None)      # closed without a button: like Cancel
    monkeypatch.setattr(QMessageBox, "clickedButton", lambda box: None)
    assert not code.window.save_script_in_place()
    assert read(code.path) == outside and "settings['fstop'] = 33e9" in code.text()


def test_layout_settings_of_a_file_go_into_the_typed_text(code):
    window = code.window
    data = {"application": "setupEM", "saved_values": dict(window.saved_values), **window.native_config_extra_struct()}
    data["saved_values"]["purpose"] = [0, 5]
    code.type(code.line("settings['fstop']"), "settings['fstop'] = 33e9  # typed")
    window._update_script_from_config(os.path.join(os.path.dirname(code.path), "x.simcfg"), data)
    assert "settings['fstop'] = 33e9  # typed" in code.text()
    assert code.line("settings['purpose']").replace(" ", "").startswith("settings['purpose']=[0,5]")
    # a text that can't be read: nothing is taken from the file, nothing typed is lost
    code.type(code.line("settings['fstart']"), SYNTAX_ERROR)
    text = code.text()
    data["saved_values"]["purpose"] = [0]
    window._update_script_from_config(os.path.join(os.path.dirname(code.path), "x.simcfg"), data)
    assert code.text() == text and not code.pane.problem_bar.isHidden()


def test_new_asks_before_typed_text_is_lost(code, boxes):
    code.type(code.line("settings['fstop']"), SYNTAX_ERROR)
    code.window.new_configuration()
    assert boxes[-1][0] == "question" and SYNTAX_ERROR in code.text()
    boxes.answers["question"] = QMessageBox.Save            # can't be saved: the script stays open
    code.window.new_configuration()
    boxes.answers["question"] = QMessageBox.Cancel
    assert code.window.script_model is not None and SYNTAX_ERROR in code.text()
    assert not code.pane.problem_bar.isHidden() and read(code.path) == code.file


def test_a_thermal_script(boxes, tmp_path):
    app = QApplication.instance() or QApplication([])
    from setupsim.setupThermal import MainWindow
    path = str(tmp_path / "thermal.py")
    shutil.copy(os.path.join(HERE, "fixtures", "generated_setupThermal.py"), path)
    win = MainWindow()
    win.edit_py_model(path)
    win.tabs_widget.setCurrentWidget(win.modeleditor_tab)
    code = Code(win, path)
    assert win.script_model is not None and not code.editor.isReadOnly()
    code.type(code.line("settings['refined_cellsize']"), "settings['refined_cellsize'] = 3.5  # typed")
    win.tabs_widget.setCurrentWidget(win.mesh_tab)
    assert win.saved_values["refined_cellsize"] == 3.5
    assert win.save_script_in_place() and "= 3.5  # typed" in read(path)
    # the same model as a generated script, and from there edited in place
    win._stop_preserve_mode()
    win.create_model_tab.modelname_edit.setText("again")
    win.saved_values["model_basename"] = "again"
    win.tabs_widget.setCurrentWidget(win.modeleditor_tab)
    win.edit_generated_script()
    assert win.script_model is not None and win.script_model.path == str(tmp_path / "again.py"), boxes
    assert win.saved_values["refined_cellsize"] == 3.5 and not win.script_has_unsaved_changes()
    win._stop_preserve_mode()
    win._config_baseline = None
    win.close()
    app.processEvents()


# ---------- from the tabs to the script ----------

def banners(tab):
    from PySide6.QtWidgets import QLabel
    return [label for label in tab.findChildren(QLabel) if label.text().startswith("Set by the script")]


def test_a_grey_field_leads_to_its_line(code):
    window, line = code.window, code.line("settings['fstop']")
    code.type(line, "top = 5e9 + 50e9\nsettings['fstop'] = 2 * top\nfor m in (40, 60):\n    settings['margin'] = m")
    old = code.line("settings['margin']")
    code.type("\n" + old, "")
    assert code.leave()
    window.frequencies_tab.start_edit.setText("3")
    [banner] = banners(window.frequencies_tab)
    assert 'href="fstop"' in banner.text() and "uses top" in banner.text()
    banner.linkActivated.emit("fstop")
    assert window.tabs_widget.currentWidget() is window.modeleditor_tab
    assert code.editor.textCursor().block().text() == "settings['fstop'] = 2 * top"
    assert len(code.editor.extraSelections()) == 1
    window.show_setting_in_script("margin")
    assert code.editor.textCursor().block().text() == "    settings['margin'] = m"
    code.editor.moveCursor(QTextCursor.Up)              # the mark goes with the first key
    assert not code.editor.extraSelections()
    window.show_setting_in_script("no_such_setting")    # nothing to show: only the Code tab


# ---------- Ctrl+click on a setting: to its field ----------

def ctrl_click(editor, part, modifiers=Qt.ControlModifier):
    """Click into the text of the Code tab, at a part of it that is there once."""
    assert editor.toPlainText().count(part) == 1, part
    cursor = editor.textCursor()
    cursor.setPosition(editor.toPlainText().index(part) + 2)
    editor.setTextCursor(cursor)
    editor.ensureCursorVisible()
    editor.update_hints()
    QTest.mouseClick(editor.viewport(), Qt.LeftButton, modifiers, editor.cursorRect(cursor).center())
    QApplication.processEvents()


def marked(window):
    """The fields' places with a frame"""
    return window.findChildren(FieldMark)


def test_ctrl_click_goes_to_the_field(code):
    window = code.window
    window.show()
    ctrl_click(code.editor, "'fstop'", Qt.NoModifier)
    assert window.tabs_widget.currentWidget() is window.modeleditor_tab
    code.type(code.line("settings['fstop']"), "settings['fstop'] = 77e9")
    ctrl_click(code.editor, "'fstop'")
    field = window.frequencies_tab.stop_edit
    assert window.tabs_widget.currentWidget() is window.frequencies_tab
    assert field.text().startswith("77") and field.selectedText() == field.text(), "typed, taken over, selected"
    [mark] = marked(window)
    assert mark.geometry().contains(field.geometry().center()) and mark.parentWidget() is field.parentWidget()
    window.show_field_of_setting("margin")
    [mark] = marked(window)         # the first one is gone
    mark.leave()
    assert not marked(window)


def test_ctrl_click_with_a_text_that_cannot_be_read(code):
    code.window.show()
    code.type(code.line("settings['fstop']"), SYNTAX_ERROR)
    ctrl_click(code.editor, "'fstop'")
    assert code.window.tabs_widget.currentWidget() is code.window.modeleditor_tab
    assert not marked(code.window)


def test_ctrl_click_in_a_generated_script(generated):
    window, path, pane = generated
    window.show()
    ctrl_click(pane.editor, "'fstop'")
    assert window.tabs_widget.currentWidget() is window.frequencies_tab and len(marked(window)) == 1


def test_an_advanced_field_is_shown(window):
    window.show()
    window.setPalaceMode()
    tab = window.mesh_tab
    tab.show_advanced_check.setChecked(False)
    field = tab.form.widget("complex_coarse_solve")
    assert not field.isVisibleTo(tab)
    window.show_field_of_setting("complex_coarse_solve")
    assert tab.show_advanced_check.isChecked() and field.isVisible() and len(marked(window)) == 1


@pytest.mark.parametrize("key, said", [("mesh_random_seed", "only be set in a script"),
                                       ("solver_tol", "File > Preferences")])
def test_a_setting_without_a_field(window, key, said):
    before = window.tabs_widget.currentWidget()
    window.show_field_of_setting(key)
    assert said in window.statusBar().currentMessage()
    assert window.tabs_widget.currentWidget() is before and not marked(window)


@pytest.mark.parametrize("simulator, only_in_a_script", [
    ("palace", {"wall_extension"}), ("elmer", {"wall_extension", "conductor_model"}), ("openems", set()),
    ("elmer_thermal", set())])
def test_every_setting_with_a_field_is_reached(window, simulator, only_in_a_script):
    from setupsim import setupThermal
    if simulator == "elmer_thermal":
        window = setupThermal.MainWindow()
    else:
        window.set_simulator(simulator)
    window.show()
    QApplication.processEvents()
    without = set()
    for key, setting in window.simulator.settings.items():
        panes = window.ports_tab.lists_splitter.count() if hasattr(window, "ports_tab") else 0
        has_field = window.modeleditor_tab.model_edit.has_field(key)
        window.show_field_of_setting(key)
        # the table of the variables is only there when the stackup has some
        assert bool(marked(window)) == has_field or key == "variable_overrides", key
        if not has_field and setting.level != "expert" and setting.scope == "model":
            without.add(key)
        for mark in marked(window):
            mark.leave()
        assert not hasattr(window, "ports_tab") or window.ports_tab.lists_splitter.count() == panes
    assert without == only_in_a_script | {"preprocess_gds"}      # its box is always hidden
    if simulator == "elmer_thermal":
        window._config_baseline = None
        window.close()


@pytest.fixture
def generated(window, tmp_path, script):
    """A model in the tabs, from a settings file, that has no script yet."""
    import json
    window.edit_py_model(script)
    data = {"application": "setupEM", "data_format": "1.0", "saved_values": dict(window.saved_values),
            **window.native_config_extra_struct()}
    data["saved_values"].update(model_basename="coil", sim_path=str(tmp_path))
    window._stop_preserve_mode()
    path = str(tmp_path / "coil.simcfg")
    with open(path, "w") as f:
        json.dump(data, f)
    window.load_configuration_from_file(path)
    window.tabs_widget.setCurrentWidget(window.modeleditor_tab)
    return window, str(tmp_path / "coil.py"), window.modeleditor_tab.code_pane


def test_a_generated_script_becomes_a_script_edited_in_place(generated, boxes):
    window, path, pane = generated
    assert not pane.generated_bar.isHidden() and pane.editor.isReadOnly() and not os.path.exists(path)
    window.tabs_widget.setCurrentWidget(window.frequencies_tab)
    window.frequencies_tab.stop_edit.setText("48")
    window.tabs_widget.setCurrentWidget(window.modeleditor_tab)
    shown, ports = pane.editor.toPlainText().strip(), window.native_config_extra_struct()["ports"]
    pane.edit_button.click()
    assert not boxes, boxes
    assert window.script_model is not None and window.script_model.path == path
    assert window.tabs_widget.currentWidget() is window.modeleditor_tab
    assert pane.generated_bar.isHidden() and not pane.editor.isReadOnly()
    assert pane.editor.toPlainText() == shown == read(path).replace("\r\n", "\n")
    assert window.saved_values["fstop"] == 48.0 and window.native_config_extra_struct()["ports"] == ports
    assert not window.script_has_unsaved_changes() and os.path.isfile(path.replace(".py", ".simcfg"))
    code = Code(window, path)
    code.type(code.line("settings['fstop']"), "settings['fstop'] = 47e9  # typed")
    assert window.save_script_in_place() and "47e9  # typed" in read(path)
    window._stop_preserve_mode()
    assert not pane.generated_bar.isHidden()


def test_an_export_while_the_script_is_typed_in(generated, monkeypatch):
    """A new export with one port less: Save asks once, also after more was typed, and the Code tab shows the new ports."""
    import json
    window, path, pane = generated
    pane.edit_button.click()
    code, config = Code(window, path), path.replace(".py", ".simcfg")
    count = code.text().count("simulation_port(")
    code.type(code.line("settings['fstop']"), "settings['fstop'] = 47e9  # typed")
    code.leave()                                    # the text is read into the tabs: no change of the file
    window.tabs_widget.setCurrentWidget(window.modeleditor_tab)
    asked, take = [], []
    monkeypatch.setattr(QMessageBox, "exec", lambda self: asked.append(self.text()))
    monkeypatch.setattr(QMessageBox, "clickedButton", lambda self: next(
        (button for button in self.buttons() if take and button.text() == "Take them from the file"), None))
    window.ports_tab.portslist.selectRow(0)
    with open(config, encoding="utf-8") as f:
        data = json.load(f)
    data["ports"] = data["ports"][:-1]
    with open(config, "w", encoding="utf-8") as f:
        json.dump(data, f)
    code.type("# typed", "# typed again")
    assert not window.save_current_file() and len(asked) == 1 and "removed" in asked[0]
    assert "# typed again" in code.text() and "47e9" not in read(path)
    take.append(True)
    assert window.save_current_file() and len(asked) == 2
    assert read(path).count("simulation_port(") == code.text().count("simulation_port(") == count - 1
    assert "47e9  # typed again" in read(path) and "47e9  # typed again" in code.text()
    code.type("# typed again", "# the end")
    assert window.save_current_file() and len(asked) == 2 and read(path).count("simulation_port(") == count - 1
    with open(config, encoding="utf-8") as f:
        data = json.load(f)
    assert len(data["ports"]) == count - 1 and data["saved_values"]["fstop"] == 47


def test_create_model_after_an_export_keeps_typed_text(generated, monkeypatch, boxes):
    import json
    window, path, pane = generated
    pane.edit_button.click()
    code, config = Code(window, path), path.replace(".py", ".simcfg")
    count = code.text().count("simulation_port(")
    with open(config, encoding="utf-8") as f:
        data = json.load(f)
    data["ports"] = data["ports"][:-1]
    with open(config, "w", encoding="utf-8") as f:
        json.dump(data, f)
    monkeypatch.setattr(QMessageBox, "exec", lambda self: None)
    monkeypatch.setattr(QMessageBox, "clickedButton", lambda self: next(
        button for button in self.buttons() if button.text() == "Take them from the file"))
    monkeypatch.setattr(type(window.create_model_tab.process), "start", lambda *a, **k: None, raising=False)
    boxes.answers["question"] = QMessageBox.Save
    code.type(code.line("settings['fstop']"), "settings['fstop'] = 47e9  # typed")
    window.create_model_tab.create_mesh()
    assert "47e9  # typed" in read(path) and read(path).count("simulation_port(") == count - 1


def test_a_port_turned_before_typing_is_no_change_of_the_file(generated, monkeypatch):
    window, path, pane = generated
    pane.edit_button.click()
    monkeypatch.setattr(QMessageBox, "exec", lambda self: pytest.fail(self.text()))
    code = Code(window, path)
    code.leave()
    table = window.ports_tab
    table.portslist.selectRow(0)
    table.direction_box.setCurrentText("-" + table.direction_box.currentText().lstrip("-"))
    table.apply_port_values_to_table()
    window.tabs_widget.setCurrentWidget(window.modeleditor_tab)
    code.type(code.line("settings['fstop']"), "settings['fstop'] = 47e9")
    code.leave()
    assert window.save_current_file() and "47e9" in read(path)


def test_another_script_is_not_overwritten_without_a_question(generated, boxes):
    window, path, pane = generated
    with open(path, "w") as f:
        f.write("# mine")
    boxes.answers["question"] = QMessageBox.No
    pane.edit_button.click()
    assert [kind for kind, _ in boxes] == ["question"] and read(path) == "# mine" and window.script_model is None
    boxes.answers["question"] = QMessageBox.Yes
    pane.edit_button.click()
    boxes.answers["question"] = QMessageBox.Cancel
    assert window.script_model is not None and read(path) != "# mine"


def test_a_model_without_ports_or_folder_stays_generated(generated, boxes):
    window, path, pane = generated
    import json
    window.tabs_widget.setCurrentWidget(window.create_model_tab)
    window.create_model_tab.targetdir_edit.setText(path + "_gone")
    window.tabs_widget.setCurrentWidget(window.modeleditor_tab)
    pane.edit_button.click()
    assert window.script_model is None and "does not exist" in boxes[-1][1]
    config = path.replace(".py", ".simcfg")
    data = json.loads(read(config))
    data["ports"] = []
    with open(config, "w") as f:
        json.dump(data, f)
    window._config_baseline = None
    window.load_configuration_from_file(config)
    pane.edit_button.click()
    assert window.script_model is None and "ports" in boxes[-1][1] and not os.path.exists(path)


# ---------- the editor alone ----------

@pytest.fixture
def pane():
    app = QApplication.instance() or QApplication([])
    from setupsim.code_editor import CodePane, ScriptEditor
    pane = CodePane(ScriptEditor())
    pane.resize(500, 300)
    pane.show()
    yield pane
    pane.close()
    app.processEvents()


def press(editor, *keys):
    from PySide6.QtTest import QTest
    for key in keys:
        if isinstance(key, str):
            QTest.keyClicks(editor, key)
        else:
            QTest.keyClick(editor, key)


def test_keys(pane):
    from PySide6.QtCore import Qt
    editor = pane.editor
    press(editor, "for i in x:", Qt.Key_Return, "a = 1  # b:", Qt.Key_Return, "b", Qt.Key_Tab, "c")
    assert editor.toPlainText() == "for i in x:\n    a = 1  # b:\n    b   c"
    editor.selectAll()
    press(editor, Qt.Key_Tab)
    assert editor.toPlainText() == "    for i in x:\n        a = 1  # b:\n        b   c"
    press(editor, Qt.Key_Backtab)
    press(editor, Qt.Key_Backtab)
    assert editor.toPlainText() == "for i in x:\na = 1  # b:\nb   c"
    editor.undo()
    assert editor.toPlainText() == "for i in x:\n    a = 1  # b:\n    b   c"


def test_find(pane):
    editor = pane.editor
    editor.setPlainText("one two\nTwo three\nend")
    pane.open_find()
    pane.find_edit.setText("two")
    assert editor.textCursor().blockNumber() == 0 and editor.textCursor().selectedText() == "two"
    assert pane.find_next() and editor.textCursor().blockNumber() == 1
    assert pane.find_next() and editor.textCursor().blockNumber() == 0      # from the start again
    assert pane.find_next(backward=True) and editor.textCursor().blockNumber() == 1
    pane.find_edit.setText("four")
    assert pane.find_label.text() == "Not found"
    pane.close_find()
    assert pane.find_bar.isHidden()


def test_replacing_lines_gives_the_new_text(pane):
    """Every kind of change, also at the start and the end, and one step of Undo for all."""
    import random
    rng = random.Random(1)
    for _ in range(300):
        before = "\n".join(rng.choice(["a", "b", "", "\U0001f600 c", "d"]) for _ in range(rng.randint(1, 8)))
        after = "\n".join(rng.choice(["a", "b", "", "\U0001f600 c", "e"]) for _ in range(rng.randint(1, 8)))
        pane.editor.setPlainText(before)
        pane.editor.replace_text(after)
        assert pane.editor.toPlainText() == after, (before, after)
        if before != after:
            pane.editor.undo()
            assert pane.editor.toPlainText() == before


def test_line_ends_of_changed_texts():
    import random
    from setupsim.code_editor import with_line_ends
    rng = random.Random(2)
    for _ in range(300):
        lines = [rng.choice(["a", "b\u00a0", "", "c"]) for _ in range(rng.randint(1, 8))]
        code = "".join(line + rng.choice(["\n", "\r\n"]) for line in lines[:-1]) + lines[-1]
        shown = code.replace("\r\n", "\n").replace("\u00a0", " ")
        assert with_line_ends(code, shown, shown, "\n") == code
        typed = "\n".join(rng.choice(["a", "b ", "", "x"]) for _ in range(rng.randint(1, 8)))
        result = with_line_ends(code, shown, typed, "\r\n")
        assert result.replace("\r\n", "\n").replace("\u00a0", " ") == typed
