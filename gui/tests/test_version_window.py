"""Help > Check for updates (version_window.py) and the update (update.py). Nothing is installed, PyPI is not asked, and
the menu and the PATH of the user are not touched.
"""
import json
import os
import subprocess
import sys
import time
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QProcess  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox, QWidget  # noqa: E402

from gds2sim import simulators  # noqa: E402
from setupsim import set_up, update, version_window  # noqa: E402

HAVE = {"setupsim": "0.1.0b4", "gds2sim": "0.1.0b4", "simstackup": "0.1.0b1"}
NEW = ["setupsim==0.1.0b5"]


def test_newer_versions():
    assert update.newer(HAVE, {"setupsim": "0.1.0b10", "gds2sim": "0.1.0", "simstackup": "0.1.0b1"}) == [
        "setupsim==0.1.0b10", "gds2sim==0.1.0"]
    assert update.newer({"setupsim": "0.2.0b1"}, {"setupsim": "0.1.0"}) == []
    assert update.newer(HAVE, {}) == [] and update.newer(HAVE, {"setupsim": None}) == []


@pytest.mark.parametrize("info, expected", [
    ({"version": "0.2.0", "requires_python": ">=3.9"}, "0.2.0"), ({"version": "0.2.0", "requires_python": None}, "0.2.0"),
    ({"version": "0.2.0", "requires_python": ">=4"}, None), ({"version": "0.2.0", "yanked": True}, None)])
def test_newest_version_that_this_python_can_use(monkeypatch, info, expected):
    import requests
    answer = SimpleNamespace(raise_for_status=lambda: None, json=lambda: {"info": info})
    monkeypatch.setattr(requests, "get", lambda address, timeout: answer)
    assert update.newest("setupsim") == expected


def test_no_update_of_a_working_copy(monkeypatch, tmp_path):
    sources = {}
    monkeypatch.setattr(update.importlib.metadata, "distribution",
                        lambda name: SimpleNamespace(read_text=lambda file: sources.get(name)))
    monkeypatch.setattr(update.sysconfig, "get_path", lambda name: str(tmp_path))
    assert update.why_not() == ""
    sources["simstackup"] = json.dumps({"url": "file:///x", "dir_info": {"editable": True}})
    assert update.why_not() == update.WORKING_COPY
    sources["simstackup"] = json.dumps({"url": "file:///x.whl", "archive_info": {}})
    assert update.why_not() == ""
    monkeypatch.setattr(update.os, "access", lambda folder, mode: False)
    assert update.why_not() == update.NOT_WRITABLE


def test_installed_versions_are_the_running_ones():
    import setupsim
    assert update.installed()["setupsim"] == setupsim.__version__ and set(update.OWN) <= set(update.installed())


# ------------------------------------------------------------------------------------------------------ the update itself

@pytest.fixture
def commands(monkeypatch):
    """The commands that the update runs; fail: a word in the one that fails"""
    done = SimpleNamespace(run=[], started=[], fail=None)

    def run(line, **_):
        done.run.append(line[1:])
        return SimpleNamespace(returncode=1 if done.fail in line else 0)
    monkeypatch.setattr(update.subprocess, "run", run)
    monkeypatch.setattr(update.subprocess, "Popen", lambda line, **_: done.started.append(line))
    return done


def test_update_installs_then_starts_setupsim_with_its_file(commands, tmp_path):
    model = tmp_path / "coil.simcfg"
    model.write_text("{}")
    assert update.main(["--open", str(model), *NEW]) == 0
    pip, menu = commands.run
    assert pip[:3] == ["-m", "pip", "install"] and pip[-1] == NEW[0]
    assert menu == ["-m", "setupsim.set_up", "--update"]
    assert commands.started[0][-2:] == ["-simcfg", str(model)]
    update.main(["--open", str(tmp_path / "gone.simcfg"), *NEW])
    assert "-simcfg" not in commands.started[1]


