# setupSim asks the simulator of gds2sim what to show and what to write, not "Palace or Elmer?" (step 6, item 2):
# simulator_choice.py, the Simulator menu and the tabs of the window, the command line, the script writer.
#
# Run from the folder gui:   python -m pytest tests

import os
import re
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = os.path.dirname(os.path.abspath(__file__))
PACKAGE = os.path.join(HERE, "..", "src", "setupsim")
sys.path.insert(0, os.path.join(HERE, "..", "src"))

from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402,F401

from setupsim import script_writer, simulator_choice  # noqa: E402


# ---------------------------------------------------------------- simulator_choice.py, no Qt

def test_what_setupsim_offers():
    assert [s.name for s in simulator_choice.offered("em")] == ["palace", "elmer", "openems", "mom25d"]
    assert [s.name for s in simulator_choice.offered("thermal")] == ["elmer_thermal"]
    # a simulator whose models come from the code of gds2palace has test models for the installation check, and a short name for
    # the window title. Another one says what it misses (Simulator.installed()), and has its label as name. One with
    # a Python environment of its own (MoM 2.5D) has the check of that environment
    for names in simulator_choice.OFFERED.values():
        for name in names:
            simulator = simulator_choice.get(name)
            palace_code = simulator.script_package == "gds2sim.palace" and simulator.own_environment is None
            assert (name in simulator_choice.SOLVER_CHECKS) == palace_code, name


def test_settings_of_a_simulator_and_what_is_not_offered():
    palace, elmer, openems, _mom25d = simulator_choice.offered("em")
    # the same thing can have another name in another simulator: the script writer leaves out the other one
    assert simulator_choice.has_setting(openems, "Boundaries") and not simulator_choice.has_setting(openems, "boundary")
    assert simulator_choice.of_another_simulator(openems, "boundary") and simulator_choice.of_another_simulator(
        palace, "Boundaries")
    assert not simulator_choice.of_another_simulator(openems, "fstart")
    assert not simulator_choice.of_another_simulator(openems, "model_basename"), "not a setting of any simulator"
    assert simulator_choice.has_setting(elmer, "ELMER_MPI_THREADS") and not simulator_choice.has_setting(
        palace, "ELMER_MPI_THREADS")
    # Elmer EM has conductor_model in the library, setupSim doesn't offer it there
    assert simulator_choice.has_setting(elmer, "conductor_model") and not simulator_choice.offers(
        elmer, "conductor_model")
    assert simulator_choice.offers(palace, "conductor_model")
    # a reason for each setting that is held back, and only settings and simulators that exist
    for name, held_back in simulator_choice.NOT_OFFERED.items():
        assert name in [n for names in simulator_choice.OFFERED.values() for n in names]
        assert all(reason for reason in held_back.values())
        assert any(simulator_choice.has_setting(simulator_choice.get(name), key) for key in held_back)


def test_field_output_is_a_list_or_a_switch():
    palace, elmer, openems, mom25d = simulator_choice.offered("em")
    # MoM 2.5D has no field output
    assert not simulator_choice.fields_at_chosen_frequencies(mom25d)
    assert not simulator_choice.fields_at_all_frequencies(mom25d)
    # openEMS: at the frequencies of a list too, over the whole box
    assert simulator_choice.fields_at_chosen_frequencies(openems)
    assert not simulator_choice.fields_at_all_frequencies(openems)
    assert simulator_choice.fields_at_chosen_frequencies(palace) and not simulator_choice.fields_at_all_frequencies(
        palace)
    assert simulator_choice.fields_at_all_frequencies(elmer) and not simulator_choice.fields_at_chosen_frequencies(
        elmer)


def test_model_name_loses_the_prefix_of_another_simulator_only():
    prefixes = {name: simulator_choice.stale_name_prefixes(simulator_choice.get(name))
                for name in ("palace", "elmer", "elmer_thermal")}
    assert prefixes == {"palace": ["elmer_", "mom25d_", "openems_"], "elmer": ["mom25d_", "openems_", "palace_"],
                        "elmer_thermal": ["mom25d_", "openems_", "palace_"]}


