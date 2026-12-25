"""The description of the settings (util_settings.py): complete, consistent, and what create_model() works with.

    python -m pytest tests/test_settings.py
"""
import ast
import glob
import inspect
import json
import os
import re
import subprocess
import sys

import pytest

import gds2sim
from gds2sim import util_stackup_reader as stackup_reader
from gds2sim.scripting import util_simulation_setup as simulation_setup
from gds2sim.core import settings as util_settings, utilities
from gds2sim.core.layout import gds_reader
from small_model import create

EVERY = [pytest.param(simulator, setting, id=f"{simulator}-{setting.key}")
         for simulator in util_settings.SIMULATORS for setting in util_settings.describe(simulator).values()]
GIVEN = dict(margin=50, refined_cellsize=5)       # what has no default


def resolve(simulator="palace", **settings):
    """(the settings of the model, the messages)"""
    messages = []
    flags = {"palace": {}, "elmer": dict(elmer=True), "elmer_thermal": dict(elmer=True, elmer_thermal=True)}[simulator]
    return util_settings.resolve({**GIVEN, **flags, **settings}, messages.append), messages


# ------------------------------------------------------------------------------------- the description and the code

def keys_in_code():
    """Every name that the package reads from a dictionary called settings."""
    keys = set()
    for path in glob.glob(os.path.join(os.path.dirname(gds2sim.__file__), "**", "*.py"), recursive=True):
        if os.path.basename(path) == "settings.py":
            continue
        with open(path, encoding="utf-8") as f:
            tree = ast.parse(f.read())
        for node in ast.walk(tree):
            owner = key = None
            if isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Load):
                owner, key = node.value, node.slice
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "get" and node.args:
                owner, key = node.func.value, node.args[0]
            elif isinstance(node, ast.Compare) and isinstance(node.ops[0], (ast.In, ast.NotIn)):
                owner, key = node.comparators[0], node.left
            name = owner.id if isinstance(owner, ast.Name) else owner.attr if isinstance(owner, ast.Attribute) else None
            if isinstance(key, ast.Constant) and name == "settings":      # settings[...] or model.settings[...]
                keys.add(key.value)
    return keys


def test_every_setting_in_the_code_is_described_and_the_other_way_round():
    described = {s.key for simulator in util_settings.SIMULATORS for s in util_settings.describe(simulator).values()
                 if s.read_by == "create_model"}
    in_code = {key for key in keys_in_code() if not key.startswith("_")} - set(util_settings.INPUTS)
    in_code -= set(util_settings.REPLACED)      # read only to say that they are not supported any more
    assert in_code - described == set(), "read by the code, but not in util_settings.py"
    assert described - in_code == set(), "in util_settings.py, but not read by the code"


def test_the_settings_for_reading_files_have_the_defaults_of_the_readers():
    arguments = {"cellname": "cellname", "purpose": "purposelist", "preprocess_gds": "preprocess",
                 "merge_polygon_size": "merge_polygon_size", "variable_overrides": "variable_overrides"}
    readers = {"read_gds": gds_reader.read_gds, "read_substrate": stackup_reader.read_substrate}
    for key, argument in arguments.items():
        setting = util_settings.describe("palace")[key]
        default = inspect.signature(readers[setting.read_by]).parameters[argument].default
        if default is not None:      # None: the reader puts in [0] or {}
            assert setting.default == default, key


def test_constants_that_setupem_checks_match_the_description():
    palace = util_settings.describe("palace")
    assert simulation_setup.CONDUCTOR_MODELS == palace["conductor_model"].choices
    assert set(simulation_setup.PALACE_LINEAR_SOLVER_SETTINGS) <= set(palace)
    assert all("fill_factor_correction" in util_settings.describe(simulator)
               for simulator in simulation_setup.FILL_FACTOR_CORRECTION_SOLVERS)


def test_agents_guide_has_every_setting():
    """The guide is the one of gds2palace: it has the settings of the simulators with a gmsh mesh. The guide of
    gds2openEMS is not a part of gds2sim."""
    with open(utilities.get_agents_guide_path(), encoding="utf-8") as f:
        text = f.read()
    names = set(re.findall(r"`(\w+)`", text))
    missing = [s.key for simulator in util_settings.GMSH for s in util_settings.describe(simulator).values()
               if s.read_by == "create_model" and s.key not in names]
    assert not missing


# ----------------------------------------------------------------------------------------------------- each setting

