# The mesh and solver rows of the Mesh tab are made from the description of the settings in gds2sim (step 6, item 3):
# settings_form.py. What they show and save is compared here with what the hand-written rows of setupEM did.
#
# Run from the folder gui:   python -m pytest tests

import os
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))

from PySide6.QtWidgets import QApplication, QComboBox, QLineEdit, QMessageBox  # noqa: E402

from gds2sim import simulators  # noqa: E402
from gds2sim.core import settings as described  # noqa: E402
from setupsim import settings_form, simulator_choice  # noqa: E402
from setupsim.settings_form import FormError, SettingsForm  # noqa: E402

ALL = simulators.names()
ELSEWHERE = ("Layout and stackup", "Frequencies", "Port walls and de-embedding", "Script control")


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


# ---------------------------------------------------------------- values and their text, no Qt

def a_setting(type, **fields):
    return described.Setting("x", type, **fields)


@pytest.mark.parametrize("type, value, text", [
    ("float", 5.0, "5.0"), ("float", 0.01, "0.01"), ("float", 5, "5"), ("int", 3, "3"), ("int", 2e6, "2000000"),
    ("text", "surface", "surface"), ("list", [["Metal1", 5]], "[['Metal1', 5]]"), ("dict", {"ymin": 20}, "{'ymin': 20}"),
])
def test_a_value_and_its_text(type, value, text):
    setting = a_setting(type)
    assert settings_form.to_text(setting, value) == text
    assert settings_form.from_text(setting, text) == value
    assert settings_form.to_text(setting, None) == "" and settings_form.from_text(setting, "  ") is None


def test_text_that_is_no_value():
    assert settings_form.from_text(a_setting("int"), "2e6") == 2000000
    assert isinstance(settings_form.from_text(a_setting("float"), "5"), float)
    for type, text in (("int", "2.5"), ("int", "many"), ("float", "5 um"), ("list", "[1, 2"), ("bool", "maybe")):
        with pytest.raises(ValueError):
            settings_form.from_text(a_setting(type), text)
    # one value per box side: a list as in a script, or one value for all sides
    sides = a_setting("text", per_side=6, choices=("PEC", "PMC"))
    assert settings_form.from_text(sides, "PEC") == "PEC"
    assert settings_form.from_text(sides, "['PEC', 'PMC', 'PEC', 'PEC', 'PEC', 'PEC']")[1] == "PMC"


def test_the_label_of_a_row_has_the_unit():
    assert settings_form.label_text(a_setting("float", label="Margin", gui_unit="µm")) == "Margin (µm)"
    assert settings_form.label_text(a_setting("float", label="Margin")) == "Margin"
    assert settings_form.label_text(a_setting("float")) == "x"
    # a note in brackets and the unit share one pair of brackets
    assert settings_form.label_text(a_setting("float", label="Size (optional)", gui_unit="µm")) == "Size (µm, optional)"
    assert settings_form.label_text(a_setting("float", label="AMR goal (relative)")) == "AMR goal (relative)"
    inner = described.describe("mom25d")["inner_cellsize"]
    assert settings_form.label_text(inner) == "Mesh size between metal edges (µm, optional)"


def test_start_value_is_the_preference_then_the_description():
    setting = a_setting("float", default=70, gui_default=100, minimum=0, exclusive=True)
    assert settings_form.start_value(setting) == 100
    assert settings_form.start_value(a_setting("float", default=70)) == 70
    assert settings_form.start_value(setting, {"x": "50"}.get) == 50.0
    # a stored preference that is no value of the setting is not used
    for stored in ("-1", "much", ""):
        assert settings_form.start_value(setting, {"x": stored}.get) == 100
    switch = a_setting("bool", default=False)
    assert settings_form.start_value(switch, {"x": "true"}.get) is True       # as the Windows registry returns it
    assert settings_form.start_value(switch, {"x": True}.get) is True


