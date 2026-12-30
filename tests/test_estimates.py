"""Simulator.estimate(folder): what solving a model will need, from its files, before the run.

    python -m pytest tests/test_estimates.py

The test with a real openEMS model is skipped without openEMS.
"""
import json
import os

import pytest

from gds2sim import simulators
from gds2sim.core.messages import ModelError
from gds2sim.simulators import base
from gds2sim.simulators.openems import engines, estimate as openems_estimate
from gds2sim.simulators.palace import estimate as palace_estimate
from small_model import inputs, openems_inputs

palace, openems = simulators.get("palace"), simulators.get("openems")


# ---------------------------------------------------------------------------------------------------- the Estimate

def test_one_line_for_the_designer():
    assert base.Estimate().text() == ""
    found = base.Estimate(size=1_718_000, counted="unknowns", memory_gb=(16.0, 27.4))
    assert found.text() == "1.7 million unknowns, about 16 GB of memory (up to 27 GB)"
    found = base.Estimate(size=432562, counted="cells", seconds=52.7, time_is="the excitation pulses of 2 ports")
    assert found.text() == "433,000 cells, 53 s for the excitation pulses of 2 ports"
    assert base.Estimate(size=8200, counted="cells", memory_gb=(0.52, 0.54)).text() == "8,200 cells, about 0.5 GB of memory"
    assert [base.duration(seconds) for seconds in (0.2, 89, 90, 3000, 9000)] == ["1 s", "89 s", "2 min", "50 min", "2.5 h"]
    assert [base.amount(count) for count in (950, 12_345, 1_000_000, 12_400_000)] == ["950", "12,000", "1 million",
                                                                                    "12 million"]
    assert set(found.as_dict()) == {"size", "counted", "memory_gb", "seconds", "time_is", "numbers", "basis", "notes"}


def test_a_simulator_without_numbers_says_so():
    class Other (base.Simulator):
        label = "Other"
    found = Other().estimate(".")
    assert found.size is None and found.text() == "" and found.notes == ["There is no estimate for Other models yet."]


# ---------------------------------------------------------------------------------------------------------- Palace

MESH = ("$MeshFormat\n2.2 0 8\n$EndMeshFormat\n$Nodes\n5\n" + "".join(f"{n} 0 0 {n}\n" for n in range(1, 6))
        + "$EndNodes\n$Elements\n{count}\n1 2 2 1 1 1 2 3\n" + "{tetrahedra}$EndElements\n")


def palace_folder(tmp_path, tetrahedra, **solver):
    """A folder with a Palace input file and a mesh file that has this number of tetrahedra, without a solver"""
    text = MESH.format(count=tetrahedra + 1, tetrahedra="".join(f"{n} 4 2 1 1 1 2 3 4\n" for n in range(2, tetrahedra + 2)))
    (tmp_path / "line.msh").write_text(text)
    config = {"Model": {"Mesh": "line.msh"}, "Solver": {"Order": 2}}
    config["Solver"].update({key: value for key, value in solver.items() if key == "Order"})
    if "Refinement" in solver:
        config["Model"]["Refinement"] = solver["Refinement"]
    (tmp_path / "config.json").write_text(json.dumps(config))
    return str(tmp_path)


def test_palace_memory_from_the_unknowns():
    assert palace_estimate.memory_gb(1_000_000) == pytest.approx((9.6, 16.6))
    assert palace_estimate.memory_gb(1_000_000, 3) == pytest.approx((5.9, 8.9))
    assert palace_estimate.memory_gb(350_000, 1) == pytest.approx((6.905, 16.955))
    assert palace_estimate.memory_gb(1_000_000, 7) == palace_estimate.memory_gb(1_000_000, 2)


def test_palace_unknowns_from_the_mesh(tmp_path):
    found = palace.estimate(palace_folder(tmp_path, 20000))
    assert found.size == 136000 and found.counted == "unknowns"       # 20000 x 6.775, to thousands
    assert found.memory_gb == (1.9, 3.6) and found.seconds is None
    assert found.numbers == {"tetrahedra": 20000, "order": 2}
    assert found.text() == "136,000 unknowns, about 1.9 GB of memory (up to 3.6 GB)"
    assert "tetrahedra of the mesh x 6.775 for order 2" in found.basis[0] and "207 runs" in found.basis[1]
    assert len(found.basis) == 2 and found.notes == [palace_estimate.NO_TIME]