@pytest.mark.parametrize("simulator, setting", EVERY)
def test_a_setting_is_fully_described(simulator, setting):
    assert setting.type in ("float", "int", "bool", "text", "list", "dict")
    assert setting.label and setting.group and setting.help.endswith(".")
    assert setting.level in ("basic", "advanced", "expert")
    assert setting.scope in ("model", "run", "control", "preference")
    assert setting.read_by in ("create_model", "read_gds", "read_substrate")
    assert setting.on_invalid in ("", "stop", "default")
    assert setting.per_side in (0, 4, 6)
    if setting.required:
        assert setting.default is None
    else:
        assert setting.default is not None or setting.default_text, "what happens without it?"
    for value in (setting.default, setting.gui_default):
        assert value is None or util_settings.is_allowed(setting, value)
    assert len(setting.choice_labels) in (0, len(setting.choices)), "a label for each choice"
    if setting.on_invalid == "default":
        assert setting.default is not None
    if setting.active_if:
        other, condition, _ = setting.active_if
        assert other in util_settings.describe(simulator) and condition in ("==", ">", "contains", "set")


@pytest.mark.parametrize("simulator", util_settings.SIMULATORS)
def test_description_as_data_and_as_text(simulator, capsys):
    data = json.loads(json.dumps(util_settings.as_data(simulator)))
    assert [item["key"] for item in data] == list(util_settings.describe(simulator))
    util_settings.main([simulator])
    text = capsys.readouterr().out
    assert all(f"  {key}  (" in text for key in util_settings.describe(simulator))


# ---------------------------------------------------------------------------------------- the settings of one model

def test_defaults_are_filled_in_per_simulator():
    values, messages = resolve()
    assert messages == []
    assert values["order"] == 2 and values["boundary"] == ["ABC"] * 6 and values["fpoint"] == []
    assert "air_around" not in values and "fstart" not in values        # no fixed default
    assert resolve("elmer")[0]["iterative"] is False
    assert resolve("elmer_thermal")[0]["iterative"] is True


def test_the_dictionary_of_the_script_is_not_changed():
    settings = {**GIVEN, "fpoint": [7e9], "boundary": ["PEC"] * 6, "filled_metals": True}
    before = {key: list(value) if isinstance(value, list) else value for key, value in settings.items()}
    values = util_settings.resolve(settings, lambda line: None)
    values["fpoint"].append(1)
    values["boundary"][0] = "PMC"
    assert settings == before


def test_a_default_list_is_not_shared_between_models():
    resolve()[0]["fpoint"].append(1)
    assert resolve()[0]["fpoint"] == []


@pytest.mark.parametrize("simulator, key, value, expected", [
    ("palace", "order", 9, 2), ("palace", "order", 3, 3), ("palace", "order", 1.0, 1), ("elmer", "order", 3, 2),
    ("palace", "cells_per_wavelength", 5, 10), ("palace", "cells_per_wavelength", 12.5, 12.5),
    ("palace", "solver_maxits", 0, 400), ("palace", "solver_maxits", True, 400), ("palace", "solver_maxits", 1000, 1000),
    ("palace", "solver_tol", 1, 1e-6), ("palace", "solver_tol", "small", 1e-6), ("palace", "solver_tol", 1e-8, 1e-8),
    ("palace", "solver_tol", float("nan"), 1e-6),
])
def test_invalid_value_is_replaced_by_the_default_with_a_warning(simulator, key, value, expected):
    values, messages = resolve(simulator, **{key: value})
    assert values[key] == expected
    assert bool(messages) == (value is not expected and value != expected)
    if messages:
        assert messages[0].startswith(f"WARNING: settings['{key}'] must be ") and "default" in messages[0]


