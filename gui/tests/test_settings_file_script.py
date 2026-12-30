"""The script that the library writes from a settings file (gds2sim.scripting.settings_file, for programs without a
window) is the model that setupSim makes of the same file.

Run: python -m pytest tests/test_settings_file_script.py
"""
import ast
import json
import os
import shutil
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))

from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

import setupsim  # noqa: E402
from gds2sim.scripting import settings_file  # noqa: E402
from setupsim import config_update, setup_common  # noqa: E402

app = QApplication.instance() or QApplication([])
EXAMPLES = os.path.join(os.path.dirname(setupsim.__file__), "examples")
# one of each simulator, one with port walls, one with field output
NAMES = ["palace_microstrip_line", "palace_rfmim_port_walls", "openems_gsg_line", "openems_line_fields",
         "thermal_heat_source"]
# what a layout tool writes into a new settings file
OF_A_LAYOUT_TOOL = ("unit", "purpose", "GdsFile", "SubstrateFile", "cellname")


def settings_of(text):
    """{key: value} of the lines settings[key] = value of a script"""
    found = {}
    for node in ast.parse(text).body:
        target = node.targets[0] if isinstance(node, ast.Assign) else None
        if isinstance(target, ast.Subscript) and getattr(target.value, "id", "") == "settings":
            try:
                found[target.slice.value] = ast.literal_eval(node.value)
            except ValueError:
                found[target.slice.value] = ast.unparse(node.value)
    return found


def copy_of(tmp_path, name, only=None):
    place = shutil.copytree(os.path.join(EXAMPLES, name), tmp_path / name)
    path = next(str(place / file) for file in os.listdir(place) if file.endswith((".simcfg", ".tsimcfg")))
    if only:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        data["saved_values"] = {key: value for key, value in data["saved_values"].items() if key in only}
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)
    return path


def window_script(monkeypatch, path):
    """The script on the Code tab after the settings file was opened, with the Preferences that setupSim comes with."""
    module = __import__("setupsim.setupThermal" if path.endswith(".tsimcfg") else "setupsim.setupEM",
                        fromlist=["MainWindow"])
    monkeypatch.setattr(module, "get_preference", lambda app_name, key, default=None: default)
    monkeypatch.setattr(module, "simulator_preference", lambda *args, **more: (lambda key: None))
    for kind in ("warning", "information", "question", "critical"):
        monkeypatch.setattr(QMessageBox, kind, staticmethod(lambda *a, **k: QMessageBox.StandardButton.Ok))
    module.saved_values.clear()
    window = module.MainWindow()
    try:
        window.load_configuration_from_file(path)
        window.modeleditor_tab.create_model_text()
        return window.modeleditor_tab.model_edit.toPlainText()
    finally:
        window._script_dirty = False
        window._config_baseline = None
        window.close()


def library_script(path):
    return settings_file.script_text(settings_file.read(path, own_stackup_path=config_update.own_stackup_path,
                                                        legacy_folders=(config_update.LEGACY_STACKUP_DIR,)))


# Settings that only one of the two scripts names, with the value that the simulator takes without them: the air
# around the stackup is the margin, no finer mesh for single layers, all cores for openEMS, no heat flux output.
SAME_WITHOUT = {"air_around": "margin", "refined_cellsize_override": [], "numThreads": 0, "heat_flux_output": False}


def same_model(library, window):
    for key in set(library) | set(window):
        if library.get(key) != window.get(key):
            assert key in SAME_WITHOUT and (key in library) != (key in window), key
            named = library if key in library else window
            wanted = named["margin"] if SAME_WITHOUT[key] == "margin" else SAME_WITHOUT[key]
            assert named[key] == wanted, key
    return True


@pytest.mark.parametrize("name", NAMES)
def test_the_same_script_as_the_window(monkeypatch, tmp_path, name):
    path = copy_of(tmp_path, name)
    assert same_model(settings_of(library_script(path)), settings_of(window_script(monkeypatch, path)))


@pytest.mark.parametrize("name", NAMES)
def test_the_same_start_values_as_the_window(monkeypatch, tmp_path, name):
    path = copy_of(tmp_path, name, only=OF_A_LAYOUT_TOOL)
    library, window = settings_of(library_script(path)), settings_of(window_script(monkeypatch, path))
    assert same_model(library, window)
    assert {"refined_cellsize", "margin"} <= set(library) & set(window)


def test_the_script_writer_of_setupsim_is_the_one_of_the_library():
    from gds2sim.scripting import script_writer, simulator_offer
    from setupsim import script_writer as of_setupsim, simulator_choice
    assert of_setupsim is script_writer
    assert simulator_choice.OFFERED is simulator_offer.OFFERED and simulator_choice.get is simulator_offer.get


def test_the_same_checksum_of_a_script():
    text = "settings = {}\r\nsettings['fstop'] = 50e9\n"
    assert settings_file.text_checksum(text) == config_update.text_checksum(text)
    assert settings_file.EDITED == config_update.EDITED
    assert settings_file.is_absolute_path("D:/a") and config_update.is_absolute_path("D:/a")


def test_setupsim_takes_the_script_of_the_library_as_its_own(tmp_path):
    path = copy_of(tmp_path, "palace_microstrip_line")
    written = settings_file.write_script(path)
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    assert config_update.script_of_settings(path, data) == (written.script, "created")
    with open(written.script, "a", encoding="utf-8") as f:
        f.write("# changed\n")
    assert config_update.script_of_settings(path, data) == (written.script, "changed")
    assert settings_file.write_script(path).state == "kept"
