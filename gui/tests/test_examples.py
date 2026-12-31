"""File > Examples: the examples that come with setupSim, and the window to choose one.

    python -m pytest tests/test_examples.py
"""
import ast
import dataclasses
import json
import os
import shutil

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox  # noqa: E402

from setupsim import example_files, examples_browser, one_window, setup_common  # noqa: E402
from setupsim.examples_browser import ExamplesBrowser  # noqa: E402
from test_one_window import program  # noqa: E402,F401  (fixture)

EXAMPLES = example_files.load_examples()
NAMES = [example.name for example in EXAMPLES]


def by_name(name):
    return next(example for example in EXAMPLES if example.name == name)


# ---------------------------------------------------------------- the examples themselves

def test_the_list():
    assert len(EXAMPLES) == 30 and len(set(NAMES)) == 30
    groups = [example.group for example in EXAMPLES]
    assert sorted(set(groups), key=groups.index) == ["FEM EM (AWS Palace)", "FDTD (openEMS)", "MoM 2.5D (experimental)",
                                                     "FEM thermal (Elmer)"]
    assert groups == sorted(groups, key=list(example_files.GROUPS.values()).index), "a group is in one piece"
    for group in set(groups):
        titles = [example.title for example in EXAMPLES if example.group == group]
        assert len(titles) == len(set(titles))


@pytest.mark.parametrize("example", EXAMPLES, ids=NAMES)
def test_what_the_table_says(example):
    assert example.size in example_files.SIZES and example.run and example.text.endswith(".")
    assert len(example.keywords) >= 3 and len(set(example.keywords)) == len(example.keywords)
    assert example.link.startswith("https://github.com/VolkerMuehlhaus/") and os.path.isfile(example.picture)
    if example.model.endswith(".py"):
        return
    with open(example.model, encoding="utf-8") as f:
        data = json.load(f)
    values = data["saved_values"]
    assert values["model_basename"] == example.name and "sim_path" not in values
    for key in ("GdsFile", "SubstrateFile"):
        assert values[key] == os.path.basename(values[key]), "next to the settings file"
        assert os.path.isfile(os.path.join(example.folder, values[key]))
    # a port on two layers (GSG pad) has two entries with its number
    assert len({port["portnumber"] for port in data.get("ports", ())}) == example.ports
    if example.simulator != "elmer_thermal":
        assert example.frequency == f"{values['fstart']:g}-{values['fstop']:g} GHz"


def test_they_are_in_the_package():
    """What an installation with pip gets: pyproject.toml names the files of the package that are no modules."""
    import tomllib
    with open(os.path.join(os.path.dirname(__file__), "..", "pyproject.toml"), "rb") as f:
        assert "examples/*/*" in tomllib.load(f)["tool"]["setuptools"]["package-data"]["setupsim"]
    for example in EXAMPLES:
        assert all(os.path.isfile(os.path.join(example.folder, name)) for name in os.listdir(example.folder)
                   if name != "__pycache__"), \
            "no folder in the folder of an example"


@pytest.mark.parametrize("words, found", [
    ("coil", {"palace_inductor_2nH", "openems_inductor_2nH", "palace_transformer"}),
    ("Capacitor, small", set()),
    ("antenna", {"openems_dual_dipole"}),
    ("fdtd mim", {"openems_rfmim"}),
    ("thermal", {"thermal_heat_source"}),
    ("5 ports hbt palace", {"palace_transistor_core"}),
    ("port wall", {"palace_line_port_walls", "palace_rfmim_port_walls", "openems_cpw_port_walls"}),
])
def test_search(words, found):
    hits = {example.name for example in EXAMPLES if example_files.matches(example, words)}
    assert found <= hits and len(hits) < 12
    if words != "coil":
        assert hits == found or not found


def test_search_without_words_finds_all():
    assert all(example_files.matches(example, words) for example in EXAMPLES for words in ("", "  "))
    assert not any(example_files.matches(example, "inductor xyz") for example in EXAMPLES)


# ---------------------------------------------------------------- the copy

def test_copy(tmp_path):
    example = by_name("palace_inductor_measured")
    place = example_files.free_place_for(example, str(tmp_path / "new" / "folder"))
    model = example_files.copy_example(example, place)
    assert model == os.path.join(place, "palace_inductor_measured.simcfg") and os.path.isfile(model)
    names = os.listdir(place)
    assert "example.json" not in names and "layout.png" not in names
    assert "meas_L5_6n2_THRU_deemb.S2P" in names and len(names) == 5 and example_files.STAMP in names
    assert os.access(model, os.W_OK)
    assert example_files.copied_model(example, place) == model
    assert example_files.free_place_for(example, str(tmp_path / "new" / "folder")) == place + "_2"


