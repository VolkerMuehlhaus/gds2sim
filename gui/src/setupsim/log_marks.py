########################################################################
#
# Copyright 2025 Volker Muehlhaus and IHP PDK Authors
#
# Licensed under the GNU General Public License, Version 3.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#    https://www.gnu.org/licenses/gpl-3.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
########################################################################

"""Errors and warnings in the log of the Create Model tab, so that they are seen: error lines bold red on a faint red
band, warning lines bold amber, notes muted blue. A count below the log ("1 error, 2 warnings") jumps to the first
one, and F8 / Shift+F8 (or the two arrows) go to the next and the previous.

The log stays plain text: the colors come from a highlighter and a band of the editor, so copying or saving the log
gives the text as it was written. Which line is what goes by how the line starts (classify()), as the programs write
them: setupSim and the model script ("ERROR:", "WARNING:", "[WARNING]", "Note:", a line with the warning sign), gmsh
("Error   :", "Warning :"), Elmer ("ERROR::", "WARNING::"), Palace ("did NOT converge"), Python (a traceback and its last line),
the layout simplifier of Simplify GDS ("...: WARNING - ...", "COULD NOT AUTO-REPAIR").
"""

import re

from PySide6.QtCore import QEvent, QObject, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QKeySequence, QShortcut, QSyntaxHighlighter, QTextCharFormat, QTextCursor, QTextFormat
from PySide6.QtWidgets import QHBoxLayout, QLabel, QTextEdit, QToolButton, QWidget

ERROR, WARNING, NOTE = "error", "warning", "note"

STDERR_PREFIX = "[Error] "      # setup_common.on_stderr() puts it before every line of the process's error output

_ERROR = re.compile(r"(ERROR\b|\[ERROR\]|Error\s*:|Traceback \(most recent call last\)|⚠\ufe0f? ?Process error|--- Process finished "
                    r"with exit code [1-9-]|⚠\ufe0f? ?The simulation was not started: the model files were not created)")
_EXCEPTION = re.compile(r"[A-Za-z_][\w.]*(Error|Exception)(: |$)")        # the last line of a Python traceback
_WARNING = re.compile(r"(WARNING\b|\[WARNING\]|Warning\s*:|\w*Warning: |⚠)")
_NOTE = re.compile(r"Note:")
# gmsh writes this after almost every mesh with thin layers, and there is nothing to do about it: gds2sim checks the
# finished mesh itself (zero_volume_elements() in mesh/gmsh/repair.py) and stops if it is not usable
_NO_WARNING = re.compile(r"Warning\s*:\s*\d+ ill-shaped tets?\b")
# Palace; a Python warning names its file first; the layout simplifier (gds_prepare_for_EM)
_ANYWHERE_WARNING = re.compile(r"did NOT converge|\b\w*Warning: |: WARNING\b|COULD NOT AUTO-REPAIR")

EXPLAINS = "⚠ → "       # setup_common._on_run_line(): what the marked line of the solver above it means
_REPEAT = re.compile(EXPLAINS + r"|⚠ \d+ warning\(s\) in this run:")      # the second: run_warnings_summary()


def classify(line):
    """ERROR, WARNING, NOTE or None for one line of the log."""
    text = line.lstrip()
    if text.startswith(STDERR_PREFIX):
        if _NO_WARNING.match(text[len(STDERR_PREFIX):]):
            return None
        # the error output of the process: a warning or a note there is what it says, anything else counts as error
        return classify(text[len(STDERR_PREFIX):]) or ERROR
    if _ERROR.match(text) or _EXCEPTION.match(text):
        return ERROR
    if _NO_WARNING.match(text):
        return None
    if _WARNING.match(text) or _ANYWHERE_WARNING.search(text):
        return WARNING
    if _NOTE.match(text):
        return NOTE
    return None


def is_marked(line):
    """Is this line of a solver shown as error or warning?"""
    return classify(line) in (ERROR, WARNING)


def is_repeat(line):
    """A line of setupSim about a problem that the log has already: shown as warning, but not counted again."""
    return bool(_REPEAT.match(line.lstrip()))