def test_simulator_of_a_settings_file():
    """Format 1.0, also written by the KLayout plug-in: one flag, and no entry means Palace."""
    assert simulator_choice.from_config({}).name == "palace"
    assert simulator_choice.from_config({"elmer_mode": False}).name == "palace"
    assert simulator_choice.from_config({"elmer_mode": True}).name == "elmer"
    assert simulator_choice.from_config({"elmer_mode": True}, "thermal").name == "elmer_thermal"
    for simulator in simulator_choice.offered("em"):
        assert simulator_choice.from_config(simulator_choice.config_entry(simulator)) is simulator
    # Palace and Elmer files stay as setupEM reads and writes them. openEMS is named by a key that setupEM ignores
    assert simulator_choice.config_entry(simulator_choice.get("palace")) == {"elmer_mode": False}
    assert simulator_choice.config_entry(simulator_choice.get("elmer")) == {"elmer_mode": True}
    assert simulator_choice.config_entry(simulator_choice.get("openems")) == {"elmer_mode": False,
                                                                              "simulator": "openems"}
    assert simulator_choice.from_config({"simulator": "of next year", "elmer_mode": True}).name == "elmer"


@pytest.mark.parametrize("text, name", [
    ("config_name, data_dir = simulation_setup.create_palace (excite_ports, settings)", "palace"),
    ("config_name, data_dir = simulation_setup.create_elmer (excite_ports, settings)", "elmer"),
    ("create_elmer(excite_ports, settings)", "elmer"),
    ("settings['elmer'] = True\ncreate_model(settings)", "elmer"),
    ('settings[ "ELMER" ] = True', "elmer"),
    ("settings['elmer'] = False", "palace"),
    ("# nothing that names a simulator", "palace"),
    ("config_name, data_dir = simulation_setup.create_openems (excite_ports, settings)", "openems"),
    # an openEMS script in the long form, which sets the simulation up itself
    ("from gds2openEMS import *\nfrom openEMS import openEMS\nsimulation_setup.setupSimulation(FDTD=FDTD)", "openems"),
    ("import CSXCAD\n", "openems"),
    ("# from openEMS import openEMS", "palace"),
])
def test_simulator_of_a_model_script(text, name):
    assert simulator_choice.of_script(text).name == name


def test_simulator_of_a_thermal_script():
    text = "simulation_setup.create_elmer_thermal (settings)"
    assert simulator_choice.of_script(text, "thermal").name == "elmer_thermal"
    # the name of the thermal function starts like the one of Elmer EM, without being a call to it
    assert simulator_choice.of_script(text, "em").name == "palace"


# ---------------------------------------------------------------- the script writer

VALUES = {"GdsFile": "D:/designs/chip.gds", "SubstrateFile": "D:/stackups/SG13G2_FEM_200um.xml", "fstart": 0.0,
          "fstop": 10.0, "fstep": 1.0, "fdump": [5.0], "fdump_enabled": True, "order": 2,
          "conductor_model": "solve_inside", "iterative": True, "ELMER_MPI_THREADS": 4,
          "adaptive_mesh_iterations": 2, "amr_tol": 0.01, "solver_tol": 1e-6}


def script(simulator, **more):
    return script_writer.em_script_text(dict(VALUES), script_writer.ports_from_struct([]), simulator, **more)


@pytest.mark.parametrize("name, flag", [("palace", False), ("elmer", True)])
def test_script_writer_takes_the_simulator_by_name_or_object_or_the_flag_of_setupem(name, flag):
    text = script(name)
    assert script(simulator_choice.get(name)) == text == script(flag)
    assert f"simulation_setup.{simulator_choice.get(name).script_function} (excite_ports, settings)" in text


def test_script_has_the_settings_of_its_simulator():
    palace, elmer = script("palace"), script("elmer")
    in_palace_only = ["settings['conductor_model']", "settings['adaptive_mesh_iterations']", "settings['amr_tol']",
                      "settings['solver_tol']", "settings['fdump'] = [5.0e9]", "create_run_script("]
    in_elmer_only = ["settings['iterative']", "settings['fdump'] = [settings['fstop']]", "dirname='elmer_model'",
                     "create_elmer_run_script("]
    for line in in_palace_only:
        assert line in palace and line not in elmer, line
    for line in in_elmer_only:
        assert line in elmer and line not in palace, line


