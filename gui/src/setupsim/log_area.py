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
"""The log of the Create Model tab: lines are never broken by the window.

A solver writes tables and lines of fixed width, which a line break in the middle makes hard to read. So the log
doesn't wrap: a line that is longer than the log is wide gets a horizontal scroll bar.

A message is a sentence, and a long one would then need the scroll bar to be read. appendPlainText() therefore
breaks a message between words, to the width that the log has at that moment. append_output() adds a line of a
solver as it is. Messages that arrive before the log was ever shown (a file that is opened at the start) are broken
when it is shown first.
"""

import re
import textwrap

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QPlainTextEdit

LINE_BREAK = "\u2028"           # a new line in the same paragraph: the parts of a message keep its color and count
#                                 as one warning (log_marks.py). toPlainText() gives it as a normal new line
_ALIGNED = re.compile(r"\S {2,}\S")     # columns of a table


def wrapped(text, columns):
    """text with its long lines broken between words. A line of a table (two spaces or more between words) and a
    line without spaces stay as they are."""
    lines = []
    for line in text.split("\n"):
        if len(line) <= columns or _ALIGNED.search(line.strip()) or " " not in line.strip():
            lines.append(line)
            continue
        indent = line[:len(line) - len(line.lstrip())]
        parts = textwrap.wrap(line, columns, subsequent_indent=indent, break_long_words=False,
                              break_on_hyphens=False)
        lines.append(LINE_BREAK.join(parts) if parts else line)
    return "\n".join(lines)


class LogArea(QPlainTextEdit):

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setReadOnly(True)
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        self._columns = None        # None until the log was shown: its width is not known before

    def columns(self):
        """How many characters fit into a line of the log, None if it was never shown"""
        if self.isVisible():
            width = self.viewport().width() - 2 * self.document().documentMargin() - 4
            self._columns = max(40, int(width / max(1, self.fontMetrics().horizontalAdvance("0"))))
        return self._columns

    def showEvent(self, event):
        super().showEvent(event)
        if self._columns is None:
            QTimer.singleShot(0, self._shown_first)     # after the layout, when the width is the real one

    def _shown_first(self):
        if self._columns is not None or not self.isVisible():
            return
        text = self.toPlainText()
        if text and wrapped(text, self.columns()) != text:
            self.setPlainText("")
            self.appendPlainText(text)

    def appendPlainText(self, text):
        """Add a message, or what a model script prints: long lines are broken between words."""
        columns = self.columns()
        super().appendPlainText(wrapped(text, columns) if columns else text)

    def append_output(self, text):
        """Add lines of a solver, as they are."""
        super().appendPlainText(text)
