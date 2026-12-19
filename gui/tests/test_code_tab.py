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

from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402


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
