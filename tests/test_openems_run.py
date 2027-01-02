"""The run command of openEMS models (simulators/openems/run.py), the run plan and the progress of a run.

Two tests solve a model with openEMS: the small line, 70 thousand cells, two ports, to -20 dB only. Together they
take about half a minute. They are skipped where openEMS is not installed."""
import json
import os
import sys
import time

import pytest

from gds2sim import run, simulators
from gds2sim.simulators.base import Progress
from gds2sim.simulators.openems import run as run_command
from small_model import openems_inputs

openems = simulators.get("openems")


@pytest.fixture
def setup():
    """The code of gds2openEMS. Skips the test where openEMS is not installed."""
    pytest.importorskip("CSXCAD")
    pytest.importorskip("openEMS")
    from gds2sim.simulators.openems import util_simulation_setup
    return util_simulation_setup


class Solved:
    """The line, solved through its run plan. Port 2 has two elements and the direction '-z'."""

    def __init__ (self, folder, **settings):
        self.settings = openems_inputs(folder, two_elements=True, energy_limit=-20, **settings)
        self.built = openems.build(openems.read(self.settings))
        self.folder = self.built.folder
        start = time.monotonic()
        self.job = run.start(openems.run_plan(self.built), detached=False, memory_interval=1)
        self.status = self.job.wait(300)
        self.seconds = time.monotonic() - start
        self.log = self.job.log()[0]

    def file (self, *names):
        return os.path.join(self.folder, *names)


@pytest.fixture(scope="module")
def solved(tmp_path_factory):
    pytest.importorskip("CSXCAD")
    pytest.importorskip("openEMS")
    return Solved(tmp_path_factory.mktemp("openems_run"))


# ------------------------------------------------------------------------------------------------ the run plan

def test_the_run_plan_is_one_step_on_this_computer(tmp_path, setup):
    built = openems.build(openems.read(openems_inputs(tmp_path)))
    plan = openems.run_plan(built)
    assert len(plan) == 1
    step = plan[0]
    assert (step.label, step.program, step.folder) == ("openEMS", "python", built.folder)
    assert step.arguments == ("-u", "-m", "gds2sim.simulators.openems.run", ".") and step.makes == ("line.s2p",)
    with open(built.files["run"], encoding="utf-8") as f:
        record = json.load(f)
    assert record == {"name": "line", "excitations": [[1], [2]], "models": ["sub-1/line.xml", "sub-2/line.xml"],
                      "fstart": 0, "fstop": 50e9, "numfreq": 401, "energy_limit": -40, "resonance_estimation": False,
                      "numThreads": 0, "engine": None, "gpu_device": None, "force_simulation": False,
                      "deembedding": None}


def test_a_model_with_a_port_that_is_not_excited_gets_no_s_parameter_file(tmp_path, setup, capsys):
    built = openems.build(openems.read(openems_inputs(tmp_path)), [[1]])
    assert openems.run_plan(built)[0].makes == ()
    with open(built.files["run"], encoding="utf-8") as f:
        record = json.load(f)
    assert run_command.write_s_parameters(record, built.folder) is None
    assert "no S-parameter file, it needs every port excited alone. Not excited alone: port 2" in capsys.readouterr().out
    assert run_command.ports_without_own_run([[1, 2]], [1, 2]) == [1, 2]
    assert run_command.ports_without_own_run([[2], [1]], [1, 2]) == []


def test_the_key_of_a_model_ignores_the_random_colours(tmp_path, setup):
    first = openems.build(openems.read(openems_inputs(tmp_path / "a")))
    again = openems.build(openems.read(openems_inputs(tmp_path / "b")))
    other = openems.build(openems.read(openems_inputs(tmp_path / "c", refined_cellsize=3)))
    with open(first.files["model_1"], "rb") as f, open(again.files["model_1"], "rb") as g:
        assert f.read() != g.read()        # CSXCAD's colours
    assert run_command.model_key(first.files["model_1"]) == run_command.model_key(again.files["model_1"])
    assert run_command.model_key(first.files["model_1"]) != run_command.model_key(other.files["model_1"])
    assert run_command.model_key(first.files["model_1"]) != run_command.model_key(first.files["model_2"])
    # with resonance_estimation the signals of a port are other ones, for the same model file
    assert run_command.model_key(first.files["model_1"]) != run_command.model_key(first.files["model_1"], True)


