# Start Simulation in the Create Model tab (step 6, item 4): the tab runs the run plan that building a model left in
# its folder, through gds2sim.run, follows its log and its state, and asks the simulator what the lines mean and
# which files are results. The plans here are small Python programs, not solvers.
#
# Run from the folder gui:   python -m pytest tests

import os
import re
import sys
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))

from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from gds2sim import run  # noqa: E402
from setupsim.run_follower import RunFollower  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(monkeypatch, app, tmp_path):
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: QMessageBox.Ok))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: QMessageBox.Ok))
    from setupsim import setupEM as module
    preferences = {}
    monkeypatch.setattr(module, "get_preference", lambda app_name, key, default=None: preferences.get(key, default))
    module.saved_values.clear()
    w = module.MainWindow()
    w.preferences = preferences
    w.saved_values["sim_path"], w.saved_values["model_basename"] = str(tmp_path).replace("\\", "/"), "m"
    yield w
    tab = w.create_model_tab
    if tab.runner.going():
        tab.runner.stop()
        wait(tab)
    w._script_dirty = False
    w._config_baseline = None
    w.close()


def python(folder, label, code, **more):
    return run.Step(label, "python", ("-c", code), str(folder), **more)


def model(window, steps=None, simulator=None):
    """The folder of the window's model, with a run plan as a build leaves it"""
    simulator = simulator or window.simulator.name
    folder = os.path.join(window.saved_values["sim_path"], window.simulator.model_folder, "m_data")
    os.makedirs(folder, exist_ok=True)
    if steps is not None:
        run.write_plan(folder, steps(folder) if callable(steps) else steps, simulator)
    return folder


def wait(tab, timeout=60):
    end = time.monotonic() + timeout
    while tab.runner.going() and time.monotonic() < end:
        QApplication.processEvents()
        tab.runner.poll()
        time.sleep(0.05)
    QApplication.processEvents()        # what the end of a run posts (the next model of a queue)
    assert not tab.runner.going(), tab.log_area.toPlainText()


def log(tab):
    return tab.log_area.toPlainText()


# --------------------------------------------------------------------------------- the follower alone

def test_a_run_is_followed_by_signals(app, tmp_path):
    follower, lines, ends, changes = RunFollower(), [], [], []
    follower.line.connect(lines.append)
    follower.finished.connect(lambda code, state: ends.append((code, state)))
    follower.changed.connect(lambda: changes.append(follower.state()))
    follower.start([python(tmp_path, "First", "print('one')"), python(tmp_path, "Second", "print('two')")])
    assert follower.going()
    end = time.monotonic() + 60
    while follower.going() and time.monotonic() < end:
        follower.poll()
        time.sleep(0.05)
    assert ends == [(0, "finished")] and changes[-1] == "finished"
    shown = [line for line in lines if not line.startswith("[gds2sim] Run")]
    shown = [re.sub(r"after \d+ s$", "after 0 s", line) for line in shown]     # a second on a busy computer
    assert shown == ["[gds2sim] Step 1 of 2: First", "one", "[gds2sim] First: done after 0 s",
                     "[gds2sim] Step 2 of 2: Second", "two", "[gds2sim] Second: done after 0 s"]
    follower.poll()
    assert len(ends) == 1, "the end comes once"


def test_the_exit_code_of_a_run():
    assert RunFollower.exit_code({"state": "finished", "steps": []}) == 0
    assert RunFollower.exit_code({"state": "failed", "steps": [{"state": "done", "exit_code": 0},
                                                              {"state": "failed", "exit_code": 3}]}) == 3
    # a step that ended well but did not write its file, and a stop: not 0
    assert RunFollower.exit_code({"state": "failed", "steps": [{"state": "failed", "exit_code": 0}]}) == 1
    assert RunFollower.exit_code({"state": "stopped", "steps": [{"state": "stopped"}]}) == 1


# --------------------------------------------------------------------------------- Start Simulation