@pytest.mark.parametrize("simulator, settings, text", [
    ("palace", dict(margin=None), "settings['margin'] is missing"),
    ("elmer_thermal", dict(refined_cellsize=None), "settings['refined_cellsize'] is missing"),
    ("palace", dict(margin=[1, 2, 3]), "one value or 4 values [xmin, xmax, ymin, ymax], each a number of 0 or more"),
    ("palace", dict(margin=[1, 2, 3, -4]), "each a number of 0 or more"),
    ("palace", dict(air_around=[1, 2]), "one value or 6 values"),
    ("palace", dict(boundary=["ABC"] * 5), "6 values [xmin, xmax, ymin, ymax, zmin, zmax]"),
    ("palace", dict(boundary="ABC"), "must be 6 values"),
    ("palace", dict(boundary=["ABC"] * 5 + ["MUR"]), "'ABC', 'PML', 'PEC', 'PMC' or 'PORTWALL'"),
    ("elmer", dict(boundary=["PORTWALL"] + ["ABC"] * 5), "Elmer doesn't support them yet"),
    ("palace", dict(conductor_model="volume"), "'surface', 'hybrid', 'solve_inside' or 'solve_inside_skin', not 'volume'"),
    ("elmer", dict(conductor_model="hybrid"), "'hybrid' is for Palace models only"),
    ("palace", dict(mesh_random_seed=0), "a whole number of 1 or more, not 0"),
    ("palace", dict(mesh_random_seed=1.5), "a whole number of 1 or more, not 1.5"),
    ("elmer_thermal", dict(device_heat_sources="Coarse"), "'detailed' or 'coarse'"),
    ("palace", dict(skin_layers=2), "was replaced by settings['conductor_model']"),
    ("palace", dict(filled_metals=0.5), "is not supported"),
    ("palace", dict(filled_metals=True, conductor_model="surface"), "contradicts"),
])
def test_invalid_value_that_stops_the_model(simulator, settings, text):
    with pytest.raises(util_settings.SettingsError) as error:
        resolve(simulator, **settings)
    assert text in str(error.value)


def test_none_means_not_set_but_off_for_a_yes_no_setting():
    values, messages = resolve(order=None, air_around=None, conductor_model=None, adaptive_sweep=None)
    assert messages == []
    assert values["order"] == 2 and "air_around" not in values and values["conductor_model"] == "surface"
    assert not values["adaptive_sweep"]


def test_one_frequency_without_a_list():
    values, _ = resolve(fpoint=7e9, fdump=9000000000)
    assert values["fpoint"] == [7e9] and values["fdump"] == [9e9]


@pytest.mark.parametrize("filled, model", [(True, "solve_inside"), (False, "surface"), (None, "surface")])
def test_filled_metals_of_old_scripts(filled, model):
    values, messages = resolve(filled_metals=filled)
    assert values["conductor_model"] == model and "is the same as" in messages[0]
    assert resolve(filled_metals=filled, conductor_model=model) == ({**values}, [])     # both, with the same meaning
    assert resolve("elmer_thermal", filled_metals=filled)[1] == []


def test_z_thickness_factor_of_old_scripts():
    assert "was removed in gds2palace 0.9.0" in resolve(z_thickness_factor=0.5)[1][0]
    assert resolve(z_thickness_factor=1)[1] == []


# ------------------------------------------------------------------------------------------------------------- names

@pytest.mark.parametrize("name, suggestion", [
    ("nogui", "no_gui"), ("Oder", "order"), ("elmer_threads", "ELMER_MPI_THREADS"), ("meshsize", "meshsize_max"),
    ("refined_cellsze", "refined_cellsize"), ("my_value", None), ("num_freq", "numfreq"),
])
def test_unknown_name_gives_a_warning_with_the_closest_known_name(name, suggestion):
    _, messages = resolve(**{name: 1})
    hint = f" Did you mean settings['{suggestion}']?" if suggestion else ""
    assert messages == [f"WARNING: settings['{name}'] is not a known setting and is ignored.{hint}"]


def test_the_name_of_another_simulator_gives_a_note_with_the_own_name():
    assert resolve(Boundaries=["PEC"] * 6, numfreq=201)[1] == [
        "Note: not used in Palace models: Boundaries (did you mean boundary?), numfreq"]
    openems = dict(GIVEN, fstart=0, fstop=1e10, Boundaries=["PEC"] * 6, energy_limit=-40)
    messages = []
    util_settings.resolve({**openems, "boundary": ["PEC"] * 6, "order": 3}, messages.append, "openems")
    assert messages == ["Note: not used in openEMS models: boundary (did you mean Boundaries?), order"]