def test_settings_that_are_preferences():
    """The limits of Palace's linear solver are preferences of the user, not settings of a project."""
    palace = simulators.get("palace")
    assert settings_form.preference_values(palace) == {"solver_maxits": 400, "solver_tol": 1e-6}
    stored = {"solver_maxits": "250", "solver_tol": "2"}.get        # the tolerance is not allowed: the default
    assert settings_form.preference_values(palace, stored) == {"solver_maxits": 250, "solver_tol": 1e-6}
    assert settings_form.preference_values(simulators.get("elmer")) == {}


def test_a_setting_is_active_or_not():
    amr = ("adaptive_mesh_iterations", ">", 0)
    assert settings_form.is_active(a_setting("float", active_if=amr), {"adaptive_mesh_iterations": 2})
    assert not settings_form.is_active(a_setting("float", active_if=amr), {"adaptive_mesh_iterations": 0})
    assert settings_form.is_active(a_setting("float", active_if=amr), {}), "nothing to decide it"
    assert settings_form.is_active(a_setting("float"), {})
    walls = a_setting("dict", active_if=("boundary", "contains", "PORTWALL"))
    assert settings_form.is_active(walls, {"boundary": ["ABC", "PORTWALL"]})
    assert not settings_form.is_active(walls, {"boundary": ["ABC"] * 6})
    assert not settings_form.is_active(a_setting("int", active_if=("engine", "==", "gpu")), {"engine": "cpu"})


@pytest.mark.parametrize("name", ALL)
def test_what_a_form_shows(name):
    simulator = simulators.get(name)
    groups = simulator_choice.settings_to_show(simulator, skip_groups=ELSEWHERE, taken=("margin",))
    shown = [setting for settings in groups.values() for setting in settings]
    assert shown and not set(groups) & set(ELSEWHERE)
    for setting in shown:
        assert setting.level in ("basic", "advanced"), "expert settings are for scripts"
        assert setting.scope in ("model", "run"), "not a preference, not set by the program"
        assert setting.label and setting.key != "margin"
    keys = [setting.key for setting in shown]
    assert keys == [key for key in simulator.settings if key in keys], "in the order of the description"


def test_what_setupsim_holds_back_is_not_in_the_form():
    groups = simulator_choice.settings_to_show(simulators.get("elmer"), skip_groups=ELSEWHERE)
    assert "conductor_model" not in [setting.key for setting in groups["Mesh"]]


# ---------------------------------------------------------------- the form, for every simulator

@pytest.mark.parametrize("name", ALL)
def test_every_setting_gets_a_field(app, name):
    """No setting needs a line of code in setupSim to be shown: this is what lets a new simulator in."""
    simulator = simulators.get(name)
    form = SettingsForm(simulator, skip_groups=ELSEWHERE)
    shown = simulator_choice.settings_to_show(simulator, skip_groups=ELSEWHERE)
    assert list(form.fields) == [setting.key for settings in shown.values() for setting in settings]
    assert set(form.boxes) == set(shown)
    for key, field in form.fields.items():
        setting = simulator.settings[key]
        assert field.label.text() == settings_form.label_text(setting)
        assert field.label.text().startswith(setting.label.split(" (")[0])
        assert (setting.gui_unit in field.label.text()) if setting.gui_unit else True
        if setting.help:
            assert field.widget.toolTip().replace("\n", " ") == setting.help
        is_list = isinstance(field.widget, QComboBox)
        literal = setting.type in ("list", "dict") or setting.per_side
        assert is_list == ((setting.type == "bool" or bool(setting.choices)) and not literal)
        # the start value is shown, and it is a value that the form accepts
        start = settings_form.start_value(setting)
        if start is None and setting.required:
            with pytest.raises(FormError, match="needs a value"):
                field.value()
        else:
            assert field.value() == start
            assert start is None or type(field.value()) is type(start) or isinstance(field.widget, QLineEdit)
    form.remove()


