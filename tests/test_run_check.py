"""gds2sim.run: the look at a target before a run, the list of the runs that have not ended, and the start that is
refused while the target is busy. The tests with WSL run only where WSL is, those on a server only with
GDS2SIM_TEST_SSH=<host>: they leave a small program in claude/gds2sim/test_runs below the home folder there."""
import contextlib
import os
import shlex
import shutil
import subprocess
import sys
import time

import pytest

from gds2sim import run
from gds2sim.core import messages
from gds2sim.run import job as jobs, shell, target_state
from gds2sim.run.targets import RunError, Target

PYTHON = sys.executable.replace("\\", "/")
LOCAL = Target("local", "local", programs={"tool": f'"{PYTHON}" {{arguments}}'})
HAS_WSL = sys.platform == "win32" and shutil.which("wsl.exe") is not None
SSH_HOST = os.environ.get("GDS2SIM_TEST_SSH")
REMOTE_DIR = "claude/gds2sim/test_runs"
TARGETS = ["local",
           pytest.param("wsl", marks=pytest.mark.skipif(not HAS_WSL, reason="no WSL")),
           pytest.param("ssh", marks=pytest.mark.skipif(not SSH_HOST, reason="GDS2SIM_TEST_SSH is not set"))]
WAIT = "import time; time.sleep(60)"
WAITING = "#!/bin/bash\ntrap 'kill $!' TERM\nsleep 60 &\nwait\n"      # a program for bash that only waits


def target_of(kind):
    if kind == "local":
        return LOCAL
    if kind == "wsl":
        return Target("wsl", "wsl")
    return Target("server", "ssh", host=SSH_HOST, remote_dir=REMOTE_DIR)


def tool(folder, label, code, **more):
    return run.Step(label, "tool", ("-c", code), str(folder), **more)


def errors(found):
    return [message.text for message in found if message.level == messages.ERROR]


def warnings(found):
    return [message.text for message in found if message.level == messages.WARNING]


