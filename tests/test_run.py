"""gds2sim.run: the steps of a run plan on a target. The steps here are small Python programs, not solvers: run knows
no simulator. The tests with WSL run only where WSL is, those on a server only with GDS2SIM_TEST_SSH=<host>: they
leave small folders in claude/gds2sim/test_runs below the home folder there."""
import os
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time

import pytest

from gds2sim import run
from gds2sim.run import job as jobs, shell, targets, worker
from gds2sim.run.targets import RunError, Target

PYTHON = sys.executable.replace("\\", "/")
LOCAL = Target("local", "local", programs={"tool": f'"{PYTHON}" {{arguments}}'})
HAS_WSL = sys.platform == "win32" and shutil.which("wsl.exe") is not None
SSH_HOST = os.environ.get("GDS2SIM_TEST_SSH")
BASH_TARGETS = [pytest.param("wsl", marks=pytest.mark.skipif(not HAS_WSL, reason="no WSL")),
                pytest.param("ssh", marks=pytest.mark.skipif(not SSH_HOST, reason="GDS2SIM_TEST_SSH is not set"))]


def tool(folder, label, code, **more):
    return run.Step(label, "tool", ("-c", code), str(folder), **more)


def bash_target(kind):
    if kind == "wsl":
        return Target("wsl", "wsl")
    return Target("server", "ssh", host=SSH_HOST, remote_dir="claude/gds2sim/test_runs")


def finished(job, timeout=60):
    status = job.wait(timeout)
    assert status["state"] not in jobs.GOING, job.log()[0]
    return status


# ---------------------------------------------------------------------------------------------------- targets

def test_without_a_file_there_is_this_computer(tmp_path, monkeypatch):
    monkeypatch.setenv(targets.TARGETS_ENV, str(tmp_path / "none.toml"))
    found = run.load_targets()
    assert found["local"].type == "local" and (("wsl" in found) == HAS_WSL)
    assert run.get_target().name == "local"


def test_the_targets_file(tmp_path, monkeypatch):
    path = tmp_path / "targets.toml"
    path.write_text('[targets.big]\ntype = "ssh"\nhost = "sim1"\nremote_dir = "runs/em"\ndescription = "64 cores"\n'
                    '[targets.big.programs]\npalace = "palace -np 32 {arguments}"\n', encoding="utf-8")
    monkeypatch.setenv(targets.TARGETS_ENV, str(path))
    target = run.get_target()
    assert (target.name, target.host, target.remote_dir, target.description) == ("big", "sim1", "runs/em", "64 cores")
    step = run.Step("Palace", "palace", ("config.json",), "x")
    assert target.command(step) == "palace -np 32 config.json" and target.program_of(step) == "palace"
    with pytest.raises(RunError, match="No target 'other' .there are: big"):
        run.get_target("other")


@pytest.mark.parametrize("text, message", [
    ('[targets.a]\ntype = "cloud"\n', "type must be one of"),
    ('[targets.a]\ntype = "ssh"\n', "needs host"),
    ('[targets.a]\ntype = "ssh"\nhost = "-oProxyCommand=x"\n', "not a valid name"),
    ('[targets.a]\ntype = "ssh"\nhost = "h"\nremote_dir = "../x"\n', "relative to the home folder"),
    ('[targets.a]\ntype = "local"\nhost = "h"\n', "'host' is not an option of local targets"),
    ('[targets.a]\ntype = "local"\ncores = "4"\n', "unknown option 'cores'"),
    ('[targets.a]\ntype = "local"\n[targets.a.programs]\npython = "python3 {arguments}"\n', "always run on this computer"),
    ('[other]\nx = 1\n', "expected one .targets.<name>. section per target, found other"),
    ('[targets.a\n', "is not valid TOML"),
])
def test_a_wrong_targets_file_is_an_error_with_the_reason(tmp_path, text, message):
    path = tmp_path / "targets.toml"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(RunError, match=message):
        run.load_targets(str(path))