def test_the_command_without_a_model(tmp_path, capsys):
    assert run_command.main([str(tmp_path)]) == 2
    assert "openems_run.json not found: build the model with the openEMS simulator" in capsys.readouterr().out


def test_force_and_the_setting_force_simulation(tmp_path, monkeypatch):
    record = {"name": "line", "excitations": [[1], [2]], "force_simulation": False}
    asked = []
    monkeypatch.setattr(run_command, "solve_port", lambda run, folder, index, force, *_: asked.append((index, bool(force))) or True)
    monkeypatch.setattr(run_command, "write_s_parameters", lambda run, folder: None)
    for setting, option, expected in ((False, [], False), (False, ["--force"], True), (True, [], True)):
        record["force_simulation"] = setting
        (tmp_path / run_command.RUN_FILE).write_text(json.dumps(record), encoding="utf-8")
        asked.clear()
        assert run_command.main([str(tmp_path), *option]) == 0
        assert asked == [(0, expected), (1, expected)]
    monkeypatch.setattr(run_command, "solve_port", lambda run, folder, index, force, *_: asked.append(index) or False)
    asked.clear()
    assert run_command.main([str(tmp_path)]) == 1 and asked == [0]      # a port that fails ends the run


def test_no_old_s_parameter_file_after_a_run_that_failed(tmp_path, setup, monkeypatch):
    """setupSim doesn't ask about old results for openEMS: the run removes the S-parameters of an earlier model before
    it simulates a port, and leaves them alone when no port is simulated."""
    built = openems.build(openems.read(openems_inputs(tmp_path)))
    old = os.path.join(built.folder, "line.s2p")
    old_deembedded = os.path.join(built.folder, "line_deembedded.s2p")
    others = [os.path.join(built.folder, name) for name in ("line.simcfg_p", "line_2.s2p", "other.s2p")]
    for path in (old, old_deembedded, *others):
        with open(path, "w") as f:
            f.write("old")

    class Broken:
        def ReadFromXML(self, path):
            return False

    monkeypatch.setattr(setup, "openEMS", Broken)
    monkeypatch.setattr(run_command, "write_s_parameters", lambda run, folder: None)
    for port in (1, 2):
        setup.write_hash_to_data_folder(os.path.dirname(built.files[f"model_{port}"]),
                                        run_command.model_key(built.files[f"model_{port}"]))
    assert run_command.main([built.folder]) == 0 and os.path.isfile(old)        # both ports reused
    setup.write_hash_to_data_folder(os.path.dirname(built.files["model_2"]), "another model")
    assert run_command.main([built.folder]) == 1 and not os.path.exists(old) and not os.path.exists(old_deembedded)
    assert all(os.path.isfile(path) for path in others)


def test_combine_needs_results_of_this_model(tmp_path, setup, monkeypatch, capsys):
    """--combine simulates nothing, and never mixes the results of two versions of a model"""
    built = openems.build(openems.read(openems_inputs(tmp_path)))
    written = []
    monkeypatch.setattr(run_command, "solve_port", lambda *args: pytest.fail("simulated"))
    monkeypatch.setattr(run_command, "write_s_parameters", lambda run, folder: written.append(folder) or "line.s2p")
    command = [built.folder, "--combine"]

    def results (port, model=None):
        folder = os.path.dirname(built.files[f"model_{port}"])
        for name in ("port_ut_1", "port_it_1"):
            with open(os.path.join(folder, name), "w") as f:
                f.write("0 0")
        if model:
            setup.write_hash_to_data_folder(folder, model)

    results(1, run_command.model_key(built.files["model_1"]))
    assert run_command.main(command) == 1 and not written
    assert "No S-parameter file written: port 2 has no results. Start the run without --combine" in capsys.readouterr().out
    results(2, "another model")
    assert run_command.main(command) == 1 and not written
    assert "the results of port 2 are of an earlier version of the model" in capsys.readouterr().out
    results(2, run_command.model_key(built.files["model_2"]))
    assert run_command.main(command) == 0 and written == [built.folder]
    assert "WARNING" not in capsys.readouterr().out
    # no mark: a run that was stopped, or openEMS started by hand
    os.remove(os.path.join(built.folder, "sub-2", run_command.HASH_FILE))
    assert run_command.main(command) == 0 and len(written) == 2
    assert "WARNING: the run of port 2 was not finished" in capsys.readouterr().out
    later = time.time() + 60
    os.utime(built.files["model_2"], (later, later))
    assert run_command.main(command) == 1 and len(written) == 2
    with pytest.raises(SystemExit):
        run_command.main([built.folder, "--combine", "--force"])


