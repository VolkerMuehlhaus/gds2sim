# The engine of openEMS for this computer: the note at the top of the window when one of the engines can be faster than
# the default, and the window that compares them (engine_window.py). openEMS itself is not started here.
#
# Run from the folder gui:   python -m pytest tests

import os
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))

from PySide6.QtWidgets import QApplication, QDialog  # noqa: E402

from gds2sim.simulators.openems import engines  # noqa: E402
from setupsim import engine_window, setup_common, setupEM  # noqa: E402
from test_one_window import program  # noqa: E402,F401

GPU = "NVIDIA GeForce RTX 3060 Laptop GPU"
ALL = engines.Found(("", "cpu", "gpu"), GPU, True)
NO_GPU = engines.Found(("", "cpu"), "", True)
OLD = engines.Found(("",), "", False)
SPEEDS = {"": (208, 34), "cpu": (1081, 654), "gpu": (3481, 2480)}


class Answers:
    """In place of processes: each command is answered when the test says so"""
    def __init__(self):
        self.commands, self.stopped = [], 0

    def __call__(self, command, parent=None):
        answers = self

        class Command(engine_window.QObject):
            done = engine_window.Signal(str)

            def stop(self):
                answers.stopped += 1
                if self in answers.commands:        # else it has answered already
                    answers.commands.remove(self)
        made = Command(parent)
        made.command = command
        self.commands.append(made)
        return made

    def give(self, text):
        self.commands.pop(0).done.emit(text)


@pytest.fixture
def answers(monkeypatch, tmp_path):
    QApplication.instance() or QApplication([])
    monkeypatch.setenv(engines.CHOICE_ENV, str(tmp_path / "openems.json"))
    monkeypatch.setattr(engines, "installed_version", lambda: "0.38")
    monkeypatch.setattr(engines, "graphics_card", lambda: "")
    made = Answers()
    monkeypatch.setattr(engine_window, "Command", made)
    return made


def stored():
    return engines.read_choice()


def look(window, answers, found, monkeypatch):
    """the main window is shown and gets the answer of openEMS"""
    monkeypatch.setattr(engines, "read_probe", lambda text: found)
    window.show()
    assert len(answers.commands) == 1 and "--probe" in answers.commands[0].command
    answers.give("")
    return window


def buttons(window):
    return [b.text() for b in (window.info_bar_button, window.info_bar_button2) if not b.isHidden()]


# ---------------------------------------------------------------- the note in the main window

def test_the_gpu_of_this_computer_is_offered(program, answers, monkeypatch):  # noqa: F811
    window = look(program("--simulator", "openems"), answers, ALL, monkeypatch)
    assert not window.info_bar.isHidden() and GPU in window.info_bar_label.text()
    assert buttons(window) == ["Use GPU", "Compare speed..."] and stored() == {}
    window.info_bar_button.click()
    assert stored() == {"engine": "gpu", "seen": "0.38"}
    assert "run on the GPU now" in window.info_bar_label.text() and buttons(window) == []


def test_closing_the_note_is_an_answer_too(program, answers, monkeypatch):  # noqa: F811
    window = look(program("--simulator", "openems"), answers, ALL, monkeypatch)
    window.findChild(setup_common.QPushButton, "infoBarClose").click()
    assert window.info_bar.isHidden() and stored() == {"seen": "0.38"}
    other = program("--simulator", "openems")
    other.show()
    assert answers.commands == [] and other.info_bar.isHidden()


def test_compare_from_the_note(program, answers, monkeypatch):  # noqa: F811
    window = look(program("--simulator", "openems"), answers, ALL, monkeypatch)
    opened = []
    monkeypatch.setattr(type(window), "choose_engine", lambda self, *a, **k: opened.append((a, k)))
    window.info_bar_button2.click()
    assert opened == [((ALL,), {})] and window.info_bar.isHidden()


def test_a_new_cpu_engine_is_offered_for_comparison(program, answers, monkeypatch):  # noqa: F811
    window = look(program("--simulator", "openems"), answers, NO_GPU, monkeypatch)
    assert "CPU engine" in window.info_bar_label.text() and buttons(window) == ["Compare speed..."]


