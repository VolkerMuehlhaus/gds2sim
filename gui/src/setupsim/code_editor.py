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

"""The text editor of the Code tab: line numbers, colors, indentation with spaces, search, and a bar for a script that
the other tabs can't show. It knows no simulator and no model; setup_common.py connects it with the window, and what
it shows at the settings of the script and suggests while somebody types comes from script_hints.py
(ScriptEditor.read_hints and .read_suggestions).
"""

import difflib
import keyword
import re

from PySide6.QtCore import QEvent, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QCursor, QFont, QFontDatabase, QKeySequence, QPainter, QShortcut, QSyntaxHighlighter,
                           QTextCharFormat, QTextCursor, QTextDocument, QTextFormat)
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QPlainTextEdit, QPushButton,
                               QTextEdit, QToolTip, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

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


def _qt_place(text, index):
    """The place of a character as Qt counts: a character like an emoji counts as two there."""
    return len(text[:index].encode("utf-16-le")) // 2


def _python_place(text, place):
    """The other way round."""
    return len(text.encode("utf-16-le")[:2 * place].decode("utf-16-le", "ignore"))


class PythonHighlighter(QSyntaxHighlighter):
    """The colors of a Python script, and of the hints at its settings (script_hints.Hint)."""

    # (on a light background, on a dark one)
    COLORS = {"keyword": ("#0033B3", "#6CA8F0"), "text": ("#1A7F37", "#98C379"), "comment": ("#6E7781", "#8B949E"),
              "number": ("#B35900", "#D19A66"), "name": ("#00627A", "#DCDCAA"),
              "setting": ("#8A2BA8", "#D2A8FF"), "unused": ("#8C959F", "#7D8590"), "problem": ("#D00000", "#FF6B6B")}

    _TOKEN = re.compile(r'''(?P<long>[rbfuRBFU]{0,2}(?P<quote>"""|\'\'\'))'''
                        r'''|(?P<text>[rbfuRBFU]{0,2}(?:"(?:\\.|[^"\\])*(?:"|$)|'(?:\\.|[^'\\])*(?:'|$)))'''
                        r'''|(?P<comment>\#.*)'''
                        r'''|(?P<number>\b(?:0[xXbBoO][\da-fA-F_]+|\d[\d_]*(?:\.\d*)?(?:[eE][+-]?\d+)?)|(?<![\w.])\.\d+(?:[eE][+-]?\d+)?)'''
                        r'''|(?P<word>[^\W\d]\w*)''')
    _LONG = ('"""', "'''")       # the state of a line that ends in such a text: its place here + 1

    def __init__(self, document, dark=False):
        super().__init__(document)
        self.hints = {}             # {line: [Hint]}
        self.set_dark(dark)

    def set_dark(self, dark):
        self.dark = dark
        self.formats = {}
        for name, colors in self.COLORS.items():
            self.formats[name] = look = QTextCharFormat()
            look.setForeground(QColor(colors[dark]))
        self.formats["keyword"].setFontWeight(QFont.Bold)
        self.formats["name"].setFontWeight(QFont.Bold)
        self.formats["setting"].setFontWeight(QFont.Bold)
        self.formats["comment"].setFontItalic(True)

    def set_hints(self, hints):
        self.hints = {}
        for hint in hints:
            self.hints.setdefault(hint.line, []).append(hint)

    def highlightBlock(self, text):
        astral = any(ord(character) > 0xFFFF for character in text)

        def show(start, end, look):
            if astral:
                start, end = _qt_place(text, start), _qt_place(text, end)
            self.setFormat(start, end - start, self.formats[look])

        place, state, before = 0, self.previousBlockState(), ""
        self.setCurrentBlockState(0)
        while place < len(text) or state > 0:
            if state > 0:           # inside a text over several lines
                end = text.find(self._LONG[state - 1], place)
                if end < 0:
                    show(place, len(text), "text")
                    self.setCurrentBlockState(state)
                    break
                show(place, end + 3, "text")
                place, state = end + 3, 0
                continue
            found = self._TOKEN.search(text, place)
            if not found:
                break
            place = found.end()
            if found["long"]:
                show(found.start(), found.end(), "text")
                state = self._LONG.index(found["quote"]) + 1
            elif found["word"]:
                word = found["word"]
                if before in ("def", "class"):
                    show(found.start(), found.end(), "name")
                elif keyword.iskeyword(word):
                    show(found.start(), found.end(), "keyword")
                before = word
            else:
                show(found.start(), found.end(), found.lastgroup)

        for hint in self.hints.get(self.currentBlock().blockNumber(), ()):
            if text[hint.start:hint.end] != hint.covers:
                continue            # typed since the hints were read
            if hint.look != "problem":
                show(hint.start, hint.end, hint.look)
                continue
            first, last = (_qt_place(text, place) for place in (hint.start, hint.end))
            for k in range(first, last):
                look = QTextCharFormat(self.format(k))      # a red line below, the color stays
                look.setUnderlineStyle(QTextCharFormat.WaveUnderline)
                look.setUnderlineColor(self.formats["problem"].foreground().color())
                self.setFormat(k, 1, look)


