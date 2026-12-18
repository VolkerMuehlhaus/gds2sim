# The script has the no_gui switch as a comment (issue #52): visible in the script, but not a setting, so an import of
# the script is unchanged.
#
# Run from the repo root:   python -m pytest tests

import os
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))

from PySide6.QtWidgets import QApplication  # noqa: E402

from setupsim.setup_common import NO_GUI_EXPORT_LINE, parse_assignments  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.mark.parametrize("module_name", ["setupEM", "setupThermal"])
def test_export_has_no_gui_comment(monkeypatch, app, tmp_path, module_name):
    module = __import__(f"setupsim.{module_name}", fromlist=["MainWindow"])
    monkeypatch.setattr(module, "get_preference", lambda app_name, key, default=None: default)
    window = module.MainWindow()
    try:
        editor = window.modeleditor_tab
        editor.create_model_text()
        exported = editor.model_edit.toPlainText()
        assert NO_GUI_EXPORT_LINE in exported
        script = tmp_path / "model.py"
        script.write_text(exported, encoding="utf-8")
        assert "no_gui" not in parse_assignments(str(script))
        # what belongs to the buttons Preview and Create Mesh is not in the script
        assert "preview_only" not in exported and "no_preview" not in exported
    finally:
        window._script_dirty = False
        window._config_baseline = None
        window.close()
