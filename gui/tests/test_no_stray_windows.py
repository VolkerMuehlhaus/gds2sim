# A widget that is made visible before it has a parent is a window of its own for a moment. On Linux, the GNOME desktop
# then waits for that window with the busy cursor for 15 s, although the program is ready.
#
# Run from the folder gui:   python -m pytest tests

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QObject  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QMainWindow, QMenu, QWidget  # noqa: E402

from setupsim import one_window, simulator_choice  # noqa: E402
from test_one_window import program  # noqa: E402,F401


class ShownWindows(QObject):
    """Collects the widgets that are shown as a window and are not made to be one"""
    def __init__(self):
        super().__init__()
        self.strays = []

    def eventFilter(self, watched, event):
        if (event.type() == QEvent.Show and isinstance(watched, QWidget) and watched.isWindow()
                and not isinstance(watched, (QMainWindow, QDialog, QMenu))):
            self.strays.append(f"{type(watched).__name__} {getattr(watched, 'text', str)()!r}")
        return False


@pytest.fixture
def shown():
    app = QApplication.instance() or QApplication([])
    windows = ShownWindows()
    app.installEventFilter(windows)
    yield windows
    app.removeEventFilter(windows)


def test_no_part_of_the_window_appears_as_its_own_window(program, shown):  # noqa: F811
    window = program()
    assert shown.strays == []
    first = window.simulator.name
    others = [name for names in simulator_choice.OFFERED.values() for name in names if name != first]
    for name in others + [first]:
        window.choose_simulator(name)
        window = one_window.current(window)
        assert window.simulator.name == name
        assert shown.strays == [], name
