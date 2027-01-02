# The steps of the Create Model tab on a rail next to the log (step_rail.py): preview, mesh, simulation, results.
# Each step shows where it stands, also for a model that was simulated before and is opened later; Stop takes the
# place of the button of the step that is going on; the rail folds. The log never breaks a line of a solver
# (log_area.py). The plans here are small Python programs, not solvers.
#
# Run from the folder gui:   python -m pytest tests

import os
import sys
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))

from PySide6.QtWidgets import QApplication, QMessageBox, QPlainTextEdit  # noqa: E402

from gds2sim import run  # noqa: E402
from setupsim import log_area, step_rail  # noqa: E402
from setupsim.step_rail import DONE, FAILED, IDLE, NEXT, RUNNING, WAITING  # noqa: E402

TOUCHSTONE = "# GHz S MA R 50\n1 0.1 0\n"


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def open_window(monkeypatch, folder, module_name="setupEM"):
    import importlib
    module = importlib.import_module("setupsim." + module_name)
    monkeypatch.setattr(module, "get_preference", lambda app_name, key, default=None: default)
    from setupsim import setup_common
    monkeypatch.setattr(setup_common, "get_preference", lambda app_name, key, default=None: default)
    monkeypatch.setattr(setup_common, "set_preference", lambda app_name, key, value: None)
    module.saved_values.clear()
    w = module.MainWindow()
    w.saved_values["sim_path"], w.saved_values["model_basename"] = str(folder).replace("\\", "/"), "m"
    w.create_model_tab.refresh_steps(reread=True)
    return w


def close(w):
    tab = w.create_model_tab
    if tab.runner.going():
        tab.runner.stop()
        wait(tab)
    w._script_dirty = False
    w._config_baseline = None
    w.close()


@pytest.fixture
def window(monkeypatch, app, tmp_path):
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: QMessageBox.Ok))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: QMessageBox.Ok))
    w = open_window(monkeypatch, tmp_path)
    yield w
    close(w)


def model(window, code=None):
    """The folder of the window's model, with a run plan of one small program as a build leaves it"""
    folder = os.path.join(window.saved_values["sim_path"], window.simulator.model_folder, "m_data")
    os.makedirs(folder, exist_ok=True)
    if code is not None:
        run.write_plan(folder, [run.Step("Solver", "python", ("-c", code), folder)], window.simulator.name)
    window.create_model_tab.refresh_steps(reread=True)
    return folder


def wait(tab, timeout=60):
    end = time.monotonic() + timeout
    while tab.runner.going() and time.monotonic() < end:
        QApplication.processEvents()
        tab.runner.poll()
        time.sleep(0.05)
    QApplication.processEvents()
    assert not tab.runner.going(), tab.log_area.toPlainText()


def marks(tab):
    return [step.mark.state for step in tab.steps.steps.values()]


def kind(button):
    return button.property("kind")


WRITES_RESULT = "open('m.s2p', 'w').write(%r); print('solved')" % TOUCHSTONE


# ----------------------------------------------------------------------------------------- where the steps stand

def test_a_new_model_has_nothing_yet(window):
    tab = window.create_model_tab
    assert list(tab.steps.steps) == ["preview", "mesh", "simulation", "results"]
    assert marks(tab) == [IDLE, NEXT, IDLE, WAITING]
    assert tab.mesh_step.status_label.text() == "Not created"
    assert tab.simulation_step.status_label.text() == "Not started"
    # the next thing to do has the blue button
    assert kind(tab.create_model_btn) == "primary" and kind(tab.create_run_btn) == "plain"
    # S-parameters can always be viewed (other models, files to compare); the others need results of this model
    assert tab.view_results_btn.isEnabled()
    assert not tab.model_fit_btn.isEnabled() and not tab.run_log_btn.isEnabled()
    assert tab.kill_btn.isHidden() and not tab.create_run_btn.isHidden()


def test_a_created_model_is_ready_to_start(window):
    tab = window.create_model_tab
    model(window, "print('solved')")
    assert marks(tab) == [IDLE, DONE, NEXT, WAITING]
    assert tab.mesh_step.status_label.text().startswith("Created ")
    assert kind(tab.create_run_btn) == "primary" and kind(tab.create_model_btn) == "plain"