def test_script_writer_asks_the_simulator_what_its_scripts_look_like():
    """No table of simulators in the script writer: package, function and folder come from the
    simulator of gds2sim."""
    for simulator in simulator_choice.offered("em"):
        text = script(simulator)
        assert f"from {simulator.script_package} import *" in text
        assert f"simulation_setup.{simulator.script_function} (excite_ports, settings)" in text
        assert "\nrun_command = None\n" in text
        assert "if start_simulation:\n    simulation_setup.run_simulation (settings, run_command)" in text
        assert f"# run after creating mesh and {simulator.script_start.made}" in text
    assert not hasattr(script_writer, "_EM_SCRIPT_PARTS"), "the table of simulators that the script writer had"


def test_script_for_openems():
    values = dict(VALUES, SubstrateFile="D:/stackups/SG13G2_FDTD_300um.xml", numfreq=201,
                  Boundaries=["PEC", "PEC", "MUR", "MUR", "PEC", "PML_8"], boundary=["ABC"] * 6, energy_limit=-50,
                  margin=50, refined_cellsize=1, fill_factor_correction=True)
    text = script_writer.em_script_text(values, script_writer.ports_from_struct([]), "openems")
    for line in ("from gds2sim.openems import *", "sim_path = utilities.create_sim_path (script_path,model_basename,dirname='output')",
                 "settings['fstop'] = 10.0e9", "settings['numfreq'] = 201",
                 "settings['Boundaries'] = ['PEC', 'PEC', 'MUR', 'MUR', 'PEC', 'PML_8']", "settings['energy_limit'] = -50",
                 "settings['fill_factor_correction'] = True",
                 "config_name, data_dir = simulation_setup.create_openems (excite_ports, settings)",
                 "simulation_setup.run_simulation (settings, run_command)", "# settings['no_gui'] = True   # no viewer window"):
        assert line in text, line
    # what the model had for Palace or Elmer is not written: openEMS would report it as not used
    for line in ("settings['boundary']", "settings['fstep']", "settings['order']", "amr_tol",
                 "conductor_model", "ELMER_MPI_THREADS", "create_run_script", "gmsh"):
        assert line not in text, line
    # field output: the frequencies and the fields, under Frequencies
    text = script_writer.em_script_text({**values, "fdump": [20.0], "fdump_fields": ["E", "J"]},
                                        script_writer.ports_from_struct([]), "openems")
    assert text.index("# ---- Frequencies ----") < text.index("settings['fdump'] = [20.0e9]") < text.index(
        "settings['fdump_fields'] = ['E', 'J']") < text.index("# ---- Mesh ----")
    # the settings come under the headings of their groups, none under "Other"
    assert "# ---- Other ----" not in text
    assert text.index("# ---- Frequencies ----") < text.index("settings['numfreq']") < text.index("# ---- Mesh ----")
    assert text.index("# ---- Solver ----") < text.index("settings['energy_limit']")
    compile(text, "model.py", "exec")


# ---------------------------------------------------------------- the window

@pytest.fixture
def em(monkeypatch):
    QApplication.instance() or QApplication([])
    for name in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(lambda *a, **k: QMessageBox.Ok))
    from setupsim import setupEM as module
    monkeypatch.setattr(module, "get_preference", lambda app_name, key, default=None: default)
    monkeypatch.setattr(module.MainWindow, "_add_recent_file", lambda *a: None)
    windows = []

    def start(*arguments):
        window = module.open_main_window(module.parse_arguments(list(arguments)))
        windows.append(window)
        return window

    yield start
    for window in windows:
        window._script_dirty = False
        window._config_baseline = None
        window.close()
    QApplication.instance().processEvents()


def test_menu_lists_the_offered_simulators_by_their_label(em):
    window = em()
    texts = [action.text() for action in window.simulator_menu.actions()]
    assert texts[:4] == ["AWS Palace", "Elmer EM", "openEMS", "MoM 2.5D (experimental)"]
    # the simulators of both kinds of model; a thermal one opens the thermal window (test_one_window.py)
    assert list(window.simulator_actions) == ["palace", "elmer", "openems", "mom25d", "elmer_thermal"]
    assert window.simulator.name == "palace" and window.simulator_actions["palace"].isChecked()
    assert window.windowTitle() == "setupSim Palace"


def shown(widget):
    return not widget.isHidden()


def orders(mesh):
    return [mesh.mesh_order_box.itemData(index) for index in range(mesh.mesh_order_box.count())]