def test_palace_other_orders_and_mesh_refinement(tmp_path):
    first = palace.estimate(palace_folder(tmp_path, 20000, Order=1))
    assert first.size == 27000 and first.numbers["order"] == 1 and "few runs" in first.basis[2]
    refined = palace.estimate(palace_folder(tmp_path, 20000, Refinement={"MaxIts": 3, "MaxSize": 2000000}))
    assert refined.size == 136000 and refined.numbers["refined_unknowns"] == 2000000
    assert refined.numbers["refined_memory_gb"] == (18.5, 31.6)
    assert "can grow to 2 million unknowns (amr_max_dof). There the model needs about 18 GB (up to 32 GB)" in refined.notes[1]
    # refinement that is switched off, or that ends below the size of the mesh
    for refinement in ({"MaxIts": 0, "MaxSize": 2000000}, {"MaxIts": 3, "MaxSize": 1000}):
        assert "refined_unknowns" not in palace.estimate(palace_folder(tmp_path, 20000, Refinement=refinement)).numbers


def test_palace_without_a_model(tmp_path):
    with pytest.raises(ModelError, match="has no Palace model: build it first"):
        palace.estimate(str(tmp_path))
    with pytest.raises(ModelError, match="does not exist"):
        palace.estimate(str(tmp_path / "nowhere"))
    (tmp_path / "config.json").write_text('{"Model": {"Mesh": "gone.msh"}}')
    with pytest.raises(ModelError, match="can't be read"):
        palace.estimate(str(tmp_path))


def test_palace_takes_the_input_file_of_its_run_plan(tmp_path):
    """A model with port walls has the input files of its calibration standards in the same folder"""
    built = palace.build(palace.read(inputs(tmp_path, preview_only=False)))
    with open(built.files["config"], encoding="utf-8") as f:
        config = json.load(f)
    with open(os.path.join(built.folder, "config_other.json"), "w", encoding="utf-8") as f:
        json.dump(config, f)
    found = palace.estimate(built.folder)
    tetrahedra = palace_estimate.mesh_counts(built.files["mesh"])["tetrahedra"]
    assert found.numbers["tetrahedra"] == tetrahedra > 100 and found.size == pytest.approx(tetrahedra * 6.775, abs=500)


# --------------------------------------------------------------------------------------------------------- openEMS

GRID = ('<openEMS><FDTD/><ContinuousStructure><RectilinearGrid DeltaUnit="1e-06"><XLines>{x}</XLines>'
        '<YLines>{y}</YLines><ZLines>{z}</ZLines></RectilinearGrid></ContinuousStructure></openEMS>')


def lines(count):
    return ",".join(str(value) for value in range(count))


def openems_folder(tmp_path, ports=2, **run):
    models = []
    for port in range(1, ports + 1):
        (tmp_path / f"sub-{port}").mkdir(parents=True)
        (tmp_path / f"sub-{port}" / "line.xml").write_text(GRID.format(x=lines(100), y=lines(80), z=lines(50)))
        models.append(f"sub-{port}/line.xml")
    (tmp_path / "openems_run.json").write_text(json.dumps({"name": "line", "models": models, "engine": None, **run}))
    return str(tmp_path)


@pytest.fixture
def this_computer(tmp_path, monkeypatch):
    """Its own file for what is stored about openEMS, an openEMS 0.37.1, and no program openEMS to ask"""
    monkeypatch.setenv(engines.CHOICE_ENV, str(tmp_path / "home" / "openems.json"))
    monkeypatch.setattr(engines, "installed_version", lambda: "0.37.1")
    monkeypatch.setattr(openems_estimate, "ask_openems", lambda model_file, timeout=600: {})


def answer(monkeypatch, **said):
    monkeypatch.setattr(openems_estimate, "ask_openems", lambda model_file, timeout=600: said)


def test_openems_cells_from_the_grid(tmp_path, this_computer):
    found = openems.estimate(openems_folder(tmp_path))
    assert (found.size, found.counted, found.seconds, found.memory_gb) == (400000, "cells", None, None)
    assert found.numbers == {"ports_to_solve": 2} and found.notes == [openems_estimate.NO_PROGRAM]
    assert found.text() == "400,000 cells"