def test_a_copy_knows_whether_it_is_from_an_older_version(tmp_path):
    example = by_name("openems_resistor")
    place = str(tmp_path / "copy")
    model = example_files.copy_example(example, place)
    assert example_files.state_of_copy(example, place) == "current"
    # the designer changes the copy: it is still a copy of the current example
    with open(model, "a") as f:
        f.write("\n")
    assert example_files.state_of_copy(example, place) == "current"
    # the example changes with a new version of setupSim
    newer = tmp_path / "newer"
    shutil.copytree(example.folder, newer)
    with open(newer / os.path.basename(example.model), "a") as f:
        f.write("\n")
    assert example_files.state_of_copy(dataclasses.replace(example, folder=str(newer)), place) == "older"
    # a copy from before the record: its files are compared, so a changed copy differs too
    os.remove(os.path.join(place, example_files.STAMP))
    assert example_files.state_of_copy(example, place) == "differs"
    shutil.copyfile(example.model, model)
    assert example_files.state_of_copy(example, place) == "current"


def test_the_question_about_an_earlier_copy(browser, monkeypatch):
    seen = {}

    def exec_(box):
        seen["text"], seen["default"] = box.text(), box.defaultButton().text()
        return 0
    monkeypatch.setattr(QMessageBox, "exec", exec_)
    browser._ask_about_copy("C:/copies/x", "current")
    assert "older" not in seen["text"] and seen["default"] == "Open That Copy"
    browser._ask_about_copy("C:/copies/x", "older")
    assert "This copy is from an older version of the example." in seen["text"]
    assert seen["default"] == "Make a New Copy"
    browser._ask_about_copy("C:/copies/x", "differs")
    assert "or was changed since" in seen["text"] and seen["default"] == "Make a New Copy"


def test_copy_with_readme(tmp_path):
    """An example with a README: it and the layout picture that it shows go with the copy, and the README of the
    copy is the one that opens."""
    example = by_name("palace_line_temperature")
    assert example.readme == os.path.join(example.folder, "README.md")
    assert not by_name("palace_inductor_measured").readme
    model = example_files.copy_example(example, str(tmp_path / "copy"))
    names = os.listdir(tmp_path / "copy")
    assert "README.md" in names and "layout.png" in names and "example.json" not in names
    assert "line_three_temperatures.py" in names
    assert example_files.readme_of_copy(example, model) == str(tmp_path / "copy" / "README.md")
    os.remove(tmp_path / "copy" / "README.md")
    assert example_files.readme_of_copy(example, model) == example.readme
    assert example_files.readme_of_copy(by_name("palace_inductor_measured"), model) == ""


def test_the_readme_text():
    """The README names the menu entry as it is, and the script that builds all three temperatures."""
    text = open(by_name("palace_line_temperature").readme, encoding="utf-8").read()
    assert "File > Edit \\*.py model in place ..." in text and "line_three_temperatures.py" in text
    assert "Models (3)" in text


def test_the_antenna_script(tmp_path):
    """The dual dipole: the antenna pattern comes from a script next to the settings file. Both are the same model."""
    example = by_name("openems_dual_dipole")
    model = example_files.copy_example(example, str(tmp_path / "copy"))
    script = tmp_path / "copy" / "run_dual_dipole.py"
    text = script.read_text(encoding="utf-8")
    assert model.endswith(".simcfg") and "run_dual_dipole.py" in example.text
    assert "run_dual_dipole.py" in open(example.readme, encoding="utf-8").read()
    for part in ("CreateNF2FFBox", "CalcNF2FF", "Directivity", "Gain", "radiation_efficiency", "plt.show()",
                 "read_cached=False"):
        assert part in text
    assert "from gds2sim.openems import *" in text and "gds2openEMS" not in text

    # the settings that the script gives as plain values
    values = {}
    for node in ast.parse(text).body:
        if isinstance(node, ast.Assign):
            try:
                values[ast.unparse(node.targets[0])] = ast.literal_eval(node.value)
            except ValueError:
                pass
    with open(model, encoding="utf-8") as f:
        saved = json.load(f)["saved_values"]
    assert values["gds_filename"] == saved["GdsFile"] and values["XML_filename"] == saved["SubstrateFile"]
    assert values["stackup_variables"] == saved["variable_overrides"] and values["num_freq"] == saved["numfreq"]
    for key in ("unit", "margin", "refined_cellsize", "cells_per_wavelength", "energy_limit", "Boundaries",
                "preprocess_gds", "merge_polygon_size"):
        assert values[f"settings['{key}']"] == saved[key], key
    for key in ("fstart", "fstop"):
        assert values[f"settings['{key}']"] == saved[key] * 1e9
    assert saved["air_around"] == pytest.approx(0.5 * 3e8 / values["settings['fstop']"] / values["settings['unit']"])


# ---------------------------------------------------------------- the window

@pytest.fixture
def browser(tmp_path, monkeypatch):
    QApplication.instance() or QApplication([])
    warnings = []
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: warnings.append(a[2])))
    window = ExamplesBrowser(folder=str(tmp_path / "copies"))
    window.warnings = warnings
    yield window
    window.close()


def shown(browser):
    return [name for name, item in browser.items.items() if not item.isHidden()]


def choose(browser, name):
    browser.tree.setCurrentItem(browser.items[name])


