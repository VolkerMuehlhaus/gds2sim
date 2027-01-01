"""The Python modules of openEMS: finding its folder, installing them from there. No pip is started, no openEMS needed.

    python -m pytest tests/test_openems_python_modules.py
"""
import json
import os
import subprocess
import sys

import pytest

from gds2sim import simulators
from gds2sim.simulators.openems import python_modules, this_computer

HERE = f"3{sys.version_info[1]}"


@pytest.fixture
def computer(tmp_path, monkeypatch):
    """A Windows computer with nothing stored and no openEMS"""
    monkeypatch.setenv(this_computer.CHOICE_ENV, str(tmp_path / "stored.json"))
    monkeypatch.delenv(this_computer.VARIABLE, raising=False)
    monkeypatch.setattr(python_modules, "WINDOWS", True)
    monkeypatch.setattr(this_computer, "WINDOWS", True)
    monkeypatch.setattr(python_modules.shutil, "which", lambda name: None)
    return tmp_path


def openems(folder, *versions):
    (folder / "python").mkdir(parents=True)
    (folder / "CSXCAD.dll").write_text("")
    for version in versions:
        for name in ("csxcad-0.7.0", "openems-0.37.0"):
            (folder / "python" / f"{name}-cp{version}-cp{version}-win_amd64.whl").write_text("")
    return str(folder)


def test_the_folder_that_the_user_means(computer):
    folder = openems(computer / "unpacked" / "openEMS")
    for chosen in (folder, os.path.join(folder, "python"), os.path.dirname(folder)):
        assert python_modules.openems_folder(chosen) == folder
    assert python_modules.openems_folder(str(computer)) is None


def test_the_stored_folder_is_used_unless_the_variable_is_set(computer, monkeypatch):
    folder = openems(computer / "openEMS")
    this_computer.use_folder()
    assert this_computer.VARIABLE not in os.environ and "It is not known where openEMS is" in this_computer.dll_problem()
    this_computer.store(folder=folder)
    this_computer.use_folder()
    assert os.environ[this_computer.VARIABLE] == folder == python_modules.find_folder()
    assert this_computer.dll_problem() == ""
    monkeypatch.setenv(this_computer.VARIABLE, str(computer))
    this_computer.use_folder()
    assert os.environ[this_computer.VARIABLE] == str(computer)
    assert "has no CSXCAD.dll" in this_computer.dll_problem()


def test_install_takes_the_modules_of_this_openems_only(computer, monkeypatch):
    folder = openems(computer / "openEMS", HERE, "399")
    this_computer.store(engine="gpu")
    started = []
    monkeypatch.setattr(subprocess, "run", lambda command, **_: started.append(command) or subprocess.CompletedProcess(command, 0))
    python_modules.install(folder)
    assert len(started) == 2 and all(command[0] == sys.executable for command in started)
    assert "h5py" in started[0]
    assert started[1][-6:] == ["--find-links", os.path.join(folder, "python"), "--force-reinstall", "--no-deps", "CSXCAD",
                               "openEMS"] and "--no-index" in started[1]
    with open(this_computer.choice_path(), encoding="utf-8") as f:
        assert json.load(f) == {"engine": "gpu", "folder": folder}, "the engine stays"
    assert os.environ[this_computer.VARIABLE] == folder


def test_what_can_not_be_installed_is_said(computer, monkeypatch):
    with pytest.raises(python_modules.ModulesError, match="There is no openEMS in"):
        python_modules.install(str(computer))
    with pytest.raises(python_modules.ModulesError, match="has no Python modules"):
        python_modules.install(openems(computer / "old"))
    with pytest.raises(python_modules.ModulesError, match="modules for Python 3.98 and 3.99. This Python environment has"):
        python_modules.install(openems(computer / "other", "399", "398"))
    assert this_computer.read_choice() == {}


@pytest.fixture
def linux(computer, monkeypatch):
    """A Linux computer with a compiler, an openEMS and its source, both not in one of the usual places"""
    for module in (python_modules, this_computer):
        monkeypatch.setattr(module, "WINDOWS", False)
    monkeypatch.setenv("HOME", str(computer / "home"))
    monkeypatch.setenv("USERPROFILE", str(computer / "home"))
    monkeypatch.setenv("PATH", "")
    monkeypatch.setattr(python_modules, "missing_tools", lambda: [])
    for name in ("CSXCAD", "openEMS"):
        (computer / "opt" / "include" / name).mkdir(parents=True)
        (computer / "code" / "openEMS-Project" / name / "python").mkdir(parents=True)
        (computer / "code" / "openEMS-Project" / name / "python" / "setup.py").write_text("")
    (computer / "opt" / "bin").mkdir()
    return computer