def test_openems_without_a_speed_test(tmp_path, this_computer, monkeypatch):
    answer(monkeypatch, cells=400000, time_step_s=2e-15, pulse_time_steps=30000)
    found = openems.estimate(openems_folder(tmp_path))
    assert found.seconds is None and found.notes == [openems_estimate.NO_SPEED]
    assert found.numbers == {"ports_to_solve": 2, "time_step_s": 2e-15, "pulse_time_steps": 30000, "engine": "default"}


def test_openems_time_for_the_excitation_pulses(tmp_path, this_computer, monkeypatch):
    answer(monkeypatch, cells=400000, time_step_s=2e-15, pulse_time_steps=30000)
    engines.store_speeds({"": {"small": 500.0, "large": 100.0}, "gpu": {"small": 3000.0, "large": 2400.0},
                          "cpu": {"small": None, "large": None}})
    found = openems.estimate(openems_folder(tmp_path, engine="gpu"))
    # 400000 cells / 3000 million cells per second = 0.133 ms for a time step, x 30000 steps x 2 ports
    assert found.seconds == pytest.approx(8.0) and found.numbers["seconds_per_1000_time_steps"] == 0.133
    assert found.numbers["engine"] == "gpu" and found.numbers["speed_mcells_per_s"] == 3000.0
    assert found.text() == ("400,000 cells, 8 s for the excitation pulses of 2 ports (30,000 time steps each): the run "
                            "takes at least that long")
    assert "measured 3000 million cells per second for the GPU engine with its small model (508,000 cells)" in found.basis[2]
    assert found.notes == [openems_estimate.ROUGH]
    # a model that names no engine has the one of the computer, and a large model takes the large test model
    slow = openems.estimate(openems_folder(tmp_path / "slow", ports=1))
    assert slow.numbers["speed_mcells_per_s"] == 500.0 and slow.seconds == pytest.approx(24.0)
    assert "the excitation pulse of 1 port (" in slow.time_is
    assert engines.speed_for("gpu", 4_000_000) == (2400.0, "large") and engines.speed_for("cpu", 400000) == (None, "")


def test_openems_calibration_lines_are_named(tmp_path, this_computer, monkeypatch):
    answer(monkeypatch, cells=400000, time_step_s=2e-15, pulse_time_steps=30000)
    engines.store_speeds({"": {"small": 500.0, "large": 100.0}})
    found = openems.estimate(openems_folder(tmp_path, calibration_lines=["cal_xmin_L", "cal_xmin_2L"]))
    assert found.notes[-1].startswith("The 2 calibration lines of the port walls are solved first.")


def test_the_speeds_of_another_openems_do_not_count(this_computer, monkeypatch):
    engines.store_speeds({"": {"small": 500.0, "large": None}, "gpu": {"small": None, "large": None}})
    stored = engines.read_choice()
    assert stored["speeds"] == {"default": {"small": 500.0}} and stored["speeds_of"] == "0.37.1" and stored["speeds_on"]
    assert engines.stored_speeds() == {"": {"small": 500.0}} and engines.speed_for("", 9_000_000) == (500.0, "small")
    monkeypatch.setattr(engines, "installed_version", lambda: "0.38.0")
    assert engines.stored_speeds() == {} and engines.speed_for("", 400000) == (None, "")


def test_openems_without_a_model(tmp_path):
    with pytest.raises(ModelError, match="has no openEMS model: build it first"):
        openems.estimate(str(tmp_path))


def test_openems_says_cells_and_time_step_of_a_real_model(tmp_path):
    pytest.importorskip("CSXCAD")
    pytest.importorskip("openEMS")
    if openems_estimate.program() is None:
        pytest.skip("the program openEMS is not found")
    built = openems.build(openems.read(openems_inputs(tmp_path)))
    model_file = built.files["model_1"]
    before = sorted(os.listdir(os.path.dirname(model_file)))
    said = openems_estimate.ask_openems(model_file)
    assert said["cells"] == openems_estimate.grid_cells(model_file) > 1000
    assert 1e-18 < said["time_step_s"] < 1e-12 and said["pulse_time_steps"] > 100
    assert sorted(os.listdir(os.path.dirname(model_file))) == before, "nothing is written into the folder of the model"
    found = openems.estimate(built.folder)
    assert found.size == said["cells"] and found.numbers["pulse_time_steps"] == said["pulse_time_steps"]