@pytest.mark.parametrize("found, text", [(OLD, "has no GPU engine"),
                                         (engines.Found(("",), "", True), "Is its driver up to date?")])
def test_a_graphics_card_that_is_not_used(program, answers, monkeypatch, found, text):  # noqa: F811
    monkeypatch.setattr(engines, "graphics_card", lambda: GPU)
    opened = []
    monkeypatch.setattr(setup_common.QDesktopServices, "openUrl", lambda url: opened.append(url.toString()))
    window = look(program("--simulator", "openems"), answers, found, monkeypatch)
    assert text in window.info_bar_label.text() and GPU in window.info_bar_label.text()
    assert buttons(window) == ["How to get it"]
    window.info_bar_button.click()
    assert opened == [engine_window.GPU_GUIDE] and stored() == {"seen": "0.38"}


def test_nothing_to_gain_nothing_to_say(program, answers, monkeypatch):  # noqa: F811
    window = look(program("--simulator", "openems"), answers, OLD, monkeypatch)
    assert window.info_bar.isHidden() and stored() == {"seen": "0.38"}


def test_no_answer_from_openems_is_asked_again_next_time(program, answers, monkeypatch):  # noqa: F811
    window = look(program("--simulator", "openems"), answers, engines.Found(), monkeypatch)
    assert window.info_bar.isHidden() and stored() == {}


def test_only_when_openems_is_chosen_in_a_window_that_is_shown(program, answers, monkeypatch):  # noqa: F811
    window = program()
    window.show()
    assert answers.commands == [], "Palace"
    window.set_simulator("openems")
    assert len(answers.commands) == 1
    window.set_simulator("palace")
    window.set_simulator("openems")
    assert len(answers.commands) == 1, "once"
    hidden = setupEM.MainWindow()
    hidden.set_simulator("openems")
    assert len(answers.commands) == 1


def test_the_note_waits_for_the_bar_and_for_openems(program, answers, monkeypatch):  # noqa: F811
    window = program("--simulator", "openems")
    window.show_info_bar("Something else")
    assert look(window, answers, ALL, monkeypatch)
    assert window.info_bar_label.text() == "Something else"
    window.hide_info_bar()
    window.set_simulator("palace")
    window._refresh_engine_notice()
    assert window.info_bar.isHidden(), "a Palace model"
    window.set_simulator("openems")
    window._refresh_engine_notice()
    assert GPU in window.info_bar_label.text()


# ---------------------------------------------------------------- the window

def speed_text(command):
    engine, size = command[-2].replace("default", ""), command[-1]
    made = {"": "compressed SSE", "cpu": "CPU, cell runs", "gpu": f"GPU, backend: HIP ({GPU})"}[engine]
    speed = SPEEDS[engine][list(engines.SIZES).index(size)]
    return f"Create FDTD engine ({made})\nSpeed: {speed} MCells/s\n"


def test_the_comparison_selects_the_fastest(answers):
    window = engine_window.EngineWindow(None, engines, ALL)
    assert answers.commands == [], "the test starts with its button only"
    window.compare_button.click()
    assert window.engine() == "" and window.compare_button.text() == "Stop"
    while answers.commands:
        answers.give(speed_text(answers.commands[0].command))
    assert [window.fields[key].text() for key in window.fields] == ["208", "34", "1081", "654", "3481", "2480"]
    assert window.engine() == "gpu" and "Fastest here: GPU engine. A rough guide" in window.status.text()
    assert [title.text() for title in window.titles] == ["small model", "large model"]
    assert window.compare_button.text() == engine_window.TEST and "engine" not in stored(), "stored with OK only"
    # what was measured is kept, for the run time estimate of a model
    assert engines.stored_speeds() == {"": {"small": 208.0, "large": 34.0}, "cpu": {"small": 1081.0, "large": 654.0},
                                       "gpu": {"small": 3481.0, "large": 2480.0}}


