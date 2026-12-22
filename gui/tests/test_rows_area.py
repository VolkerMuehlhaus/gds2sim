# The Mesh tab on a low screen: the boxes scroll, "Show advanced settings" stays at the top, and the mouse wheel over a
# list scrolls the tab and doesn't change the setting.
#
# Run from the folder gui:   python -m pytest tests

import os
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))

from PySide6.QtCore import QPoint, QPointF  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QComboBox, QMessageBox, QTabWidget  # noqa: E402

from setupsim import simulator_choice  # noqa: E402
from setupsim.start_values import StartValuesTab  # noqa: E402
from test_one_window import program  # noqa: E402,F401

SIMULATORS = [name for names in simulator_choice.OFFERED.values() for name in names]


def low_window(program, simulator, height=640):  # noqa: F811
    """A window of a laptop with a small screen, with the Mesh tab in front and all settings shown."""
    window = program("--simulator", simulator)
    tab = window.mesh_tab
    if hasattr(tab, "show_advanced_check"):
        tab.show_advanced_check.setChecked(True)
    window.show()
    window.findChild(QTabWidget).setCurrentWidget(tab)
    window.resize(window.width(), height)
    QApplication.processEvents()
    return window, tab


def in_view(tab, widget):
    area = tab.rows_area.viewport()
    place = widget.mapTo(area, QPoint(0, 0))
    return 0 <= place.y() and place.y() + widget.height() <= area.height()


def wheel(widget):
    """Turn the mouse wheel down over a widget that is in view, through the window, as the mouse does it: Qt passes
    only such an event on to the scroll area."""
    window = widget.window()
    place = widget.mapTo(window, widget.rect().center())
    QTest.wheelEvent(window.windowHandle(), QPointF(place), QPoint(0, -120))
    QApplication.processEvents()


@pytest.mark.parametrize("simulator", SIMULATORS)
def test_the_rows_do_not_set_the_height_of_the_window(program, simulator):  # noqa: F811
    window, tab = low_window(program, simulator)
    # as low as asked for, or as low as the other tabs allow (larger fonts on some systems)
    assert window.height() == max(640, window.minimumSizeHint().height())
    assert tab.minimumSizeHint().height() < 200
    # every row can be reached
    for field in tab.form.fields.values():
        tab.rows_area.show_widget(field.widget)
        assert in_view(tab, field.widget), field.setting.key
    tab.rows_area.show_widget(tab.margins_edit)
    assert in_view(tab, tab.margins_edit)


def test_advanced_stays_at_the_top(program):  # noqa: F811
    window, tab = low_window(program, "palace")
    bar = tab.rows_area.verticalScrollBar()
    assert bar.maximum() > 0
    before = tab.show_advanced_check.mapTo(window, QPoint(0, 0))
    bar.setValue(bar.maximum())
    QApplication.processEvents()
    assert tab.show_advanced_check.mapTo(window, QPoint(0, 0)) == before
    assert in_view(tab, tab.airaround_edit) and not in_view(tab, tab.conductor_model_box)


@pytest.mark.parametrize("simulator", SIMULATORS)
def test_the_wheel_changes_no_setting(program, simulator):  # noqa: F811
    window, tab = low_window(program, simulator)
    lists = tab.rows_area.findChildren(QComboBox)
    assert lists
    chosen = [box.currentIndex() for box in lists]
    for box in lists:
        tab.rows_area.show_widget(box)
        wheel(box)
    assert [box.currentIndex() for box in lists] == chosen


def test_the_wheel_over_a_list_scrolls(program):  # noqa: F811
    window, tab = low_window(program, "palace")
    bar = tab.rows_area.verticalScrollBar()
    assert bar.value() == 0
    wheel(tab.conductor_model_box)
    assert bar.value() > 0


def test_the_wheel_changes_no_start_value(program):  # noqa: F811
    window = program("--simulator", "palace")
    start_values = StartValuesTab(window.APP_NAME, window.simulator)
    start_values.resize(800, 400)
    start_values.show()
    for box in start_values.findChildren(QComboBox):
        start_values.ensureWidgetVisible(box)
        QApplication.processEvents()
        chosen = box.currentIndex()
        wheel(box)
        assert box.currentIndex() == chosen


def test_a_wrong_value_is_scrolled_into_view(program, monkeypatch):  # noqa: F811
    window, tab = low_window(program, "palace")
    bar = tab.rows_area.verticalScrollBar()
    bar.setValue(bar.maximum())
    seen = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *_: seen.append(in_view(tab, tab.refinement_edit)))
    tab.refinement_edit.setText("-1")
    assert not tab.save_values()
    assert seen == [True]