def test_the_run_script_in_the_folder_of_the_model(tmp_path, setup):
    """run_openems, as run_sim for Palace: not for a preview, works from another folder, passes the options on"""
    import subprocess
    folder = tmp_path / "with space & 100% ä"
    settings = openems_inputs(folder)
    assert "run_script" not in openems.build(openems.read(settings), mesh=False).files
    built = openems.build(openems.read(settings))
    path = built.files["run_script"]
    assert os.path.basename(path) == ("run_openems.bat" if os.name == "nt" else "run_openems")
    assert os.path.dirname(path) == built.folder
    done = subprocess.run([path, "--combine"], capture_output=True, text=True, errors="replace", cwd=str(tmp_path))
    assert "No S-parameter file written: port 1 has no results; port 2 has no results" in done.stdout, done
    assert done.returncode == 1
    if os.name == "nt":
        with open(path, "rb") as f:
            assert f.read().count(b"\r\n") == f.seek(0) + len(open(path).readlines())


# ------------------------------------------------------------------------------------------------ progress

def test_progress_from_the_lines_of_a_run():
    state = None
    seen = []
    for line in ("[gds2sim] Step 1 of 1: openEMS",
                 "openEMS: port 1 (1 of 2), ends at -40 dB",
                 "Starting FDTD simulation for excitation  [1]",
                 "FDTD simulation size: 51x41x35 --> 73185 FDTD cells ",
                 "[@ 4s] Timestep: 11130 || Speed: 195.3 MC/s ( 2669 TS/s) || Energy: ~7.76e-22 (- 0.00dB)",
                 "[@ 8s] Timestep: 22260 || Speed: 195.3 MC/s ( 2669 TS/s) || Energy: ~3.71e-24 (-23.21dB)",
                 "[resonance_estimation] Extrapolated S-parameters converged after 81.3 ps, stopping openEMS",
                 "openEMS: port 2 (2 of 2), ends at -40 dB",
                 "Data for this model already exists, skipping simulation!",
                 "Created S-parameter output file at C:\\models\\line_data\\line.s2p"):
        state = openems.progress(line, state)
        seen.append(state.text())
    assert seen == ["openEMS",
                    "openEMS · starting · port 1/2",
                    "openEMS · starting · port 1/2",
                    "openEMS · starting · port 1/2 · 73,185 cells",
                    "openEMS · energy 0.0 dB, ends at -40 dB · port 1/2 · 73,185 cells",
                    "openEMS · energy -23.2 dB, ends at -40 dB · port 1/2 · 73,185 cells",
                    "openEMS · S-parameters have settled, stopped early · port 1/2 · 73,185 cells",
                    "openEMS · starting · port 2/2 · 73,185 cells",
                    "openEMS · results are there already · port 2/2 · 73,185 cells",
                    "openEMS · S-parameters written · 73,185 cells"]


def test_progress_names_the_ports_where_they_are_not_the_number_of_the_run():
    state = Progress()
    openems._progress("openEMS: port 2 (1 of 1), ends at -30 dB", state)
    assert state.text() == "port 2 excited: starting · port 1/1"
    openems._progress("openEMS: port 1, 2 (1 of 1), ends at -30 dB", state)
    openems._progress("[@ 8s] Timestep: 22260 || Speed: 195.3 MC/s ( 2669 TS/s) || Energy: ~3.71e-24 (-12.00dB)", state)
    assert state.text() == "port 1, 2 excited: energy -12.0 dB, ends at -30 dB · port 1/1"
    openems._progress("[ERROR] openEMS setup failed for excitation [1, 2], error code 3, see the openEMS messages above", state)
    assert state.warnings == ["[ERROR] openEMS setup failed for excitation [1, 2], error code 3, see the openEMS messages above"]


def test_signals_that_can_not_be_followed_are_a_warning_in_the_status_line():
    """The run goes on to its energy limit, so it is no error, but it must be seen"""
    from gds2sim.simulators.openems import run
    state = Progress()
    line = f"{run.NOT_FOLLOWED}, openEMS continues to its energy limit: KeyError(1)"
    openems._progress(line, state)
    assert line.startswith("[WARNING]") and state.warnings == [line] and "1 warning" in state.text()