@pytest.mark.parametrize("name", ALL)
def test_values_go_in_and_come_out(app, name):
    simulator = simulators.get(name)
    form = SettingsForm(simulator, skip_groups=ELSEWHERE)
    values = {}
    for key, field in form.fields.items():
        setting = field.setting
        if isinstance(field.widget, QComboBox):
            values[key] = field.widget.itemData(field.widget.count() - 1)      # the last choice
        elif setting.type in ("int", "float"):
            number = (setting.minimum or 0) + 7 if setting.maximum is None else setting.maximum - 7
            values[key] = float(number) if setting.type == "float" else number
        elif setting.type == "dict":
            values[key] = {"ymin": 20}
        elif setting.per_side:
            values[key] = [setting.choices[0] if setting.choices else 3] * setting.per_side
        elif setting.type == "list":
            values[key] = list(setting.choices[-2:]) if setting.choices else [1, 2]
        else:
            values[key] = "word"
    form.load(values)
    assert form.values() == values
    entered = form.raw()
    form.load({})
    assert form.raw() != entered, "without values: the start values again"
    form.set_raw(entered)
    assert form.values() == values
    form.remove()


def test_labels_of_the_choices(app):
    form = SettingsForm(simulators.get("palace"), skip_groups=ELSEWHERE)
    order, model = form.widget("order"), form.widget("conductor_model")
    assert [order.itemText(i) for i in range(3)] == ["faster, less accurate (N=1)", "recommended (N=2)",
                                                     "slower, most accurate (N=3)"]
    assert [order.itemData(i) for i in range(3)] == [1, 2, 3] and order.currentData() == 2
    assert model.itemText(0) == "Surface impedance (fastest)" and model.currentData() == "surface"
    assert [model.itemData(i) for i in range(model.count())] == ["surface", "hybrid", "solve_inside", "solve_inside_skin"]
    assert model.itemText(1) == "Hybrid (by trace width, experimental)"
    switch = form.widget("adaptive_mesh_conformal")
    assert [(switch.itemText(i), switch.itemData(i)) for i in range(2)] == [("No", False), ("Yes", True)]
    form.remove()


def test_a_value_outside_the_limits_is_refused_with_the_limit(app):
    form = SettingsForm(simulators.get("palace"), skip_groups=ELSEWHERE)
    for key, text, message in (("cells_per_wavelength", "5", "a number of 10 or more"),
                               ("refined_cellsize", "0", "a number above 0"),
                               ("refined_cellsize", "", "needs a value"),
                               ("adaptive_mesh_iterations", "1.5", "a whole number of 0 or more"),
                               ("meshsize_max", "wide", "a number above 0")):
        form.load({})
        form.widget(key).setText(text)
        with pytest.raises(FormError, match=message) as error:
            form.values()
        assert error.value.field is form.fields[key]
    form.remove()


def test_advanced_rows_and_empty_boxes(app):
    form = SettingsForm(simulators.get("palace"), skip_groups=ELSEWHERE)
    hidden = lambda key: form.fields[key].row.isHidden()
    assert form.has_advanced()
    assert hidden("amr_tol") and hidden("complex_coarse_solve") and not hidden("adaptive_mesh_iterations")
    assert form.boxes["Solver"].isHidden(), "only an advanced row in it"
    assert not form.boxes["Adaptive mesh refinement"].isHidden()
    form.set_advanced(True)
    assert not hidden("amr_tol") and not hidden("complex_coarse_solve") and not form.boxes["Solver"].isHidden()
    form.set_advanced(False)
    assert hidden("amr_tol") and form.boxes["Solver"].isHidden()
    # hidden or not, a row has its value
    assert form.values()["amr_tol"] == 0.01
    form.remove()


def test_rows_that_are_not_used_are_grey(app):
    form = SettingsForm(simulators.get("palace"), skip_groups=ELSEWHERE)
    grey = lambda key: not form.fields[key].row.isEnabled()
    assert grey("amr_tol") and grey("amr_max_dof") and grey("adaptive_mesh_conformal")
    form.widget("adaptive_mesh_iterations").setText("2")
    assert not grey("amr_tol") and not grey("amr_max_dof")
    form.widget("adaptive_mesh_iterations").setText("0")
    assert grey("amr_tol")
    form.remove()

    # Elmer EM: models of order 1 always use the same solver
    form = SettingsForm(simulators.get("elmer"), skip_groups=ELSEWHERE)
    assert form.fields["iterative"].row.isEnabled()
    form.fields["order"].set_value(1)
    assert not form.fields["iterative"].row.isEnabled()
    form.remove()


