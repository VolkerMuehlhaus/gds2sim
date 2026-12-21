"""The engines of openEMS on this computer (simulators/openems/engines.py): what openEMS says about them, and the choice
for models that name no engine."""
import json
import os
import subprocess
import sys

import pytest

from gds2sim import simulators
from gds2sim.simulators.openems import engines, run as run_command
from small_model import openems_inputs

openems = simulators.get("openems")

# from openEMS v0.37.0-69, shortened
CPU_MADE = "Create FDTD engine (CPU, cell runs + multi-threading, experimental)\n"
DEFAULT_MADE = "Create FDTD engine (compressed SSE + multi-threading)\n"
GPU_MADE = ("GPU devices:\n  0: NVIDIA GeForce RTX 3060 Laptop GPU\n"
            "Create FDTD engine (GPU, backend: HIP (NVIDIA GeForce RTX 3060 Laptop GPU))\n")
NO_GPU = ("GPU devices:\nGPU_Backend::New: Warning: no hip-nvidia device\n"
          "openEMS::SetupFDTD: Error: no GPU backend with a usable device is available for --engine=gpu\n")


def output(default=DEFAULT_MADE, cpu=CPU_MADE, gpu=GPU_MADE):
    return "openEMS\n" + "".join(f"{engines.ASKED_LINE}{name}\nFDTD simulation size: 12x12x12\n{text}"
                                 for name, text in (("default", default), ("cpu", cpu), ("gpu", gpu)))


@pytest.fixture(autouse=True)
def choice(tmp_path, monkeypatch):
    path = tmp_path / "home" / "openems.json"
    monkeypatch.setenv(engines.CHOICE_ENV, str(path))
    monkeypatch.delenv("OPENEMS_ENGINE", raising=False)
    monkeypatch.setattr(run_command, "_failed_engines", set())
    return path


def test_what_openems_says_about_its_engines():
    found = engines.read_probe(output().replace("\n", "\r\n"))
    assert found.engines == ("", "cpu", "gpu") and found.faster and found.has_gpu_engine
    assert found.gpu == "NVIDIA GeForce RTX 3060 Laptop GPU"


def test_a_computer_without_a_gpu():
    found = engines.read_probe(output(gpu=NO_GPU))
    assert found.engines == ("", "cpu") and found.gpu == "" and found.has_gpu_engine and found.faster


def test_an_openems_without_the_new_engines():
    """openEMS 0.37.0 takes its default engine without a word"""
    found = engines.read_probe(output(cpu=DEFAULT_MADE, gpu=DEFAULT_MADE))
    assert found.engines == ("",) and not found.faster and not found.has_gpu_engine


def test_an_engine_that_crashes_leaves_the_others():
    text = output()
    assert engines.read_probe(text[:text.index("Create FDTD engine (GPU")]).engines == ("", "cpu")
    assert engines.read_probe("") == engines.Found()


def test_the_speed_after_the_trials_counts():
    text = GPU_MADE + "Speed: 3060.09 MCells/s \nSpeed after the trials: 3491.71 MCells/s (3013 timesteps in 2.6 sec)\n"
    assert engines.read_speed(text, "gpu") == 3491.71
    assert engines.read_speed(DEFAULT_MADE + "Speed: 206.676 MCells/s \n", "") == 206.676
    assert engines.read_speed(DEFAULT_MADE + "Speed: 206.676 MCells/s \n", "gpu") is None      # another engine ran
    assert engines.read_speed(GPU_MADE, "gpu") is None


def test_the_recommendation():
    def speeds(default, cpu, gpu=None):
        rows = {"": default, "cpu": cpu, "gpu": gpu}
        return {engine: dict(zip(engines.SIZES, row)) for engine, row in rows.items() if row}
    assert engines.fastest(speeds((208, 34), (1081, 654), (3481, 2480))) == "gpu"
    assert engines.fastest(speeds((535, 137), (6537, 1712), (3634, 1907))) == "cpu"
    assert engines.fastest(speeds((500, 100), (550, 110))) == ""                # not worth a change
    assert engines.fastest(speeds((500, 100), (900, None), (900, 200))) == "gpu"    # one that failed once is out
    assert engines.fastest({}) == ""
    best, text = engines.verdict(speeds((630, 361), (3332, 1945), (7094, 2212)))
    assert best == "gpu" and text.startswith("Fastest here: GPU engine. A rough guide")
    best, text = engines.verdict(speeds((630, 361), (3332, 1945), (2000, 2212)))
    assert best == "cpu" and "new CPU engine (experimental) for a small model, GPU engine for a large model" in text
    assert [engines.cells(size) for size in engines.SIZES] == [507840, 5046000]


def test_the_choice_is_kept_for_the_computer(choice):
    assert engines.chosen() == "" and engines.read_choice() == {}
    engines.store(engine="gpu", seen="0.37.1")
    engines.store(seen="0.38")
    assert json.loads(choice.read_text()) == {"engine": "gpu", "seen": "0.38"} and engines.chosen() == "gpu"
    with pytest.raises(ValueError, match="warp"):
        engines.store(engine="warp")
    for text in ('{"engine": "warp"}', "[1]", "{"):
        choice.write_text(text)
        assert engines.chosen() == ""