def test_a_simulator_without_a_mesh_step_starts_right_away(window):
    tab = window.create_model_tab
    window.set_simulator("openems")
    assert tab.mesh_step.title_label.text() == "Model files"
    assert kind(tab.create_run_btn) == "primary", "Start creates the files first"
    window.set_simulator("palace")
    assert tab.mesh_step.title_label.text() == "Mesh" and kind(tab.create_model_btn) == "primary"


def test_a_run_from_start_to_results(window):
    tab = window.create_model_tab
    model(window, "import time; time.sleep(1.5); " + WRITES_RESULT)
    tab.start_simulation()
    assert tab.runner.going()
    # Stop is where Start was
    assert marks(tab)[2] == RUNNING and tab.steps.running() == "simulation"
    assert tab.create_run_btn.isHidden() and not tab.kill_btn.isHidden()
    assert tab.kill_btn.parentWidget() is tab.simulation_step.content
    assert tab.view_results_btn.isEnabled(), "the result viewer shows what is solved so far"
    end = time.monotonic() + 20
    while "Running for" not in tab.simulation_step.status_label.text() and time.monotonic() < end:
        QApplication.processEvents()
        tab.runner.poll()
        time.sleep(0.05)
    assert "Running for 0:0" in tab.simulation_step.status_label.text()
    wait(tab)
    assert marks(tab) == [IDLE, DONE, DONE, NEXT]
    status = tab.simulation_step.status_label.text()
    assert status.startswith("Finished ") and " s" in status.splitlines()[1]
    assert tab.kill_btn.isHidden() and not tab.create_run_btn.isHidden()
    # the results are the next thing to look at
    assert kind(tab.view_results_btn) == "primary" and kind(tab.create_run_btn) == "plain"
    assert tab.model_fit_btn.isEnabled() and tab.run_log_btn.isEnabled()


def test_a_model_that_was_simulated_before_shows_its_run(window, monkeypatch, tmp_path):
    tab = window.create_model_tab
    model(window, WRITES_RESULT)
    tab.start_simulation()
    wait(tab)
    # another window, later: what the folder of the model holds
    other = open_window(monkeypatch, tmp_path)
    try:
        later = other.create_model_tab
        assert later.log_area.toPlainText() == ""
        assert marks(later) == [IDLE, DONE, DONE, NEXT]
        assert later.simulation_step.status_label.text().startswith("Finished ")
        assert kind(later.view_results_btn) == "primary" and later.model_fit_btn.isEnabled()
        # its log again, on request: opening a model writes its own messages into the log
        assert later.run_log_btn.isEnabled()
        later.run_log_btn.click()
        text = later.log_area.toPlainText()
        assert text.startswith("Log of the last simulation of m (finished ") and "solved" in text
    finally:
        close(other)


def test_model_files_that_are_newer_than_the_run_are_not_simulated_yet(window):
    tab = window.create_model_tab
    folder = model(window, WRITES_RESULT)
    tab.start_simulation()
    wait(tab)
    assert marks(tab)[2] == DONE
    plan = os.path.join(folder, run.plan.PLAN_FILE)
    os.utime(plan, (time.time() + 60, time.time() + 60))        # Create Mesh after the run
    tab.refresh_steps(reread=True)
    assert marks(tab) == [IDLE, DONE, NEXT, IDLE]
    assert tab.simulation_step.status_label.text() == "Not started"
    assert kind(tab.create_run_btn) == "primary"
    assert tab.model_fit_btn.isEnabled(), "the old result is still there, until Start asks about it"