def test_both_programs_start_a_simulation_the_same_way():
    """No solver command in the tabs: Start Simulation is the one of the shared tab."""
    from setupsim import setupEM, setupThermal, setup_common
    for module in (setupEM, setupThermal):
        assert "run_model" not in vars(module.CreateModelTab)
        assert module.CreateModelTab.run_model is setup_common.CreateModelTabBase.run_model
    for name in ("setupEM.py", "setupThermal.py", "setup_common.py"):
        with open(os.path.join(HERE, "..", "src", "setupsim", name), encoding="utf-8") as file:
            text = file.read()
        for start in ('"wsl.exe", [', "run_elmer.bat", '.start("ElmerSolver")', "./run_sim", "pkill"):
            assert start not in text, f"{name} starts or ends a solver itself: {start}"


def test_start_simulation_runs_the_plan_of_the_model(window, monkeypatch):
    tab = window.create_model_tab
    ended = []
    monkeypatch.setattr(tab, "_append_results_summary", lambda: ended.append(tab._process_purpose))
    model(window, lambda folder: [
        python(folder, "Palace", "print('Running with 4 MPI processes'); open('port-S.csv', 'w').close()",
               makes=("port-S.csv",)),
        python(folder, "S-parameter files", "print('written')", also_after_failure=True)])
    tab.start_simulation()
    assert tab.is_busy() and tab.simulation_running() and tab.process.state() == tab.process.ProcessState.NotRunning
    wait(tab)
    text = log(tab)
    for line in ("[gds2sim] Step 1 of 2: Palace", "Running with 4 MPI processes", "[gds2sim] Step 2 of 2: S-parameter files",
                 "written", "--- Simulation finished ---"):
        assert line in text
    assert text.index("Running with 4 MPI") < text.index("written") < text.index("--- Simulation finished")
    assert ended == ["run_simulation"] and tab._process_purpose is None
    assert tab.status_text() == "Finished" and not tab.is_busy()


def test_without_a_model_it_says_what_to_do(window):
    tab = window.create_model_tab
    tab.start_simulation()
    assert "No model to simulate in" in log(tab) and "Create mesh and simulation settings file" in log(tab)
    assert not tab.is_busy()
    # a folder without a plan: built by nothing, or a preview only
    model(window)
    tab.log_area.clear()
    tab.start_simulation()
    assert "No model to simulate in" in log(tab) and not tab.is_busy()


def test_a_step_that_fails_ends_the_run_and_the_results_are_still_written(window):
    tab = window.create_model_tab
    model(window, lambda folder: [python(folder, "Palace", "import sys; print('no licence'); sys.exit(3)"),
                                  python(folder, "S-parameter files", "print('of what is there')", also_after_failure=True)])
    codes = []
    tab.runner.finished.connect(lambda code, state: codes.append((code, state)))
    tab.start_simulation()
    wait(tab)
    assert codes == [(3, "failed")]
    assert "--- Simulation failed: Palace ended with exit code 3. ---" in log(tab) and "of what is there" in log(tab)
    assert tab.status_text().startswith("Failed")


def test_terminate_ends_the_solver(window):
    tab = window.create_model_tab
    model(window, lambda folder: [python(folder, "Palace", "import time; print('started', flush=True); time.sleep(300)")])
    tab.start_simulation()
    end = time.monotonic() + 60
    while "started" not in log(tab) and time.monotonic() < end:
        tab.runner.poll()
        time.sleep(0.05)
    tab.terminate_run()
    assert "Stopping the simulation" in log(tab)
    wait(tab, 60)
    assert "--- Simulation stopped ---" in log(tab) and tab.status_text().startswith("Stopped")


def test_a_program_that_is_missing_is_named_with_what_to_install(window, monkeypatch):
    from setupsim import setup_common
    tab = window.create_model_tab
    folder = model(window, lambda folder: [run.Step("Elmer", "ElmerSolver", ("case.sif",), folder, processes=4)])
    local = run.Target("local", "local")
    monkeypatch.setattr(setup_common.solver_run, "target_here", lambda plan: local)
    monkeypatch.setattr(setup_common.solver_run, "missing_programs", lambda plan, target: ["ElmerSolver", "mpiexec"])
    tab.start_simulation()
    text = log(tab)
    assert "'ElmerSolver' was not found on PATH on this computer." in text and "Install Elmer FEM" in text
    assert "'mpiexec' was not found" in text and "several MPI processes" in text and "switch to 1 thread" in text
    assert not tab.is_busy() and run.find(folder) is None