# ------------------------------------------------------------------------------------------------ runs with openEMS

def test_the_run_solves_all_ports_and_writes_the_s_parameters(solved):
    assert solved.status["state"] == "finished", solved.log
    assert solved.status["peak_memory_gb"] > 0.01           # openEMS runs inside the Python step: it is measured
    for port in (1, 2):
        with open(solved.file(f"sub-{port}", "simulation_model.hash")) as f:
            assert f.read() == run_command.model_key(solved.built.files[f"model_{port}"])
        with open(solved.file(f"sub-{port}", "time_information.txt")) as f:
            assert "openEMS solve time for this excitation" in f.read()
    assert os.path.isfile(solved.file("sub-1", "e2_port_ut_2"))      # port 2 has two elements, each with its signals
    results = openems.results(solved.folder)
    assert [(os.path.basename(result.path), result.note) for result in results] == [("line.s2p", ""),
                                                                                    ("line_deembedded.s2p", "de-embedded")]
    data = results[0].read()
    assert data.s.shape == (401, 2, 2) and data.z0 == 50
    assert abs(data.s[:, 1, 0] - data.s[:, 0, 1]).max() < 0.02      # the same line in both directions
    assert abs(data.s[1, 1, 0]) > 0.98                              # 125 MHz: all of it arrives

    state, phases = None, []
    for line in solved.log.splitlines():
        state = openems.progress(line, state)
        phases.append((state.port, state.phase.split()[0] if state.phase else ""))
    assert state.text() == "openEMS · S-parameters written · 69,615 cells" and state.warnings == []
    assert ((1, 2), "energy") in phases and ((2, 2), "energy") in phases


def test_the_s_parameters_are_what_a_script_calculates_from_the_same_signals(solved, setup, tmp_path):
    """The run command makes the ports for reading from port_information.json. A script has the ports of its
    model: the same numbers must come out, also for a port of two elements and for a port in the direction -z."""
    import numpy as np
    from gds2sim.simulators.openems import util_utilities as utilities
    settings = openems_inputs(tmp_path, setup, two_elements=True, energy_limit=-20)
    FDTD = setup.openEMS(EndCriteria=1e-2)
    FDTD.SetGaussExcite(25e9, 25e9)
    FDTD.SetBoundaryCond(settings["Boundaries"])
    settings["excite_portnumbers"] = [1]
    setup.setupSimulation(FDTD=FDTD, settings=settings)
    ports = settings["simulation_ports"]
    assert isinstance(ports.get_port_by_number(2).CSXport, setup.MultiElementPort)
    f = np.linspace(0, 50e9, 401)
    data = openems.results(solved.folder)[0].read()
    assert np.allclose(data.frequencies, f)
    for i in (1, 2):
        for j in (1, 2):
            expected = utilities.calculate_Sij(i, j, f, solved.folder, ports)
            assert np.allclose(data.s[:, i - 1, j - 1], expected, rtol=0, atol=1e-6), (i, j)   # the digits of the file


def test_the_deembedded_file_has_less_inductance(solved):
    """The ports are 20 um wide, port 2 has two elements of 8 um in parallel. Input at port 1, port 2 shorted: what is
    missing is the inductance of both ports, at a low frequency, where the line is an inductance too."""
    import numpy as np
    from gds2sim.results import deembedding
    raw, clean = (result.read() for result in openems.results(solved.folder))

    def inductance (data, index=40):
        s = data.s[index]
        reflection = s[0, 0] - s[0, 1] * s[1, 0] / (1 + s[1, 1])        # port 2 shorted
        return (50 * (1 + reflection) / (1 - reflection)).imag / (2 * np.pi * data.frequencies[index])

    with open(solved.file("port_information.json"), encoding="utf-8") as f:
        ports = deembedding.port_inductances(json.load(f)["ports"])
    assert sorted(ports) == [1, 2] and all(ports.values())
    assert inductance(raw) - inductance(clean) == pytest.approx(sum(ports.values()), rel=0.05)
    assert np.allclose(raw.frequencies, clean.frequencies) and clean.z0 == 50 and np.isfinite(clean.s).all()
    with open(solved.file("line_deembedded.s2p")) as f:
        assert f.readline().startswith("! De-embedded: estimated port inductance removed, port 1: ")