def test_one_list_per_box_side(app):
    """a setting with one choice per box side, for a program that has no fields of its own for the box sides
    (setupSim has: the boundary group of the Mesh tab)"""
    form = SettingsForm(simulators.get("openems"), skip_groups=ELSEWHERE)
    field = form.fields["Boundaries"]
    sides = field.widget
    assert isinstance(sides, settings_form.SideChoices) and len(sides.boxes) == 6
    assert [box.accessibleName().split()[-1] for box in sides.boxes] == list(described.SIDES)
    choices = list(simulators.get("openems").settings["Boundaries"].choices)
    assert all([box.itemData(i) for i in range(box.count())] == choices and isinstance(box, QComboBox)
               for box in sides.boxes)
    assert sides.boxes[0].itemText(choices.index("MUR")) == "Absorbing (MUR)"
    sides.boxes[2].setCurrentIndex(choices.index("MUR"))
    sides.boxes[5].setCurrentIndex(choices.index("PML_8"))
    assert field.value() == ["PEC", "PEC", "MUR", "PEC", "PEC", "PML_8"]
    # a value that the lists don't have (a settings file written by hand): the start value
    field.set_value(["PEC", "PEC", "ABC", "PEC", "PEC", "PEC"])
    assert field.value() == ["PEC"] * 6
    field.set_value(["MUR"] * 5)
    assert field.value() == ["PEC"] * 6
    # the text of a text field, and one word for all sides
    assert field.set_raw("['PMC', 'PMC', 'PEC', 'PEC', 'MUR', 'MUR']")
    assert field.value() == ["PMC", "PMC", "PEC", "PEC", "MUR", "MUR"]
    assert field.set_raw("MUR") and field.value() == ["MUR"] * 6
    assert not field.set_raw("no list") and field.value() == ["MUR"] * 6
    changes = []
    field.on_change(lambda: changes.append(1))
    sides.boxes[0].setCurrentIndex(0)
    assert changes
    form.remove()


def test_rows_in_a_box_of_the_caller(app):
    from PySide6.QtWidgets import QVBoxLayout, QWidget
    host = QWidget()
    layout = QVBoxLayout(host)
    form = SettingsForm(simulators.get("openems"), skip_groups=ELSEWHERE, hosted={"Simulation box": layout})
    assert "Simulation box" not in form.boxes and layout.count() == 3
    assert form.fields["Boundaries"].row.parentWidget() is host
    form.remove()
    QApplication.instance().processEvents()
    assert all(layout.itemAt(i).widget().parentWidget() is None for i in range(layout.count())) or layout.count() == 0


# ---------------------------------------------------------------- the Mesh tab of the window

@pytest.fixture
def window(monkeypatch, app):
    warnings = []
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: warnings.append(a[2]) or QMessageBox.Ok))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: QMessageBox.Ok))
    from setupsim import setupEM as module
    monkeypatch.setattr(module, "get_preference", lambda app_name, key, default=None: default)
    module.saved_values.clear()
    w = module.MainWindow()
    w.warnings, w.saved = warnings, module.saved_values
    yield w
    w._script_dirty = False
    w._config_baseline = None
    w.close()


# What a new project saves from the generated rows: the start values of setupEM's Mesh tab, with their types.
START_PALACE = {"conductor_model": "surface", "refined_cellsize": 5.0, "refined_cellsize_override": [],
                "cells_per_wavelength": 10.0, "meshsize_max": 100.0, "order": 2, "adaptive_mesh_iterations": 0,
                "amr_tol": 0.01, "amr_max_dof": 2000000, "adaptive_mesh_conformal": False,
                "complex_coarse_solve": True, "solver_maxits": 400, "solver_tol": 1e-6}