def test_the_memory_limit_of_the_preferences_goes_to_the_run(window, monkeypatch):
    tab = window.create_model_tab
    assert tab.memory_limit_gb() == 100
    window.preferences["palace_max_ram_gb"] = "24"
    assert tab.memory_limit_gb() == 24
    window.preferences["palace_max_ram_gb"] = "0"
    assert tab.memory_limit_gb() is None
    window.preferences["palace_max_ram_gb"] = "24"
    started = []
    monkeypatch.setattr(tab.runner, "start", lambda plan, target, memory_limit_gb=None: started.append(memory_limit_gb))
    model(window, lambda folder: [python(folder, "Palace", "pass")])
    tab.start_simulation()
    assert started == [24]


def test_a_run_that_goes_on_is_followed_again(window):
    """A run goes on without the window that started it. Start Simulation for the same model shows it again."""
    tab = window.create_model_tab
    folder = model(window, lambda folder: [python(folder, "Palace", "import time; print('early', flush=True); time.sleep(3); print('late')")])
    job = run.start(run.read_plan(folder))
    while "early" not in job.log()[0]:
        time.sleep(0.05)
    tab.start_simulation()
    assert "still running: showing its log" in log(tab) and tab.simulation_running()
    wait(tab)
    assert "early" in log(tab) and "late" in log(tab) and "--- Simulation finished ---" in log(tab)
    assert job.log()[0].count("[gds2sim] Run") == 2, "one run: its first and its last line"


def test_no_new_mesh_while_the_solver_reads_the_old_one(window, monkeypatch):
    tab = window.create_model_tab
    started = []
    monkeypatch.setattr(tab.process, "start", lambda *a: started.append(a))
    assert tab.confirm_close_with_run(), "nothing runs: the window closes without a question"
    model(window, lambda folder: [python(folder, "Palace", "import time; time.sleep(300)")])
    tab.start_simulation()
    for action, name in ((tab.create_mesh, "Create Mesh"), (tab.preview_model, "Preview"), (tab.start_simulation, "Start Simulation")):
        tab.log_area.clear()
        action()
        assert f"A simulation is running: {name} is possible when it has ended" in log(tab)
    assert not started
    tab.terminate_run()
    wait(tab)


# --------------------------------------------------------------------------------- the status line

PALACE_TWO_PORTS = ["Running with 16 MPI processes",
                    "Excitation 1/2 with index 1 has contributions from:",
                    "Excitation 2/2 with index 2 has contributions from:",
                    "Adding excitation index 1 (1/2):",
                    "Greedy iteration 1 (n = 4): ω* = 5.902e+00 GHz (7.064e+00), error = 3.901e-01, memory = 0/2",
                    "Adding excitation index 2 (2/2):"]


def feed(tab, lines, simulator="palace"):
    from setupsim import simulator_choice
    tab._begin_run(simulator_choice.get(simulator))
    for line in lines:
        tab._on_run_line(line)
    return tab.status_line.text()