def is_traceback_end(line):
    """The line with the exception at the end of a Python traceback: shown as error, counted with its traceback."""
    text = line.lstrip()
    if text.startswith(STDERR_PREFIX):
        text = text[len(STDERR_PREFIX):]
    return bool(_EXCEPTION.match(text))


def is_traceback_start(line):
    return "Traceback (most recent call last)" in line


def colors(dark):
    """{kind: (text color, band color or None)} for a light or a dark log"""
    if dark:
        return {ERROR: ("#ff8a80", "#4a2024"), WARNING: ("#ffc266", None), NOTE: ("#8ab4f8", None)}
    return {ERROR: ("#b00020", "#fde7e9"), WARNING: ("#9a5b00", None), NOTE: ("#2f5f8f", None)}


class _Highlighter(QSyntaxHighlighter):
    def __init__(self, document, dark):
        super().__init__(document)
        self.set_dark(dark)

    def set_dark(self, dark):
        self.formats = {}
        for kind, (text, _band) in colors(dark).items():
            f = QTextCharFormat()
            f.setForeground(QColor(text))
            if kind != NOTE:
                f.setFontWeight(QFont.Bold)
            self.formats[kind] = f

    def highlightBlock(self, text):
        kind = classify(text)
        if kind is not None:
            self.setFormat(0, len(text), self.formats[kind])