def test_how_a_step_becomes_a_command():
    palace = run.Step("Palace", "palace", ("config file.json",), "x")
    one = run.Step("Elmer", "ElmerSolver", ("case.sif",), "x", processes=1)
    four = run.Step("Elmer", "ElmerSolver", ("case.sif",), "x", processes=4)
    module = run.Step("S-parameter files", "python", ("-m", "gds2sim.scripts.combine_extend_snp", "."), "x")
    server = Target("s", "ssh", host="h")
    assert server.command(palace) == "run_palace 'config file.json'"
    assert server.command(one) == "ElmerSolver case.sif"
    assert server.command(four) == "mpirun -np 4 ElmerSolver case.sif"
    # a module of this package runs here, with this Python, whatever the target is
    assert server.command(module) == [sys.executable, "-m", "gds2sim.scripts.combine_extend_snp", "."]
    here = Target("local", "local")
    if sys.platform == "win32":
        assert here.command(four) == ["mpiexec", "-n", "4", "ElmerSolver", "case.sif"]
        with pytest.raises(RunError, match="Palace does not run on Windows itself"):
            here.command(palace)
        own = Target("local", "local", programs={"ElmerSolver": r'"C:\Program Files\Elmer\bin\ElmerSolver.exe" {arguments}'})
        assert own.command(one) == [r"C:\Program Files\Elmer\bin\ElmerSolver.exe", "case.sif"]
    else:
        assert here.command(palace) == "run_palace 'config file.json'"


def test_the_script_of_a_step_on_a_server():
    text = shell.wrapper("ab12", "run_palace config.json", "s.session", log="s.log", exit_file="s.exit")
    assert text.splitlines()[-4:] == ["export GDS2SIM_RUN=ab12", 'export HWLOC_COMPONENTS="${HWLOC_COMPONENTS--gl}"',
                                      "run_palace config.json", "echo $? > s.exit"]
    assert "exec > s.log 2>&1 < /dev/null" in text
    assert text.splitlines()[2] == 'cd "$(dirname "$0")/.." || exit 1', "the script is in the folder of the run, one below the model"
    assert [run.plan.step_file(0, kind) for kind in ("sh", "session")] == ["gds2sim_run/step_1.sh", "gds2sim_run/step_1.session"]
    assert shell.sections("hello from .profile\n@@exit\n0\n@@memory\n 1000000\n 500000\n") == {"exit": ["0"],
                                                                                           "memory": [" 1000000", " 500000"]}
    assert shell.memory_gb([" 1000000", " 500000"]) == 1.5 and shell.memory_gb([]) is None


def test_the_target_on_this_computer_that_can_run_a_plan(tmp_path, monkeypatch):
    elmer = [run.Step("Elmer", "ElmerSolver", ("case.sif",), str(tmp_path)), run.Step("Results", "python", ("-m", "x"), str(tmp_path))]
    palace = [run.Step("Palace", "palace", ("config.json",), str(tmp_path))]
    monkeypatch.setenv(targets.TARGETS_ENV, str(tmp_path / "none.toml"))
    assert run.target_here(elmer).type == "local"
    if sys.platform == "win32":
        monkeypatch.setattr(targets.shutil, "which", lambda name: "wsl.exe")
        assert run.target_here(palace).type == "wsl"
        monkeypatch.setattr(targets.shutil, "which", lambda name: None)
        with pytest.raises(RunError, match="does not run on Windows itself"):
            run.target_here(palace)
    else:
        assert run.target_here(palace).type == "local"

    # a targets file says how programs start here; a server in it is never chosen by itself
    file = tmp_path / "targets.toml"
    file.write_text('[targets.cluster]\ntype = "ssh"\nhost = "big"\n'
                    '[targets.here]\ntype = "local"\n[targets.here.programs]\npalace = "my_palace {arguments}"\n')
    monkeypatch.setenv(targets.TARGETS_ENV, str(file))
    chosen = run.target_here(palace)
    command = chosen.command(palace[0])     # a list for Windows itself, a text for bash
    words = command if isinstance(command, list) else shlex.split(command)
    assert chosen.name == "here" and words[0] == "my_palace"


# ------------------------------------------------------------------------------------- the plan in the folder

