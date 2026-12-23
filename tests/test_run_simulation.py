"""simulation_setup.run_simulation(): a model script solves the model that it has built. The solver here is a small Python
program; the run itself is tested in test_run.py.

    python -m pytest tests/test_run_simulation.py
"""
import os
import subprocess
import sys

import pytest

from gds2sim import run
from gds2sim.run import job as jobs, script, targets

PYTHON = sys.executable.replace("\\", "/")


@pytest.fixture
def model(tmp_path, monkeypatch):
    """a folder with a run plan of one step, made by model(code)"""
    toml = tmp_path / "targets.toml"
    toml.write_text(f"[targets.here]\ntype = 'local'\n[targets.here.programs]\ntool = '\"{PYTHON}\" {{arguments}}'\n",
                    encoding="utf-8")
    monkeypatch.setenv(targets.TARGETS_ENV, str(toml))
    folder = tmp_path / "my model"
    folder.mkdir()

    def make(code):
        run.write_plan(str(folder), [run.Step("Solver", "tool", ("-c", code), str(folder))], "palace")
        return {"sim_path": str(folder)}
    return make


def test_it_waits_shows_the_log_and_returns_the_folder(model, capsys):
    settings = model("import time; print('first', flush=True); time.sleep(1); open('result.s2p', 'w').close(); print('last')")
    folder = script.run_simulation(settings)
    assert os.path.isfile(os.path.join(folder, "result.s2p")), "the script goes on when the results are there"
    text = capsys.readouterr().out
    assert text.count("first\n") == 1 and text.count("last\n") == 1 and "Ctrl+C stops it" in text


@pytest.mark.parametrize("code, message", [("import sys; sys.exit(3)", "The simulation is failed")])
def test_a_failed_simulation_ends_the_script(model, capsys, code, message):
    with pytest.raises(SystemExit) as end:
        script.run_simulation(model(code))
    assert end.value.code == 1 and f"ERROR: {message}" in capsys.readouterr().out


def test_a_missing_solver_and_a_missing_model_say_so(model, capsys, monkeypatch, tmp_path):
    settings = model("pass")
    monkeypatch.setattr(script, "missing_programs", lambda plan, target: ["/usr/bin/run_palace"])
    with pytest.raises(SystemExit):
        script.run_simulation(settings)
    text = capsys.readouterr().out
    assert "ERROR: run_palace was not found on this computer" in text and "installation.md" in text
    with pytest.raises(SystemExit):
        script.run_simulation({"sim_path": str(tmp_path)})
    assert "No model to solve" in capsys.readouterr().out


def test_ctrl_c_stops_the_simulation(model, capsys, monkeypatch):
    settings = model("import time; time.sleep(60)")
    calls = []

    def sleep(seconds):
        calls.append(seconds)
        if run.find(settings["sim_path"]).status()["steps"][0]["state"] == "running":
            raise KeyboardInterrupt
        real_sleep(seconds)
    real_sleep = script.time.sleep
    monkeypatch.setattr(script, "time", type("Time", (), {"sleep": staticmethod(sleep)}))
    with pytest.raises(SystemExit):
        script.run_simulation(settings)
    assert "The simulation was stopped" in capsys.readouterr().out
    assert run.find(settings["sim_path"]).status()["state"] not in jobs.GOING


def test_an_own_command_runs_in_the_folder_of_the_model(model, capsys):
    settings = model("raise SystemExit('the plan must not run')")
    code = "open('mine.txt', 'w').close()"
    folder = script.run_simulation(settings, [sys.executable, "-c", code])
    assert os.path.isfile(os.path.join(folder, "mine.txt")) and run.find(folder) is None
    os.remove(os.path.join(folder, "mine.txt"))
    script.run_simulation(settings, f'"{PYTHON}" -c "{code}"')
    assert os.path.isfile(os.path.join(folder, "mine.txt"))
    for wrong in (f'"{PYTHON}" -c "raise SystemExit(4)"', ["no_such_program_here"]):
        with pytest.raises(SystemExit):
            script.run_simulation(settings, wrong)
        assert "ERROR: The command" in capsys.readouterr().out


def test_nothing_is_started_for_a_preview_or_by_a_program(model, capsys, monkeypatch):
    settings = model("raise SystemExit(1)")
    assert script.run_simulation(dict(settings, Preview_Only=True)) is None
    assert "only a preview" in capsys.readouterr().out
    monkeypatch.setattr(script, "started_by_program", True)
    assert script.run_simulation(settings) is None and script.run_simulation(settings, "exit 1") is None
    assert run.find(settings["sim_path"]) is None


def test_both_kinds_of_scripts_have_it():
    code = "from gds2sim.palace import *; print(simulation_setup.run_simulation.__module__)"
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert done.stdout.strip() == "gds2sim.run.script", done.stderr
    pytest.importorskip("CSXCAD")
    from gds2sim.openems import simulation_setup
    assert simulation_setup.run_simulation is script.run_simulation