@contextlib.contextmanager
def a_solver_runs(target, tmp_path, name="ElmerSolver_mpi"):
    """A program with the name of a solver runs on the target for a while: one that only waits"""
    if target.bash:
        where = "/tmp/gds2sim_test_solver" if target.type != "ssh" else REMOTE_DIR + "/solver"
        program = shlex.quote(f"{where}/{name}")
        shell.run_script(target, f"mkdir -p {where} && cat > {program} <<'END'\n{WAITING}END\n"
                                 f"chmod +x {program} && (setsid -f {program} > /dev/null 2>&1 < /dev/null)\n")
        try:
            yield
        finally:
            # by its exact name: a pattern for the whole command line would also find the shell that runs this
            shell.run_script(target, f"pkill -x {name}; rm -rf {where}\n")
    else:
        program = str(tmp_path / (name + ".exe"))
        shutil.copy(shutil.which("ping.exe"), program)
        process = subprocess.Popen([program, "-n", "60", "127.0.0.1"], stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            yield
        finally:
            process.kill()
            process.wait()


# ------------------------------------------------------------------------------------------- what is on a target

@pytest.mark.parametrize("kind", TARGETS)
def test_memory_and_cores_of_a_target(kind):
    state = run.look_at(target_of(kind))
    assert state.reachable and not state.problem
    assert 0 < state.memory_free_gb <= state.memory_total_gb
    assert 1 <= state.cores <= state.threads
    assert not state.busy and state.busy_text() == ""


@pytest.mark.parametrize("kind", TARGETS)
def test_the_programs_of_a_plan_are_looked_for(kind, tmp_path):
    there = "ping" if kind == "local" and sys.platform == "win32" else "ls"
    target = Target(**{**target_of(kind).as_dict(), "programs": {"a": there + " {arguments}",
                                                                 "b": "no_such_program_of_gds2sim {arguments}"}})
    steps = [run.Step("A", "a", (), str(tmp_path)), run.Step("B", "b", (), str(tmp_path)),
             run.Step("C", "python", ("-V",), str(tmp_path))]
    state = run.look_at(target, steps)
    assert state.programs == {there: True, "no_such_program_of_gds2sim": False}
    found = errors(run.check(steps, target, state=state))
    assert len(found) == 1 and "no_such_program_of_gds2sim was not found on target" in found[0]


@pytest.mark.parametrize("kind", TARGETS)
def test_a_solver_that_runs_makes_the_target_busy(kind, tmp_path):
    target = target_of(kind)
    with a_solver_runs(target, tmp_path):
        state = run.look_at(target)
        assert state.busy and state.solver_processes == 1
        assert "A solver is running on target" in state.busy_text() and "1 process," in state.busy_text()
        if target.bash:
            assert list(state.solver_users.values()) == [1]
        with pytest.raises(RunError, match="A solver is running on target"):
            run.start([tool(tmp_path, "Wait", WAIT, needs=("x",))], target, if_busy="refuse")
        assert run.find(tmp_path) is None
    assert not run.look_at(target).busy


def test_a_target_that_does_not_answer():
    state = run.look_at(Target("nowhere", "ssh", host="no-such-host.invalid"))
    assert not state.reachable and "no-such-host.invalid" in state.problem
    found = run.check([], state.target, state=state)
    assert errors(found) == [state.problem] and len(found) == 1


def test_the_processes_of_solvers_are_counted():
    lines = ["alice 2000000 palace-x86_64.bin", "alice 1000000 palace-x86_64.bin", "bob 500000 ElmerSolver_mpi",
             "bob 900000 python3", "carl 100 run_palace", "- 250000 elmersolver.exe", "", "x"]
    assert target_state._solvers(lines) == (4, 3.8, {"alice": 2, "bob": 1})


# ------------------------------------------------------------------------------- what speaks against a run

def state_with(**values):
    return target_state.TargetState(Target("server", "ssh", host="sim"), **values)


def test_memory_of_the_model_against_the_free_memory():
    state = state_with(memory_total_gb=64.0, memory_free_gb=20.0)
    assert run.check([], state=state) == [] and run.check([], state=state, memory_gb=(12, 19)) == []
    found = run.check([], state=state, memory_gb=(12.2, 31.6))
    assert errors(found) == [] and len(found) == 1
    assert warnings(found)[0] == ("The model can need up to 32 GB of memory (typical: 12 GB), and target 'server' has "
                                  "20 GB free now.")
    for memory in ((25, 40), 25):
        found = warnings(run.check([], state=state, memory_gb=memory))
        assert len(found) == 1 and found[0].startswith("The model needs about 25 GB of memory, and target 'server' "
                                                       "has 20 GB free now")
    assert run.check([], state=state_with(), memory_gb=100) == []      # a target that doesn't tell its memory


def test_more_processes_than_real_cores(tmp_path):
    state = state_with(cores=8, threads=16)
    steps = [run.Step("Elmer", "ElmerSolver", ("case.sif",), str(tmp_path), processes=16)]
    found = warnings(run.check(steps, state=state))
    assert len(found) == 1 and "starts 16 processes, but target 'server' has 8 real cores (16 with" in found[0]
    assert run.check([dataclass_with(steps[0], processes=8)], state=state) == []
    # the number can also be in the command of the target
    state.target = Target("server", "ssh", host="sim", programs={"palace": "palace -np 12 {arguments}"})
    found = warnings(run.check([run.Step("Palace", "palace", ("config.json",), str(tmp_path))], state=state))
    assert len(found) == 1 and "starts 12 processes" in found[0]


def dataclass_with(step, **values):
    import dataclasses
    return dataclasses.replace(step, **values)


def test_a_busy_target_is_an_error():
    found = run.check([], state=state_with(solver_processes=16, solver_memory_gb=12.5, solver_users={"alice": 16}))
    assert errors(found) == ["A solver is running on target 'server' already (16 processes, 12.5 GB; by user: "
                             "alice: 16). One run at a time: wait until it has ended, or use another target."]


# --------------------------------------------------------------------------------- the runs that have not ended

def test_the_runs_that_are_going_on(tmp_path):
    first, second = tmp_path / "first", tmp_path / "second"
    first.mkdir(), second.mkdir()
    assert run.going() == []
    job = run.start([tool(first, "Wait", WAIT)], LOCAL, detached=False)
    try:
        assert [found.folder for found in run.going()] == [str(first)]
        other = run.start([tool(second, "Short", "print('done')")], LOCAL, detached=False)
        assert other.wait(60)["state"] == "finished"
        assert [found.folder for found in run.going()] == [str(first)]      # a run that has ended is not listed
        assert len(os.listdir(jobs.runs_folder())) == 1
    finally:
        assert job.stop()["state"] == "stopped"
    assert run.going() == [] and os.listdir(jobs.runs_folder()) == []


def test_a_run_whose_folder_is_gone_is_forgotten(tmp_path):
    folder = tmp_path / "model"
    folder.mkdir()
    job = run.start([tool(folder, "Short", "print('done')")], LOCAL, detached=False)
    job.wait(60)
    for attempt in range(50):       # Windows: the worker has just ended
        try:
            shutil.rmtree(folder)
            break
        except PermissionError:
            time.sleep(0.1)
    assert len(os.listdir(jobs.runs_folder())) == 1
    assert run.going() == [] and os.listdir(jobs.runs_folder()) == []


def test_no_second_run_on_a_busy_target(tmp_path):
    first, second = tmp_path / "first", tmp_path / "second"
    first.mkdir(), second.mkdir()
    job = run.start([tool(first, "Wait", WAIT)], LOCAL, detached=False, if_busy="refuse")
    try:
        state = run.look_at(LOCAL)
        assert state.runs == [str(first)] and state.busy
        with pytest.raises(RunError) as refused:
            run.start([tool(second, "Short", "print('done')")], LOCAL, detached=False, if_busy="refuse")
        assert str(refused.value).startswith(f"A run is going on on target 'local' already ({first}). One run at a time")
        assert run.find(second) is None
        # a run on another system doesn't count, and without the option the start is as before
        assert run.look_at(Target("local", "local")).busy
        assert not target_state._same_place(Target("server", "ssh", host="sim"), job.status()["target"])
        other = run.start([tool(second, "Short", "print('done')")], LOCAL, detached=False)
        assert other.wait(60)["state"] == "finished"
    finally:
        job.stop()
    again = run.start([tool(second, "Short", "print('done')")], LOCAL, detached=False, if_busy="refuse")
    assert again.wait(60)["state"] == "finished"


def test_if_busy_must_be_a_known_word(tmp_path):
    with pytest.raises(ValueError, match="if_busy"):
        run.start([tool(tmp_path, "Short", "print('done')")], LOCAL, if_busy="wait")