def test_the_window(browser):
    assert shown(browser) == NAMES and browser.example().name == NAMES[0]
    assert browser.open_button.isEnabled() and not browser.picture_label.pixmap().isNull()
    choose(browser, "openems_rfmim")
    text = browser.text_label.text()
    assert "RF MIM capacitor" in text and "Model size" in text and "More about it on GitHub" in text
    assert "edited in place" not in text
    choose(browser, "openems_line_fields")
    assert "field viewer" in browser.text_label.text() and "edited in place" not in browser.text_label.text()
    browser.tree.setCurrentItem(browser.tree.topLevelItem(0))       # the title of a group
    assert browser.example() is None and not browser.open_button.isEnabled()


def test_search_in_the_window(browser):
    browser.search_edit.setText("antenna")
    assert shown(browser) == ["openems_dual_dipole"] and browser.example().name == "openems_dual_dipole"
    assert [group.isHidden() for group in browser._groups()] == [True, False, True, True]
    browser.search_edit.setText("antenna thermal")
    assert not shown(browser) and browser.example() is None and not browser.open_button.isEnabled()
    assert not browser.nothing_label.isHidden()
    browser.search_edit.clear()
    assert shown(browser) == NAMES and browser.open_button.isEnabled() and browser.nothing_label.isHidden()


def test_open(browser, tmp_path, monkeypatch):
    choose(browser, "openems_resistor")
    browser.open_example()
    first = browser.model
    assert browser.result() == QDialog.Accepted
    assert first == str(tmp_path / "copies" / "openems_resistor" / "openems_resistor.simcfg")
    # it is there already
    for answer, model in ((None, None), ("open", first), ("new", first.replace("openems_resistor" + os.sep,
                                                                             "openems_resistor_2" + os.sep))):
        browser.model = None
        monkeypatch.setattr(browser, "_ask_about_copy", lambda place, state, answer=answer: answer)
        browser.open_example()
        assert browser.model == model
    browser.folder_edit.setText("  ")
    assert not browser.open_button.isEnabled()


def test_open_with_readme(browser, tmp_path):
    choose(browser, "palace_line_temperature")
    assert "README opens with it" in browser.text_label.text()
    browser.open_example()
    assert browser.readme == str(tmp_path / "copies" / "palace_line_temperature" / "README.md")
    window = examples_browser.ReadmeWindow(browser.readme)
    text = window.text.toPlainText()
    assert "A line at three temperatures" in text and "Models (3)" in text
    assert window.windowTitle() == "palace_line_temperature - README"
    window.close()
    choose(browser, "openems_resistor")
    assert "README opens" not in browser.text_label.text()
    browser.open_example()
    assert browser.readme == ""


def test_a_folder_that_cannot_be_written(browser, tmp_path):
    (tmp_path / "file").write_text("no folder")
    browser.folder_edit.setText(str(tmp_path / "file"))
    browser.open_example()
    assert browser.model is None and len(browser.warnings) == 1 and browser.result() != QDialog.Accepted


# ---------------------------------------------------------------- File > Examples

@pytest.mark.parametrize("name", NAMES)
def test_open_in_the_program(program, monkeypatch, tmp_path, name):
    """Each example opens, in the window of its kind, without a question and without a message."""
    class Store(dict):
        def setValue(self, key, value):
            self[key] = value

        def value(self, key, default=None):
            return self.get(key, default)

    store = Store(examples_folder=str(tmp_path))
    real = QSettings
    monkeypatch.setattr(setup_common, "QSettings",
                        lambda *a: store if a == (setup_common.RECENT_FILES_ORG, setup_common.PROGRAM_SETTINGS)
                        else real(*a))

    def choose_it(browser):
        choose(browser, name)
        browser.open_example()
        return browser.result()

    monkeypatch.setattr(ExamplesBrowser, "exec", choose_it)
    window = program()
    window.examples_action.trigger()
    window = one_window.current(window)
    example = by_name(name)
    assert window.simulator.name == example.simulator and not program.boxes
    readme = getattr(window, "readme_window", None)
    assert (readme is not None) == bool(example.readme)
    if readme is not None:
        assert readme.isVisible() and readme.path == str(tmp_path / name / "README.md")
        assert "README of the example" in window.create_model_tab.log_area.toPlainText()
        readme.close()
    values = window.saved_values
    assert os.path.dirname(os.path.abspath(values["GdsFile"])) == str(tmp_path / name)
    assert os.path.isfile(values["GdsFile"]) and os.path.isfile(values["SubstrateFile"])
    if example.model.endswith(".py"):
        assert window.script_model is not None
        return
    assert not window.config_has_unsaved_changes()
    window.tabs_widget.setCurrentWidget(window.modeleditor_tab)
    script = window.modeleditor_tab.model_edit.toPlainText()
    assert window.simulator.script_function in script
    assert not [hint for hint in window.script_hints(script) if hint.look == "problem"]
    assert os.path.normcase(values["sim_path"]) == os.path.normcase(str(tmp_path / name))


def test_the_folder_is_remembered():
    folder = examples_browser.default_folder()
    assert os.path.basename(folder) == "setupSim_examples" and os.path.isabs(folder)
