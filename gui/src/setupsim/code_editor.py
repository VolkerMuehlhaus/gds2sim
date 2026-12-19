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

"""The text editor of the Code tab: line numbers, indentation with spaces, search, and a bar for a script that the
other tabs can't show. It knows no simulator and no model; setup_common.py connects it with the window.
"""

import difflib
import re

from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontDatabase, QKeySequence, QPainter, QShortcut, QTextCursor, QTextDocument, QTextFormat
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QTextEdit,
                               QVBoxLayout, QWidget)

INDENT = "    "

_LINE_END = re.compile(r"\r\n|\r|\n")


def with_line_ends(code, shown, typed, newline):
    """The typed text as it goes into the file.

    An editor of Qt has all line ends as \\n and no-break spaces as spaces. So every line that was not changed is
    taken from the code that the editor was filled with, and a new line gets the line end of the file.

    Args:
        code (string): what the editor was filled with
        shown (string): the same, as the editor gave it back before anything was typed
        typed (string): what the editor has now
        newline (string): the line end of the file
    """
    ends = [match.group() for match in _LINE_END.finditer(code)]
    originals = _LINE_END.split(code)
    before, after = shown.split("\n"), typed.split("\n")
    if len(originals) != len(before):       # a separator that only one of the two counts as a line end
        return typed.replace("\n", newline)
    lines = []                              # (text, line end)
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, before, after, autojunk=False).get_opcodes():
        if tag == "equal":
            lines += [(originals[i], ends[i] if i < len(ends) else newline) for i in range(i1, i2)]
        else:
            lines += [(after[j], ends[i1 + j - j1] if i1 + j - j1 < min(i2, len(ends)) else newline)
                      for j in range(j1, j2)]
    return "".join(text + end for text, end in lines[:-1]) + lines[-1][0]


class _LineNumbers(QWidget):
    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor

    def sizeHint(self):
        return QSize(self.editor.line_numbers_width(), 0)

    def paintEvent(self, event):
        self.editor.paint_line_numbers(event)