class _LineNumbers(QWidget):
    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor

    def sizeHint(self):
        return QSize(self.editor.line_numbers_width(), 0)

    def paintEvent(self, event):
        self.editor.paint_line_numbers(event)


class SuggestionList(QFrame):
    """What can be typed at the cursor, with the text of the chosen one below. It lies on the editor and never gets
    the focus: the editor keeps the keys."""

    ROWS = 10
    WIDTH = 560

    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor
        self.found = None           # script_hints.Suggestions
        self.setObjectName("suggestions")
        self.setFrameShape(QFrame.Box)
        self.setAutoFillBackground(True)
        self.list = QTreeWidget()
        self.list.setColumnCount(2)
        self.list.setHeaderHidden(True)
        self.list.setRootIsDecorated(False)
        self.list.setUniformRowHeights(True)
        self.list.setFrameShape(QFrame.NoFrame)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.header().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.info = QLabel()
        self.info.setWordWrap(True)
        self.info.setTextFormat(Qt.RichText)
        self.info.setAlignment(Qt.AlignTop)
        self.info.setContentsMargins(6, 4, 6, 4)
        self.info.setAutoFillBackground(True)
        for part in (self, self.list, self.info):
            part.setFocusPolicy(Qt.NoFocus)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(1, 1, 1, 1)
        layout.setSpacing(0)
        layout.addWidget(self.list)
        layout.addWidget(self.info)
        self.list.currentItemChanged.connect(lambda *_: self._show_info())
        self.list.itemClicked.connect(lambda _item: self.editor.take_suggestion())
        self.hide()

    def show_at_cursor(self, found, choose):
        """choose: the first one is chosen, so that Enter takes it. Else Enter is a new line, as without the list."""
        self.found = found
        self.list.clear()
        grey = self.palette().placeholderText()
        for item in found.items:
            row = QTreeWidgetItem([item.shown, item.note])
            row.setFont(0, self.editor.font())
            row.setForeground(1, grey)
            self.list.addTopLevelItem(row)
        self.list.setCurrentItem(self.list.topLevelItem(0) if choose else None)
        self._show_info()
        # below the line of the cursor, or above it where there is more room
        editor = self.editor
        area = editor.viewport().geometry()
        cursor = editor.cursorRect().translated(area.topLeft())
        row = max(self.list.sizeHintForRow(0), 1)
        room = max(area.bottom() - cursor.bottom(), cursor.top() - area.top()) - 4
        width = min(self.WIDTH, area.width() - 4)
        info = self.info.heightForWidth(width - 2)
        height = row * min(self.ROWS, len(found.items)) + 4
        self.info.setVisible(height + info + 2 <= room)         # a low window: the list is more important
        height = min(height + (info if not self.info.isHidden() else 0) + 2, max(room, 3 * row))
        top = cursor.bottom() + 2
        if top + height > area.bottom() and cursor.top() - area.top() > area.bottom() - cursor.bottom():
            top = cursor.top() - height - 2
        left = max(area.left(), min(cursor.left(), area.right() - width))
        self.setGeometry(left, top, width, height)
        self.show()
        self.raise_()

    def chosen(self):
        """The index of the chosen one, -1 if none is"""
        return self.list.indexOfTopLevelItem(self.list.currentItem()) if self.list.currentItem() else -1

    def move(self, step):
        count = self.list.topLevelItemCount()
        now = self.chosen()
        new = (0 if step > 0 else count - 1) if now < 0 else now + step
        if abs(step) == 1:
            new %= count            # from the last one to the first
        self.list.setCurrentItem(self.list.topLevelItem(max(0, min(count - 1, new))))

    def _show_info(self):
        if self.found is not None and self.list.topLevelItemCount() == len(self.found.items):
            self.info.setText(self.found.items[max(0, self.chosen())].info)