def test_results_without_a_run_record_are_shown(window):
    """A model that another program or an earlier version simulated: results in its folder, no record of a run"""
    tab = window.create_model_tab
    folder = model(window)
    with open(os.path.join(folder, "m.s2p"), "w") as f:
        f.write(TOUCHSTONE)
    tab.refresh_steps(reread=True)
    assert marks(tab) == [IDLE, IDLE, DONE, NEXT]
    assert tab.simulation_step.status_label.text().startswith("Results of ")
    assert tab.mesh_step.status_label.text() == "Create again before a new simulation"
    assert tab.status_text().startswith("Simulation: results of ")
    assert kind(tab.view_results_btn) == "primary" and tab.model_fit_btn.isEnabled()
    assert not tab.run_log_btn.isEnabled(), "no log in the folder"
    # the mesh was created again since: these results are older than the model
    run.write_plan(folder, [run.Step("Solver", "python", ("-c", "pass"), folder)], window.simulator.name)
    plan = os.path.join(folder, run.plan.PLAN_FILE)
    os.utime(plan, (time.time() + 60, time.time() + 60))
    tab.refresh_steps(reread=True)
    assert marks(tab) == [IDLE, DONE, NEXT, IDLE]
    assert tab.simulation_step.status_label.text() == "Not started"


def test_settings_that_changed_since_the_model_was_created(window):
    """Create keeps a checksum of its settings in the folder of the model. Other settings in the tabs: the mesh is
    to be created again, and the results are those of the settings before."""
    from PySide6.QtCore import QProcess
    tab = window.create_model_tab
    folder = model(window, WRITES_RESULT)
    # Create has ended well
    tab._settings_key_at_create = (folder, tab._settings_key())
    assert os.path.samefile(tab.model_folder(), folder), "reading the tabs keeps the model"
    tab._process_purpose, tab._previewing = "create_mesh", False
    tab.on_finished(0, QProcess.NormalExit)
    assert os.path.isfile(os.path.join(folder, "gds2sim_run", "settings.key"))
    tab.start_simulation()
    wait(tab)
    tab.look_for_changed_settings()
    assert marks(tab) == [IDLE, DONE, DONE, NEXT]

    field = window.mesh_tab.refinement_edit
    before = field.text()
    field.setText("7.5")
    tab.look_for_changed_settings()         # as when the tab is shown again
    assert marks(tab) == [IDLE, NEXT, IDLE, IDLE]
    assert tab.mesh_step.status_label.text().endswith("Settings changed since")
    assert tab.simulation_step.status_label.text().endswith("with the earlier settings")
    assert kind(tab.create_model_btn) == "primary" and kind(tab.view_results_btn) == "plain"
    assert tab.view_results_btn.isEnabled() and tab.model_fit_btn.isEnabled(), "the results are still there"

    field.setText(before)
    tab.look_for_changed_settings()
    assert marks(tab) == [IDLE, DONE, DONE, NEXT]

    # model files that a script or the command line built later: their settings are taken to be the ones that the
    # window has when it sees them first
    field.setText("7.5")
    plan = os.path.join(folder, run.plan.PLAN_FILE)
    os.utime(plan, (time.time() + 60, time.time() + 60))
    tab.look_for_changed_settings()
    assert not tab.mesh_step.status_label.text().endswith("Settings changed since")
    field.setText("8")
    tab.look_for_changed_settings()
    assert tab.mesh_step.status_label.text().endswith("Settings changed since")


def test_settings_that_changed_since_a_model_of_another_program_was_opened(window):
    """Results of setupEM or a script: no checksum in the folder. The settings of the window when it first sees the
    model count as those of the results."""
    tab = window.create_model_tab
    folder = model(window)
    with open(os.path.join(folder, "m.s2p"), "w") as f:
        f.write(TOUCHSTONE)
    tab.look_for_changed_settings()
    assert marks(tab) == [IDLE, IDLE, DONE, NEXT]
    field = window.mesh_tab.refinement_edit
    before = field.text()
    field.setText("7.5")
    tab.look_for_changed_settings()
    assert marks(tab) == [IDLE, NEXT, IDLE, IDLE]
    assert tab.mesh_step.status_label.text() == "Settings changed since the simulation"
    assert tab.simulation_step.status_label.text().endswith("with the earlier settings")
    assert kind(tab.create_model_btn) == "primary" and tab.model_fit_btn.isEnabled()
    field.setText(before)
    tab.look_for_changed_settings()
    assert marks(tab) == [IDLE, IDLE, DONE, NEXT]


def test_a_run_that_failed(window):
    tab = window.create_model_tab
    model(window, "import sys; sys.exit(3)")
    tab.start_simulation()
    wait(tab)
    assert marks(tab) == [IDLE, DONE, FAILED, WAITING]
    assert tab.simulation_step.status_label.text().startswith("Failed ")
    assert kind(tab.create_run_btn) == "primary"