class ScriptEditor(QPlainTextEdit):
    """A text editor for Python scripts."""

    focus_in = Signal()
    focus_out = Signal()

    def __init__(self):
        super().__init__()
        self.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))     # indentation needs equal widths
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.setTabStopDistance(8 * self.fontMetrics().horizontalAdvance(" "))      # as Python counts a tab
        self._shown_line = False        # a line is marked to show it, until the cursor moves
        self._line_numbers = _LineNumbers(self)
        self.blockCountChanged.connect(lambda _count: self._update_margin())
        self.updateRequest.connect(self._scroll_line_numbers)
        self.cursorPositionChanged.connect(self._end_show_line)
        self._update_margin()

    # ---------- line numbers ----------

    def line_numbers_width(self):
        return 12 + self.fontMetrics().horizontalAdvance("9") * max(3, len(str(self.blockCount())))

    def _update_margin(self):
        self.setViewportMargins(self.line_numbers_width(), 0, 0, 0)

    def _scroll_line_numbers(self, rect, dy):
        if dy:
            self._line_numbers.scroll(0, dy)
        else:
            self._line_numbers.update(0, rect.y(), self._line_numbers.width(), rect.height())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        area = self.contentsRect()
        self._line_numbers.setGeometry(QRect(area.left(), area.top(), self.line_numbers_width(), area.height()))

    def paint_line_numbers(self, event):
        painter = QPainter(self._line_numbers)
        # the colors of the palette: they also fit the dark mode of Windows
        painter.fillRect(event.rect(), self.palette().alternateBase())
        painter.setFont(self.font())
        painter.setPen(self.palette().placeholderText().color())
        block = self.firstVisibleBlock()
        top = self.blockBoundingGeometry(block).translated(self.contentOffset()).top()
        while block.isValid() and top <= event.rect().bottom():
            height = self.blockBoundingRect(block).height()
            if block.isVisible() and top + height >= event.rect().top():
                painter.drawText(0, round(top), self._line_numbers.width() - 6, self.fontMetrics().height(),
                                 Qt.AlignRight, str(block.blockNumber() + 1))
            top += height
            block = block.next()
        painter.end()

    # ---------- text ----------

    def replace_text(self, text):
        """Show another text: only the lines that differ are replaced, as one step that Undo takes back. The cursor,
        the scroll position and what was typed before stay."""
        text = _LINE_END.sub("\n", text).replace("\u00a0", " ")      # as toPlainText() gives it
        before, after = self.toPlainText().split("\n"), text.split("\n")
        if before == after:
            return
        document = self.document()
        cursor = QTextCursor(document)
        cursor.beginEditBlock()
        changes = [c for c in difflib.SequenceMatcher(None, before, after, autojunk=False).get_opcodes()
                   if c[0] != "equal"]
        for tag, i1, i2, j1, j2 in reversed(changes):       # from the end: the line numbers before it stay right
            new = "\n".join(after[j1:j2])
            if tag == "insert" and i1 == len(before):
                cursor.movePosition(QTextCursor.End)
                cursor.insertText("\n" + new)
                continue
            first = document.findBlockByNumber(i1)
            cursor.setPosition(first.position())
            if tag == "insert":
                cursor.insertText(new + "\n")
                continue
            last = document.findBlockByNumber(i2 - 1)
            end = last.position() + last.length() - 1        # before the line end
            if tag == "delete":
                if last.next().isValid():
                    end += 1
                elif first.previous().isValid():
                    cursor.setPosition(first.position() - 1)
            cursor.setPosition(end, QTextCursor.KeepAnchor)
            cursor.insertText(new)
        cursor.endEditBlock()

    def go_to_line(self, number):
        block = self.document().findBlockByNumber(max(0, number - 1))
        if block.isValid():
            self.setTextCursor(QTextCursor(block))
            self.centerCursor()
        self.setFocus()

    def show_line(self, number):
        """Go to a line and mark it until the cursor moves."""
        self.go_to_line(number)
        self.mark_line(number, QColor(255, 200, 0, 90))
        self._shown_line = True

    def _end_show_line(self):
        if self._shown_line:
            self.mark_line(None)

    def mark_line(self, number, color=QColor(255, 60, 60, 90)):     # transparent: readable on light and dark
        """Mark a line, red if nothing else is said. None: no line."""
        self._shown_line = False
        block = self.document().findBlockByNumber(number - 1) if number else None
        if block is None or not block.isValid():
            self.setExtraSelections([])
            return
        mark = QTextEdit.ExtraSelection()
        mark.format.setBackground(color)
        mark.format.setProperty(QTextFormat.FullWidthSelection, True)
        mark.cursor = QTextCursor(block)
        self.setExtraSelections([mark])

    # ---------- keys ----------

    def keyPressEvent(self, event):
        if self.isReadOnly():
            super().keyPressEvent(event)
            return
        plain = not event.modifiers() & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier)
        if event.key() == Qt.Key_Tab and plain:
            if self._selects_several_lines():
                self._change_indent(True)
            else:
                cursor = self.textCursor()
                cursor.removeSelectedText()
                cursor.insertText(" " * (len(INDENT) - cursor.positionInBlock() % len(INDENT)))
                self.ensureCursorVisible()
        elif event.key() == Qt.Key_Backtab:
            self._change_indent(False)
        elif event.key() in (Qt.Key_Return, Qt.Key_Enter) and plain:
            self._new_line()
        else:
            super().keyPressEvent(event)

    def _selects_several_lines(self):
        cursor = self.textCursor()
        document = self.document()
        return document.findBlock(cursor.selectionStart()) != document.findBlock(cursor.selectionEnd())

    def _change_indent(self, more):
        """Indent the lines of the selection, or the line of the cursor, by one step more or less."""
        cursor = self.textCursor()
        document = self.document()
        start, end = cursor.selectionStart(), cursor.selectionEnd()
        block, last = document.findBlock(start), document.findBlock(end)
        if end > start and end == last.position():
            last = last.previous()          # the selection ends before the first character of this line
        numbers = range(block.blockNumber(), last.blockNumber() + 1)
        cursor.beginEditBlock()
        for number in numbers:
            block = document.findBlockByNumber(number)
            edit = QTextCursor(block)
            if more:
                if block.text().strip():
                    edit.insertText(INDENT)
            else:
                remove = len(re.match(r"\t| {0,%d}" % len(INDENT), block.text()).group())
                edit.movePosition(QTextCursor.Right, QTextCursor.KeepAnchor, remove)
                edit.removeSelectedText()
        cursor.endEditBlock()

    def _new_line(self):
        """A new line with the indent of this one, and one step more after a colon."""
        cursor = self.textCursor()
        cursor.beginEditBlock()
        cursor.removeSelectedText()
        before = cursor.block().text()[:cursor.positionInBlock()]
        indent = re.match(r"[ \t]*", before).group()
        if before.split("#")[0].rstrip().endswith(":"):
            indent += INDENT
        cursor.insertText("\n" + indent)
        cursor.endEditBlock()
        self.setTextCursor(cursor)
        self.ensureCursorVisible()

    # ---------- focus ----------

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self.focus_in.emit()

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.focus_out.emit()


