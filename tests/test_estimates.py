"""Simulator.estimate(folder): what solving a model will need, from its files, before the run.

    python -m pytest tests/test_estimates.py

The test with a real openEMS model is skipped without openEMS.
"""
import json
import os

import pytest

from gds2sim import simulators
from gds2sim.core.messages import ModelError
from gds2sim.simulators import base, elmer_estimate
from gds2sim.simulators.openems import engines, estimate as openems_estimate
from gds2sim.simulators.palace import estimate as palace_estimate
from small_model import inputs, openems_inputs

palace, openems = simulators.get("palace"), simulators.get("openems")
elmer_em, elmer_thermal = simulators.get("elmer"), simulators.get("elmer_thermal")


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


def openems_folder(tmp_path, ports=2, grid=(100, 80, 50), **run):
    models = []
    for port in range(1, ports + 1):
        (tmp_path / f"sub-{port}").mkdir(parents=True)
        (tmp_path / f"sub-{port}" / "line.xml").write_text(GRID.format(x=lines(grid[0]), y=lines(grid[1]), z=lines(grid[2])))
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
    assert (found.size, found.counted, found.seconds) == (400000, "cells", None)
    assert found.numbers == {"ports_to_solve": 2, "engine": "default"} and found.notes == [openems_estimate.NO_PROGRAM]
    assert found.text() == "400,000 cells, about 0.1 GB of memory (up to 0.2 GB)"


# The runs behind the memory lines of openems/estimate.py (2026-12-30): (million cells, peak memory in GB)
MEASURED_MEMORY = {
    "": [(0.61, 0.11), (2.00, 0.16), (7.24, 0.78), (20.49, 2.05)],
    "cpu": [(0.61, 0.11), (2.00, 0.14), (7.24, 0.45), (20.49, 1.19)],
    "gpu": [(0.61, 0.21), (2.00, 0.27), (7.24, 0.54), (20.49, 1.60),
            # examples of setupSim: resistor, microstrip line, line with fields, transistor core, MIM, coplanar line
            # with port walls, 2 nH inductor, GSG line, dual dipole
            (0.26, 0.21), (0.40, 0.22), (0.40, 0.30), (0.51, 0.23), (0.56, 0.24), (0.97, 0.26), (2.00, 0.31),
            (2.17, 0.31), (8.97, 0.65)],
}
MEASURED_GRAPHICS_CARD = [(0.61, 124), (2.00, 165), (7.24, 303), (20.49, 670)]    # (million cells, MiB)


@pytest.mark.parametrize("engine", ["", "cpu", "gpu"])
def test_openems_memory_lines_and_their_runs(engine):
    for million_cells, measured in MEASURED_MEMORY[engine]:
        (typical, upper), card = openems_estimate.memory(engine, million_cells * 1e6)
        assert measured <= upper, "the upper value lies above every measured run"
        assert abs(measured - typical) < 0.12
        assert (card is None) == (engine != "gpu")
    if engine == "gpu":
        for million_cells, mib in MEASURED_GRAPHICS_CARD:
            assert openems_estimate.memory("gpu", million_cells * 1e6)[1] == pytest.approx(mib / 1024, abs=0.01)
    assert openems_estimate.memory("other", 1e6) == (None, None)


def test_openems_memory_of_the_engine_of_the_model(tmp_path, this_computer):
    found = openems.estimate(openems_folder(tmp_path, engine="gpu"))
    assert found.memory_gb == pytest.approx((0.204, 0.324), abs=1e-3) and found.numbers["graphics_card_memory_gb"] == 0.12
    assert found.text() == "400,000 cells, about 0.2 GB of memory (up to 0.3 GB)"
    assert found.basis[1].startswith("Memory: a straight line through measured runs with the GPU engine (")
    assert found.notes == ["The GPU engine also needs about 0.1 GB of the memory of the graphics card.",
                           openems_estimate.NO_PROGRAM]
    # the engine of this computer for a model that names none
    engines.store(engine="cpu")
    found = openems.estimate(openems_folder(tmp_path / "cpu"))
    assert found.numbers["engine"] == "cpu" and "new CPU engine" in found.basis[1]
    assert "graphics_card_memory_gb" not in found.numbers and found.notes == [openems_estimate.NO_PROGRAM]