def test_the_status_line_is_what_the_simulator_reads_from_the_log(window):
    """The tab has no log format of its own: the lines of real Palace 0.18 and 0.19 runs, read by the library."""
    tab = window.create_model_tab
    assert tab.status_line.text() == "Simulation: not started"
    text = feed(tab, ["[gds2sim] Step 1 of 2: Palace"] + PALACE_TWO_PORTS + [
        "Sweeping excitation index 2 (2/2):", "It 3/119: ω/2π = 2.000e-01 GHz (total elapsed time = 8.19e+00 s)"])
    assert text.startswith("Starting: Palace · ") and "port 2/2" in text and "frequency 3/119 (0.2 GHz)" in text
    assert "16 processes" in text
    # Palace 0.19 names the excitation in the line of the frequency
    text = feed(tab, PALACE_TWO_PORTS + ["It 60/119, excitation 1: ω/2π = 3.050e+00 GHz (total elapsed time = 7.62e+00 s)"])
    assert "port 1/2" in text and "frequency 60/119" in text
    # mesh refinement
    text = feed(tab, ["Adaptive mesh refinement (AMR) iteration 1:", "Proceeding with solve/estimate iteration 2..."])
    assert "mesh refinement 1" in text
    # the memory of the solver as the run measures it, with the limit of the preferences
    tab.runner._going, tab.runner.record = True, {"state": "running", "memory_gb": 12.345}
    assert "memory 12.35 of at most 100 GB" in tab.status_text() and tab.status_text().startswith("Running: ")
    tab.runner._going, tab.runner.record = False, {"state": "failed", "peak_memory_gb": 14.0}
    assert tab.status_text().startswith("Failed: mesh refinement 1") and "peak memory 14.00 GB" in tab.status_text()
    tab.runner.record = {"state": "finished", "peak_memory_gb": 14.0}
    assert tab.status_text() == "Finished: peak memory 14.00 GB", "where the solver was is of no interest any more"
    # a new model on the screen: the status of the old run is gone
    tab._reset_live_status()
    assert tab.status_line.text() == "Simulation: not started"


def test_the_status_line_of_an_elmer_run(window):
    window.set_simulator("elmer")
    tab = window.create_model_tab
    text = feed(tab, ["[gds2sim] Step 1 of 2: Elmer", "ParCommInit:  Initialize #PEs:            4",
                      "MAIN: Time: 3/40:   3.000E+00"], "elmer")
    assert "Elmer · frequency sweep · frequency 3/40" in text and "4 processes" in text
    assert tab.status_line.isVisibleTo(tab), "the status line is for every simulator"


def test_a_solve_that_did_not_converge_is_said_at_once_and_again_at_the_end(window):
    from setupsim import setupEM as module
    tab = window.create_model_tab
    feed(tab, ["[gds2sim] Step 1 of 2: Palace", "Sweeping excitation index 1 (1/2):",
               "It 7/7: ω/2π = 1.700e+02 GHz (total elapsed time = 1.52e+01 s, solve 7/14)",
               "GMRES solver did NOT converge in 400 iterations (avg. reduction factor: 9.9e-01)"])
    assert "⚠ → Palace: the linear solver did not converge at 170 GHz (excitation 1/2) after 400 iterations" in log(tab)
    assert "1 warning" in tab.status_line.text()
    summary = tab.run_warnings_summary()
    assert "1 warning(s) in this run" in summary and "at 170 GHz" in summary
    module.saved_values["complex_coarse_solve"] = False
    assert 'Set "Complex coarse solve" to Yes' in tab._warnings_hint()
    module.saved_values["complex_coarse_solve"] = True
    assert "Maximum solver iterations" in tab._warnings_hint()
    # a simulator without that setting gets no such advice, and a run without warnings no summary
    feed(tab, ["ERROR:: IterSolve: Numerical Error: Too many iterations was needed."], "elmer")
    assert tab.run_warnings_summary() and tab._warnings_hint() == ""
    feed(tab, ["Running with 2 MPI processes"])
    assert tab.run_warnings_summary() == ""


@pytest.mark.parametrize("simulator, lines, errors, warnings, repeated", [
    # Palace's line doesn't say at which frequency: the line below it does
    ("palace", ["It 7/7: ω/2π = 1.700e+02 GHz (total elapsed time = 1.52e+01 s, solve 7/14)",
                "GMRES solver did NOT converge in 400 iterations (avg. reduction factor: 9.9e-01)"], 0, 1, "⚠ → "),
    # nothing to add to these
    ("openems", ["[ERROR] openEMS setup failed for excitation [1], error code 3, see the openEMS messages above"], 1, 0, None),
    ("openems", ["[WARNING] The port signals could not be followed, openEMS continues to its energy limit: KeyError(1)"],
     0, 1, None),
    ("elmer", ["[gds2sim] Step 1 of 2: Elmer", "ERROR:: IterSolve: Numerical Error: Too many iterations was needed."],
     1, 0, None),
    ("mom25d", ["WARNING: 2 gaps are smaller than half the metal thickness"], 0, 1, None),
    # a line that isn't marked itself
    ("openems", ["[resonance_estimation] Monitor stopped after an error, openEMS continues to its energy limit"],
     0, 1, "⚠ [resonance_estimation]")])