def test_stop_ends_the_run(window):
    tab = window.create_model_tab
    model(window, "import time; time.sleep(60)")
    tab.start_simulation()
    assert not tab.kill_btn.isHidden()
    tab.kill_btn.click()
    wait(tab)
    assert tab.simulation_step.status_label.text().startswith("Stopped ")
    assert tab.kill_btn.isHidden() and not tab.create_run_btn.isHidden()


@pytest.mark.parametrize("step, previewing", [("preview", True), ("mesh", False)])
def test_stop_is_in_the_step_that_is_going_on(window, monkeypatch, step, previewing):
    tab = window.create_model_tab
    monkeypatch.setattr(tab, "_running_step", lambda: step)
    tab.refresh_steps()
    going = tab.steps.steps[step]
    assert going.mark.state == RUNNING and tab.kill_btn.parentWidget() is going.content
    assert going.action.isHidden() and not tab.kill_btn.isHidden()
    others = [s for name, s in tab.steps.steps.items() if name != step and s.action is not None]
    assert others and not any(s.action.isHidden() for s in others)
    assert kind(tab.create_model_btn) == kind(tab.create_run_btn) == "plain", "nothing else to start meanwhile"


@pytest.mark.parametrize("points", [7, 9, 11, 14, 17.5])
def test_no_title_or_button_is_cut_off(app, points):
    """The fonts of a Linux desktop are wider than those of Windows: "Simulation" and "Create" were cut off."""
    from PySide6.QtWidgets import QPushButton
    before = app.font()
    font = app.font()
    font.setPointSizeF(points)
    app.setFont(font)
    try:
        rail = step_rail.StepRail()
        buttons = []
        for key, title, text in (("mesh", "Model file", "Create"), ("simulation", "Simulation", "Start")):
            buttons.append(QPushButton(text))
            rail.add_step(key, title).set_action(buttons[-1], "play")
        log = QPushButton("Log of the last run")
        rail.add_step("results", "Results").add_to_list(log, "log")
        stop = QPushButton("Stop")
        rail.set_stop_button(stop)
        rail.show()
        widths = set()
        for running in (None, "mesh", "simulation", None):
            for bold in (None, *buttons, log):
                for button in (*buttons, log):
                    step_rail.dress(button, kind="primary" if button is bold else "plain")
                rail.set_running(running)
                for _ in range(3):
                    QApplication.processEvents()
                widths.add(rail.width())
                texts = [step.title_label for step in rail.steps.values()] + [*buttons, log, stop]
                assert [w.text() for w in texts if w.isVisible() and w.width() < w.sizeHint().width()] == []
        assert len(widths) == 1 and widths.pop() >= step_rail.WIDTH, "the log beside it stays where it is"
        rail.set_folded(True)
        assert rail.maximumWidth() == step_rail.FOLDED_WIDTH
    finally:
        app.setFont(before)


def test_a_button_needs_the_same_width_when_it_is_bold(app):
    """Measured in another way than Qt does, it was a pixel more or less with many fonts of Linux."""
    from PySide6.QtWidgets import QPushButton
    before = app.font()
    try:
        for half_points in range(14, 40):
            font = app.font()
            font.setPointSizeF(half_points / 2)
            app.setFont(font)
            rail, button = step_rail.StepRail(), QPushButton("Start")
            rail.add_step("simulation", "Simulation").set_action(button, "play")
            rail.show()
            widths = set()
            for kind in ("plain", "primary"):
                step_rail.dress(button, kind=kind)
                QApplication.processEvents()
                widths.add(step_rail._bold_width(button))
            assert widths == {button.sizeHint().width()}, half_points / 2
    finally:
        app.setFont(before)