def test_a_plan_is_kept_in_the_folder_of_its_model(tmp_path):
    steps = [run.Step("Solver", "palace", ("config.json",), str(tmp_path), makes=("output/port-S.csv",), processes=4,
                      key="a.key", result_of="output", needs=("config.json", "a.msh"), results=("output",),
                      large=("paraview",)),
             run.Step("Results", "python", ("-m", "some.module", "."), str(tmp_path), also_after_failure=True)]
    assert run.read_plan(str(tmp_path)) is None
    run.write_plan(str(tmp_path), steps, "palace")
    plan = run.read_plan(str(tmp_path))
    assert plan == steps and plan.simulator == "palace" and isinstance(plan, list)

    # the folder is not in the file: a model that was moved or copied still runs
    moved = tmp_path.parent / (tmp_path.name + "_moved")
    shutil.copytree(tmp_path, moved)
    assert [step.folder for step in run.read_plan(str(moved))] == [str(moved)] * 2
    assert str(tmp_path).replace("\\", "/") not in open(tmp_path / "gds2sim_run" / "plan.json").read().replace("\\", "/")

    with pytest.raises(ValueError, match="in the folder of its model"):
        run.write_plan(str(moved), steps)
    (moved / "gds2sim_run" / "plan.json").write_text('{"format": 1, "steps": [{"label": "no program"}]}')
    with pytest.raises(RunError, match="can't be read.*Build the model again"):
        run.read_plan(str(moved))
    (moved / "gds2sim_run" / "plan.json").write_text('{"format": 2, "steps": []}')
    with pytest.raises(RunError, match="newer version"):
        run.read_plan(str(moved))


def test_a_plan_from_the_folder_runs(tmp_path):
    run.write_plan(str(tmp_path), [run.Step("Say", "python", ("-c", "print('from the plan')"), str(tmp_path))], "any")
    job = run.start(run.read_plan(str(tmp_path)), detached=False)
    assert finished(job)["state"] == "finished" and "from the plan" in job.log()[0]


# ------------------------------------------------------------------------------------------ runs on this computer

def test_the_steps_run_in_order_with_one_log(tmp_path):
    steps = [tool(tmp_path, "First", "print('one'); open('a.txt', 'w').close()", makes=("a.txt",)),
             run.Step("Second", "python", ("-c", "import os; print('two', os.path.exists('a.txt'))"), str(tmp_path))]
    job = run.start(steps, LOCAL)
    status = finished(job)
    assert status["state"] == "finished" and [step["state"] for step in status["steps"]] == ["done", "done"]
    text, position = job.log()
    # the steps can take a second on a busy computer
    lines = [re.sub(r"after \d+ s$", "after 0 s", line) for line in text.splitlines() if not line.startswith("[gds2sim] Run")]
    assert lines == ["[gds2sim] Step 1 of 2: First", "one", "[gds2sim] First: done after 0 s",
                     "[gds2sim] Step 2 of 2: Second", "two True", "[gds2sim] Second: done after 0 s"]
    assert job.log(position) == ("", position)
    assert run.find(str(tmp_path)).status()["id"] == status["id"] and run.find(str(tmp_path / "a.txt")) is None


def test_a_failed_step_ends_the_plan_but_not_what_also_runs_after_a_failure(tmp_path):
    steps = [tool(tmp_path, "Solver", "import sys; print('no licence'); sys.exit(3)"),
             tool(tmp_path, "More", "print('never')"),
             tool(tmp_path, "Results", "print('of what is there')", also_after_failure=True)]
    status = finished(run.start(steps, LOCAL))
    assert status["state"] == "failed" and status["message"] == "Solver ended with exit code 3."
    assert [step["state"] for step in status["steps"]] == ["failed", "skipped", "done"]
    text = jobs.Job(str(tmp_path)).log()[0]
    assert "never" not in text and "of what is there" in text


def test_a_step_that_does_not_write_its_file_failed(tmp_path):
    status = finished(run.start([tool(tmp_path, "Solver", "print('fine')", makes=("out/result.csv",))], LOCAL))
    assert status["state"] == "failed" and status["message"] == "Solver: out/result.csv was not written."


def test_a_program_that_is_not_there(tmp_path):
    step = run.Step("Solver", "no_such_solver", ("x",), str(tmp_path))
    assert run.missing_programs([step], Target("local", "local")) == ["no_such_solver"]
    assert run.missing_programs([tool(tmp_path, "T", "1")], LOCAL) == []
    status = finished(run.start([step], Target("local", "local")))
    assert status["state"] == "failed" and "no_such_solver was not found on this computer" in jobs.Job(str(tmp_path)).log()[0]


