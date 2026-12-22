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
    monkeypatch.setattr(python_modules, "WINDOWS", False)
    with pytest.raises(python_modules.ModulesError, match="installation.md#openems"):
        python_modules.install(str(computer))
    assert this_computer.read_choice() == {}


def test_modules_of_another_openems_are_explained(computer, monkeypatch, capsys):
    """The variable of the user names one openEMS, the modules are from another one."""
    folder = openems(computer / "openEMS")
    monkeypatch.setenv(this_computer.VARIABLE, folder)
    monkeypatch.setattr(python_modules, "missing", lambda: [])
    monkeypatch.setattr(python_modules, "load_error", lambda: "ImportError: DLL load failed")
    assert python_modules.report() == 1
    said = capsys.readouterr().out
    assert said.startswith(python_modules.NOT_READY) and folder in said and "must be the one that the modules come from" in said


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