def test_tabs_show_what_the_simulator_has(em):
    """The rows of the Mesh tab are made from the settings of the simulator: more in test_settings_form.py."""
    window = em()
    frequencies, mesh = window.frequencies_tab, window.mesh_tab

    window.simulator_actions["elmer"].trigger()
    assert window.simulator.name == "elmer" and window.windowTitle() == "setupSim Elmer"
    assert shown(frequencies.fdump_enabled_checkbox) and not shown(frequencies.fdump_edit)
    assert mesh.AMR_iterations_edit is None and mesh.conductor_model_box is None and mesh.threads_box is not None
    assert orders(mesh) == [1, 2], "Elmer has no third order"

    window.simulator_actions["palace"].trigger()
    assert window.simulator.name == "palace"
    assert not shown(frequencies.fdump_enabled_checkbox) and shown(frequencies.fdump_edit)
    assert mesh.AMR_iterations_edit is not None and mesh.conductor_model_box is not None and mesh.threads_box is None
    assert orders(mesh) == [1, 2, 3]


def test_file_tab_asks_the_window_for_its_simulator(em):
    window = em()
    assert window.file_tab._current_solver() == "palace"
    assert window.file_tab._app_solvers() == ("palace", "elmer", "openems", "mom25d")
    window.set_simulator("elmer")
    assert window.file_tab._current_solver() == "elmer"


def test_thermal_window_has_its_simulator():
    from setupsim import setupThermal
    assert setupThermal.MainWindow.PHYSICS == "thermal"
    assert setupThermal.MainWindow.simulator.name == "elmer_thermal"


def test_simulator_option_of_the_command_line(em, capsys):
    assert em("--simulator", "elmer").simulator.name == "elmer"
    assert em("--simulator", "palace").simulator.name == "palace"
    assert em("--elmer").simulator.name == "elmer"
    from setupsim import setupEM as module
    with pytest.raises(SystemExit):
        module.parse_arguments(["--elmer", "--simulator", "palace"])
    assert "--elmer and --simulator palace don't go together" in capsys.readouterr().err
    assert em("--simulator", "openems").simulator.name == "openems"
    with pytest.raises(SystemExit):
        module.parse_arguments(["--simulator", "another"])
    assert "invalid choice" in capsys.readouterr().err


def test_code_tab_writes_the_script_of_the_simulator(em):
    window = em("--simulator", "elmer")
    code = window.modeleditor_tab
    window.save_all_tabs()
    code.create_model_text()
    assert "simulation_setup.create_elmer (" in code.model_edit.toPlainText()
    window.set_simulator("palace")
    window.save_all_tabs()
    code.create_model_text()
    assert "simulation_setup.create_palace (" in code.model_edit.toPlainText()


# ---------------------------------------------------------------- no new questions "Palace or Elmer?"

OLD_NAMES = re.compile(r"\b(PalaceMode|ElmerMode|palace_mode|elmer_mode|setPalaceMode|setElmerMode|optionPalace|"
                       r"optionElmer)\b")
# The names of setupEM for the two simulators, kept for code and tests that come over from setupEM: one line each.
KEPT_IN_THE_WINDOW = ["PalaceMode = property(", "ElmerMode = property(", "optionPalace = property(",
                      "optionElmer = property(", "def setPalaceMode(self):", "def setElmerMode(self):"]
# Where the old names are still used, and until when.
# (none here any more: the flag of a settings file of format 1.0 is read in the library,
# gds2sim.scripting.simulator_offer.from_config)
STILL_THERE = {}


def old_names(file_name):
    with open(os.path.join(PACKAGE, file_name), encoding="utf-8") as file:
        text = file.read()
    return [line.strip() for line in text.splitlines() if OLD_NAMES.search(line)]


def test_no_question_palace_or_elmer_outside_the_known_places():
    found = {}
    for file_name in sorted(os.listdir(PACKAGE)):
        if file_name.endswith(".py") and file_name not in STILL_THERE:
            lines = old_names(file_name)
            if file_name == "setupEM.py":
                assert lines, "the names of setupEM are gone: update this test"
                lines = [line for line in lines if not any(line.startswith(kept) for kept in KEPT_IN_THE_WINDOW)]
            if lines:
                found[file_name] = lines
    assert found == {}, "ask the simulator (window.simulator, simulator_choice.py), not for Palace or Elmer"
    for file_name in STILL_THERE:
        assert old_names(file_name), f"{file_name} has no such question any more: remove it from STILL_THERE"