def test_a_result_with_the_same_key_is_not_solved_again(tmp_path):
    (tmp_path / "standard.key").write_text("length 100\n")
    code = "import os; os.makedirs('out', exist_ok=True); open('out/s.csv', 'a').write('solved\\n')"
    step = tool(tmp_path, "Standard", code, makes=("out/s.csv",), key="standard.key", result_of="out")
    assert finished(run.start([step], LOCAL))["steps"][0]["state"] == "done"
    status = finished(run.start([step], LOCAL))
    assert status["state"] == "finished" and status["steps"][0]["state"] == "reused"
    assert "[gds2sim] reused, solved 20" in jobs.Job(str(tmp_path)).log()[0]
    (tmp_path / "standard.key").write_text("length 200\n")
    assert finished(run.start([step], LOCAL))["steps"][0]["state"] == "done"
    assert (tmp_path / "out" / "s.csv").read_text() == "solved\nsolved\n"


SLOW = ("import subprocess, sys, time; print('started', flush=True); "
        "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)']); time.sleep(120)")


def end_worker(pid):
    """only the worker, not what it started: as when the computer is switched off while a server goes on"""
    if sys.platform == "win32":
        subprocess.run([shell.program("taskkill"), "/F", "/PID", str(pid)], capture_output=True)
    else:
        os.kill(pid, 9)


def wait_for_log(job, text, timeout=30):
    end = time.monotonic() + timeout
    while text not in job.log()[0]:
        assert time.monotonic() < end, job.log()[0]
        time.sleep(0.1)


def test_stop_ends_the_step_with_all_that_it_started(tmp_path):
    steps = [tool(tmp_path, "Solver", SLOW), tool(tmp_path, "More", "print('never')"),
             tool(tmp_path, "Results", "print('of what is there')", also_after_failure=True)]
    job = run.start(steps, LOCAL)
    wait_for_log(job, "started")
    pid = job.status()["steps"][0]["pid"]
    with pytest.raises(RunError, match="still going on"):
        run.start(steps, LOCAL)
    begin = time.monotonic()
    status = job.stop()
    assert time.monotonic() - begin < 20
    assert status["state"] == "stopped" and status["message"] == "Stopped."
    assert [step["state"] for step in status["steps"]] == ["stopped", "skipped", "done"]
    assert not jobs.alive(pid) and worker.tree_memory_gb(pid) is None
    assert not os.path.exists(tmp_path / jobs.STOP)


def test_a_step_over_the_memory_limit_is_stopped(tmp_path):
    code = "import time; data = bytearray(300_000_000); print('started', flush=True); time.sleep(120)"
    job = run.start([tool(tmp_path, "Solver", code)], LOCAL, memory_limit_gb=0.1, memory_interval=0.5)
    status = finished(job)
    assert status["state"] == "stopped" and status["message"] == "Stopped: more memory than the limit."
    assert status["peak_memory_gb"] >= 0.3
    assert "more than the limit of 0.1 GB: it is stopped" in job.log()[0]


def test_a_run_without_its_worker_is_interrupted_and_can_go_on(tmp_path):
    code = ("import os, time; n = len(os.listdir('.')); open(f'try{n}', 'w').close(); print('started', flush=True); "
            "time.sleep(0 if os.path.exists('quick') else 120)")
    job = run.start([tool(tmp_path, "Solver", code), tool(tmp_path, "Results", "print('results')")], LOCAL)
    wait_for_log(job, "started")
    status = job.status()
    end_worker(status["worker_pid"])
    end = time.monotonic() + 20
    while job.status()["state"] != "interrupted":
        assert time.monotonic() < end
        time.sleep(0.1)
    (tmp_path / "quick").write_text("")
    job.resume()
    with pytest.raises(RunError, match="not interrupted"):
        job.resume()        # it is going on already
    status = finished(job)
    assert status["state"] == "finished" and [step["state"] for step in status["steps"]] == ["done", "done"]
    assert not jobs.alive(status["steps"][0]["pid"])