def test_the_rail_folds(window, monkeypatch):
    tab = window.create_model_tab
    rail = tab.steps
    assert not rail.is_folded() and rail.maximumWidth() >= step_rail.WIDTH
    rail.fold_button.click()
    assert rail.is_folded() and rail.maximumWidth() == step_rail.FOLDED_WIDTH
    assert all(step.content.isHidden() for step in rail.steps.values())
    assert rail.folded_stop.isHidden(), "nothing is going on"
    assert "Not created" in tab.mesh_step.toolTip(), "the state of a step is its tooltip"
    monkeypatch.setattr(tab, "_running_step", lambda: "mesh")
    tab.refresh_steps()
    assert not rail.folded_stop.isHidden()
    stopped = []
    monkeypatch.setattr(type(tab), "terminate_run", lambda self: stopped.append(1))
    tab.kill_btn.clicked.disconnect()
    tab.kill_btn.clicked.connect(tab.terminate_run)
    rail.folded_stop.click()
    assert stopped == [1]
    rail.fold_button.click()
    assert not rail.is_folded() and not any(step.content.isHidden() for step in rail.steps.values())


def test_a_thermal_model_has_its_own_results(monkeypatch, app, tmp_path):
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: QMessageBox.Ok))
    w = open_window(monkeypatch, tmp_path, "setupThermal")
    try:
        tab = w.create_model_tab
        texts = [button.text() for button in tab.results_step.list_buttons()]
        assert texts == ["Fields", "Temperatures", "Log of the last run"]
        assert not tab.viewer_btn.isEnabled() and not tab.results_btn.isEnabled()
        assert marks(tab) == [IDLE, NEXT, IDLE, WAITING]
    finally:
        close(w)


def test_a_thermal_model_that_was_simulated_before(monkeypatch, app, tmp_path):
    """Its temperatures come back: from the result files (Temperatures), and below the log of its last run"""
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: QMessageBox.Ok))
    w = open_window(monkeypatch, tmp_path, "setupThermal")
    try:
        tab = w.create_model_tab
        folder = model(w)
        from test_thermal_results import make_result
        make_result(folder)
        with open(os.path.join(folder, "thermal_results.dat"), "w") as f:
            f.write("300.0 310.0\n")
        tab.refresh_steps(reread=True)
        # simulated by another program: results, but no record and no log of a run
        assert marks(tab) == [IDLE, IDLE, DONE, NEXT]
        assert tab.simulation_step.status_label.text().startswith("Results of ")
        assert kind(tab.viewer_btn) == "primary" and tab.results_btn.isEnabled() and not tab.run_log_btn.isEnabled()
        tab.results_btn.click()
        assert "=== Thermal results ===" in tab.log_area.toPlainText()
        # simulated here: the log of the run is kept, and comes back with the results below it
        model(w, "print('solved')")
        tab.start_simulation()
        wait(tab)
        tab.log_area.clear()
        assert tab.run_log_btn.isEnabled()
        tab.run_log_btn.click()
        text = tab.log_area.toPlainText()
        assert text.startswith("Log of the last simulation of m") and "solved" in text
        assert text.index("=== Thermal results ===") > text.index("solved")
    finally:
        close(w)


def test_the_results_of_an_em_model(window):
    tab = window.create_model_tab
    texts = [button.text() for button in tab.results_step.list_buttons()]
    assert texts == ["S-parameters", "Model fit", "Fields", "Log of the last run"]


# ------------------------------------------------------------------------------------------------------ the log

def test_the_log_never_breaks_a_line(window):
    log = window.create_model_tab.log_area
    assert log.lineWrapMode() == QPlainTextEdit.NoWrap


LONG = "It 60/119, excitation 1: f = 3.050e+00 GHz (total elapsed time = 7.62e+00 s) " * 3
SENTENCE = "WARNING: " + "the model has a part that needs a look before it is simulated " * 4


def test_a_long_status_line_does_not_make_the_window_wider(window):
    tab = window.create_model_tab
    before = tab.minimumSizeHint().width()
    tab.status_line.setText("Running: Palace · frequency sweep from the reduced model · port 1 · frequency 76/119 · "
                            "memory 2.70 of at most 100 GB " * 3)
    QApplication.processEvents()
    assert tab.minimumSizeHint().width() == before


def test_a_message_is_broken_between_words_and_a_solver_line_is_not():
    text = log_area.wrapped(SENTENCE.strip(), 80)
    lines = text.split(log_area.LINE_BREAK)
    assert len(lines) > 2 and all(len(line) <= 80 for line in lines)
    assert " ".join(lines) == SENTENCE.strip(), "nothing lost"
    # a table and a file name stay as they are
    table = "Layer       Thickness    Material     " * 4
    path = "m:/designs/" + "folder/" * 30
    assert log_area.wrapped(table, 80) == table and log_area.wrapped(path, 80) == path
    assert log_area.wrapped("short", 80) == "short"


