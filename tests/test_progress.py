"""progress() of the simulators: the lines of a solver's log in a common form. The Palace lines are from runs of
0.18 to 0.20, the cases those of setupEM's status line."""
import pytest

from gds2sim import simulators
from gds2sim.simulators.palace import progress as palace_lines

SETUP_TWO = ["Running with 16 MPI processes",
             "Excitation 1/2 with index 1 has contributions from:",
             "Excitation 2/2 with index 2 has contributions from:"]
ADAPTIVE_TWO = SETUP_TWO + ["Adding excitation index 1 (1/2):",
                            "Greedy iteration 1 (n = 4): ω* = 5.902e+00 GHz (7.064e+00), error = 3.901e-01, memory = 0/2",
                            "Adding excitation index 2 (2/2):"]


def feed(lines, name="palace", state=None):
    simulator = simulators.get(name)
    for line in lines:
        state = simulator.progress(line, state)
    return state


def test_the_version_of_palace():
    assert feed(["Git changeset ID: v0.20.0"]).solver_version == "0.20.0"
    assert feed(SETUP_TWO).solver_version is None, "a log that doesn't name it"


def test_the_version_of_elmer_and_of_openems():
    """the lines are from logs of real runs"""
    for name in ("elmer", "elmer_thermal"):
        state = feed(["ELMER SOLVER (v 26.2) STARTED AT: 2026/12/30 09:56:35", "ParCommInit: Initialize #PEs: 1"], name)
        assert (state.solver_version, state.processes) == ("26.2", 1)
    state = feed([" | openEMS 64bit -- version v0.37.0-69-g1b46454", "\t\thdf5   -- Version: 2.2.0"], "openems")
    assert state.solver_version == "0.37.0-69-g1b46454"


def test_a_frequency_sweep():
    state = feed(SETUP_TWO + ["Sweeping excitation index 1 (1/2):",
                              "Assembling system matrices, number of global unknowns:",
                              " H1 (p = 2): 17906, ND (p = 2): 79746, RT (p = 2): 108423",
                              "It 3/40: ω/2π = 1.000e+01 GHz (total elapsed time = 1.93e-01 s, solve 3/80)"])
    assert (state.phase, state.port, state.frequency, state.frequency_hz) == ("frequency sweep", (1, 2), (3, 40), 10e9)
    assert (state.processes, state.unknowns, state.refinement, state.warnings) == (16, 79746, None, [])
    assert state.text() == "frequency sweep · port 1/2 · frequency 3/40 (10 GHz) · 79,746 unknowns · 16 processes"
    state = feed(["Sweeping excitation index 2 (2/2):"], state=state)
    assert (state.port, state.frequency, state.frequency_hz) == ((2, 2), None, None)


def test_an_adaptive_sweep_builds_a_model_and_then_sweeps_from_it():
    state = feed(ADAPTIVE_TWO)
    assert (state.phase, state.port, state.frequency) == (palace_lines.BUILDING, (2, 2), None)
    assert state.text() == "building the reduced model for the adaptive sweep · port 2/2 · 16 processes"
    state = feed(["Greedy iteration 2 (n = 5): ω* = 2.716e+01 GHz (4.986e-01), error = 7.573e-03, memory = 1/2"], state=state)
    assert state.frequency_hz == 27.16e9 and "27.16 GHz" in state.text()
    # 0.18: one excitation after the other
    state = feed(["Sweeping excitation index 2 (2/2):",
                  "It 3/119: ω/2π = 2.000e-01 GHz (total elapsed time = 8.19e+00 s)"], state=state)
    assert (state.phase, state.port, state.frequency) == (palace_lines.FROM_MODEL, (2, 2), (3, 119))


def test_palace_019_names_the_excitation_in_the_line_of_the_frequency():
    state = feed(ADAPTIVE_TWO + ["It 60/119, excitation 1: ω/2π = 3.050e+00 GHz (total elapsed time = 7.62e+00 s)"])
    assert (state.port, state.frequency, state.phase) == ((1, 2), (60, 119), palace_lines.FROM_MODEL)
    state = feed(["It 60/119, excitation 2: ω/2π = 3.050e+00 GHz (total elapsed time = 7.62e+00 s)"], state=state)
    assert state.port == (2, 2)
    # with field output: "Sweeping excitation index k:" without (k/N)
    assert feed(ADAPTIVE_TWO + ["Sweeping excitation index 2:"]).port == (2, 2)
    assert feed(["Sweeping excitation index 5:"]).port == (5, None)


