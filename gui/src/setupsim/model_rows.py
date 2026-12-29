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
"""The look of the list of models above the log of the Create Model tab (a parameter sweep, the pieces of a split
region): a white card in the colors of the step rail next to it, the same in every style of Qt.

    dress_models(group_box, table)

Each row is drawn here: the tick box, the name of the model, and its state at the right in the color of its item.
The table stays a QTableWidget with checkable items, so the code that reads the ticks is as before.
"""

from PySide6.QtCore import QEvent, QPointF, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame, QStyle, QStyledItemDelegate

if __package__ in (None, ""):
    from step_rail import BLUE, FAINT, TEXT
else:
    from .step_rail import BLUE, FAINT, TEXT

BOX = 16            # the tick box
PAD = 8             # left and right of a row, and between tick box and name
SELECTED = "#eaeef4"

STYLE = """
QGroupBox#modelsBox { background: #ffffff; border: 1px solid #d5d9df; border-radius: 8px; margin-top: 0px;
                      padding: 24px 2px 2px 2px; }
QGroupBox#modelsBox::title { subcontrol-origin: padding; subcontrol-position: top left; left: 10px; top: 6px;
                             color: #6b7280; }
QGroupBox#modelsBox QTableWidget { background: #ffffff; border: none; outline: none; }
QGroupBox#modelsBox QScrollBar:vertical { width: 10px; margin: 2px; background: transparent; border: none; }
QGroupBox#modelsBox QScrollBar::handle:vertical { background: #c9ced6; border-radius: 3px; min-height: 24px; }
QGroupBox#modelsBox QScrollBar::handle:vertical:hover { background: #a8aeb6; }
QGroupBox#modelsBox QScrollBar::add-line:vertical, QGroupBox#modelsBox QScrollBar::sub-line:vertical { height: 0px; }
QGroupBox#modelsBox QScrollBar::add-page:vertical, QGroupBox#modelsBox QScrollBar::sub-page:vertical {
    background: transparent; }
"""


class ModelRow(QStyledItemDelegate):
    """Draws a cell of the list: column 0 has the tick box and the name, the other columns their text at the
    right."""

    @staticmethod
    def box(cell):
        """Where the tick box of a cell is"""
        return QRect(cell.left() + PAD, cell.top() + (cell.height() - BOX) // 2, BOX, BOX)

    def paint(self, painter, option, index):
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        cell = option.rect
        enabled = bool(option.state & QStyle.State_Enabled)
        if option.state & QStyle.State_Selected:
            painter.fillRect(cell, QColor(SELECTED))
        painter.setFont(option.font)
        text = index.data(Qt.DisplayRole) or ""
        metrics = option.fontMetrics
        state = index.data(Qt.CheckStateRole)
        if state is not None:
            box = QRectF(self.box(cell)).adjusted(0.5, 0.5, -0.5, -0.5)
            ticked = Qt.CheckState(state) == Qt.Checked
            if ticked:
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(BLUE if enabled else FAINT))
            else:
                painter.setPen(QPen(QColor("#98a2b3" if enabled else "#d5d9df"), 1.2))
                painter.setBrush(QColor("#ffffff"))
            painter.drawRoundedRect(box, 4, 4)
            if ticked:
                x, y = box.center().x(), box.center().y()
                tick = QPainterPath()
                tick.moveTo(x - 3.8, y + 0.2)
                tick.lineTo(x - 1.2, y + 2.8)
                tick.lineTo(x + 3.9, y - 2.7)
                painter.setPen(QPen(QColor("#ffffff"), 1.7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                painter.setBrush(Qt.NoBrush)
                painter.drawPath(tick)
            room = cell.adjusted(PAD + BOX + PAD, 0, -PAD, 0)
            painter.setPen(QColor(TEXT if enabled else FAINT))
            painter.drawText(room, Qt.AlignVCenter | Qt.AlignLeft,
                             metrics.elidedText(text, Qt.ElideMiddle, room.width()))
        else:
            color = index.data(Qt.ForegroundRole)
            painter.setPen(color.color() if color is not None and enabled else QColor(TEXT if enabled else FAINT))
            painter.drawText(cell.adjusted(PAD, 0, -PAD - 2, 0), Qt.AlignVCenter | Qt.AlignRight, text)
        painter.restore()

    def sizeHint(self, option, index):
        width = option.fontMetrics.horizontalAdvance(index.data(Qt.DisplayRole) or "") + 2 * PAD + 4
        if index.data(Qt.CheckStateRole) is not None:
            width += BOX + PAD
        return QSize(width, option.fontMetrics.height() + 12)

    def editorEvent(self, event, model, option, index):
        """A click on the tick box changes the tick. The keys are left to Qt (Space)."""
        mouse = (QEvent.MouseButtonPress, QEvent.MouseButtonRelease, QEvent.MouseButtonDblClick)
        if event.type() not in mouse:
            return super().editorEvent(event, model, option, index)
        flags = model.flags(index)
        state = index.data(Qt.CheckStateRole)
        if (state is None or not (flags & Qt.ItemIsUserCheckable) or not (flags & Qt.ItemIsEnabled)
                or event.button() != Qt.LeftButton
                or not self.box(option.rect).adjusted(-3, -3, 3, 3).contains(event.position().toPoint())):
            return False
        if event.type() == QEvent.MouseButtonRelease:
            ticked = Qt.CheckState(state) == Qt.Checked
            return model.setData(index, Qt.Unchecked if ticked else Qt.Checked, Qt.CheckStateRole)
        return True


def dress_models(group, table):
    """Give the box with the list of models and its table the look of this module."""
    group.setObjectName("modelsBox")
    group.setStyleSheet(STYLE)
    table.setFrameShape(QFrame.NoFrame)
    table.setShowGrid(False)
    table.setItemDelegate(ModelRow(table))
    table.verticalHeader().setMinimumSectionSize(0)
    table.verticalHeader().setDefaultSectionSize(table.fontMetrics().height() + 12)