def test_openems_memory_beyond_the_measured_models(tmp_path, this_computer):
    found = openems.estimate(openems_folder(tmp_path, grid=(1000, 1000, 50)))
    assert found.size == 50_000_000 and found.memory_gb[0] == pytest.approx(5.05)
    assert found.notes == [openems_estimate.EXTRAPOLATED, openems_estimate.NO_PROGRAM]


def test_openems_without_a_speed_test(tmp_path, this_computer, monkeypatch):
    answer(monkeypatch, cells=400000, time_step_s=2e-15, pulse_time_steps=30000)
    found = openems.estimate(openems_folder(tmp_path))
    assert found.seconds is None and found.notes == [openems_estimate.NO_SPEED]
    assert found.numbers == {"ports_to_solve": 2, "engine": "default", "time_step_s": 2e-15, "pulse_time_steps": 30000}


def test_openems_time_for_the_excitation_pulses(tmp_path, this_computer, monkeypatch):
    answer(monkeypatch, cells=400000, time_step_s=2e-15, pulse_time_steps=30000)
    engines.store_speeds({"": {"small": 500.0, "large": 100.0}, "gpu": {"small": 3000.0, "large": 2400.0},
                          "cpu": {"small": None, "large": None}})
    found = openems.estimate(openems_folder(tmp_path, engine="gpu"))
    # 400000 cells / 3000 million cells per second = 0.133 ms for a time step, x 30000 steps x 2 ports
    assert found.seconds == pytest.approx(8.0) and found.numbers["seconds_per_1000_time_steps"] == 0.133
    assert found.numbers["engine"] == "gpu" and found.numbers["speed_mcells_per_s"] == 3000.0
    assert found.text() == ("400,000 cells, about 0.2 GB of memory (up to 0.3 GB), 8 s for the excitation pulses of "
                            "2 ports (30,000 time steps each): the run takes at least that long")
    assert "measured 3000 million cells per second for the GPU engine with its small model (508,000 cells)" in found.basis[-1]
    assert found.notes[1:] == [openems_estimate.ROUGH]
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


# ----------------------------------------------------------------------------------------------------------- Elmer

EM_CASE = """Solver 1
    Procedure = File "VectorHelmholtz" "VectorHelmholtzSolver"
    ! - quadratic approximation true
    {order}
    include "{include}"
End
"""
THERMAL_CASE = """Solver 1
Equation = Heat Equation
Procedure = "HeatSolve" "HeatSolver"
{solver}
End
"""


def elmer_folder(tmp_path, case, nodes, tetrahedra, frequencies=0, processes=1):
    """A folder with the files of an Elmer model that the estimate reads, without a mesh"""
    (tmp_path / "mesh").mkdir(parents=True)
    (tmp_path / "mesh" / "mesh.header").write_text(f"{nodes}  {tetrahedra} 6644 \n2\n303 6644\n504 {tetrahedra}\n")
    (tmp_path / "case.sif").write_text(case)
    if frequencies:
        (tmp_path / "frequencies.dat").write_text("".join(f"{n}  {n}.000e+09\n" for n in range(1, frequencies + 1)))
    if processes > 1:
        from gds2sim.run import plan
        plan.write_plan(str(tmp_path), [plan.Step("Elmer", "ElmerSolver", ("case.sif",), str(tmp_path),
                                                    processes=processes)], "elmer")
    return str(tmp_path)


def em_case(order=2, iterative=False):
    if order == 1:
        return EM_CASE.format(order="", include="first-order.sif")
    return EM_CASE.format(order="quadratic approximation = true",
                          include="quadratic-iterative.sif" if iterative else "quadratic-direct.sif")


# The runs behind the memory lines of elmer_estimate.py (2026-12-30): (tetrahedra or nodes, peak memory in GB)
MEASURED_ELMER_EM = [(33583, 4.30), (36407, 5.18), (61833, 8.99), (77081, 9.68)]
MEASURED_ELMER_THERMAL = [(22364, 0.18), (43699, 0.33), (86513, 0.58), (289264, 1.85), (665430, 4.19)]


def test_elmer_em_unknowns_and_memory(tmp_path):
    found = elmer_em.estimate(elmer_folder(tmp_path, em_case(), 7224, 33583, frequencies=21))
    # 33583 tetrahedra x 6.83 = 229,372 unknowns; 0.6 + 18.0 x 0.229 = 4.7 GB
    assert (found.size, found.counted, found.memory_gb, found.seconds) == (229000, "unknowns", (4.7, 5.2), None)
    assert found.numbers == {"tetrahedra": 33583, "order": 2, "solver": "direct", "frequencies": 21}
    assert found.text() == "229,000 unknowns, about 4.7 GB of memory (up to 5.2 GB)"
    assert "x 6.83 for order 2" in found.basis[0] and found.basis[1] == elmer_estimate.EM_BASIS_MEMORY
    assert found.notes == [elmer_estimate.EM_TIME.format(count=21)]