def a_record(folder, step=None, **more):
    """The record of a run whose worker is gone, as it is left when the computer is switched off"""
    entry = {name: None for name in jobs.STEP_FIELDS}
    entry.update(label="Solver", program="tool", folder=str(folder), arguments=[], makes=[], needs=[], results=[], large=[],
                 processes=0, also_after_failure=False, state="running", native=True)
    entry.update(step or {})
    record = {"id": "ab12", "folder": str(folder), "target": LOCAL.as_dict(), "submitted": jobs.now(), "state": "running",
              "step": 0, "fields": False, "memory_limit_gb": None, "memory_interval": 10, "worker_pid": None,
              "worker_mark": None, "message": "", "steps": [entry]}
    record.update(more)
    jobs.write_record(record)
    return run.Job(str(folder))


@pytest.fixture
def someone_else():
    """A process that does not belong to the run"""
    process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
    yield process
    process.kill()
    process.wait()


def test_the_mark_of_a_process(someone_else):
    mark = jobs.process_mark(someone_else.pid)
    assert mark and mark == jobs.process_mark(someone_else.pid) != jobs.process_mark(os.getpid())
    assert jobs.still_there(someone_else.pid, mark)
    assert not jobs.still_there(someone_else.pid, jobs.process_mark(os.getpid()))
    assert not jobs.still_there(someone_else.pid, None), "without a mark nobody knows whose process it is"
    someone_else.kill()
    someone_else.wait()
    assert not jobs.still_there(someone_else.pid, mark) and jobs.process_mark(None) is None


@pytest.mark.parametrize("mark", [None, "the start of the process of the run"])
@pytest.mark.parametrize("action", ["stop", "resume"])
def test_a_process_that_got_the_number_of_a_step_is_not_ended(tmp_path, someone_else, action, mark):
    job = a_record(tmp_path, step={"pid": someone_else.pid, "pid_mark": mark, "arguments": ["-c", "pass"]},
                   worker_pid=someone_else.pid, worker_mark="the start of the worker")
    assert job.status()["state"] == "interrupted"
    if action == "stop":
        assert job.stop()["state"] == "stopped"
    else:
        assert finished(job.resume())["state"] == "finished"    # the step was started again
    assert someone_else.poll() is None


def test_a_process_that_got_the_number_of_the_worker_does_not_block_the_folder(tmp_path, someone_else):
    job = a_record(tmp_path, worker_pid=someone_else.pid, worker_mark="the start of the worker")
    assert job.status()["state"] == "interrupted"
    job = run.start([run.Step("Say", "python", ("-c", "print('again')"), str(tmp_path))])
    assert finished(job)["state"] == "finished" and "again" in job.log()[0]


def test_the_record_can_be_read_while_it_is_replaced(tmp_path):
    job = a_record(tmp_path, worker_pid=os.getpid(), worker_mark=jobs.process_mark(os.getpid()))
    record, end = job.status(), time.monotonic() + 3

    def replace():
        while time.monotonic() < end:
            jobs.write_record(record)
            time.sleep(0.01)

    writer = threading.Thread(target=replace)
    writer.start()
    while time.monotonic() < end:
        assert job.status()["state"] == "running"       # Windows: PermissionError in some of the reads before
    writer.join()


# ------------------------------------------------------------------------------ a server that does not answer

class Server:
    """Stands in for the server of a run: what the worker asks it, with a failure where the test wants one"""

    def __init__(self, monkeypatch, folder):
        self.answers, self.killed, self.kill_fails, self.downloads = [], 0, False, []
        monkeypatch.setattr(worker, "RETRY", 0.05)
        monkeypatch.setattr(worker.shell, "run_script", self.run_script)
        monkeypatch.setattr(worker.shell, "download", self.download)
        target = Target("server", "ssh", host="nowhere")
        self.job = a_record(folder, target=target.as_dict(), remote_dir="runs/model", state="waiting",
                            step={"remote_started": True, "log_offset": 0, "results": ["out"], "native": False})
        self.worker = worker.Worker(str(folder))
        self.worker.poll_remote = self.poll

    def poll(self, index, offset):
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if answer == "ask for a stop":
            open(os.path.join(self.worker.folder, jobs.STOP), "w").close()
            answer = RunError("no answer")
        if isinstance(answer, Exception):
            raise answer
        return answer

    def run_script(self, target, script, **options):
        assert "kill -TERM" in script
        if self.kill_fails:
            raise RunError("no answer")
        self.killed += 1

    def download(self, target, remote_dir, folder, names, leave_out=()):
        answer = self.downloads.pop(0) if self.downloads else ["out/a"]
        if isinstance(answer, Exception):
            raise answer
        return answer

    def follow(self):
        """Run the worker in this process. Returns the record as a program sees it when the worker is gone."""
        self.worker.main()
        record = jobs.read_record(self.worker.folder)
        record["worker_mark"] = "of a worker that has ended"
        jobs.write_record(record)
        return self.job.status()