START_ELMER = {"refined_cellsize": 5.0, "refined_cellsize_override": [], "cells_per_wavelength": 10.0,
               "meshsize_max": 100.0, "order": 2, "iterative": False, "ELMER_MPI_THREADS": 4}
BOX = ("boundary", "margin", "air_around")


@pytest.mark.parametrize("name, start", [("palace", START_PALACE), ("elmer", START_ELMER)])
def test_a_new_project_saves_the_start_values_of_setupem(window, name, start):
    window.saved.clear()
    window.set_simulator(name)
    assert window.mesh_tab.save_values()
    saved = {key: value for key, value in window.saved.items() if key not in BOX}
    assert saved == start
    assert {key: type(value) for key, value in saved.items()} == {key: type(value) for key, value in start.items()}
    assert [window.saved[key] for key in BOX] == [["ABC"] * 6, 200.0, 200.0]


def test_the_fields_have_the_names_of_setupem(window):
    mesh = window.mesh_tab
    for key, name in mesh.SETUPEM_FIELD_NAMES.items():
        assert getattr(mesh, name) is mesh.form.widget(key)
    assert mesh.refinement_edit.text() == "5" and mesh.threads_box is None and mesh.solver_box is None
    window.set_simulator("elmer")
    assert mesh.threads_box.text() == "4" and mesh.amr_maxdof_edit is None
    # the button for the mesh size of single layers is in the row of the mesh refinement, for both
    assert mesh.refined_override_btn.parentWidget() is mesh.form.fields["refined_cellsize"].row
    assert "refined_cellsize_override" not in mesh.form.fields


def test_the_rows_of_palace_and_of_elmer(window):
    mesh = window.mesh_tab
    assert list(mesh.form.boxes) == ["Mesh", "Adaptive mesh refinement", "Solver", "Temperature"]
    assert list(mesh.form.fields) == ["conductor_model", "refined_cellsize", "cells_per_wavelength",
                                      "meshsize_max", "order", "adaptive_mesh_iterations", "amr_tol", "amr_max_dof",
                                      "adaptive_mesh_conformal", "complex_coarse_solve", "temperature"]
    assert mesh.amr_ram_note.parentWidget() is mesh.form.fields["amr_max_dof"].row
    assert not mesh.show_advanced_check.isHidden()
    window.set_simulator("elmer")
    assert list(mesh.form.boxes) == ["Mesh", "Solver", "Temperature", "Running"]
    assert list(mesh.form.fields) == ["refined_cellsize", "cells_per_wavelength", "meshsize_max",
                                      "order", "iterative", "temperature", "ELMER_MPI_THREADS"]
    assert mesh.amr_ram_note.parentWidget() is None
    # the box sides keep their own fields and window, for every simulator that has the three settings
    assert not mesh.boundary_box.isHidden() and not mesh.margins_edit.isHidden()
    window.set_simulator("openems")
    assert not mesh.boundary_box.isHidden() and not mesh.margins_edit.isHidden()
    assert not {"Boundaries", "margin", "air_around"} & set(mesh.form.fields)
    window.set_simulator("elmer")


def test_one_label_width_for_all_rows(window):
    mesh = window.mesh_tab
    widths = {label.width() for label in mesh.form.labels() + mesh._mesh_labels}
    assert len(widths) == 1


def test_a_wrong_value_is_reported_and_replaced_by_the_start_value(window):
    mesh = window.mesh_tab
    mesh.cells_lambda_edit.setText("5")
    assert mesh.save_values() is False
    assert window.warnings == ["Not a valid value for Mesh cells per wavelength: it must be a number of 10 or more."]
    assert mesh.cells_lambda_edit.text() == "10"
    assert mesh.save_values() is True and window.saved["cells_per_wavelength"] == 10.0