def test_capitals_in_names_do_not_count():
    """For every simulator: numthreads is numThreads, No_GUI is no_gui."""
    given = dict(GIVEN, fstart=0, fstop=1e10, energy_limit=-40)
    messages = []
    values = util_settings.resolve({**given, "boundaries": ["MUR"] * 6, "NUMTHREADS": 4, "Numfreq": 201}, messages.append,
                                   "openems")
    assert values["Boundaries"] == ["MUR"] * 6 and values["numThreads"] == 4 and values["numfreq"] == 201
    assert "boundaries" not in values and "NUMTHREADS" not in values
    assert messages == ["Note: settings['boundaries'] is used as settings['Boundaries']",
                        "Note: settings['NUMTHREADS'] is used as settings['numThreads']",
                        "Note: settings['Numfreq'] is used as settings['numfreq']"]

    values, messages = resolve(Order=3, No_GUI=True, elmer_mpi_threads=4, Boundary=["PEC"] * 6)
    assert values["order"] == 3 and values["no_gui"] is True and values["boundary"] == ["PEC"] * 6
    assert "Order" not in values and "No_GUI" not in values
    assert messages == ["Note: settings['Order'] is used as settings['order']",
                        "Note: settings['No_GUI'] is used as settings['no_gui']",
                        "Note: settings['elmer_mpi_threads'] is used as settings['ELMER_MPI_THREADS']",
                        "Note: settings['Boundary'] is used as settings['boundary']",
                        "Note: not used in Palace models: ELMER_MPI_THREADS"]
    values, messages = resolve("elmer", Elmer_MPI_Threads=4)
    assert values["ELMER_MPI_THREADS"] == 4


def test_a_required_setting_in_other_capitals_is_found():
    values = util_settings.resolve(dict(Margin=30, Refined_Cellsize=2), lambda line: None)
    assert values["margin"] == 30 and values["refined_cellsize"] == 2


def test_old_names_in_other_capitals_are_translated():
    values, messages = resolve(Filled_Metals=True)
    assert values["conductor_model"] == "solve_inside"
    assert messages[0] == "Note: settings['Filled_Metals'] is used as settings['filled_metals']"


def test_a_name_in_several_spellings():
    # the exact one counts, wherever it stands
    for settings in (dict(order=3, Order=1), dict(Order=1, order=3)):
        values, messages = resolve(**settings)
        assert values["order"] == 3
        assert messages == ["WARNING: settings['order'] and settings['Order'] are both set, with different values. "
                            "Using settings['order'] = 3"]
    assert resolve(order=3, Order=3) == (resolve(order=3)[0], [])
    # no exact one: the first
    values, messages = resolve(Order=1, ORDER=3)
    assert values["order"] == 1
    assert messages == ["Note: settings['Order'] is used as settings['order']",
                        "WARNING: settings['Order'] and settings['ORDER'] are both set, with different values. "
                        "Using settings['Order'] = 1"]


def test_the_dictionary_of_the_script_keeps_its_spelling():
    settings = {**GIVEN, "Order": 3}
    util_settings.resolve(settings, lambda line: None)
    assert "Order" in settings and "order" not in settings


def test_a_setting_of_another_simulator_has_the_default_of_the_first_one_that_has_it():
    """openEMS has other defaults for some settings. They must not reach a model of another simulator."""
    values = resolve("elmer_thermal")[0]
    assert values["cells_per_wavelength"] == 10 and "air_around" not in values
    assert util_settings.describe("openems")["air_around"].default == 0
    assert util_settings.describe("openems")["cells_per_wavelength"].default is None


def test_openems_defaults_in_the_code_of_gds2openems_are_the_ones_of_the_description():
    """Model scripts call the functions of gds2openEMS, which have their own defaults: settings.get('numfreq', 401).
    The simulator class fills in the defaults of the description. Both must give the same model."""
    described = util_settings.describe("openems")
    package = os.path.dirname(gds2sim.__file__)
    found = {}
    for path in (os.path.join(package, "simulators", "openems", "util_simulation_setup.py"),
                 os.path.join(package, "mesh", "grid", "meshlines.py")):
        with open(path, encoding="utf-8") as f:
            tree = ast.parse(f.read())
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "get"
                    and isinstance(node.func.value, ast.Name) and node.func.value.id == "settings" and len(node.args) == 2
                    and isinstance(node.args[0], ast.Constant)):
                try:
                    found.setdefault(node.args[0].value, set()).add(repr(ast.literal_eval(node.args[1])))
                except ValueError:      # a function
                    pass
    assert {"numfreq", "numThreads", "air_around", "fill_factor_correction"} <= set(found)
    for key, defaults in found.items():
        if key in util_settings.INPUTS or described[key].required:
            continue
        for default in map(ast.literal_eval, defaults):
            # None in the code: no default at that place. '' and False are both "no"
            assert default is None or default == described[key].default or not (default or described[key].default), key


def test_names_that_scripts_use_give_no_warning():
    names = dict.fromkeys([*util_settings.INPUTS, "GdsFile", "SubstrateFile", "cellname", "purpose", "preprocess_gds",
                           "merge_polygon_size", "variable_overrides", "_internal"])
    assert util_settings.resolve({**GIVEN, **names}, pytest.fail)