@pytest.mark.parametrize("line", [
    "It 7/119: ω/2π = 4.000e-01 GHz (total elapsed time = 5.93e+00 s)",              # 0.18
    "It 7/119, excitation 1: ω/2π = 4.000e-01 GHz (total elapsed time = 5.90e+00 s)",  # 0.19
])
def test_one_excitation_is_port_1_of_1(line):
    """Palace prints no "excitation index" line for a single excitation"""
    state = feed(["Excitation with index 1 has contributions from:", line])
    assert (state.port, state.frequency) == ((1, 1), (7, 119))


def test_mesh_refinement_counts_the_refinements():
    """a run with two refinements, the same lines in Palace 0.18.1 and 0.19.0"""
    state, seen = None, []
    for line in ["It 3/3: ω/2π = 5.000e+00 GHz (total elapsed time = 2.06e+00 s, solve 3/6)",
                 "Adaptive mesh refinement (AMR) iteration 1:",
                 "Proceeding with solve/estimate iteration 2...",
                 "Adaptive mesh refinement (AMR) iteration 2:",
                 "Proceeding with solve/estimate iteration 3...",
                 "Completed 2 iterations of adaptive mesh refinement (AMR):"]:
        state = feed([line], state=state)
        seen.append((state.refinement, state.phase))
    assert seen == [(None, "frequency sweep"), (0, "refining the mesh"), (1, ""), (1, "refining the mesh"), (2, ""), (2, "")]
    assert feed(["Completed 0 iterations of adaptive mesh refinement (AMR):"]).refinement == 0


def test_a_solve_that_did_not_converge_is_a_warning_with_the_place():
    state = feed(["[gds2sim] Step 2 of 3: Palace"] + SETUP_TWO + [
        "Sweeping excitation index 2 (2/2):",
        "It 1/1: ω/2π = 9.300e+01 GHz (total elapsed time = 1.52e+01 s, solve 2/2)",
        "GMRES solver did NOT converge in 400 iterations (avg. reduction factor: 9.8e-01)"])
    assert state.warnings == ["Palace: the linear solver did not converge at 93 GHz (excitation 2/2) after 400 "
                              "iterations. The result at this frequency is not reliable."]
    assert state.text().endswith("16 processes · 1 warning")
    assert "at a frequency that the log does not name" in feed(["FGMRES solver did NOT converge in 9 iterations"]).warnings[0]


def test_each_step_of_a_run_starts_again_but_the_warnings_stay():
    state = feed(["[gds2sim] Run ab12cd34 on target 'wsl', 2026-12-18 10:00:00. The run goes on ...",
                  "[gds2sim] Step 1 of 3: Calibration standard cal_xmin_L",
                  "Running with 8 MPI processes",
                  "It 1/2: ω/2π = 1.000e+00 GHz (total elapsed time = 1 s, solve 1/2)",
                  "GMRES solver did NOT converge in 400 iterations",
                  "[gds2sim] Calibration standard cal_xmin_L: done after 12 s"])
    assert (state.step, state.frequency, state.processes) == ("Calibration standard cal_xmin_L", (1, 2), 8)
    state = feed(["[gds2sim] Step 2 of 3: Palace"], state=state)
    assert (state.step, state.frequency, state.processes, len(state.warnings)) == ("Palace", None, None, 1)
    assert state.text() == "Palace · 1 warning"


def test_elmer():
    lines = ["[gds2sim] Step 1 of 2: Elmer", "ParCommInit: ", "Initialize #PEs:            2",
             "MAIN: Time: 3/40:   3.000E+00",
             "IterSolve: Numerical Error: Too many iterations was needed.",
             "IterSolve: Numerical Error: Too many iterations was needed."]
    state = feed(lines, "elmer")
    assert (state.step, state.processes, state.frequency, state.phase) == ("Elmer", 2, (3, 40), "frequency sweep")
    assert state.warnings == ["Elmer: IterSolve: Numerical Error: Too many iterations was needed."]
    state = feed(lines, "elmer_thermal")
    assert (state.processes, state.frequency, state.phase, len(state.warnings)) == (2, None, "", 1)
    assert state.text() == "Elmer · 2 processes · 1 warning"
    assert feed(["Initialize #PEs:            1"], "elmer_thermal").text() == "1 process"