def test_the_shown_log_breaks_messages_only(app):
    log = log_area.LogArea()
    log.resize(500, 300)
    log.appendPlainText(SENTENCE)
    assert log.document().blockCount() == 1 and log_area.LINE_BREAK not in log.document().toRawText()
    log.show()
    QApplication.processEvents()
    QApplication.processEvents()
    # the message that was there before the log was shown is broken now, and stays one paragraph: one warning
    assert log.document().blockCount() == 1 and log_area.LINE_BREAK in log.document().toRawText()
    log.append_output(LONG)
    solver_line = log.document().lastBlock().text()
    assert solver_line == LONG and log_area.LINE_BREAK not in solver_line
    log.appendPlainText(SENTENCE)
    assert log_area.LINE_BREAK in log.document().lastBlock().text()
    log.close()


def test_the_log_follows_when_a_long_line_brings_the_scroll_bar(app):
    """the horizontal scroll bar takes the room of the last line: QPlainTextEdit alone stopped following there"""
    log = log_area.LogArea()
    log.resize(500, 300)
    log.show()
    QApplication.processEvents()
    bar = log.verticalScrollBar()
    for number in range(60):
        log.append_output(f"Info    : line {number}")
    QApplication.processEvents()
    assert bar.value() == bar.maximum() and not log.horizontalScrollBar().isVisible()
    log.append_output(LONG)
    QApplication.processEvents()
    assert log.horizontalScrollBar().isVisible()
    for number in range(5):
        log.append_output(f"Info    : later line {number}")
    QApplication.processEvents()
    assert bar.value() == bar.maximum(), "the last line is in view"
    # after scrolling up, the log stays where the user reads
    bar.setValue(10)
    log.append_output("Info    : one more")
    QApplication.processEvents()
    assert bar.value() == 10
    # back at the end, it follows again
    bar.setValue(bar.maximum())
    log.append_output("Info    : the last one")
    QApplication.processEvents()
    assert bar.value() == bar.maximum()
    log.close()


# ------------------------------------------------------------------------------------------- the list of models

def test_the_list_of_models_has_its_own_look_and_its_ticks_work(window):
    """the rows are drawn by model_rows.py, the same in every style of Qt; a click on the tick box changes the tick,
    a click on the name only selects the row"""
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QTableWidgetItem

    from setupsim import model_rows

    tab = window.create_model_tab
    table = tab.runs_table
    assert isinstance(table.itemDelegate(), model_rows.ModelRow) and tab.runs_group.objectName() == "modelsBox"
    table.setRowCount(2)
    for row, name in enumerate(["temperature = -40", "temperature = 25"]):
        item = QTableWidgetItem(name)
        item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
        item.setCheckState(Qt.Checked)
        table.setItem(row, 0, item)
        table.setItem(row, 1, QTableWidgetItem("meshed"))
    tab.runs_group.setVisible(True)
    table.setVisible(True)
    table.resize(400, 80)
    QApplication.processEvents()
    cell = table.visualItemRect(table.item(1, 0))
    assert cell.height() >= model_rows.BOX + 4, "the row has room for the tick box"
    box = model_rows.ModelRow.box(cell)
    QTest.mouseClick(table.viewport(), Qt.LeftButton, Qt.NoModifier, box.center())
    assert table.item(1, 0).checkState() == Qt.Unchecked and table.item(0, 0).checkState() == Qt.Checked
    QTest.mouseClick(table.viewport(), Qt.LeftButton, Qt.NoModifier, box.center())
    assert table.item(1, 0).checkState() == Qt.Checked
    QTest.mouseClick(table.viewport(), Qt.LeftButton, Qt.NoModifier, QPoint(cell.left() + 120, cell.center().y()))
    assert table.item(1, 0).checkState() == Qt.Checked and table.currentRow() == 1
    # the state at the right has room for its text
    assert table.columnWidth(1) >= table.fontMetrics().horizontalAdvance("meshed") + 2 * model_rows.PAD