def test_a_problem_of_a_run_is_counted_once(window, simulator, lines, errors, warnings, repeated):
    tab = window.create_model_tab
    tab.log_area.clear()
    feed(tab, lines, simulator)
    own = [line for line in log(tab).splitlines() if line.startswith("⚠")]
    assert [line.startswith(repeated) for line in own] == ([True] if repeated else []), own
    tab.log_area.appendPlainText(tab.run_warnings_summary())        # the end of the run says it again
    assert "1 warning(s) in this run" in log(tab)
    tab.log_marks.scan()
    assert (len(tab.log_marks.errors), len(tab.log_marks.warnings)) == (errors, warnings)


# --------------------------------------------------------------------------------- results, as the simulator finds them

def touch(folder, *names):
    for name in names:
        path = os.path.join(folder, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as file:
            file.write("x")


def relative(folder, paths):
    return sorted(os.path.relpath(path, folder).replace("\\", "/") for path in paths)


def palace_plan(folder):
    return [run.Step("Calibration standard cal_L", "palace", ("config_cal_L.json",), folder, key="cal_L.key",
                     result_of="output/m_cal_L", needs=("config_cal_L.json", "m_cal_L.msh"), results=("output/m_cal_L",)),
            run.Step("Palace", "palace", ("config.json",), folder, makes=("output/m/port-S.csv",),
                     needs=("config.json", "m.msh"), results=("output/m",), large=("paraview",)),
            python(folder, "S-parameter files", "pass", also_after_failure=True)]


def test_results_of_an_earlier_run_are_what_the_plan_says(window):
    tab = window.create_model_tab
    folder = model(window)
    assert tab._previous_result_targets(folder) == [], "no plan: nothing is known to be a result"
    model(window, palace_plan)
    touch(folder, "config.json", "m.msh", "config_cal_L.json", "m_cal_L.msh", "port_information.json")
    os.makedirs(os.path.join(folder, "output", "m"))
    assert tab._previous_result_targets(folder) == [], "an empty result folder is no result"
    touch(folder, "output/m/port-S.csv", "output/m/m.s2p", "output/m/paraview/driven/driven.pvd",
          "output/m_cal_L/port-S.csv", "output/m_cal_L/m_cal_L.s2p")
    # the result folder of the model. Not the one of the calibration standard, which is solved again only when the
    # standard has changed, and no input file
    assert relative(folder, tab._previous_result_targets(folder)) == ["output/m"]
    tab._delete_results(tab._previous_result_targets(folder))
    assert not os.path.exists(os.path.join(folder, "output", "m"))
    assert os.path.isfile(os.path.join(folder, "output", "m_cal_L", "port-S.csv")) and os.path.isfile(os.path.join(folder, "m.msh"))


def test_results_of_an_earlier_elmer_run(window):
    window.set_simulator("elmer")
    tab = window.create_model_tab
    folder = model(window, lambda folder: [
        run.Step("Elmer", "ElmerSolver", ("case.sif",), folder, makes=("SMatrix.dat",),
                 needs=("case.sif", "ELMERSOLVER_STARTINFO", "mesh"),
                 results=("SMatrix.dat*", "mesh/scalar_results*", "mesh/fields*"), large=("fields*",)),
        python(folder, "S-parameter files", "pass")])
    touch(folder, "case.sif", "ELMERSOLVER_STARTINFO", "mesh/mesh.nodes", "mesh/mesh.elements")
    assert tab._previous_result_targets(folder) == []
    touch(folder, "SMatrix.dat", "SMatrix.dat.1", "mesh/scalar_results", "mesh/scalar_results.names",
          "mesh/fields_t0001.vtu", "mesh/m.s2p")
    assert relative(folder, tab._previous_result_targets(folder)) == [
        "SMatrix.dat", "SMatrix.dat.1", "mesh/fields_t0001.vtu", "mesh/m.s2p", "mesh/scalar_results",
        "mesh/scalar_results.names"]


def test_the_question_about_earlier_results_can_cancel_the_start(window, monkeypatch):
    tab = window.create_model_tab
    folder = model(window, palace_plan)
    touch(folder, "output/m/port-S.csv")
    monkeypatch.setattr(tab, "_ask_previous_results", lambda text: None)       # Cancel simulation
    monkeypatch.setattr(tab, "_check_target_ready", lambda target, plan: True)
    tab.start_simulation()
    assert "Start Simulation cancelled, the existing results are kept." in log(tab)
    assert not tab.is_busy() and tab._run_cancelled and os.path.isfile(os.path.join(folder, "output", "m", "port-S.csv"))


def test_no_question_about_earlier_results_for_openems(window, monkeypatch):
    """An openEMS run solves only the ports that have changed and removes old S-parameters by itself."""
    window.set_simulator("openems")
    tab = window.create_model_tab
    folder = model(window, lambda folder: [python(folder, "openEMS", "pass")])
    touch(folder, "m.s2p", "sub-1/port_ut_1")
    monkeypatch.setattr(tab, "_ask_previous_results", lambda text: pytest.fail("asks"))
    assert tab._confirm_clear_previous_results(folder) is True
    assert tab._ask_queue_previous_results([{"sim_path": folder, "model_basename": "m", "label": "m"}]) is True
    assert os.path.isfile(os.path.join(folder, "m.s2p"))


def test_field_files_are_those_that_the_simulator_finds(window):
    tab = window.create_model_tab
    folder = model(window, palace_plan)
    paths, not_found = tab._field_files()
    assert paths == [] and "No field output of AWS Palace found under" in not_found
    touch(folder, "output/m/paraview/driven/driven.pvd", "output/m/paraview/driven_boundary/driven_boundary.pvd",
          "output/m_cal_L/paraview/driven/driven.pvd")
    paths, _ = tab._field_files()
    assert relative(folder, paths) == ["output/m/paraview/driven/driven.pvd",
                                       "output/m/paraview/driven_boundary/driven_boundary.pvd"]
    # Elmer: one file per frequency, in the mesh folder
    window.set_simulator("elmer")
    folder = model(window, lambda folder: [run.Step("Elmer", "ElmerSolver", ("case.sif",), folder)])
    touch(folder, "mesh/fields_t0001.vtu", "mesh/fields_t0002.vtu", "mesh/other.vtu")
    assert relative(folder, tab._field_files()[0]) == ["mesh/fields_t0001.vtu", "mesh/fields_t0002.vtu"]
    from setupsim import simulator_choice
    # every simulator with field output from the window has a name for the field viewer
    with_fields = {name for names in simulator_choice.OFFERED.values() for name in names
                   if simulator_choice.get(name).capabilities.field_output not in ("", "defined in the script")}
    assert set(simulator_choice.FIELD_VIEWER_SOURCE) == with_fields


def test_the_step_says_starting_before_the_checks_of_a_run(window, monkeypatch):
    """The checks before a run take a second or two (programs are looked for inside WSL): the window must not look
    as if the click did nothing."""
    tab = window.create_model_tab
    model(window, lambda folder: [python(folder, "solve", "print('done')")])
    tab.refresh_steps(reread=True)
    assert "Starting" not in tab.simulation_step.status_label.text()
    seen = []

    def checks(target, plan):
        seen.append(tab.simulation_step.status_label.text())
        tab.start_simulation()          # a second click meanwhile starts nothing
        return False                    # as when a program is missing
    monkeypatch.setattr(tab, "_check_target_ready", checks)
    tab.start_simulation()
    assert seen == ["Starting ..."]
    assert not tab.runner.going()
    assert "Starting" not in tab.simulation_step.status_label.text()      # nothing was started: the step is as before
