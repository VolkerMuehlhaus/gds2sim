# setupEM's Simulator > Check Solver Installation... and setupThermal's Tools > Check Elmer Installation...:
# finding gds2palace's check_palace, check_elmer and install_palace, the commands (Palace in WSL on Windows, Elmer
# native), the output window with its install button when no Palace is found, and the menu entries. No solver is
# run: the window runs stand-in Python commands.
#
# Run from the repo root:   python -m pytest tests

import os
import sys
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))

from PySide6.QtCore import QProcess  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from setupsim import solver_check  # noqa: E402

NEW_GDS2PALACE = solver_check.find_script("check_elmer") is not None


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def wait(dialog, seconds=30):
    end = time.time() + seconds
    while dialog.process.state() != QProcess.NotRunning or dialog.exit_code is None:
        QApplication.processEvents()
        if time.time() > end:
            raise TimeoutError("the command did not finish")
        time.sleep(0.02)
    QApplication.processEvents()


def touch(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write("")


def dialog_for(arguments, **kwargs):
    return solver_check.SolverCheckDialog("Check", "intro", sys.executable, arguments, **kwargs)


# ---------- finding the scripts and the test data ----------

def test_scripts_are_those_of_the_package(tmp_path):
    touch(str(tmp_path / "scripts" / "check_palace.py"))
    assert solver_check.find_script("check_palace", str(tmp_path)) == os.path.normpath(tmp_path / "scripts" / "check_palace.py")
    assert solver_check.find_script("check_elmer", str(tmp_path)) is None
    for name in ("check_palace", "check_elmer", "install_palace", "setup_palace"):
        assert os.path.dirname(os.path.dirname(solver_check.find_script(name))) == solver_check.gds2sim_dir()


def test_smoke_testdata_needs_its_config_or_expected_results(tmp_path):
    palace = tmp_path / "testdata" / "palace_smoke"
    elmer = tmp_path / "testdata" / "elmer_smoke"
    os.makedirs(palace)
    os.makedirs(elmer)
    assert solver_check.smoke_testdata("palace_smoke", str(tmp_path)) is None
    touch(str(palace / "config.json"))
    touch(str(elmer / "expected.json"))
    assert solver_check.smoke_testdata("palace_smoke", str(tmp_path)) == str(palace)
    assert solver_check.smoke_testdata("elmer_smoke", str(tmp_path)) == str(elmer)


def test_installed_gds2palace_has_the_scripts():
    if not NEW_GDS2PALACE:
        pytest.skip("the installed gds2palace is older than 0.13.2")
    for name in ("check_palace", "install_palace", "check_elmer"):
        assert solver_check.find_script(name) is not None, name
    assert solver_check.smoke_testdata("palace_smoke") is not None
    assert solver_check.smoke_testdata("elmer_smoke") is not None


# ---------- the commands ----------

def test_palace_check_runs_in_a_wsl_login_shell_with_mnt_paths():
    program, arguments = solver_check.check_command(r"C:\Program Files\venv\gds2palace\scripts\check_palace.py",
                                                    r"D:\venv\gds2palace\testdata\palace_smoke", wsl=True)
    assert program == "wsl.exe"
    assert arguments[:3] == ["-e", "bash", "-lc"]          # -e: wsl.exe passes the line unchanged
    assert arguments[3] == ("python3 -u '/mnt/c/Program Files/venv/gds2palace/scripts/check_palace.py' "
                            "--testdata /mnt/d/venv/gds2palace/testdata/palace_smoke")


def test_native_checks_and_install_use_this_python():
    program, arguments = solver_check.check_command("/v/check_palace.py", "/v/palace_smoke", wsl=False)
    assert (program, arguments) == (sys.executable, ["-u", "/v/check_palace.py", "--testdata", "/v/palace_smoke"])
    program, arguments = solver_check.check_command("/v/check_elmer.py", "/v/elmer_smoke", wsl=False,
                                                    extra=("--thermal-only",))
    assert arguments == ["-u", "/v/check_elmer.py", "--testdata", "/v/elmer_smoke", "--thermal-only"]
    assert solver_check.install_command("/v/setup_palace.py") == (sys.executable, ["-u", "/v/setup_palace.py"])


# ---------- the window ----------

@pytest.mark.parametrize("code, status", [(0, "Palace is ready."), (1, "The smoke test failed"),
                                          (2, "The check could not run (exit code 2)")])
def test_window_shows_the_output_and_the_result(app, code, status):
    dialog = dialog_for(["-c", f"print('Palace 0.20.0 is ready: /x/run_palace'); raise SystemExit({code})"])
    try:
        wait(dialog)
        assert "Palace 0.20.0 is ready" in dialog.output.toPlainText()
        assert dialog.status.text().startswith(status)
        assert not dialog.stop_button.isEnabled()
    finally:
        dialog.close()


def test_window_reports_a_program_that_does_not_start(app):
    dialog = solver_check.SolverCheckDialog("Check", "intro", "no-such-program-for-palace", [])
    try:
        end = time.time() + 10
        while dialog.exit_code is None and time.time() < end:
            QApplication.processEvents()
        assert "Could not start" in dialog.status.text()
    finally:
        dialog.close()


def test_stop_ends_a_running_command(app):
    dialog = dialog_for(["-c", "import time; time.sleep(60)"])
    try:
        assert dialog.process.waitForStarted(10000)
        dialog.stop()
        wait(dialog)
        assert dialog.status.text() == "Stopped."
    finally:
        dialog.close()


def test_a_solver_of_another_version_is_ready_and_can_be_replaced(app):
    """MoM 2.5D: the solver of an earlier version of the program is still on the computer"""
    def install():
        return sys.executable, ["-c", "print('This is the tested one.'); print('solver is ready.')"]
    other = ["-c", "print('WARNING: this is not the tested one. Results can differ.'); print('solver is ready.')"]
    dialog = dialog_for(other, solver="solver", install=install, install_text="Install solver",
                        other_mark="this is not the tested one", other_text="Not the tested version.")
    try:
        wait(dialog)
        assert dialog.exit_code == 0 and dialog.status.text() == "Not the tested version."
        assert dialog.install_button.isVisibleTo(dialog)
        dialog.install_button.click()
        wait(dialog)
        assert dialog.status.text() == "solver is ready." and not dialog.install_button.isVisibleTo(dialog)
    finally:
        dialog.close()
    # a solver that the program did not install stays: the text, and no button
    dialog = dialog_for(other, solver="solver", install=install, install_text="Install solver", other_install=False,
                        other_mark="this is not the tested one", other_text="Not the tested version. It stays.")
    try:
        wait(dialog)
        assert dialog.exit_code == 0 and dialog.status.text() == "Not the tested version. It stays."
        assert not dialog.install_button.isVisibleTo(dialog)
    finally:
        dialog.close()
    # without the mark in the output, and for a solver that has no installation: ready
    for arguments, more in ((["-c", "print('solver is ready.')"], dict(install=install)), (other, {})):
        dialog = dialog_for(arguments, solver="solver", other_mark="this is not the tested one",
                            other_text="Not the tested version.", **more)
        try:
            wait(dialog)
            assert dialog.status.text() == "solver is ready." and not dialog.install_button.isVisibleTo(dialog)
        finally:
            dialog.close()


NO_PALACE = ["-c", "print('ERROR: no run_palace on PATH. Palace is started through this wrapper script'); "
                   "raise SystemExit(2)"]
NO_ELMER = ["-c", "print('ERROR: Elmer not found: ElmerSolver and ElmerGrid is missing.'); raise SystemExit(2)"]


def test_no_palace_offers_the_install_button_which_runs_in_the_same_window(app):
    installs = []

    def install():
        installs.append(1)
        return sys.executable, ["-c", "print('palace-solver provides Palace 0.19.0'); print('Palace 0.19.0 is ready')"]
    dialog = dialog_for(NO_PALACE, missing_text=solver_check.PALACE_MISSING_LINUX, install=install)
    try:
        wait(dialog)
        assert dialog.install_button.isVisibleTo(dialog)
        assert dialog.status.text().startswith("No Palace found. The button below installs it")
        dialog.install_button.click()
        wait(dialog)
        assert installs == [1]
        assert not dialog.install_button.isVisibleTo(dialog)
        out = dialog.output.toPlainText()
        assert "no run_palace on PATH" in out and "Palace 0.19.0 is ready" in out     # one window, both runs
        assert dialog.status.text() == "Palace is ready."
    finally:
        dialog.close()


def test_install_declined_keeps_the_button(app):
    dialog = dialog_for(NO_PALACE, missing_text=solver_check.PALACE_MISSING_LINUX, install=lambda: None)
    try:
        wait(dialog)
        dialog.install_button.click()
        assert dialog.install_button.isVisibleTo(dialog) and dialog.exit_code == 2
    finally:
        dialog.close()


def test_failed_install_is_reported(app):
    install = lambda: (sys.executable, ["-c", "print('ERROR: pip install failed'); raise SystemExit(2)"])  # noqa: E731
    dialog = dialog_for(NO_PALACE, missing_text=solver_check.PALACE_MISSING_LINUX, install=install)
    try:
        wait(dialog)
        dialog.install_button.click()
        wait(dialog)
        assert dialog.status.text().startswith("Palace could not be installed")
        assert not dialog.install_button.isVisibleTo(dialog)
        dialog.again_button.click()     # and it can be tried again
        wait(dialog)
        assert dialog.install_button.isVisibleTo(dialog) and not dialog.again_button.isVisibleTo(dialog)
    finally:
        dialog.close()


def test_an_installation_in_another_window_is_followed_by_a_new_check(app):
    """Windows: Palace is installed in WSL in a console window, which can ask for the Linux password"""
    dialog = dialog_for(NO_PALACE, install=lambda: solver_check.PALACE_IN_OTHER_WINDOW)
    try:
        wait(dialog)
        assert "WSL" in dialog.status.text() and not dialog.again_button.isVisibleTo(dialog)
        dialog.install_button.click()
        assert dialog.status.text() == solver_check.PALACE_IN_OTHER_WINDOW
        assert dialog.again_button.isVisibleTo(dialog) and not dialog.install_button.isVisibleTo(dialog)
        dialog._check = (sys.executable, ["-c", "print('Palace 0.20.0 is ready')"])
        dialog.again_button.click()
        wait(dialog)
        assert dialog.status.text() == "Palace is ready." and not dialog.again_button.isVisibleTo(dialog)
    finally:
        dialog.close()


@pytest.mark.parametrize("code", [1, 2])
def test_openems_modules_that_are_missing_or_do_not_load_offer_the_button(app, code):
    from gds2sim.simulators.openems import python_modules
    assert python_modules.NOT_READY == solver_check.NO_OPENEMS
    dialog = dialog_for(["-c", f"print('{solver_check.NO_OPENEMS}: ...'); raise SystemExit({code})"], solver="openEMS",
                        missing_mark=solver_check.NO_OPENEMS, missing_text=solver_check.OPENEMS_MISSING_WINDOWS,
                        install=lambda: None, install_text="Install from openEMS Folder...", missing_codes=(1, 2))
    try:
        wait(dialog)
        assert dialog.install_button.isVisibleTo(dialog)
        assert "choose its folder" in dialog.status.text()
    finally:
        dialog.close()


def test_the_folders_for_building_the_openems_modules_are_suggested_and_checked(app, monkeypatch):
    from gds2sim.simulators.openems import python_modules
    monkeypatch.setattr(python_modules, "find_source", lambda: "/found/openEMS-Project")
    monkeypatch.setattr(python_modules, "find_folder", lambda: None)
    monkeypatch.setattr(python_modules, "source_folder", lambda path: path if "Project" in path else None)
    monkeypatch.setattr(python_modules, "openems_folder", lambda path: path[:-4] if path.endswith("/bin") else None)
    dialog = solver_check.OpenEMSFoldersDialog(python_modules)
    assert dialog.source_edit.text() == "/found/openEMS-Project" and dialog.folder_edit.text() == ""
    dialog.accept()
    assert dialog.result() == 0 and "second folder" in dialog.problem.text() and "first" not in dialog.problem.text()
    dialog.folder_edit.setText("/opt/openEMS/bin")
    dialog.accept()
    assert dialog.result() == 1 and (dialog.source, dialog.folder) == ("/found/openEMS-Project", "/opt/openEMS")


def test_nothing_sends_the_user_to_the_installer_of_gds2palace():
    texts = [value for name, value in vars(solver_check).items() if name.isupper() and isinstance(value, str)]
    assert len(texts) > 5 and not any("gds2palace" in text for text in texts)


def test_a_solver_that_is_there_already_can_be_named(app):
    """MoM 2.5D: the second button asks where the solver is, and the check goes on with it"""
    missing = ["-c", "print('solver is not ready: nothing stored'); raise SystemExit(2)"]
    asked = []

    def existing():
        asked.append(True)
        return answers.pop(0)

    def make():
        return dialog_for(missing, solver="solver", missing_mark="solver is not ready", missing_text="No solver.",
                          install=lambda: None, install_text="Install solver", existing=existing,
                          existing_text="Use an Existing solver...", other_mark="not the tested one",
                          other_text="Not the tested version. It stays.", other_install=False)
    # Cancel in the file window, then a place without the solver, then Check Again
    answers = [None, (sys.executable, missing)]
    dialog = make()
    try:
        wait(dialog)
        assert dialog.existing_button.isVisibleTo(dialog) and dialog.existing_button.text() == "Use an Existing solver..."
        assert dialog.install_button.isVisibleTo(dialog)
        dialog.existing_button.click()
        assert asked == [True] and dialog.existing_button.isVisibleTo(dialog), "Cancel changes nothing"
        dialog.existing_button.click()
        wait(dialog)
        assert dialog.status.text() == "solver was not found there: see the output above."
        assert not dialog.existing_button.isVisibleTo(dialog) and dialog.again_button.isVisibleTo(dialog)
        dialog.again_button.click()
        wait(dialog)
        assert dialog.status.text() == "No solver." and dialog.existing_button.isVisibleTo(dialog)
    finally:
        dialog.close()
    # the solver is there: ready, or named as another version than the tested one
    for said, status in (("solver is ready.", "solver is ready."),
                         ("WARNING: not the tested one", "Not the tested version. It stays.")):
        answers = [(sys.executable, ["-c", f"print('{said}')"])]
        dialog = make()
        try:
            wait(dialog)
            dialog.existing_button.click()
            wait(dialog)
            assert dialog.status.text() == status
            assert not dialog.existing_button.isVisibleTo(dialog) and not dialog.install_button.isVisibleTo(dialog)
        finally:
            dialog.close()
    # a solver without that: no second button
    dialog = dialog_for(missing, solver="solver", missing_mark="solver is not ready", missing_text="No solver.")
    try:
        wait(dialog)
        assert not dialog.existing_button.isVisibleTo(dialog)
    finally:
        dialog.close()


def test_the_texts_say_what_to_do_with_a_solver_that_is_installed_already():
    for text in (solver_check.PALACE_MISSING_WINDOWS, solver_check.PALACE_MISSING_LINUX):
        assert text.endswith("If Palace is installed already, the output above says how setupSim finds it.")
    assert solver_check.ELMER_MISSING.endswith("If Elmer is installed already, the output above says how setupSim "
                                               "finds it.")
    assert "choose its folder with the button below" in solver_check.OPENEMS_MISSING_WINDOWS
    assert '"Use an Existing {solver}..."' in solver_check.OWN_ENVIRONMENT_MISSING


def test_no_elmer_names_the_elmer_installer_without_a_button(app):
    dialog = dialog_for(NO_ELMER, solver="Elmer", missing_mark=solver_check.NO_ELMER,
                        missing_text=solver_check.ELMER_MISSING)
    try:
        wait(dialog)
        assert not dialog.install_button.isVisibleTo(dialog)
        assert "elmerfem.org" in dialog.status.text() and "ELMER_HOME" in dialog.status.text()
    finally:
        dialog.close()


def test_elmer_ready(app):
    dialog = dialog_for(["-c", "print('Elmer 26.2 is ready for thermal and EM models')"], solver="Elmer",
                        missing_mark=solver_check.NO_ELMER, missing_text=solver_check.ELMER_MISSING)
    try:
        wait(dialog)
        assert dialog.status.text() == "Elmer is ready."
    finally:
        dialog.close()


def test_other_check_errors_offer_no_install(app):
    dialog = dialog_for(["-c", "print('ERROR: the smoke test model was not found'); raise SystemExit(2)"],
                        missing_text=solver_check.PALACE_MISSING_LINUX, install=lambda: None)
    try:
        wait(dialog)
        assert not dialog.install_button.isVisibleTo(dialog)
    finally:
        dialog.close()


# ---------- the menu entries ----------

def open_main_window(monkeypatch, module_name):
    module = __import__(module_name, fromlist=["MainWindow"])
    monkeypatch.setattr(module, "get_preference", lambda app_name, key, default=None: default)
    module.saved_values.clear()
    return module.MainWindow()


def close_main_window(w):
    if getattr(w, "solver_check_window", None) is not None:
        w.solver_check_window.close()
    w._script_dirty = False
    w._config_baseline = None
    w.close()


@pytest.fixture
def window(monkeypatch, app):
    w = open_main_window(monkeypatch, "setupsim.setupEM")
    yield w
    close_main_window(w)


@pytest.fixture
def thermal_window(monkeypatch, app):
    w = open_main_window(monkeypatch, "setupsim.setupThermal")
    yield w
    close_main_window(w)


def fake_check(monkeypatch):
    called = []

    def fake_command(script, testdata, wsl, extra=()):
        called.append((script, testdata, wsl, tuple(extra)))
        return sys.executable, ["-c", "print('check stand-in')"]
    monkeypatch.setattr(solver_check, "check_command", fake_command)
    return called


def test_setupem_simulator_menu_has_one_check_entry(window):
    texts = [a.text() for a in window.simulator_menu.actions()]
    assert [t for t in texts if "Install" in t] == ["Check Palace Installation..."]


def test_check_follows_the_selected_solver(monkeypatch, window):
    if not NEW_GDS2PALACE:
        pytest.skip("the installed gds2palace is older than 0.13.2")
    called = fake_check(monkeypatch)
    window.check_solver_action.trigger()
    wait(window.solver_check_window)
    script, testdata, wsl, extra = called[-1]
    assert script.endswith("check_palace.py") and testdata.endswith("palace_smoke") and wsl == (os.name == "nt")
    assert window.solver_check_window.windowTitle() == "Check Palace Installation"
    assert window.solver_check_window.status.text() == "Palace is ready."

    window.setElmerMode()
    window.check_solver_action.trigger()
    wait(window.solver_check_window)
    script, testdata, wsl, extra = called[-1]
    assert script.endswith("check_elmer.py") and testdata.endswith("elmer_smoke") and not wsl and extra == ()
    assert window.solver_check_window.windowTitle() == "Check Elmer Installation"
    assert window.solver_check_window.status.text() == "Elmer is ready."


def test_setupthermal_checks_the_thermal_model_only(monkeypatch, thermal_window):
    if not NEW_GDS2PALACE:
        pytest.skip("the installed gds2palace is older than 0.13.2")
    called = fake_check(monkeypatch)
    thermal_window.check_elmer_action.trigger()
    wait(thermal_window.solver_check_window)
    script, testdata, wsl, extra = called[-1]
    assert script.endswith("check_elmer.py") and not wsl and extra == ("--thermal-only",)


def test_check_says_which_program_is_missing(monkeypatch, window):
    shown = []
    monkeypatch.setattr(solver_check, "find_script", lambda name, package_dir=None: None)
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda parent, title, text, *a: shown.append(text)))
    assert window.check_solver_installation("Elmer") is None
    assert "check_elmer" in shown[0] and "Install gds2sim again" in shown[0] and "pip install" not in shown[0]