def test_a_model_with_one_port_gets_its_files(tmp_path, setup, monkeypatch):
    import numpy as np
    from gds2sim.simulators.openems import util_utilities as utilities
    built = openems.build(openems.read(openems_inputs(tmp_path, setup)))
    folder = built.folder
    path = os.path.join(folder, "port_information.json")
    with open(path, encoding="utf-8") as f:
        information = json.load(f)
    information["ports"] = information["ports"][:1]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(information, f)
    monkeypatch.setattr(utilities, "calculate_Sij", lambda i, j, f, *rest: np.full(len(f), 0.3 + 0.1j))
    record = {**run_command.read_run(folder), "excitations": [[1]]}
    name = run_command.write_s_parameters(record, folder)
    raw, clean = (result.read() for result in openems.results(folder))
    assert name.endswith("line.s1p") and raw.s.shape[1:] == (1, 1) and np.allclose(raw.s, 0.3 + 0.1j)
    assert clean.s.shape == raw.s.shape and abs(clean.s - raw.s).max() > 1e-3


def test_no_deembedded_file_when_the_script_says_none(solved, tmp_path):
    import shutil
    folder = shutil.copytree(solved.folder, tmp_path / "copy")
    path = folder / run_command.RUN_FILE
    record = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps({**record, "deembedding": "none"}), encoding="utf-8")
    assert run_command.main([str(folder), "--combine"]) == 0
    assert (folder / "line.s2p").is_file() and not (folder / "line_deembedded.s2p").exists()


def test_no_deembedded_file_for_ports_that_stand_for_conductors(solved, tmp_path, capsys):
    import shutil
    folder = shutil.copytree(solved.folder, tmp_path / "copy")
    path = folder / "port_information.json"
    information = json.loads(path.read_text(encoding="utf-8"))
    for port in information["ports"]:
        port["xmax"] = port["xmin"] + port["width"]
    path.write_text(json.dumps(information), encoding="utf-8")
    assert run_command.main([str(folder), "--combine"]) == 0
    assert (folder / "line.s2p").is_file() and not (folder / "line_deembedded.s2p").exists()
    text = capsys.readouterr().out
    assert "Port 1: inductance not removed, a via port drawn with area" in text and "No de-embedded S-parameter file" in text


def test_the_run_script_writes_the_s_parameters_again(solved):
    """run_openems --combine: the same file, from the results that are there"""
    import subprocess
    with open(solved.file("line.s2p"), "rb") as f:
        before = f.read()
    os.remove(solved.file("line.s2p"))
    done = subprocess.run([solved.built.files["run_script"], "--combine"], capture_output=True, text=True)
    assert done.returncode == 0 and run_command.WRITTEN_LINE in done.stdout, done
    assert "Starting FDTD simulation" not in done.stdout and "WARNING" not in done.stdout
    with open(solved.file("line.s2p"), "rb") as f:
        assert f.read() == before


def test_a_second_run_solves_nothing_again(solved):
    """Last of the tests with 'solved': it replaces the log of the first run."""
    with open(solved.file("line.s2p"), "rb") as f:
        before = f.read()
    start = time.monotonic()
    job = run.start(openems.run_plan(solved.built), detached=False)
    status = job.wait(120)
    log = job.log()[0]
    assert status["state"] == "finished", log
    assert log.count(run_command.REUSED_LINE) == 2 and "Starting FDTD simulation" not in log
    assert time.monotonic() - start < solved.seconds
    with open(solved.file("line.s2p"), "rb") as f:
        assert f.read() == before
    # another model in the folder of a port: its results are not of that model any more
    with open(solved.built.files["model_1"], "a") as f:
        f.write("<!-- changed -->\n")
    assert run_command.model_key(solved.built.files["model_1"]) != open(solved.file("sub-1", "simulation_model.hash")).read()


def test_the_run_command_starts_without_a_warning(tmp_path):
    """python -m must not find run.py loaded by its package before: Python then warns in the log of every run"""
    import subprocess
    done = subprocess.run([sys.executable, "-W", "error", "-m", "gds2sim.simulators.openems.run", "--help"],
                          capture_output=True, text=True, cwd=str(tmp_path))
    assert done.returncode == 0 and "RuntimeWarning" not in done.stderr, done.stderr
    code = "import sys, gds2sim.simulators as s; s.get('openems'); print('gds2sim.simulators.openems.run' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code], capture_output=True, text=True).stdout.strip() == "False"