def test_elmer_em_memory_line_and_its_runs(tmp_path):
    for number, (tetrahedra, measured) in enumerate(MEASURED_ELMER_EM):
        typical, upper = elmer_em.estimate(elmer_folder(tmp_path / str(number), em_case(), 7000, tetrahedra)).memory_gb
        assert measured <= upper, "the upper value lies above every measured run"
        assert 0.9 < measured / typical < 1.1


def test_elmer_em_says_what_was_not_measured(tmp_path):
    found = elmer_em.estimate(elmer_folder(tmp_path / "order1", em_case(order=1), 7224, 33582))
    assert (found.size, found.memory_gb, found.numbers["order"]) == (44000, None, 1)
    assert found.notes == [elmer_estimate.EM_NO_MEMORY.format(what="order 1")]
    found = elmer_em.estimate(elmer_folder(tmp_path / "iterative", em_case(iterative=True), 7224, 33581))
    assert found.memory_gb is None and found.numbers["solver"] == "iterative"
    assert found.notes == [elmer_estimate.EM_NO_MEMORY.format(what="the iterative solver")]
    # a model above the measured ones, and one that runs with several processes
    found = elmer_em.estimate(elmer_folder(tmp_path / "large", em_case(), 40000, 200000, processes=4))
    assert found.size == 1_366_000 and found.memory_gb == (25.2, 27.7)
    assert found.notes == [elmer_estimate.EM_LARGER.format(largest="532,000"),
                           elmer_estimate.SEVERAL_PROCESSES.format(count=4)]


def test_elmer_thermal_unknowns_and_memory(tmp_path):
    case = THERMAL_CASE.format(solver="Linear System Solver = Iterative\nLinear System Iterative Method = BiCGStabl")
    found = elmer_thermal.estimate(elmer_folder(tmp_path, case, 289264, 1700122))
    assert (found.size, found.counted, found.memory_gb) == (289264, "unknowns", (1.85, 2.04))
    assert found.text() == "289,000 unknowns, about 1.9 GB of memory (up to 2 GB)"
    assert found.basis == [elmer_estimate.THERMAL_BASIS_UNKNOWNS, elmer_estimate.THERMAL_BASIS_MEMORY]
    assert found.notes == [elmer_estimate.THERMAL_TIME]
    for number, (nodes, measured) in enumerate(MEASURED_ELMER_THERMAL):
        typical, upper = elmer_thermal.estimate(elmer_folder(tmp_path / str(number), case, nodes, 6 * nodes)).memory_gb
        assert measured <= upper and abs(measured - typical) < 0.03
    large = elmer_thermal.estimate(elmer_folder(tmp_path / "large", case, 2_000_000, 12_000_000))
    assert large.notes == [elmer_estimate.THERMAL_LARGER.format(largest="665,000"), elmer_estimate.THERMAL_TIME]
    direct = THERMAL_CASE.format(solver="Linear System Solver = Direct\nLinear System Direct Method = umfpack")
    found = elmer_thermal.estimate(elmer_folder(tmp_path / "direct", direct, 86513, 502992))
    assert found.memory_gb is None and found.numbers["solver"] == "direct"
    assert found.notes == [elmer_estimate.THERMAL_NO_MEMORY, elmer_estimate.THERMAL_TIME]


def test_elmer_without_a_model(tmp_path):
    with pytest.raises(ModelError, match=r"has no Elmer model \(case.sif\): build the model first"):
        elmer_em.estimate(str(tmp_path))
    folder = elmer_folder(tmp_path / "thermal", THERMAL_CASE.format(solver=""), 100, 600)
    with pytest.raises(ModelError, match="has no Elmer EM model"):
        elmer_em.estimate(folder)
    with pytest.raises(ModelError, match="has no Elmer thermal model"):
        elmer_thermal.estimate(elmer_folder(tmp_path / "em", em_case(), 100, 600))
    os.remove(os.path.join(folder, "mesh", "mesh.header"))
    with pytest.raises(ModelError, match="has no Elmer mesh"):
        elmer_thermal.estimate(folder)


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