def test_the_designer_is_asked_once_for_each_openems(monkeypatch):
    monkeypatch.setattr(engines, "installed_version", lambda: "0.38")
    assert engines.is_new()
    engines.store(seen="0.38")
    assert not engines.is_new()
    monkeypatch.setattr(engines, "installed_version", lambda: "0.39")
    assert engines.is_new()
    monkeypatch.setattr(engines, "installed_version", lambda: "")
    assert not engines.is_new()


@pytest.mark.parametrize("name, expected", [
    ("NVIDIA GeForce RTX 3060 Laptop GPU", True), ("NVIDIA Quadro P2000", True), ("AMD Radeon RX 7800 XT", True),
    ("AMD Radeon(TM) RX Vega 10", True), ("AMD Radeon PRO W7600", True),
    ("AMD Radeon(TM) Graphics", False), ("Intel(R) UHD Graphics 630", False), ("Microsoft Basic Display Adapter", False)])
def test_graphics_cards_with_a_gain(name, expected, monkeypatch):
    monkeypatch.setattr(engines, "_windows_cards", lambda: ["Intel(R) Iris(R) Xe Graphics", name])
    monkeypatch.setattr(engines, "_nvidia_cards", lambda: [name])
    assert engines.graphics_card() == (name if expected else "")


def test_which_engine_a_model_gets(monkeypatch):
    engines.store(engine="gpu")
    assert run_command.engine_of_this_computer({"engine": None}) == "gpu"
    assert run_command.engine_of_this_computer({"engine": "cpu"}) == ""         # the model has its own
    monkeypatch.setenv("OPENEMS_ENGINE", "multithreaded")
    assert run_command.engine_of_this_computer({"engine": None}) == ""          # openEMS reads this one itself


def test_the_choice_is_not_in_the_model(tmp_path):
    """A model that is copied to another computer runs with the engine of that computer."""
    pytest.importorskip("CSXCAD")
    engines.store(engine="gpu")
    built = openems.build(openems.read(openems_inputs(tmp_path)))
    assert run_command.read_run(built.folder)["engine"] is None


class FakeOpenEMS:
    """Doesn't start the GPU engine"""
    asked = []

    def ReadFromXML (self, name):
        return True

    def Run (self, path, **options):
        self.asked.append(options.get("engine"))
        return 2 if options.get("engine") == "gpu" else 0


def solve_with_fake(tmp_path, monkeypatch, **settings):
    pytest.importorskip("CSXCAD")
    from gds2sim.simulators.openems import util_simulation_setup as setup
    folder = openems.build(openems.read(openems_inputs(tmp_path, **settings))).folder
    monkeypatch.setattr(setup, "openEMS", FakeOpenEMS)
    monkeypatch.setattr(setup, "_openEMS_has_gpu_engine", lambda: True)
    monkeypatch.setattr(run_command, "ended_unstable", lambda *args: False)
    monkeypatch.setattr(run_command, "write_s_parameters", lambda *args: None)
    monkeypatch.setattr(FakeOpenEMS, "asked", [])
    return run_command.solve(folder), FakeOpenEMS.asked


def test_a_choice_that_does_not_work_falls_back(tmp_path, monkeypatch, capsys):
    engines.store(engine="gpu")
    code, asked = solve_with_fake(tmp_path, monkeypatch)
    text = capsys.readouterr().out
    assert code == 0 and asked == ["gpu", None, None]         # port 1 twice, port 2 without another attempt
    assert text.count("Engine chosen for this computer: gpu") == 1
    assert text.count("WARNING: openEMS could not start the engine 'gpu'") == 1


def test_an_engine_that_the_model_names_must_work(tmp_path, monkeypatch, capsys):
    code, asked = solve_with_fake(tmp_path, monkeypatch, engine="gpu")
    assert code == 1 and asked == ["gpu"] and "[ERROR] openEMS setup failed" in capsys.readouterr().out


def test_the_command(choice):
    """With the real openEMS: the tiny model with each engine, no test model"""
    if not engines.installed_version():
        pytest.skip("openEMS is not installed")
    def command(*arguments):
        return subprocess.run([sys.executable, "-m", "gds2sim.simulators.openems.engines", *arguments],
                              capture_output=True, text=True, timeout=120)
    result = command()
    assert result.returncode == 0 and "RuntimeWarning" not in result.stderr, result.stderr
    assert "Models that name no engine use: openEMS default engine" in result.stdout and not choice.exists()
    assert command("--use", "default").returncode == 0
    assert json.loads(choice.read_text()) == {"engine": "", "seen": engines.installed_version()}


def test_loading_it_loads_no_openems():
    code = ("import sys; from gds2sim.simulators.openems import engines; engines.is_new(); "
            "print([name for name in ('openEMS', 'CSXCAD') if name in sys.modules])")
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=dict(os.environ))
    assert result.stdout.strip() == "[]", result.stderr