class CodePane(QWidget):
    """An editor with a search line (Ctrl+F), a bar that says why the other tabs can't show the text, and one that
    says that the script is generated, with a button to edit it."""

    discard = Signal()
    edit_in_place = Signal()

    def __init__(self, editor):
        super().__init__()
        self.editor = editor
        self.problem_line = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.problem_bar = QFrame()
        self.problem_bar.setObjectName("codeProblem")
        # text colors too: Windows dark mode would give light text on the light background
        self.problem_bar.setStyleSheet(
            "QFrame#codeProblem { background-color: #FDE7E7; border: 1px solid #E09D9D; border-radius: 3px; } "
            "QLabel { color: #5A1F1F; } QPushButton { color: #5A1F1F; background-color: #FFFFFF; "
            "border: 1px solid #E09D9D; border-radius: 3px; padding: 3px 10px; } "
            "QPushButton:hover { background-color: #F7D6D6; }")
        bar = QHBoxLayout(self.problem_bar)
        bar.setContentsMargins(8, 4, 4, 4)
        self.problem_label = QLabel()
        self.problem_label.setWordWrap(True)
        self.problem_label.setTextFormat(Qt.PlainText)
        self.line_button = QPushButton()
        self.line_button.clicked.connect(lambda: self.editor.go_to_line(self.problem_line))
        self.discard_button = QPushButton("Discard my edits")
        self.discard_button.setToolTip("Back to the text before your edits. Ctrl+Z brings them back")
        self.discard_button.clicked.connect(self.discard.emit)
        bar.addWidget(self.problem_label, 1)
        bar.addWidget(self.line_button)
        bar.addWidget(self.discard_button)
        self.problem_bar.hide()
        layout.addWidget(self.problem_bar)

        self.generated_bar = QFrame()
        self.generated_bar.setObjectName("codeGenerated")
        self.generated_bar.setStyleSheet(
            "QFrame#codeGenerated { background-color: #E8F1FB; border: 1px solid #9DBCE0; border-radius: 3px; } "
            "QLabel { color: #1F3A5A; } QPushButton { color: #1F3A5A; background-color: #FFFFFF; "
            "border: 1px solid #9DBCE0; border-radius: 3px; padding: 3px 10px; } "
            "QPushButton:hover { background-color: #D6E6F7; }")
        bar = QHBoxLayout(self.generated_bar)
        bar.setContentsMargins(8, 4, 4, 4)
        generated_label = QLabel("This script is made from the other tabs.")
        generated_label.setWordWrap(True)
        self.edit_button = QPushButton("Edit this script in place")
        self.edit_button.setToolTip("Writes the script into the model folder and opens it as your own script: you can "
                                    "type here,\nand the other tabs change only the values in it")
        self.edit_button.clicked.connect(self.edit_in_place.emit)
        bar.addWidget(generated_label, 1)
        bar.addWidget(self.edit_button)
        self.generated_bar.hide()
        layout.addWidget(self.generated_bar)

        layout.addWidget(editor)

        self.find_bar = QWidget()
        find = QHBoxLayout(self.find_bar)
        find.setContentsMargins(0, 0, 0, 0)
        self.find_edit = QLineEdit()
        self.find_edit.setPlaceholderText("Find")
        self.find_edit.textChanged.connect(lambda _text: self.find_next(from_here=True))
        self.find_edit.returnPressed.connect(self.find_next)
        self.find_label = QLabel()
        previous, following, close = QPushButton("Previous"), QPushButton("Next"), QPushButton("Close")
        previous.clicked.connect(lambda: self.find_next(backward=True))
        following.clicked.connect(lambda: self.find_next())
        close.clicked.connect(self.close_find)
        for widget in (self.find_edit, self.find_label, previous, following, close):
            find.addWidget(widget)
        self.find_bar.hide()
        layout.addWidget(self.find_bar)

        for keys, action in ((QKeySequence.Find, self.open_find), (QKeySequence.FindNext, self.find_next),
                             (QKeySequence.FindPrevious, lambda: self.find_next(backward=True)),
                             (QKeySequence(Qt.Key_Escape), self.close_find)):
            QShortcut(keys, self, context=Qt.WidgetWithChildrenShortcut).activated.connect(action)

    def show_problem(self, text, line=None):
        self.problem_line = line
        self.problem_label.setText(text)
        self.line_button.setText(f"Go to line {line}")
        self.line_button.setVisible(line is not None)
        self.editor.mark_line(line)
        self.problem_bar.show()
        if line is not None:
            self.editor.go_to_line(line)

    def hide_problem(self):
        if not self.problem_bar.isHidden():
            self.problem_bar.hide()
            self.editor.mark_line(None)

    def open_find(self):
        selected = self.editor.textCursor().selectedText()
        self.find_bar.show()
        if selected and "\u2029" not in selected:       # not a selection over several lines
            self.find_edit.setText(selected)
        self.find_edit.setFocus()
        self.find_edit.selectAll()

    def close_find(self):
        if not self.find_bar.isHidden():
            self.find_bar.hide()
            self.editor.setFocus()

    def find_next(self, backward=False, from_here=False):
        """Select the next place with the text, and go on at the other end of the script when there is none.
        from_here: a place at the cursor counts too (while the text is typed)."""
        text = self.find_edit.text()
        if self.find_bar.isHidden() and not text:
            self.open_find()
            return False
        flags = QTextDocument.FindBackward if backward else QTextDocument.FindFlags()
        cursor = self.editor.textCursor()
        if from_here:
            cursor.setPosition(cursor.selectionStart())
        found = self.editor.document().find(text, cursor, flags) if text else QTextCursor()
        if text and found.isNull():
            end = QTextCursor(self.editor.document())
            if backward:
                end.movePosition(QTextCursor.End)
            found = self.editor.document().find(text, end, flags)
        self.find_label.setText("Not found" if text and found.isNull() else "")
        if found.isNull():
            return False
        self.editor.setTextCursor(found)
        return True
