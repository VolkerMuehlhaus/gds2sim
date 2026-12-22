"""The run scripts in the folder of a model: run_sim (Palace), run_elmer / run_elmer.bat (Elmer). They run here with
small programs in place of the solvers. And run_openems of Linux; the one of the computer is also tested with a model in
test_openems_run.py."""
import json
import os
import platform
import shutil
import subprocess
import sys

import pytest

from gds2sim.core import utilities

PROGRAMS = ("run_palace", "ElmerSolver", "combine_snp", "mpirun", "mpiexec")


def bash():
    """Git Bash on Windows: the bash of the search path there is the one of WSL, which has other paths."""
    if os.name != "nt":
        return shutil.which("bash")
    path = os.path.join(os.environ.get("ProgramFiles", ""), "Git", "bin", "bash.exe")
    return path if os.path.isfile(path) else None


def run_in_bash(folder, script, *options):
    """Run a script with programs that only print their name and arguments. Returns the lines."""
    if bash() is None:
        pytest.skip("no bash")
    stubs = "\n".join(f'{name}() {{ echo "{name} $*"; }}; export -f {name}' for name in PROGRAMS)
    command = f'{stubs}\nbash ./{script} {" ".join(options)}'
    done = subprocess.run([bash(), "-c", command], capture_output=True, text=True, cwd=str(folder))
    assert done.returncode == 0, done.stderr
    return [line.strip() for line in done.stdout.splitlines() if not line.startswith("WARNING: your combine_snp")]


@pytest.fixture
def no_python_of_the_model(monkeypatch):
    """The run scripts as on another computer, without the Python that built the model: combine_snp does its work"""
    monkeypatch.setattr(sys, "executable", "/not/here/python")


@pytest.mark.skipif(os.name == "nt", reason="the scripts are for bash on Linux")
@pytest.mark.parametrize("script", ["run_sim", "run_elmer"])
def test_the_python_of_the_model_makes_the_s_parameter_files(tmp_path, monkeypatch, script):
    """combine_snp may be there and not work: it is often a script that looks for ~/venv/palace"""
    python = tmp_path / "my venv" / "python"
    python.parent.mkdir()
    python.write_text('#!/bin/bash\necho "python $*"\n')
    python.chmod(0o755)
    monkeypatch.setattr(sys, "executable", str(python))
    if script == "run_sim":
        utilities.create_run_script(str(tmp_path))
        expected = "python ./combine_extend_snp.py"
    else:
        utilities.create_elmer_run_script(str(tmp_path), {"ELMER_MPI_THREADS": 1})
        expected = "python -m gds2sim.scripts.combine_extend_snp ."
    assert run_in_bash(tmp_path, script, "--combine") == [expected]
    assert run_in_bash(tmp_path, script)[-1] == expected


def test_run_scripts_look_for_no_display(tmp_path):
    """hwloc's OpenGL plug-in off, but a value of the designer stays"""
    utilities.create_run_script(str(tmp_path))
    text = (tmp_path / "run_sim").read_text()
    assert text.splitlines()[1] == 'export HWLOC_COMPONENTS="${HWLOC_COMPONENTS--gl}"'
    from gds2sim.run import shell
    assert text.splitlines()[1] in shell.wrapper("id", "x", "s").splitlines()


def test_check_elmer_looks_for_no_display(tmp_path, monkeypatch):
    from gds2sim.scripts import check_elmer
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(check_elmer, "find_elmer_program", lambda name: None)
    for before, after in ((None, "-gl"), ("all", "all")):
        monkeypatch.delenv("HWLOC_COMPONENTS", raising=False)
        if before:
            monkeypatch.setenv("HWLOC_COMPONENTS", before)
        check_elmer.main(["--testdata", str(tmp_path)])
        assert os.environ["HWLOC_COMPONENTS"] == after


def test_run_sim(tmp_path, no_python_of_the_model):
    utilities.create_run_script(str(tmp_path))
    assert run_in_bash(tmp_path, "run_sim") == ["run_palace config.json", "combine_snp"]
    assert run_in_bash(tmp_path, "run_sim", "--combine") == ["combine_snp"]


def test_run_sim_with_calibration_standards(tmp_path, no_python_of_the_model):
    """--combine solves no standard either"""
    from gds2sim.core import port_walls
    record = {"name": "cal_xmin_L", "output": "output/cal", "key": "cal.key", "config": "config_cal.json"}
    (tmp_path / "port_information.json").write_text('{"port_walls": [{"standards": [%s]}]}' % str(record).replace("'", '"'))
    (tmp_path / "config_cal.json").write_text('{"Solver": {"Driven": {"Samples": []}}}')
    (tmp_path / "cal.key").write_text("k")
    (tmp_path / "output" / "cal").mkdir(parents=True)
    assert port_walls.run_script_lines(str(tmp_path))
    utilities.create_run_script(str(tmp_path))
    lines = run_in_bash(tmp_path, "run_sim")
    assert [line for line in lines if line.startswith(("run_", "combine"))] == \
        ["run_palace config_cal.json", "run_palace config.json", "combine_snp"]
    assert run_in_bash(tmp_path, "run_sim", "--combine") == ["combine_snp"]