DONE = (0, None, b"", True)
WORKS = (None, 1.0, b"", True)


def test_a_server_that_answers_again(tmp_path, monkeypatch):
    server = Server(monkeypatch, tmp_path)
    server.answers = [WORKS, RunError("no answer"), RunError("no answer"), DONE]
    assert server.follow()["state"] == "finished"
    assert server.job.log()[0].count("no answer Trying again") == 1


def test_stop_while_the_server_does_not_answer(tmp_path, monkeypatch):
    """The run ends here, and can be stopped or resumed later: the step may still go on there"""
    server = Server(monkeypatch, tmp_path)
    server.answers = [WORKS, "ask for a stop", RunError("no answer")]
    status = server.follow()
    assert status["state"] == "interrupted" and "could not be stopped" in status["message"]
    assert not os.path.exists(tmp_path / jobs.STOP)
    server.kill_fails = True
    with pytest.raises(RunError, match="no answer"):
        server.job.stop()
    assert server.job.status()["state"] == "interrupted", "still to be stopped"
    server.kill_fails = False
    assert server.job.stop()["state"] == "stopped" and server.killed == 1


def test_a_step_that_was_ended_is_stopped_also_when_the_server_is_lost_then(tmp_path, monkeypatch):
    server = Server(monkeypatch, tmp_path)
    server.answers = ["ask for a stop", WORKS, RunError("no answer")]
    server.downloads = [RunError("no connection")]
    status = server.follow()
    assert status["state"] == "stopped" and server.killed == 1
    assert "The results are on nowhere in runs/model" in server.job.log()[0]


def test_results_that_can_not_be_copied_are_not_lost(tmp_path, monkeypatch):
    server = Server(monkeypatch, tmp_path)
    server.answers = [DONE]
    server.downloads = [RunError("no connection")] * 2
    assert server.follow()["state"] == "finished", "tried again"

    server = Server(monkeypatch, tmp_path)
    server.answers = [DONE]
    server.downloads = [RunError("no connection")] * worker.DOWNLOAD_TRIES
    status = server.follow()
    assert status["state"] == "interrupted" and "Resume the run to copy them" in status["message"]
    record = jobs.read_record(str(tmp_path))
    assert record["steps"][0]["state"] == "running" and record["steps"][0]["remote_started"]
    server.worker = worker.Worker(str(tmp_path))        # what resume() starts
    server.worker.poll_remote = server.poll
    assert server.follow()["state"] == "finished"


def test_a_step_that_is_gone_from_the_server_failed(tmp_path, monkeypatch):
    """The server was restarted: no process of the step, and no exit code"""
    monkeypatch.setattr(worker, "GONE_AFTER", 0.5)
    server = Server(monkeypatch, tmp_path)
    server.answers = [(None, None, b"", True)]
    assert server.follow()["state"] == "failed"
    assert "Was the server restarted?" in server.job.log()[0]
    server = Server(monkeypatch, tmp_path)
    server.answers = [None]
    assert "is not on nowhere any more" in server.follow()["message"]


def test_the_run_goes_on_when_the_program_that_started_it_ends(tmp_path):
    code = (f"from gds2sim import run; run.start([run.Step('Solver', 'python', ('-c', 'import time; time.sleep(3); "
            f"print(42)'), {str(tmp_path)!r})], run.Target('local', 'local')); print('started')")
    assert subprocess.run([sys.executable, "-c", code], capture_output=True, text=True).stdout.strip() == "started"
    job = run.find(str(tmp_path))
    assert job.status()["state"] in jobs.GOING
    assert finished(job)["state"] == "finished" and "42" in job.log()[0]