def test_an_engine_that_fails_is_not_selected(answers):
    window = engine_window.EngineWindow(None, engines, ALL)
    assert answers.commands == [], "the test starts with its button only"
    window.compare_button.click()
    while answers.commands:
        command = answers.commands[0].command
        answers.give("crashed" if command[-2] == "gpu" else speed_text(command))
    assert window.fields["gpu", "small"].text() == "failed" and window.engine() == "cpu"


def test_stop_and_close_end_the_process(answers):
    window = engine_window.EngineWindow(None, engines, ALL)
    assert answers.commands == [], "the test starts with its button only"
    window.compare_button.click()
    window.compare_button.click()
    assert answers.stopped == 1 and answers.commands == [] and window.status.text() == "Stopped."
    assert not any(field.text() for field in window.fields.values())
    window.compare_button.click()
    window.reject()
    assert answers.stopped == 2 and answers.commands == []


def test_the_window_asks_openems_itself_and_shows_the_stored_engine(answers, monkeypatch):
    engines.store(engine="cpu")
    monkeypatch.setattr(engines, "read_probe", lambda text: NO_GPU)
    window = engine_window.EngineWindow(None, engines)
    assert not window.ok_button.isEnabled()
    answers.give("")
    assert window.engine() == "cpu" and window.ok_button.isEnabled() and not window.rows["gpu"].isEnabled()
    assert window.states["gpu"].text() == "no GPU that it can use"


def test_the_stored_engine_no_longer_works(answers):
    engines.store(engine="gpu")
    window = engine_window.EngineWindow(None, engines, OLD)
    assert window.engine() == "" and not window.compare_button.isEnabled()
    assert window.states["gpu"].text() == window.states["cpu"].text() == "not in this openEMS"


def test_ok_stores_the_engine_for_the_computer(program, answers, monkeypatch):  # noqa: F811
    window = program("--simulator", "openems")
    monkeypatch.setattr(engine_window.EngineWindow, "exec",
                        lambda self: (self.rows["cpu"].setChecked(True), QDialog.Accepted)[1])
    window.choose_engine(ALL)
    assert stored() == {"engine": "cpu", "seen": "0.38"}
    monkeypatch.setattr(engine_window.EngineWindow, "exec",
                        lambda self: (self.rows["gpu"].setChecked(True), QDialog.Rejected)[1])
    window.choose_engine(ALL)
    assert stored()["engine"] == "cpu"


def test_closing_the_window_ends_the_question(program, answers, monkeypatch):  # noqa: F811
    """setupSim is closed while openEMS still looks for its engines: it is asked again next time"""
    window = program("--simulator", "openems")
    window.show()
    assert len(answers.commands) == 1
    monkeypatch.setattr(window, "confirm_unsaved_script", lambda: False)        # Cancel: the window stays
    window.close()
    assert answers.stopped == 0 and len(answers.commands) == 1
    monkeypatch.setattr(window, "confirm_unsaved_script", lambda: True)
    window.close()
    assert answers.stopped == 1 and answers.commands == [] and stored().get("seen") != "0.38"


def test_a_process_that_goes_with_its_window_says_nothing(capfd):
    """Qt ends the process when it deletes the window: no Python error on the terminal"""
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtWidgets import QWidget
    QApplication.instance() or QApplication([])
    window, texts = QWidget(), []
    running = engine_window.Command([sys.executable, "-c", "import time; time.sleep(30)"], window)
    running.done.connect(texts.append)
    assert running.process.waitForStarted(10000)
    window.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    assert texts == [] and "Traceback" not in capfd.readouterr().err


def test_a_real_process(qt_wait=10000):
    """Command with Python itself: output and end arrive, also of a program that doesn't exist"""
    from PySide6.QtCore import QEventLoop, QTimer
    QApplication.instance() or QApplication([])
    for command, expected in (([sys.executable, "-c", "print('one'); import sys; sys.exit(3)"], "one"),
                              (["no_such_program_here"], "")):
        loop, texts = QEventLoop(), []
        running = engine_window.Command(command)
        running.done.connect(lambda text: (texts.append(text.strip()), loop.quit()))
        QTimer.singleShot(qt_wait, loop.quit)
        loop.exec()
        assert texts == [expected]