@pytest.mark.parametrize("processes, solver", [(1, "ElmerSolver"), (4, "mpirun -np 4 ElmerSolver case.sif")])
def test_run_elmer_on_linux(tmp_path, monkeypatch, no_python_of_the_model, processes, solver):
    monkeypatch.setattr(platform, "system", lambda: "Linux")
    settings = {"ELMER_MPI_THREADS": processes}
    utilities.create_elmer_run_script(str(tmp_path), settings)
    assert run_in_bash(tmp_path, "run_elmer") == [solver, "combine_snp"]
    assert run_in_bash(tmp_path, "run_elmer", "--combine") == ["combine_snp"]
    if sys.platform != "win32":
        assert os.access(tmp_path / "run_elmer", os.X_OK)
    # a thermal model has no S-parameters
    utilities.create_elmer_run_script(str(tmp_path), {**settings, "elmer_thermal": True})
    assert run_in_bash(tmp_path, "run_elmer") == [solver]


def test_results_missing(tmp_path, capsys):
    """Without results of the model there is a message and an error code, not a silent end."""
    from gds2sim.scripts import combine_extend_snp
    table = ("f (GHz), |S[1][1]| (dB), arg(S[1][1]) (deg.)\n" + "".join(f"{f}, -20.0, {f}\n" for f in (10, 20, 30)))
    info = {"name": "line", "deembedding": "none", "ports": [{"portnumber": 1, "Z0": 50}],
            "port_walls": [{"standards": [{"name": "cal_xmin_L", "model": "line_cal_xmin_L"}]}]}
    (tmp_path / "port_information.json").write_text(json.dumps(info))
    assert combine_extend_snp.cli([str(tmp_path)]) == 1
    assert "no simulation results" in capsys.readouterr().out

    def solved(name):
        folder = tmp_path / "output" / name
        folder.mkdir(parents=True)
        (folder / "port-S.csv").write_text(table)

    solved("line_cal_xmin_L")
    assert combine_extend_snp.cli([str(tmp_path)]) == 1
    assert "only calibration standards are solved" in capsys.readouterr().out
    assert not list(tmp_path.rglob("*.s1p"))

    solved("line")
    assert combine_extend_snp.cli([str(tmp_path)]) == 0
    assert "ERROR" not in capsys.readouterr().out
    assert (tmp_path / "output" / "line" / "line.s1p").is_file()


def test_run_openems_on_linux(tmp_path, monkeypatch):
    """The Python that built the model, the folder of the script, and the options."""
    from gds2sim.simulators.openems import run as run_command
    monkeypatch.setattr(sys, "platform", "linux")
    path = run_command.write_run_script(str(tmp_path))
    monkeypatch.undo()
    assert os.path.basename(path) == "run_openems"
    if bash() is None:
        pytest.skip("no bash")
    done = subprocess.run([bash(), path.replace(os.sep, "/"), "--combine"], capture_output=True, text=True)
    assert done.returncode == 2 and "openems_run.json not found" in done.stdout, done      # no model in this folder
    assert os.path.basename(str(tmp_path)) in done.stdout


@pytest.mark.skipif(os.name != "nt", reason="a batch file")
@pytest.mark.parametrize("processes, solver", [(1, "ElmerSolver"), (4, "mpiexec")])
def test_run_elmer_on_windows(tmp_path, processes, solver):
    model, programs = tmp_path / "model", tmp_path / "programs"
    model.mkdir()
    programs.mkdir()
    # the solvers are programs, so a copy of where.exe stands for them: it runs, and what it says doesn't matter
    for name in ("ElmerSolver", "mpiexec"):
        shutil.copy(os.path.join(os.environ["SystemRoot"], "System32", "where.exe"), programs / f"{name}.exe")
    (programs / "combine_snp.bat").write_text("@echo combined\n")
    environment = dict(os.environ, PATH=str(programs) + os.pathsep + os.environ["PATH"])

    def lines(*options):
        done = subprocess.run([os.environ["ComSpec"], "/c", ".\\run_elmer.bat", *options], capture_output=True, text=True, cwd=str(model),
                              env=environment, errors="replace")
        # cmd.exe shows each command with the folder in front of it
        return [line.split(">", 1)[1].split()[0] for line in done.stdout.splitlines() if ">" in line], done.stdout

    utilities.create_elmer_run_script(str(model), {"ELMER_MPI_THREADS": processes})
    started, output = lines()
    assert started == [solver, "combine_snp"] and "combined" in output
    started, output = lines("--combine")
    assert started == ["combine_snp"] and "combined" in output
    # without the command combine_snp: the Python that built the model
    (programs / "combine_snp.bat").unlink()
    if shutil.which("combine_snp") is None:
        started, output = lines("--combine")
        assert started == [f'"{sys.executable}"'] and "combined" not in output
    utilities.create_elmer_run_script(str(model), {"ELMER_MPI_THREADS": processes, "elmer_thermal": True})
    assert lines()[0] == [solver]