class ScriptEditor(QPlainTextEdit):
    """A text editor for Python scripts."""

    focus_in = Signal()
    focus_out = Signal()
    setting_clicked = Signal(str)       # Ctrl+click on a setting that has a field in the window
    HINTS_AFTER = 250           # ms without a key: the hints are read again

    def __init__(self):
        super().__init__()
        self.read_hints = None      # function of the text that returns the hints of a script (script_hints.read())
        self.has_field = lambda key: False      # is there a field for this setting in the window?
        self.viewport().setMouseTracking(True)  # the hand over such a setting, with Ctrl
        self.read_suggestions = None    # function of (text, line, column) that returns script_hints.Suggestions
        self._suggestions = None        # the list, made when it is needed
        self._hints = []
        self._coloring = False
        self.highlighter = PythonHighlighter(self.document(), self._is_dark())
        self._hint_timer = QTimer(self)
        self._hint_timer.setSingleShot(True)
        self._hint_timer.timeout.connect(self.update_hints)
        self.textChanged.connect(self._text_changed)
        self.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))     # indentation needs equal widths
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.setTabStopDistance(8 * self.fontMetrics().horizontalAdvance(" "))      # as Python counts a tab
        self._shown_line = False        # a line is marked to show it, until the cursor moves
        self._line_numbers = _LineNumbers(self)
        self.blockCountChanged.connect(lambda _count: self._update_margin())
        self.updateRequest.connect(self._scroll_line_numbers)
        self.cursorPositionChanged.connect(self._end_show_line)
        self._update_margin()

    # ---------- colors and hints ----------

    def _is_dark(self):
        return self.palette().base().color().lightness() < 128

    def _text_changed(self):
        if self.read_hints is not None and not self._coloring:      # new colors count as a change of the text, too
            self._hint_timer.start(self.HINTS_AFTER if self.document().isUndoAvailable() else 0)

    def update_hints(self):
        """Read the hints again and show them. Not while the tab is hidden: showEvent() does it then."""
        self._hint_timer.stop()
        if self.read_hints is None or not self.isVisible():
            return
        hints = self.read_hints(self.toPlainText())
        if hints != self._hints:
            self._hints = hints
            self.highlighter.set_hints(hints)
            self._color_again()

    def _color_again(self):
        self._coloring = True
        try:
            self.highlighter.rehighlight()
        finally:
            self._coloring = False

    def hint_at(self, position):
        """The hint at a place of the view (in pixels), or None. A value that can't be right comes first."""
        cursor = self.cursorForPosition(position)
        block = cursor.block()
        area = self.blockBoundingGeometry(block).translated(self.contentOffset())
        if not area.top() <= position.y() <= area.bottom():
            return None             # below the last line
        found = None
        text = block.text()
        for hint in self._hints:
            if hint.line == block.blockNumber() and text[hint.start:hint.end] == hint.covers:
                edges = []
                for place in (hint.start, hint.end):
                    edge = QTextCursor(block)
                    edge.setPosition(block.position() + _qt_place(text, place))
                    edges.append(self.cursorRect(edge).left())
                if edges[0] <= position.x() <= edges[1] and (found is None or hint.look == "problem"):
                    found = hint
        return found

    def viewportEvent(self, event):
        if event.type() == QEvent.ToolTip:
            hint = self.hint_at(event.pos())
            if hint is None:
                QToolTip.hideText()
            else:
                more = "<p style='margin: 0'><i>Ctrl+click: go to its field</i></p>" if self.leads_to_field(hint) else ""
                QToolTip.showText(event.globalPos(), f"<div style='width: 420px'>{hint.tooltip}{more}</div>",
                                  self.viewport())
            return True
        return super().viewportEvent(event)

    def leads_to_field(self, hint):
        return hint is not None and bool(hint.key) and self.has_field(hint.key)

    def _show_hand(self, position, modifiers):
        """The hand over a setting that a click with Ctrl leads from to its field"""
        hand = modifiers == Qt.ControlModifier and self.leads_to_field(self.hint_at(position))
        self.viewport().setCursor(Qt.PointingHandCursor if hand else Qt.IBeamCursor)

    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)
        self._show_hand(event.position().toPoint(), event.modifiers())

    def keyReleaseEvent(self, event):
        super().keyReleaseEvent(event)
        if event.key() == Qt.Key_Control:
            self.viewport().setCursor(Qt.IBeamCursor)

    def showEvent(self, event):
        super().showEvent(event)
        if self.read_hints is not None:
            self._hint_timer.start(0)       # the stackup or the simulator can have changed

    def changeEvent(self, event):
        super().changeEvent(event)
        # also called while this object is made
        if event.type() == QEvent.PaletteChange and getattr(self, "highlighter", None) is not None \
                and self._is_dark() != self.highlighter.dark:
            self.highlighter.set_dark(self._is_dark())
            self._color_again()

    # ---------- suggestions ----------

    def suggestions_open(self):
        return self._suggestions is not None and not self._suggestions.isHidden()

    def close_suggestions(self):
        if self.suggestions_open():
            self._suggestions.hide()

    def suggest(self, asked=False):
        """Open, change or close the list of what can be typed at the cursor. asked: Ctrl+Space, not just typing."""
        cursor = self.textCursor()
        found = None
        if self.read_suggestions is not None and not self.isReadOnly() and not cursor.hasSelection():
            block = cursor.block()
            found = self.read_suggestions(self.toPlainText(), block.blockNumber(),
                                          _python_place(block.text(), cursor.positionInBlock()))
        if found is None:
            self.close_suggestions()
            return
        if self._suggestions is None:
            self._suggestions = SuggestionList(self)
        self._suggestions.show_at_cursor(found, choose=asked or bool(found.typed.strip("'\"")))

    def take_suggestion(self):
        """Type the chosen one, or the first one if none is chosen."""
        found = self._suggestions.found
        item = found.items[max(0, self._suggestions.chosen())]
        self.close_suggestions()
        cursor = self.textCursor()
        block, text = cursor.block(), cursor.block().text()
        cursor.setPosition(block.position() + _qt_place(text, found.start))
        cursor.setPosition(block.position() + _qt_place(text, found.end), QTextCursor.KeepAnchor)
        cursor.insertText(item.text)            # one step for Undo
        self.setTextCursor(cursor)
        self.ensureCursorVisible()
        if found.more:
            self.suggest()

    def _key_for_suggestions(self, event):
        """The keys of the open list. Returns True if the key was for it."""
        steps = {Qt.Key_Down: 1, Qt.Key_Up: -1, Qt.Key_PageDown: SuggestionList.ROWS, Qt.Key_PageUp: -SuggestionList.ROWS}
        key = event.key()
        if event.modifiers() & ~Qt.KeypadModifier:
            return False
        if key in steps:
            self._suggestions.move(steps[key])
        elif key == Qt.Key_Tab or key in (Qt.Key_Return, Qt.Key_Enter) and self._suggestions.chosen() >= 0:
            self.take_suggestion()
        elif key == Qt.Key_Escape:
            self.close_suggestions()
        else:
            return False
        return True

    def mousePressEvent(self, event):
        self.close_suggestions()
        if event.button() == Qt.LeftButton and event.modifiers() == Qt.ControlModifier:
            hint = self.hint_at(event.position().toPoint())
            if hint is not None and hint.key:
                self.viewport().setCursor(Qt.IBeamCursor)
                self.setting_clicked.emit(hint.key)
                return
        super().mousePressEvent(event)

    def scrollContentsBy(self, dx, dy):
        super().scrollContentsBy(dx, dy)
        self.close_suggestions()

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
        self.close_suggestions()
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
        if event.key() == Qt.Key_Control:
            self._show_hand(self.viewport().mapFromGlobal(QCursor.pos()), Qt.ControlModifier)
        if self.isReadOnly():
            super().keyPressEvent(event)
            return
        if self.suggestions_open() and self._key_for_suggestions(event):
            return
        if event.key() == Qt.Key_Space and event.modifiers() == Qt.ControlModifier:
            self.suggest(asked=True)
            return
        was_open = self.suggestions_open()
        self._type(event)
        typed = event.text()
        if typed and (typed.isprintable() or was_open and event.key() in (Qt.Key_Backspace, Qt.Key_Delete)):
            self.suggest()
        elif event.key() not in (Qt.Key_Shift, Qt.Key_Control, Qt.Key_Alt, Qt.Key_AltGr, Qt.Key_Meta, Qt.Key_CapsLock):
            self.close_suggestions()

    def _type(self, event):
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
        self.close_suggestions()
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