def test_an_old_settings_file_with_filled_metals(window):
    window.saved.clear()
    window.saved.update({"filled_metals": True, "refined_cellsize": 3})
    window.mesh_tab.load_values()
    assert window.mesh_tab.conductor_model_box.currentData() == "solve_inside"
    assert window.mesh_tab.save_values()
    assert window.saved["conductor_model"] == "solve_inside" and "filled_metals" not in window.saved


def test_a_value_that_the_simulator_does_not_have(window):
    """Order 3 in a file, opened for Elmer: the start value, as in setupEM."""
    window.set_simulator("elmer")
    window.saved.update({"order": 3, "ELMER_MPI_THREADS": 12})
    window.mesh_tab.load_values()
    assert window.mesh_tab.mesh_order_box.currentData() == 2
    assert window.mesh_tab.save_values() and window.saved["order"] == 2
    assert window.saved["ELMER_MPI_THREADS"] == 12, "any number of processes, not only 1, 2, 4, 8, 16"


def test_changing_the_simulator_keeps_what_was_entered(window):
    mesh = window.mesh_tab
    mesh.refinement_edit.setText("2.5")                 # both have it
    mesh.AMR_iterations_edit.setText("3")               # only Palace
    mesh.mesh_order_box.setCurrentIndex(2)              # order 3: only Palace
    window.set_simulator("elmer")
    assert mesh.refinement_edit.text() == "2.5"
    assert mesh.mesh_order_box.currentData() == 2
    mesh.threads_box.setText("8")                       # only Elmer
    mesh.refinement_edit.setText("1.5")
    window.set_simulator("palace")
    assert mesh.refinement_edit.text() == "1.5", "the value that was entered last"
    assert mesh.AMR_iterations_edit.text() == "3", "the fields of Palace as they were"
    window.set_simulator("elmer")
    assert mesh.threads_box.text() == "8"
    # another file: nothing of the fields before
    window.saved.clear()
    mesh.load_values()
    window.set_simulator("palace")
    assert mesh.AMR_iterations_edit.text() == "0" and mesh.refinement_edit.text() == "5"


def test_a_setting_of_only_one_simulator_stays_in_the_project(window):
    """Saved for Palace, then for Elmer: the settings of Palace are still in the settings."""
    mesh = window.mesh_tab
    mesh.AMR_iterations_edit.setText("3")
    assert mesh.save_values()
    window.set_simulator("elmer")
    assert mesh.save_values()
    assert window.saved["adaptive_mesh_iterations"] == 3 and window.saved["ELMER_MPI_THREADS"] == 4


def test_a_setting_without_a_window_is_a_text_field(window, monkeypatch):
    """A setting with a dictionary as value, and no window for it in setupSim: written as in a model script. The
    wall extension is such a setting; setupSim holds it back, because the split of a region sets it."""
    monkeypatch.setitem(simulator_choice.NOT_OFFERED, "palace", {})
    mesh = window.mesh_tab
    mesh.build_form()
    field = mesh.form.fields["wall_extension"]
    assert field.row.parentWidget() is mesh.mesh_group, "in the box of the box sides, its group"
    assert field.row.isHidden(), "an advanced setting"
    assert mesh.save_values() and "wall_extension" not in window.saved, "an empty field: not in the settings"
    field.widget.setText("{'ymin': 20}")
    assert mesh.save_values() and window.saved["wall_extension"] == {"ymin": 20}
    mesh.load_values()
    assert field.widget.text() == "{'ymin': 20}"
    field.widget.setText("{'ymin': ")
    assert mesh.save_values() is False and "Not a valid value for Wall extension" in window.warnings[-1]
    field.widget.setText("")
    assert mesh.save_values() and "wall_extension" not in window.saved
    assert window.generated_setting_widgets("wall_extension") == (mesh, [field.widget])


def test_a_setting_that_is_held_back_keeps_its_value(window):
    """The split of a region sets the wall extension of a piece: the tab has no field for it and leaves it alone."""
    assert "wall_extension" not in window.mesh_tab.form.fields
    window.saved["wall_extension"] = {"xmax": 2000}
    window.mesh_tab.load_values()
    assert window.mesh_tab.save_values() and window.saved["wall_extension"] == {"xmax": 2000}


