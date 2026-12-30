"""Building the model of a model script without a window, also as a run of its own: scripting/build_script.py

Run: python -m pytest tests/test_build_script.py
"""
import os
import subprocess
import sys

import pytest

from gds2sim import run, simulators
from gds2sim.core.messages import ModelError
from gds2sim.scripting import build_script, read_script
from test_read_script import script


def model_folder(tmp_path):
    return str(tmp_path / "palace_model" / "line_data")


def test_the_ports_that_a_script_solves_are_read(tmp_path):
    assert read_script.read_model(script(tmp_path)).excite_ports == [[1], [2]]
    only_one = "simulation_setup.create_palace([2], settings)"
    assert read_script.read_model(script(tmp_path, only_one)).excite_ports == [2]


def test_the_first_model_of_a_script_is_built(tmp_path):
    before = os.getcwd()
    found, built = build_script.build(script(tmp_path), {"refined_cellsize": 8})
    assert built.folder == model_folder(tmp_path) and found.model.settings["refined_cellsize"] == 8
    assert os.path.isfile(built.files["mesh"]) and built.excite_ports == [[1], [2]]
    plan = run.read_plan(built.folder)
    assert plan.simulator == "palace" and plan, "the model can be solved from its folder"
    assert not (tmp_path / "ran_to_the_end").exists(), "what the script does after its model doesn't happen"
    assert os.getcwd() == before


def test_a_model_with_an_error_is_not_built(tmp_path):
    with pytest.raises(ModelError) as error:
        build_script.build(script(tmp_path), {"conductor_model": "gold"})
    assert error.value.message.setting == "conductor_model"
    assert not os.path.exists(model_folder(tmp_path))


def test_a_build_as_a_run(tmp_path):
    folder = model_folder(tmp_path)
    job = build_script.start(script(tmp_path), folder, {"refined_cellsize": 8}, detached=False)
    with pytest.raises(run.RunError, match="is being built already"):
        build_script.start(script(tmp_path), folder, detached=False)
    status = job.wait(300)
    text = job.log()[0]
    assert status["state"] == "finished", text
    assert [step["label"] for step in status["steps"]] == [build_script.STEP_LABEL]
    assert build_script.BUILT_LINE + folder in text and "before the model" in text
    # the record of the build is its own: the folder of the model has no run yet, and can be solved
    assert build_script.find(folder).folder == os.path.join(folder, build_script.BUILD_FOLDER)
    assert run.find(folder) is None and run.read_plan(folder).simulator == "palace"
    assert simulators.get("palace").estimate(folder).size > 0


def test_a_build_that_fails_says_why_in_its_log(tmp_path):
    job = build_script.start(script(tmp_path), model_folder(tmp_path), {"conductor_model": "gold"}, detached=False)
    status = job.wait(300)
    assert status["state"] == "failed" and "ERROR:" in job.log()[0] and "conductor_model" in job.log()[0]
    assert run.read_plan(model_folder(tmp_path)) is None


def test_no_build_while_the_model_is_solved(tmp_path):
    folder = model_folder(tmp_path)
    os.makedirs(folder)
    waiting = run.start([run.Step("Wait", "python", ("-c", "import time; time.sleep(60)"), folder)], detached=False)
    try:
        with pytest.raises(run.RunError, match="is being solved"):
            build_script.start(script(tmp_path), folder, detached=False)
    finally:
        waiting.stop()


def test_the_command(tmp_path):
    done = subprocess.run([sys.executable, "-m", "gds2sim.scripting.build_script", script(tmp_path), "--set",
                           "refined_cellsize=8"], capture_output=True, text=True, cwd=str(tmp_path))
    assert done.returncode == 0, done.stdout[-2000:] + done.stderr[-2000:]
    assert done.stdout.rstrip().endswith(build_script.BUILT_LINE + model_folder(tmp_path))
    failed = subprocess.run([sys.executable, "-m", "gds2sim.scripting.build_script", script(tmp_path), "--set",
                             "conductor_model='gold'"], capture_output=True, text=True)
    assert failed.returncode == 1 and "ERROR:" in failed.stdout