@pytest.mark.parametrize("fail", ["pip", "setupsim.set_up"])
def test_a_failed_update_starts_nothing_and_keeps_its_window(commands, fail, monkeypatch, capsys):
    asked = []
    monkeypatch.setattr("builtins.input", lambda text: asked.append(text))
    commands.fail = fail
    assert update.main(["--pause", *NEW]) == 1
    assert not commands.started and asked and "see above" in capsys.readouterr().out


def test_the_program_part_needs_no_package(tmp_path):
    """pip replaces the packages while it runs"""
    done = subprocess.run([sys.executable, "-I", "-S", update.__file__, "--help"], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


@pytest.mark.skipif(sys.platform != "win32", reason="Windows locks running programs")
def test_windows_waits_for_setupsim(monkeypatch, tmp_path, capsys):
    import shutil
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(update.sysconfig, "get_path", lambda name: str(tmp_path))
    program = tmp_path / "setupSimStackupEditor.exe"
    shutil.copy(os.path.join(os.environ["SystemRoot"], "System32", "ping.exe"), program)
    running = subprocess.Popen([str(program), "-n", "3", "127.0.0.1"], stdout=subprocess.DEVNULL)
    assert update.is_running(running.pid) and update.programs_in_use() == ["setupSimStackupEditor"]
    update.wait_until_closed(running.pid, patience=0)
    assert running.poll() is not None and not update.is_running(running.pid)
    assert "Still open: setupSimStackupEditor" in capsys.readouterr().out


# ------------------------------------------------------------------------------------------------ the menu entry afterwards

def test_an_update_renews_only_its_own_menu_entry(monkeypatch, tmp_path):
    monkeypatch.setattr(set_up, "WINDOWS", False)
    monkeypatch.setattr(set_up, "bin_folder", lambda: str(tmp_path))
    monkeypatch.setattr(set_up, "menu_file", lambda: str(tmp_path / "setupsim.desktop"))
    monkeypatch.setattr(set_up, "command_path", lambda name: f"/my env/bin/{name}")
    renewed = []
    monkeypatch.setattr(set_up, "start_on_linux", lambda: renewed.append(True))
    assert set_up.main(["--update"]) == 0 and not renewed, "never set up: stays so"
    for env, expected in (("other env", 0), ("my env", 1)):
        (tmp_path / "setupSim").write_text(set_up.START_SCRIPT.format(marker=set_up.MARKER, command=f"'/{env}/bin/setupSim'"))
        set_up.main(["--update"])
        assert len(renewed) == expected


@pytest.mark.parametrize("target, expected", [("C:\\env\\Scripts\\setupSim.exe", 1), ("C:\\b\\Scripts\\setupSim.exe", 0), ("", 0)])
@pytest.mark.skipif(sys.platform != "win32", reason="the Start menu of Windows")
def test_an_update_renews_only_its_own_shortcut(monkeypatch, target, expected):
    monkeypatch.setattr(set_up, "powershell", lambda script, **values: (True, target))
    monkeypatch.setattr(set_up, "command_path", lambda name: f"C:\\env\\Scripts\\{name}.exe")
    renewed = []
    monkeypatch.setattr(set_up, "start_on_windows", lambda: renewed.append(True))
    set_up.main(["--update"])
    assert len(renewed) == expected


# ------------------------------------------------------------------------------------------------------------- the window

class MainWindow(QWidget):
    running, saved, closes = False, True, True

    def __init__(self):
        super().__init__()
        self.create_model_tab = SimpleNamespace(process_running=lambda: self.running)

    def confirm_model_without_file(self):
        return self.saved

    def closeEvent(self, event):
        event.setAccepted(self.closes)

    def _current_config_file(self):
        return "coil.simcfg"


@pytest.fixture
def open_window(monkeypatch):
    app = QApplication.instance() or QApplication([])
    main = MainWindow()
    monkeypatch.setattr(update, "installed", lambda: dict(HAVE))

    def open_it(latest, reason=""):
        def newest(name):
            if latest is None:
                raise OSError("no internet")
            return latest[name]
        monkeypatch.setattr(update, "newest", newest)
        monkeypatch.setattr(update, "why_not", lambda: reason)
        window = version_window.VersionWindow(main)
        window.look_up.join(10)
        app.processEvents()
        return window
    open_it.main = main
    yield open_it
    main.closes = True
    main.close()


@pytest.mark.parametrize("latest, reason, text, button", [
    (HAVE, "", "up to date", False), ({**HAVE, "setupsim": "0.1.0b5"}, "", "newer version", True),
    ({**HAVE, "setupsim": "0.1.0b5"}, update.WORKING_COPY, "repository", False), (None, "", "could not be reached", False)])
def test_what_the_window_says(open_window, latest, reason, text, button):
    window = open_window(latest, reason)
    assert text in window.status.text() and window.update_button.isHidden() != button
    shown = " ".join(label.text() for label in window.findChildren(QLabel))
    assert not any(name in shown for name in ("setupEM", "gds2palace", "gds2openEMS")), "setupSim doesn't use them"


def test_the_window_gets_the_height_of_its_text(open_window):
    """The warning of Qt about a first height that is too small comes only with real windows on Windows, not here"""
    window = open_window(HAVE)
    window.status.setText("Looking for newer versions ...")
    window.adjustSize()
    window.show()
    QApplication.processEvents()
    low = window.height()
    window.show_newest({**HAVE, "setupsim": "0.1.0b5"}, {})
    assert window.height() == window.layout().totalHeightForWidth(window.width()) > low


def test_a_solver_that_setupsim_installed_has_a_row(open_window, monkeypatch):
    """MoM 2.5D: the newest release of the solver is asked for on GitHub, and the window replaces an older one"""
    mom = simulators.get("mom25d")
    here = {"version": "0.3.0", "earlier": True}
    newest = ["0.3.1", "newer"]

    def newest_solver(simulator):
        assert simulator is mom
        if newest[0] is None:
            raise OSError("no internet")
        return tuple(newest)
    monkeypatch.setattr(update, "solvers", lambda: [(mom, here)])
    monkeypatch.setattr(update, "newest_solver", newest_solver)
    window = open_window(HAVE)
    shown = [label.text() for label in window.findChildren(QLabel)]
    assert "mom25d (MoM 2.5D)" in shown and "0.3.0" in shown and "0.3.1" in shown
    (button, _, _), = window.solver_buttons
    assert not button.isHidden() and button.text() == "Update mom25d..."
    assert window.status.text() == (
        "setupSim is up to date.\n\nmom25d, the solver of MoM 2.5D models, is the one of an earlier setupSim. "
        "\"Update mom25d\" replaces it with the newest release.")
    checked = []
    open_window.main.check_own_environment = lambda simulator, newest: checked.append((simulator, newest))
    button.click()
    assert checked == [(mom, "0.3.1")], "the check window of that simulator, whatever the simulator of the window is"

    # with a newer setupSim: that one first, it can have another solver again
    window = open_window({**HAVE, "setupsim": "0.1.0b5"})
    (button, _, _), = window.solver_buttons
    assert button.isHidden() and not window.update_button.isHidden()
    assert "earlier setupSim" not in window.status.text()

    def says(have, *latest):
        here.update(version=have, earlier=False)
        newest[:] = latest
        window = open_window(HAVE)
        (button, _, _), = window.solver_buttons
        return window.newest_labels["mom25d"].text(), window.status.text(), not button.isHidden()

    # a release after the tested one
    assert says("0.3.1", "0.4.0", "newer") == (
        "0.4.0", "setupSim is up to date.\n\nThere is a newer mom25d, the solver of MoM 2.5D models. "
        "\"Update mom25d\" installs it.", True)
    # the newest one, one that this setupSim can't use, and no answer: a row without a button
    assert says("0.3.1", "0.3.1", "") == ("0.3.1", "setupSim is up to date.", False)
    assert says("0.3.1", "0.5.0", "unfit") == ("0.5.0, needs a newer setupSim", "setupSim is up to date.", False)
    assert says("0.3.1", None, "") == ("unknown", "setupSim is up to date.", False)


def test_the_button(open_window, monkeypatch):
    main, started, told = open_window.main, [], []
    monkeypatch.setattr(version_window, "run_update", lambda *what: started.append(what))
    monkeypatch.setattr(QMessageBox, "information", lambda *what: told.append(what[-1]))
    window = open_window({**HAVE, "setupsim": "0.1.0b5"})
    main.show()
    main.running = True
    window.start_update()
    main.running, main.saved = False, False         # Cancel at the question about a model without a file
    window.start_update()
    main.saved, main.closes = True, False           # Cancel at the question about unsaved changes
    window.start_update()
    assert not started and told == [version_window.RUNNING]
    main.closes = True
    window.start_update()
    assert started == [(NEW, "coil.simcfg")]


@pytest.mark.parametrize("code", [0, 1])
def test_the_window_on_linux(monkeypatch, code):
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(version_window.update, "WINDOWS", False)
    monkeypatch.setattr(version_window.update, "command",
                        lambda *what: [sys.executable, "-c", f"import time; print('hello'); time.sleep(1); raise SystemExit({code})"])
    window = version_window.run_update(NEW, None)
    assert window.process.waitForStarted(10000)
    window.close()
    assert window.isVisible(), "stays open while pip works"
    end = time.time() + 30
    while window.exit_code is None and time.time() < end:
        app.processEvents()
        time.sleep(0.02)
    if code:
        assert window.exit_code == 1 and window.process.state() == QProcess.NotRunning
        assert "hello" in window.output.toPlainText() and "did not work" in window.status.text()
        window.close()
        assert not window.isVisible()
    else:
        assert window.exit_code == 0 and not window.isVisible()


@pytest.fixture(params=["setupEM", "setupThermal"])
def main_window(request):
    from setupsim import setupEM, setupThermal
    QApplication.instance() or QApplication([])
    module = {"setupEM": setupEM, "setupThermal": setupThermal}[request.param]
    module.saved_values.clear()
    window = module.open_main_window(module.parse_arguments([]))
    yield window
    window.confirm_unsaved_script = lambda: True
    window.close()


def test_a_new_model_is_not_lost(main_window, monkeypatch, tmp_path):
    asked, answer = [], [QMessageBox.Cancel]
    monkeypatch.setattr(QMessageBox, "question", lambda *what: asked.append(what[2]) or answer[0])
    assert main_window.confirm_model_without_file() and not asked, "nothing in it"
    main_window.file_tab.set_gds_file(str(tmp_path / "coil.gds"))
    assert not main_window.confirm_model_without_file() and len(asked) == 1
    answer[0] = QMessageBox.Discard
    assert main_window.confirm_model_without_file()
    answer[0] = QMessageBox.Save
    path = tmp_path / ("model." + main_window.CONFIG_SUFFIX)
    monkeypatch.setattr(main_window, "save_ask_filenamefile",
                        lambda: main_window._write_config(str(path), keep_other_keys=False))
    assert main_window.confirm_model_without_file() and main_window._current_config_file() == str(path)
    count = len(asked)
    assert main_window.confirm_model_without_file() and len(asked) == count, "it has a file now"


def test_everything_that_runs_counts(main_window, monkeypatch):
    tab = main_window.create_model_tab
    assert not tab.process_running()
    monkeypatch.setattr(tab, "_piece_runner", {})
    assert tab.process_running()
    monkeypatch.setattr(tab, "_piece_runner", None)
    monkeypatch.setattr(tab, "simulation_running", lambda: True)
    assert tab.process_running()


def test_both_kinds_of_model_have_the_window():
    from setupsim import setupEM, setupThermal
    assert setupEM.MainWindow.show_version is setupThermal.MainWindow.show_version