class LogMarks(QObject):
    """The marks of one log (a QPlainTextEdit). bar() is the row below it with the count and the two arrows; a
    separate widget, so the window can put it next to its status line."""

    counts_changed = Signal(int, int)       # errors, warnings

    SCAN_AFTER = 100        # ms: the lines that came in the meantime are scanned together

    def __init__(self, edit, shortcut_parent=None):
        super().__init__(edit)
        self.edit = edit
        self.highlighter = _Highlighter(edit.document(), self._dark())
        self.errors, self.warnings = [], []     # block numbers, in order; a traceback counts once, at its first line
        self._scanned = 0                       # blocks scanned so far
        self._open_traceback = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(self.SCAN_AFTER)
        self._timer.timeout.connect(self.scan)
        edit.document().contentsChange.connect(self._changed)
        edit.installEventFilter(self)
        self._bar = None
        self._shortcut_parent = shortcut_parent

    # ---------- what is in the log ----------

    def _dark(self):
        return self.edit.palette().base().color().lightness() < 128

    def _changed(self, _position, removed, added):
        # cleared or replaced: start again. removed == added is the highlighter marking a line for new colors
        if removed and removed != added:
            self._reset()
        self._timer.start()

    def _reset(self):
        self.errors, self.warnings, self._scanned, self._open_traceback = [], [], 0, False

    def scan(self):
        """Read the lines that came since the last scan. Called by the timer; tests call it directly."""
        document = self.edit.document()
        count = document.blockCount()
        if count < self._scanned:
            self._reset()
        block = document.findBlockByNumber(self._scanned)
        while block.isValid() and block.blockNumber() < count:
            text = block.text()
            kind = classify(text)
            if kind == ERROR:
                if self._open_traceback and is_traceback_end(text):
                    self._open_traceback = False        # the end of a traceback already counted
                else:
                    self.errors.append(block.blockNumber())
                    self._open_traceback = is_traceback_start(text)
            elif kind == WARNING and not is_repeat(text):
                self.warnings.append(block.blockNumber())
            block = block.next()
        self._scanned = count
        self._show_bands()
        self._show_counts()
        self.counts_changed.emit(len(self.errors), len(self.warnings))

    def _show_bands(self):
        """The red band over the full width of each error line (a highlighter colors only the characters)"""
        band = colors(self._dark())[ERROR][1]
        selections = []
        document = self.edit.document()
        for number in self.errors + self._traceback_ends():
            selection = QTextEdit.ExtraSelection()
            selection.format.setBackground(QColor(band))
            selection.format.setProperty(QTextFormat.FullWidthSelection, True)
            cursor = QTextCursor(document.findBlockByNumber(number))
            cursor.movePosition(QTextCursor.EndOfBlock, QTextCursor.KeepAnchor)     # all rows of a wrapped line
            selection.cursor = cursor
            selections.append(selection)
        self.edit.setExtraSelections(selections)

    def _traceback_ends(self):
        """the exception lines of the tracebacks, which get the band but are not counted"""
        found = []
        document = self.edit.document()
        for number in self.errors:
            block = document.findBlockByNumber(number)
            if not is_traceback_start(block.text()):
                continue
            block = block.next()
            while block.isValid() and block.blockNumber() < self._scanned:
                if is_traceback_end(block.text()):
                    found.append(block.blockNumber())
                    break
                block = block.next()
        return found

    def eventFilter(self, watched, event):
        if watched is self.edit and event.type() == QEvent.PaletteChange:      # dark or light mode changed
            self.highlighter.set_dark(self._dark())
            self.highlighter.rehighlight()
            self._show_bands()
        return False

    # ---------- going there ----------

    def issues(self):
        """the error and warning lines, in the order of the log"""
        return sorted(self.errors + self.warnings)

    def go_to(self, number):
        cursor = QTextCursor(self.edit.document().findBlockByNumber(number))
        cursor.movePosition(QTextCursor.EndOfBlock, QTextCursor.KeepAnchor)
        self.edit.setTextCursor(cursor)
        self.edit.centerCursor()

    def next_issue(self, backward=False):
        """Go to the next (or previous) error or warning after the selected line, round the end. Returns its line."""
        issues = self.issues()
        if not issues:
            return None
        here = self.edit.textCursor().blockNumber()
        if backward:
            earlier = [n for n in issues if n < here]
            target = earlier[-1] if earlier else issues[-1]
        else:
            later = [n for n in issues if n > here]
            target = later[0] if later else issues[0]
        self.go_to(target)
        return target

    def first_issue(self):
        """the first error, or the first warning if there is none"""
        target = (self.errors or self.warnings or [None])[0]
        if target is not None:
            self.go_to(target)
        return target

    # ---------- the row below the log ----------

    def bar(self):
        """The count and the arrows; hidden while the log has no error and no warning."""
        if self._bar is not None:
            return self._bar
        self._bar = QWidget()
        layout = QHBoxLayout(self._bar)
        layout.setContentsMargins(0, 0, 0, 0)
        self.count_label = QLabel()
        self.count_label.setTextFormat(Qt.RichText)
        self.count_label.linkActivated.connect(lambda _link: self.first_issue())
        self.count_label.setToolTip("Go to the first error (or warning) in the log")
        layout.addWidget(self.count_label)
        self.previous_button, self.next_button = QToolButton(), QToolButton()
        for button, arrow, text, backward in ((self.previous_button, Qt.UpArrow, "Previous error or warning (Shift+F8)", True),
                                              (self.next_button, Qt.DownArrow, "Next error or warning (F8)", False)):
            button.setArrowType(arrow)
            button.setAutoRaise(True)
            button.setToolTip(text)
            button.clicked.connect(lambda _checked=False, b=backward: self.next_issue(b))
            layout.addWidget(button)
        parent = self._shortcut_parent or self.edit
        for key, backward in (("F8", False), ("Shift+F8", True)):
            shortcut = QShortcut(QKeySequence(key), parent)
            shortcut.setContext(Qt.WidgetWithChildrenShortcut)
            shortcut.activated.connect(lambda b=backward: self.next_issue(b))
        self._show_counts()
        return self._bar

    def count_text(self):
        parts = []
        for number, word in ((len(self.errors), "error"), (len(self.warnings), "warning")):
            if number:
                parts.append(f"{number} {word}{'' if number == 1 else 's'}")
        return ", ".join(parts)

    def _show_counts(self):
        if self._bar is None:
            return
        text = self.count_text()
        self._bar.setVisible(bool(text))
        if text:
            color = colors(self._dark())[ERROR if self.errors else WARNING][0]
            self.count_label.setText(f'<a href="first" style="color:{color}; font-weight:bold">{text}</a>')
