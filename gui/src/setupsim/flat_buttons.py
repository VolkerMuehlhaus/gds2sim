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
"""Buttons with the look of the steps of the Create Model tab (step_rail.py), for other windows: flat and rounded, the
same in every style of Qt.

    flat(QPushButton("Fit"))                                        # one button
    switch = Segments([("2D", False, "tooltip"), ("3D", True, "tooltip")])      # buttons joined to one switch
    switch.chosen.connect(...)                                      # a click, with the data of its button
    switch.set_data(True)                                           # by the program: no signal

Each button carries its own style, so nothing else in the window changes its look, and neither do its message boxes.
No setupsim imports.
"""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QPushButton, QWidget

STYLE = """
QPushButton { border: 1px solid #c9ced6; border-radius: 6px; padding: 4px 12px; background: #ffffff;
              color: #1f2328; }
QPushButton:hover { background: #eef1f5; }
QPushButton:pressed { background: #e2e6ec; }
QPushButton:disabled { color: #a8aeb6; border-color: #e3e6ea; background: #fafbfc; }
QPushButton[place="first"], QPushButton[place="middle"], QPushButton[place="last"] {
    font-weight: 600; padding: 4px 11px; border-radius: 0px; }
QPushButton[place="first"] { border-top-left-radius: 6px; border-bottom-left-radius: 6px; }
QPushButton[place="middle"], QPushButton[place="last"] { border-left: none; }
QPushButton[place="last"] { border-top-right-radius: 6px; border-bottom-right-radius: 6px; }
/* the blue of the next step of the Create Model tab */
QPushButton:checked { background: #2563eb; border-color: #2563eb; color: #ffffff; }
QPushButton:checked:hover { background: #1d4fd0; }
"""


def flat(button):
    """Give a button the look. In a dialog it would otherwise also be the button that Enter presses."""
    button.setStyleSheet(STYLE)
    button.setAutoDefault(False)
    return button


class Segments(QWidget):
    """Buttons joined to one switch, one of them chosen (blue). items: (text, data, tooltip) for each."""

    chosen = Signal(object)     # the data of the button that was clicked

    def __init__(self, items, parent=None):
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        self._group = QButtonGroup(self)
        self._buttons = []      # (data, button)
        for number, (text, data, tooltip) in enumerate(items):
            button = QPushButton(text)
            button.setCheckable(True)
            button.setChecked(number == 0)
            button.setToolTip(tooltip)
            button.setProperty("place", "first" if number == 0 else "last" if number == len(items) - 1 else "middle")
            flat(button)
            button.clicked.connect(lambda _checked=False, value=data: self.chosen.emit(value))
            self._group.addButton(button)
            self._buttons.append((data, button))
            row.addWidget(button)

    def data(self):
        return next(data for data, button in self._buttons if button.isChecked())

    def set_data(self, data):
        self.button(data).setChecked(True)

    def button(self, data):
        return next(button for value, button in self._buttons if value == data)