def test_memory_note_follows_the_number_of_unknowns_and_the_order(window):
    mesh = window.mesh_tab
    before = mesh.amr_ram_note.text()
    assert before
    mesh.amr_maxdof_edit.setText("8000000")
    more = mesh.amr_ram_note.text()
    assert more != before
    mesh.mesh_order_box.setCurrentIndex(0)
    assert mesh.amr_ram_note.text() != more


def test_the_window_finds_the_field_of_a_generated_row(window):
    """For "set by the script": a setting needs no entry in a table of the window."""
    mesh = window.mesh_tab
    assert window.generated_setting_widgets("amr_tol") == (mesh, [mesh.amr_goal_edit])
    assert window.generated_setting_widgets("no_such_setting") == (None, [])
    assert window.generated_setting_widgets("boundary") == (None, []), "not a generated row"
    window.set_simulator("elmer")
    assert window.generated_setting_widgets("ELMER_MPI_THREADS") == (mesh, [mesh.threads_box])


def test_the_tab_names_no_setting_that_the_form_makes():
    """The rows come from the description: the tab only names what it adds to a row or keeps for itself."""
    with open(os.path.join(HERE, "..", "src", "setupsim", "settings_form.py"), encoding="utf-8") as file:
        text = file.read()
    for key in set(described.describe("palace")) | set(described.describe("openems")):
        assert f'"{key}"' not in text and f"'{key}'" not in text, f"settings_form.py names the setting {key}"


# ---------------------------------------------------------------- the Mesh tab of thermal models (step 6, item 5)

@pytest.fixture
def thermal(monkeypatch, app):
    warnings = []
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: warnings.append(a[2]) or QMessageBox.Ok))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: QMessageBox.Ok))
    from setupsim import setupThermal as module
    monkeypatch.setattr(module, "get_preference", lambda app_name, key, default=None: default)
    module.saved_values.clear()
    w = module.MainWindow()
    w.warnings, w.saved = warnings, module.saved_values
    yield w
    w._script_dirty = False
    w._config_baseline = None
    w.close()


def test_the_rows_of_a_thermal_model(thermal):
    mesh = thermal.mesh_tab
    assert list(mesh.form.fields) == ["refined_cellsize", "meshsize_max", "iterative", "device_heat_sources",
                                      "heat_flux_output"]
    assert list(mesh.form.boxes) == ["Mesh", "Solver", "Thermal"]
    assert [field.label.text() for field in mesh.form.fields.values()] == [
        "Mesh size at heat sources (µm)", "Mesh cell maximum size (µm)", "Iterative solver", "Device heat sources",
        "Heat flux and temperature gradient"]
    assert not mesh.form.has_advanced()
    assert "box around each heat source" in mesh.refinement_edit.toolTip()
    # the oversize of each box side keeps its own field and window
    assert mesh.margins_edit.text() == "100" and mesh.margin_override_btn.text() == "Advanced..."
    # held back, with the reason
    assert simulator_choice.has_setting(thermal.simulator, "ELMER_MPI_THREADS")
    assert "not tried" in simulator_choice.NOT_OFFERED["elmer_thermal"]["ELMER_MPI_THREADS"]


def test_a_new_thermal_project_saves_the_start_values_of_setupthermal_in_its_order(thermal):
    """The model script has the settings in the order in which the tabs saved them."""
    thermal.saved.clear()
    assert thermal.mesh_tab.save_values()
    assert list(thermal.saved.items()) == [("refined_cellsize", 5.0), ("meshsize_max", 100.0), ("margin", 100.0),
                                           ("iterative", False), ("device_heat_sources", "detailed")]