def test_mistyped_required_setting_is_named_before_the_stop():
    messages = []
    with pytest.raises(util_settings.SettingsError):
        util_settings.resolve(dict(margin=50, refined_cellsze=5), messages.append)
    assert "Did you mean settings['refined_cellsize']?" in messages[0]


def test_settings_of_another_simulator_have_no_effect_and_give_one_note():
    values, messages = resolve("elmer", adaptive_mesh_iterations=3, solver_tol=5, stacked_edge_refinement=True)
    assert messages == ["Note: not used in Elmer EM models: adaptive_mesh_iterations, solver_tol"]   # not the default
    assert values["adaptive_mesh_iterations"] == 0
    values, messages = resolve("elmer_thermal", fpoint=[200e9], iterative=False)
    assert messages == ["Note: not used in Elmer thermal models: fpoint"]
    assert values["fpoint"] == []


def test_calibration_standards_dont_repeat_the_messages():
    assert resolve(nogui=True, iterative=True, _calibration_standard=True)[1] == []


# ---------------------------------------------------------------------------------------------------- create_model()

def test_create_model_prints_the_messages_and_leaves_the_script_alone(tmp_path, capsys, monkeypatch):
    """with fstart = 0, two low frequencies are added to fpoint: not in the script's own list"""
    given = {}
    create_model = simulation_setup.create_model

    def with_more_settings(excite_ports, settings):
        settings.update(fstart=0, fstop=20e9, fpoint=[7e9], nogui=True)
        given.update(settings=settings, keys=list(settings))
        return create_model(excite_ports, settings)
    monkeypatch.setattr(simulation_setup, "create_model", with_more_settings)
    sim_path = create(tmp_path, order=2)
    assert "Did you mean settings['no_gui']?" in capsys.readouterr().out
    assert given["settings"]["fpoint"] == [7e9] and list(given["settings"]) == given["keys"]
    with open(os.path.join(sim_path, "config.json")) as f:
        samples = json.load(f)["Solver"]["Driven"]["Samples"]
    assert [s["Freq"] for s in samples if s["Type"] == "Point"] == [[7.0, 0.01, 0.02]]


def test_create_model_stops_with_the_reason(tmp_path, capsys):
    with pytest.raises(SystemExit):
        simulation_setup.create_palace([1], dict(margin=50))
    assert "ERROR: settings['refined_cellsize'] is missing" in capsys.readouterr().out


def test_the_description_loads_without_gmsh():
    code = ("import sys; sys.modules['gmsh'] = None\n"
            "from gds2sim.core import settings as util_settings; print(len(util_settings.as_data('palace')))")
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr


def test_look_up():
    """what a name in a script is, for programs that show a script"""
    assert util_settings.look_up("Order", "palace") == ("setting", "order", "")
    assert util_settings.look_up("Boundaries", "palace") == ("other", "Boundaries", "boundary")
    assert util_settings.look_up("sim_path", "openems") == ("input", "sim_path", "")
    assert util_settings.look_up("filled_metals", "palace")[0] == "replaced"
    assert util_settings.look_up("refined_celsize", "palace") == ("unknown", "refined_celsize", "refined_cellsize")
    assert util_settings.look_up("qqqq", "palace") == ("unknown", "qqqq", "")


def test_the_list_in_the_document_is_complete():
    """doc/architecture/settings.md: every setting, the simulators that have it, and a star at the expert settings"""
    path = os.path.join(os.path.dirname(__file__), "..", "doc", "architecture", "settings.md")
    if not os.path.isfile(path):
        pytest.skip("the documents are only in the repository")
    with open(path, encoding="utf-8") as f:
        text = f.read()
    listed = {}
    for line in text[text.index("## 4. Full list"):text.index("### Replaced settings")].splitlines():
        cells = [cell.strip() for cell in line.split("|")]
        if len(cells) == 9 and cells[1].startswith("`"):
            listed[cells[1].split("`")[1]] = (cells[3:7], cells[1].endswith("*"))
    described = {}
    for column, simulator in enumerate(("palace", "elmer", "elmer_thermal", "openems")):
        for key, setting in util_settings.describe(simulator).items():
            marks, _ = described.setdefault(key, (["", "", "", ""], setting.level == "expert" and setting.scope in ("model", "run")))
            marks[column] = "x"
    for key in set(listed) & set(util_settings.INPUTS):      # objects that only openEMS scripts pass
        del listed[key]
    assert listed == described