def test_a_plan_must_be_in_one_folder_that_exists(tmp_path):
    with pytest.raises(RunError, match="The run plan is empty"):
        run.start([], LOCAL)
    with pytest.raises(RunError, match="in the folder of one model"):
        run.start([tool(tmp_path, "A", "1"), tool(tmp_path / "other", "B", "1")], LOCAL)
    with pytest.raises(RunError, match="does not exist: build the model first"):
        run.start([tool(tmp_path / "none", "A", "1")], LOCAL)
    with pytest.raises(RunError, match="doesn't say which files tool reads"):
        run.start([tool(tmp_path, "A", "1")], Target("s", "ssh", host="h"))


def test_run_knows_no_simulator_and_the_plans_say_what_a_server_needs(tmp_path):
    from gds2sim import simulators
    from small_model import inputs, openems_inputs
    for name in simulators.names():
        simulator = simulators.get(name)
        folder = tmp_path / name
        folder.mkdir()
        if name == "openems":
            pytest.importorskip("openEMS")
            given = openems_inputs(folder)
        elif name == "mom25d":
            given = inputs(folder, fstart=1e9, fstop=20e9)
        else:
            given = inputs(folder, thermal=simulator.physics == "thermal")
        built = simulator.build(simulator.read(given), mesh=False)
        plan = simulator.run_plan(built)
        assert plan
        for step in plan:
            assert isinstance(step, run.Step)
            if step.program != "python":
                assert step.needs and step.results and step.makes, step


def test_a_plan_of_python_steps_runs_here_whatever_the_targets_file_says(tmp_path, monkeypatch):
    path = tmp_path / "targets.toml"
    path.write_text('[targets.big]\ntype = "ssh"\nhost = "sim1"\n', encoding="utf-8")
    monkeypatch.setenv(targets.TARGETS_ENV, str(path))
    plan = [run.Step("Here", "python", ("-c", "print('done here')"), str(tmp_path))]
    with pytest.raises(RunError, match="runs on this computer only, not on the target 'big'"):
        run.start(plan, "big")
    job = run.start(plan, detached=False)      # no target given: not the only one of the file, which is a server
    assert finished(job)["state"] == "finished" and job.status()["target"]["type"] == "local"
    assert "done here" in job.log()[0]


def test_the_memory_of_a_python_step_is_measured(tmp_path):
    code = "import time; data = bytearray(150000000); time.sleep(3)"
    job = run.start([run.Step("Solver in Python", "python", ("-c", code), str(tmp_path))], LOCAL, memory_interval=0.5,
                    detached=False)
    status = finished(job)
    assert status["state"] == "finished" and status["peak_memory_gb"] > 0.1


# --------------------------------------------------------------------------------- runs through bash: WSL, a server

@pytest.mark.parametrize("kind", BASH_TARGETS)
def test_a_run_through_bash(tmp_path, kind):
    target = bash_target(kind)
    (tmp_path / "input.txt").write_bytes(b"21\n")
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "more.txt").write_bytes(b"2\n")
    code = ('mkdir -p out/fields; echo "$(( $(cat input.txt) * $(cat data/more.txt) ))" > out/result.txt; '
            'echo big > out/fields/f.vtu; echo "on $(uname -s)"')
    steps = [run.Step("Solver", "bash", ("-c", code), str(tmp_path), makes=("out/result.txt",),
                      needs=("input.txt", "data"), results=("out",), large=("fields",)),
             run.Step("Results", "python", ("-c", "print('result', open('out/result.txt').read().strip())"), str(tmp_path))]
    assert run.missing_programs(steps, target) == []
    assert run.missing_programs([run.Step("S", "no_such_solver", (), str(tmp_path))], target) == ["no_such_solver"]
    job = run.start(steps, target)
    status = finished(job, 120)
    text = job.log()[0]
    assert status["state"] == "finished", text
    assert "on Linux" in text and "result 42" in text
    # in the folder of the model: one folder with the record and the log of the run, not the files that started
    # its steps
    assert sorted(p.name for p in tmp_path.iterdir()) == ["data", "gds2sim_run", "input.txt", "out"]
    assert sorted(p.name for p in (tmp_path / "gds2sim_run").iterdir()) == ["log.txt", "start.lock", "status.json"]
    if kind == "ssh":
        assert "1 result files copied back" in text and not (tmp_path / "out" / "fields").exists()