def test_heat_flux_and_single_mesh_sizes_are_saved_only_when_set(thermal):
    mesh = thermal.mesh_tab
    mesh.form.fields["heat_flux_output"].set_value(True)
    mesh._refined_cellsize_override = [["source_201", 1.0]]
    mesh.form.fields["iterative"].set_value(True)
    thermal.saved.clear()
    assert mesh.save_values()
    assert list(thermal.saved) == ["refined_cellsize", "refined_cellsize_override", "meshsize_max", "margin",
                                   "iterative", "heat_flux_output", "device_heat_sources"]
    assert thermal.saved["heat_flux_output"] is True and thermal.saved["iterative"] is True
    assert thermal.saved["refined_cellsize_override"] == [["source_201", 1.0]]
    mesh.form.fields["heat_flux_output"].set_value(False)
    mesh._refined_cellsize_override = []
    assert mesh.save_values()
    assert "heat_flux_output" not in thermal.saved and "refined_cellsize_override" not in thermal.saved

    thermal.saved.update(heat_flux_output=True, meshsize_max=33.3, device_heat_sources="no such choice")
    mesh.load_values()
    assert mesh.heat_flux_checkbox.currentData() is True and mesh.cells_maxsize_edit.text() == "33.3"
    assert mesh.device_mode_box.currentData() == "detailed"


def test_the_thermal_fields_have_the_names_of_setupthermal(thermal):
    mesh = thermal.mesh_tab
    for key, name in mesh.SETUPTHERMAL_FIELD_NAMES.items():
        assert getattr(mesh, name) is mesh.form.widget(key) is not None
    assert mesh.refined_override_btn.parentWidget() is mesh.form.fields["refined_cellsize"].row
    assert mesh.device_mode_note.parentWidget() is mesh.form.fields["device_heat_sources"].row
    assert [mesh.device_mode_box.itemText(index) for index in range(2)] == ["detailed", "coarse"]
    assert thermal.generated_setting_widgets("heat_flux_output") == (mesh, [mesh.heat_flux_checkbox])


def test_a_wrong_thermal_value_is_reported_and_replaced_by_the_start_value(thermal):
    mesh = thermal.mesh_tab
    mesh.refinement_edit.setText("fine")
    assert not mesh.save_values()
    assert thermal.warnings == ["Not a valid value for Mesh size at heat sources: it must be a number above 0."] \
        or "Mesh size at heat sources" in thermal.warnings[0]
    assert mesh.refinement_edit.text() == "5"
    mesh.margins_edit.setText("-1")
    assert not mesh.save_values() and mesh.margins_edit.text() == "100"
    mesh.cells_maxsize_edit.setText("")
    assert mesh.save_values() and "meshsize_max" not in thermal.saved, "an empty field: the default of the library"


def test_the_thermal_tab_writes_out_no_row_of_its_own():
    """Mesh size, solver and output rows come from the description; the tab has the oversize and what it adds."""
    with open(os.path.join(HERE, "..", "src", "setupsim", "setupThermal.py"), encoding="utf-8") as file:
        text = file.read()
    tab = text[text.index("class MeshTab(QWidget):"):text.index("class CreateModelTab(")]
    assert tab.count("QLineEdit(") == 1 and "QCheckBox(" not in tab and "QComboBox(" not in tab
    assert "SettingsForm(" in tab


# ------------------------------------------------- a field that can't be used with what the window has now

def test_a_field_that_cant_be_used_is_empty_and_gives_no_value(app):
    from setupsim.settings_form import Field
    field = Field(simulators.get("palace").settings["temperature"], 200, 100)
    field.set_value(85)
    assert field.value() == 85

    field.set_available(False, "no coefficients")
    assert not field.widget.isEnabled() and field.widget.text() == ""
    assert not field._reason.isHidden() and field._reason.text() == "no coefficients"
    assert field.value() is None, "the model gets no temperature"
    assert field.raw() == "85", "what it had goes to the form of another simulator"

    field.set_value(60)             # a file is loaded meanwhile
    assert field.widget.text() == ""
    field.set_available(True)
    assert field.widget.isEnabled() and field.value() == 60 and field._reason.isHidden()
