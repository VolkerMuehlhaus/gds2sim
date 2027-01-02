# Errors and warnings in the log of the Create Model tab (log_marks.py): which line is what, the count below the log
# (a traceback counts once), the red band of error lines, F8 / Shift+F8, and a cleared log.
#
# Run from the folder gui:   python -m pytest tests

import os
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))

from PySide6.QtWidgets import QApplication, QPlainTextEdit  # noqa: E402

from setupsim import log_marks  # noqa: E402
from setupsim.log_marks import ERROR, NOTE, WARNING, LogMarks, classify  # noqa: E402
from test_one_window import program  # noqa: E402,F401


@pytest.mark.parametrize("line, kind", [
    ("ERROR: port 2: layer Metal9 is not in the stackup", ERROR),
    ("Error   : Unable to recover the edge 12", ERROR),                  # gmsh
    ("ERROR:: ElmerSolver: Matrix is singular", ERROR),                    # Elmer
    ("Traceback (most recent call last):", ERROR),
    ("gds2sim.core.messages.ModelError: no port on layer 201", ERROR),
    ("ValueError", ERROR),
    ("\n⚠️ Process error: the program could not be started", ERROR),
    ("--- Process finished with exit code 1 ---", ERROR),
    ("⚠️ The simulation was not started: the model files were not created.", ERROR),
    ("[Error] Traceback (most recent call last):", ERROR),
    ("[Error] something on the error output", ERROR),
    ("WARNING: Start frequency changed from DC to  0.01  GHz!", WARNING),
    ("[WARNING] The absorbing cells of the PML boundary reach into the layout", WARNING),      # openEMS models
    ("[ERROR] No port found", ERROR),
    ("Warning : 3 elements remain invalid in surface 12", WARNING),       # gmsh
    ("WARNING:: CheckTimer: Requesting time", WARNING),                     # Elmer
    ("  Iteration 12 did NOT converge", WARNING),                           # Palace
    ("⚠️ Not written into the script:", WARNING),
    ("⚠ No model ticked in the list above.", WARNING),
    ("[Error] Warning : 3 elements remain invalid", WARNING),               # error output, but a warning
    ("Warning : 11 ill-shaped tets are still in the mesh", None),          # normal with thin layers, gds2sim checks
    ("[Error] Warning : 1 ill-shaped tets are still in the mesh", None),
    ("C:\\x.py:12: UserWarning: deprecated", WARNING),                    # a Python warning names the file first
    ("UserWarning: deprecated", WARNING),
    ("Final validity check: WARNING - 2 polygon(s) could not be auto-repaired", WARNING),     # Simplify GDS
    ("cell : COULD NOT AUTO-REPAIR invalid polygon # 3", WARNING),
    ("Final validity check: no invalid polygons found", None),
    ("Note: GDS layer 8 (Metal1): read 8/0", NOTE),
    ("--- Process finished with exit code 0 ---", None),
    ("Info    : Meshing 3D...", None),
    ("Info    : Optimizing mesh (error estimate 0.3)", None),
    ("Error estimate (global): 1.2e-3", None),
    ("The error of the last step is small", None),
    ("", None)])
def test_which_line_is_what(line, kind):
    assert classify(line.strip("\n")) == kind


def log():
    QApplication.instance() or QApplication([])
    edit = QPlainTextEdit()
    edit.setReadOnly(True)
    return edit, LogMarks(edit)


def test_count_and_going_there():
    edit, marks = log()
    bar = marks.bar()
    marks.scan()
    assert marks.count_text() == "" and bar.isHidden()
    for line in ("Info    : start", "WARNING: one", "Note: n", "ERROR: two", "WARNING: three",
                 "Traceback (most recent call last):", '  File "x.py", line 1', "ValueError: bad", "Info    : end"):
        edit.appendPlainText(line)
    marks.scan()
    assert marks.count_text() == "2 errors, 2 warnings" and not bar.isHidden()     # the traceback once
    assert marks.issues() == [1, 3, 4, 5]
    assert "2 errors" in marks.count_label.text()
    assert marks.first_issue() == 3                     # the first error before the first warning
    assert edit.textCursor().selectedText() == "ERROR: two"
    assert marks.next_issue() == 4 and marks.next_issue() == 5 and marks.next_issue() == 1      # round the end
    assert marks.next_issue(backward=True) == 5
    # the band: the error lines and the last line of the traceback
    banded = sorted(s.cursor.blockNumber() for s in edit.extraSelections())
    assert banded == [3, 5, 7]


def test_new_lines_and_a_cleared_log():
    edit, marks = log()
    marks.bar()
    edit.appendPlainText("WARNING: one")
    marks.scan()
    edit.appendPlainText("ERROR: two")
    marks.scan()
    assert (marks.errors, marks.warnings) == ([1], [0])
    edit.clear()
    edit.appendPlainText("Info: all fine")
    marks.scan()
    assert marks.count_text() == "" and marks.bar().isHidden() and edit.extraSelections() == []
    assert marks.next_issue() is None and marks.first_issue() is None


def test_lines_get_their_colors():
    edit, marks = log()
    edit.appendPlainText("ERROR: two\nWARNING: one\nNote: n\nplain")
    formats = []
    block = edit.document().begin()
    while block.isValid():
        ranges = block.layout().formats()
        formats.append((ranges[0].format.foreground().color().name(), ranges[0].format.fontWeight()) if ranges else None)
        block = block.next()
    light = log_marks.colors(False)
    assert formats[0][0] == light[ERROR][0] and formats[0][1] > 500
    assert formats[1][0] == light[WARNING][0] and formats[1][1] > 500
    assert formats[2][0] == light[NOTE][0] and formats[2][1] < 600
    assert formats[3] is None


def test_dark_colors_are_lighter():
    from PySide6.QtGui import QColor
    for kind in (ERROR, WARNING, NOTE):
        assert QColor(log_marks.colors(True)[kind][0]).lightness() > QColor(log_marks.colors(False)[kind][0]).lightness()


def test_the_window_has_it(program):  # noqa: F811
    window = program()
    tab = window.create_model_tab
    assert isinstance(tab.log_marks, LogMarks) and tab.log_marks.edit is tab.log_area
    tab.log_area.appendPlainText("WARNING: Start frequency changed from DC to  0.01  GHz!")
    tab.log_marks.scan()
    assert tab.log_marks.count_text() == "1 warning"


def test_the_simplify_dialog_has_it(program):  # noqa: F811
    from setupsim.simplify_gds import SimplifyGdsDialog
    dialog = SimplifyGdsDialog(program())
    assert isinstance(dialog.log_marks, LogMarks) and dialog.log_marks.edit is dialog.log_area
    dialog.log_area.setPlainText("Running ...")
    dialog.log_area.setPlainText("Final validity check: WARNING - 2 polygon(s) could not be auto-repaired\n"
                                 "  cell polygon #3 layer 134: self-intersection")
    dialog.log_marks.scan()
    assert dialog.log_marks.count_text() == "1 warning" and not dialog.log_marks.bar().isHidden()
    dialog.close()