@pytest.mark.parametrize("kind", BASH_TARGETS)
def test_stop_and_memory_through_bash(tmp_path, kind):
    target = bash_target(kind)
    (tmp_path / "input.txt").write_text("")
    # a process in a session of its own, as MPI starts the processes of a solver: found by the name of the run
    code = 'echo started; setsid sleep 300 & python3 -c "import time; data = bytearray(200000000); time.sleep(300)"'
    step = run.Step("Solver", "bash", ("-c", code), str(tmp_path), needs=("input.txt",), results=("out",))
    job = run.start([step], target, memory_interval=1)
    wait_for_log(job, "started", 60)
    end = time.monotonic() + 60
    while (job.status().get("memory_gb") or 0) < 0.2:
        assert time.monotonic() < end, job.status()
        time.sleep(0.5)
    status = job.stop(60)
    assert status["state"] == "stopped", job.log()[0]
    where = status.get("remote_dir") or shell.wsl_path(str(tmp_path))
    left = shell.run_script(target, f"cd {where} && " + shell.memory_script(status["id"], "gds2sim_run/step_1.session"))
    assert shell.memory_gb(shell.sections(left)["memory"]) is None


@pytest.mark.skipif(not SSH_HOST, reason="GDS2SIM_TEST_SSH is not set")
def test_a_step_on_a_server_goes_on_without_the_worker_and_is_followed_again(tmp_path):
    target = bash_target("ssh")
    (tmp_path / "input.txt").write_text("")
    code = "echo started; sleep 15; mkdir out; echo 42 > out/result.txt; echo solved"
    step = run.Step("Solver", "bash", ("-c", code), str(tmp_path), makes=("out/result.txt",), needs=("input.txt",),
                    results=("out",))
    job = run.start([step], target)
    wait_for_log(job, "started", 60)
    end_worker(job.status()["worker_pid"])
    time.sleep(2)
    assert job.status()["state"] == "interrupted"
    status = finished(job.resume(), 120)
    text = job.log()[0]
    assert status["state"] == "finished", text
    assert text.count("started") == 1 and "Following the step on" in text and "solved" in text
    assert (tmp_path / "out" / "result.txt").read_text() == "42\n"


def test_two_programs_that_start_at_the_same_moment(tmp_path, monkeypatch):
    """both look for a run before one of them has written its record: only one run begins"""
    both_have_looked = threading.Barrier(2, timeout=20)
    first_look = threading.local()
    look = jobs.find

    def find(folder):
        found = look(folder)
        if not getattr(first_look, "done", False):
            first_look.done = True
            both_have_looked.wait()
        return found
    monkeypatch.setattr(jobs, "find", find)
    outcome = []

    def begin():
        try:
            outcome.append(run.start([tool(tmp_path, "wait", "import time; time.sleep(3)")], LOCAL, detached=False))
        except RunError as error:
            outcome.append(str(error))
    threads = [threading.Thread(target=begin) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(60)
    started = [entry for entry in outcome if not isinstance(entry, str)]
    refused = [entry for entry in outcome if isinstance(entry, str)]
    assert len(started) == 1 and len(refused) == 1 and "still going on" in refused[0], outcome
    assert finished(started[0])["state"] == "finished"


def test_the_lock_of_another_program(tmp_path):
    """a program that holds the lock is waited for, and one that crashed doesn't keep it"""
    code = ("import sys, time; from gds2sim.run import job\n"
            "with job.only_one(sys.argv[1]):\n    print('locked', flush=True); time.sleep(60)")
    other = subprocess.Popen([sys.executable, "-c", code, str(tmp_path)], stdout=subprocess.PIPE, text=True)
    try:
        assert other.stdout.readline().strip() == "locked"
        with pytest.raises(RunError, match="Another program is starting a run"):
            with jobs.only_one(str(tmp_path), timeout=0.3):
                pass
    finally:
        other.kill()
        other.wait(20)
        other.stdout.close()
    with jobs.only_one(str(tmp_path), timeout=5):
        pass