def test_install_confirmation_returns_the_command_and_puts_run_palace_on_path(monkeypatch, window):
    asked, started = [], []
    monkeypatch.setattr(solver_check, "find_script", lambda name, package_dir=None: f"/v/{name}.py")
    monkeypatch.setattr(solver_check, "install_in_own_window", started.append)
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda parent, title, text, *a: asked.append(text) or QMessageBox.Yes))
    monkeypatch.setenv("PATH", "")
    if os.name == "nt":
        assert window._confirm_palace_install() == solver_check.PALACE_IN_OTHER_WINDOW
        assert started == ["/v/setup_palace.py"] and "WSL" in asked[0] and "Linux password" in asked[0]
        assert os.environ["PATH"] == "", "run_palace is in WSL"
    else:
        assert window._confirm_palace_install() == (sys.executable, ["-u", "/v/setup_palace.py"])
        assert not started and "palace-solver" in asked[0] and solver_check.default_bin_dir() in asked[0]
        assert solver_check.default_bin_dir() in os.environ["PATH"].split(os.pathsep)


def test_install_declined(monkeypatch, window):
    monkeypatch.setattr(solver_check, "find_script", lambda name, package_dir=None: "/v/install_palace.py")
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda parent, title, text, *a: QMessageBox.No))
    assert window._confirm_palace_install() is None