def test_linux_builds_the_modules_for_the_openems_of_the_user(linux, monkeypatch):
    started = []

    def run(command, env):
        with open(env["DIST_EXTRA_CONFIG"], encoding="utf-8") as f:
            started.append((command, env, f.read()))
        return subprocess.CompletedProcess(command, 0)
    monkeypatch.setattr(subprocess, "run", run)
    folder, source = str(linux / "opt"), str(linux / "code" / "openEMS-Project")
    python_modules.install(str(linux / "opt" / "bin"), str(linux / "code"))     # the folders next to the right ones
    assert "cython" in started[0][0]
    assert [command[-1] for command, _, _ in started[1:]] == [os.path.join(source, "CSXCAD/python"),
                                                              os.path.join(source, "openEMS/python")]
    for command, env, config in started[1:]:
        assert env["CSXCAD_INSTALL_PATH"] == env["OPENEMS_INSTALL_PATH"] == folder and "--no-build-isolation" in command
        assert "build_base" in config and source not in config, "nothing of an earlier build in the source is used"
    assert this_computer.read_choice() == {"folder": folder, "source": source}
    assert python_modules.find_folder() == folder and python_modules.find_source() == source
    assert os.path.join(folder, "bin") in os.environ["PATH"].split(os.pathsep), "the viewer AppCSXCAD is found"
    this_computer.use_folder()
    assert os.environ["PATH"].count(os.path.join(folder, "bin")) == 1


def test_linux_says_what_is_missing_for_the_build(linux, monkeypatch):
    folder, source = str(linux / "opt"), str(linux / "code")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("nothing is started"))
    with pytest.raises(python_modules.ModulesError, match="no openEMS in .*installation.md#openems"):
        python_modules.install(source, source)
    with pytest.raises(python_modules.ModulesError, match="no source of openEMS in .*git clone --recursive"):
        python_modules.install(folder, folder)
    monkeypatch.setattr(python_modules, "missing_tools", lambda: ["a C++ compiler (package g++)"])
    with pytest.raises(python_modules.ModulesError, match="still needs a C.. compiler"):
        python_modules.install(folder, source)
    assert this_computer.read_choice() == {}


def test_the_missing_build_tools_have_the_names_of_their_packages(computer, monkeypatch):
    monkeypatch.delenv("CXX", raising=False)
    monkeypatch.setattr(python_modules.sysconfig, "get_path", lambda name: str(computer))
    compiler, headers = python_modules.missing_tools()
    assert "g++" in compiler and "python3-dev" in headers
    (computer / "Python.h").write_text("")
    monkeypatch.setattr(python_modules.shutil, "which", lambda name: name == "g++" and "/usr/bin/g++")
    assert python_modules.missing_tools() == []


NO_MODULES = """
import sys
class Hide:
    def find_spec(self, name, path=None, target=None):
        if name in ("CSXCAD", "openEMS"):
            raise ModuleNotFoundError(f"No module named {name!r}", name=name)
sys.meta_path.insert(0, Hide())
"""


@pytest.mark.parametrize("script, short", [
    ("from gds2sim.openems import *", True),
    ("import gds2sim.openems as o\ntry:\n    o.simulation_setup\nexcept ModuleNotFoundError as e:\n    print('caught', e.name)", None),
    ("import gds2sim.openems as o\ntry:\n    o.simulation_setup\nexcept ModuleNotFoundError:\n    pass\nimport not_there", False)])
def test_a_script_without_the_modules_ends_with_two_lines(script, short):
    done = subprocess.run([sys.executable, "-c", NO_MODULES + script], capture_output=True, text=True)
    if short is None:
        assert done.returncode == 0 and done.stdout.strip() == "caught CSXCAD"
    elif short:
        lines = done.stderr.strip().splitlines()
        assert done.returncode == 1 and len(lines) == 2, done.stderr
        assert "CSXCAD of openEMS is missing" in lines[0] and "Check openEMS Installation" in lines[1]
    else:
        assert "Traceback" in done.stderr and "not_there" in done.stderr


def test_modules_of_another_openems_are_explained(computer, monkeypatch, capsys):
    """The variable of the user names one openEMS, the modules are from another one."""
    folder = openems(computer / "openEMS")
    monkeypatch.setenv(this_computer.VARIABLE, folder)
    monkeypatch.setattr(python_modules, "missing", lambda: [])
    monkeypatch.setattr(python_modules, "load_error", lambda: "ImportError: DLL load failed")
    assert python_modules.report() == 1
    said = capsys.readouterr().out
    assert said.startswith(python_modules.NOT_READY) and folder in said and "must be the one that the modules come from" in said
    # and for an openEMS that is there already: the command, and the file that it writes
    assert "If openEMS is on this computer already" in said and "python_modules --folder <folder of openEMS>" in said
    assert f"That stores the folder in {this_computer.choice_path()}:" in said and '"folder": ' in said
    assert said.rstrip().endswith("installation.md#a-solver-that-is-already-installed")


def test_modules_without_their_dlls_are_a_problem_of_the_simulator(computer, monkeypatch):
    import importlib.util
    monkeypatch.setattr(importlib.util, "find_spec", lambda name: object())
    simulator = simulators.get("openems")
    assert simulator.python_modules is python_modules
    assert "CSXCAD.dll" in simulator.installed()[0].text
    this_computer.store(folder=openems(computer / "openEMS"))
    this_computer.use_folder()
    assert simulator.installed() == []


@pytest.mark.parametrize("module", ["python_modules", "engines"])
def test_started_as_a_program_it_gives_no_warning(module):
    done = subprocess.run([sys.executable, "-m", f"gds2sim.simulators.openems.{module}", "--help"], capture_output=True, text=True)
    assert done.returncode == 0 and done.stderr == ""
