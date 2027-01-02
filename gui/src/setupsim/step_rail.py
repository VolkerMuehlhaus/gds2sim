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
"""The steps of the Create Model tab, from top to bottom on a rail next to the log.

Each step has a round mark that shows where it stands, a title, one or two lines of status, and its button. A step
can also have a list of buttons below it (the results). While a step is going on, the Stop button takes the place
of its own button. The rail folds to a narrow strip with the marks only, so that the log gets the width.

    rail = StepRail()
    step = rail.add_step("mesh", "Mesh")
    step.set_action(button, "mesh")                 # the button of the step, with an icon
    step.add_to_list(other_button, "chart")         # a button in the list below the step
    rail.set_stop_button(stop_button)
    step.show_state(DONE, "Created 14:19", tone="done")
    rail.set_running("mesh")                        # Stop in place of the button of this step; None: nowhere

It knows nothing of the window: what a step is and where it stands says the tab (CreateModelTabBase.refresh_steps()).
The colors are fixed, with a text color for every background: the programs set the light color scheme.
"""

from PySide6.QtCore import QByteArray, QEvent, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget

WIDTH, FOLDED_WIDTH = 216, 46       # WIDTH: the least, see StepRail._fit_width()

# where a step stands
IDLE = "idle"           # can be done, nothing to say
NEXT = "next"           # the step to do next
RUNNING = "running"
DONE = "done"
FAILED = "failed"
WAITING = "waiting"     # not possible yet

BLUE, GREEN, RED = "#2563eb", "#1a7f37", "#b42318"
TEXT, MUTED, FAINT, LINE = "#1f2328", "#6b7280", "#a8aeb6", "#cfd4da"

ICONS = {
    "eye": '<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
    "mesh": '<path d="M3 20L12 4l9 16z"/><path d="M7.5 12h9L12 20z"/>',
    "play": '<path d="M7 4.5v15l12-7.5z" fill="{c}"/>',
    "stop": '<rect x="6" y="6" width="12" height="12" rx="2" fill="{c}"/>',
    "chart": '<path d="M3 3v18h18"/><path d="M6.5 15c3 0 3-8 6-8s3 6 5.5 6 2-2.5 3-2.5"/>',
    "fit": '<path d="M2 12h4l1.5-4 3 8 3-8 3 8 1.5-4h4"/>',
    "cube": '<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z"/><path d="M4 7.5l8 4.5 8-4.5M12 12v9"/>',
    "list": '<path d="M9 6h11M9 12h11M9 18h11"/><path d="M4.5 6h.01M4.5 12h.01M4.5 18h.01"/>',
    "log": '<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4M9 12h6M9 16h6"/>',
    "fold": '<path d="M11 7l-5 5 5 5M18 7l-5 5 5 5"/>',
    "unfold": '<path d="M6 7l5 5-5 5M13 7l5 5-5 5"/>',
}
_SVG = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="1.9" '
        'stroke-linecap="round" stroke-linejoin="round">{body}</svg>')

STYLE = """
QFrame#stepRail { background: #f6f7f9; border: 1px solid #d5d9df; border-radius: 8px; }
QFrame#stepRail QLabel { background: transparent; color: #1f2328; }
QFrame#stepRail QLabel[role="caption"] { color: #8b929a; font-weight: 600; }
QFrame#stepRail QLabel[role="title"] { font-weight: 600; }
QFrame#stepRail QLabel[role="title"][dim="true"] { color: #8b929a; }
QFrame#stepRail QLabel[role="status"] { color: #6b7280; }
QFrame#stepRail QLabel[role="status"][tone="running"] { color: #2563eb; }
QFrame#stepRail QLabel[role="status"][tone="done"] { color: #1a7f37; }
QFrame#stepRail QLabel[role="status"][tone="failed"] { color: #b42318; }
QFrame#stepRail QPushButton { border: 1px solid #c9ced6; border-radius: 6px; padding: 3px 10px;
                              background: #ffffff; color: #1f2328; }
QFrame#stepRail QPushButton:hover { background: #eef1f5; }
QFrame#stepRail QPushButton:pressed { background: #e2e6ec; }
QFrame#stepRail QPushButton:disabled { color: #a8aeb6; border-color: #e3e6ea; background: #fafbfc; }
QFrame#stepRail QPushButton[kind="primary"] { background: #2563eb; border-color: #2563eb; color: #ffffff;
                                              font-weight: 600; }
QFrame#stepRail QPushButton[kind="primary"]:hover { background: #1d4fd0; }
QFrame#stepRail QPushButton[kind="primary"]:pressed { background: #1a45b8; }
QFrame#stepRail QPushButton[kind="stop"] { background: #fff4f2; border-color: #e3a199; color: #b42318;
                                           font-weight: 600; }
QFrame#stepRail QPushButton[kind="stop"]:hover { background: #ffe6e2; }
QFrame#stepRail QPushButton[place="list"] { text-align: left; padding: 4px 8px; }
QFrame#stepRail QPushButton[place="list"][kind="plain"] { border-color: transparent; background: transparent; }
QFrame#stepRail QPushButton[place="list"][kind="plain"]:hover { background: #e9edf2; }
QFrame#stepRail QPushButton[place="list"][kind="plain"]:disabled { background: transparent;
                                                                   border-color: transparent; }
QFrame#stepRail QPushButton[place="icon"] { padding: 0px; border-color: transparent; background: transparent; }
QFrame#stepRail QPushButton[place="icon"]:hover { background: #e9edf2; }
QFrame#stepRail QPushButton[place="icon"][kind="stop"] { background: #fff4f2; border-color: #e3a199; }
"""

_pixmaps = {}


def pixmap(name, color, size=16, room=0):
    """An icon of ICONS in a color, sharp on every screen. room: empty pixels right of it, before the text of a
    button."""
    key = (name, color, size, room)
    if key not in _pixmaps:
        scale = 3
        svg = _SVG.replace("{body}", ICONS[name]).replace("{c}", color)
        pm = QPixmap((size + room) * scale, size * scale)
        pm.fill(Qt.transparent)
        painter = QPainter(pm)
        QSvgRenderer(QByteArray(svg.encode())).render(painter, QRectF(0, 0, size * scale, size * scale))
        painter.end()
        pm.setDevicePixelRatio(scale)
        _pixmaps[key] = pm
    return _pixmaps[key]


def _restyle(widget, **properties):
    """Set properties that the style sheet asks for. True if one has changed."""
    changed = False
    for name, value in properties.items():
        if widget.property(name) != value:
            widget.setProperty(name, value)
            changed = True
    if changed:
        widget.style().unpolish(widget)
        widget.style().polish(widget)
    return changed


def dress(button, icon=None, kind=None, place=None):
    """Give a button the look of the rail: 'plain', 'primary' (the next thing to do) or 'stop', with an icon of
    ICONS in the color of its text. Left out: as it was."""
    if icon is not None:
        button.setProperty("railIcon", icon)
    properties = {}
    if kind is not None:
        properties["kind"] = kind
    if place is not None:
        properties["place"] = place
    changed = _restyle(button, **properties)
    name = button.property("railIcon")
    if name and (changed or icon is not None):
        color = {"primary": "#ffffff", "stop": RED}.get(button.property("kind"), "#475160")
        room = 4 if button.text() else 0
        qicon = QIcon()
        qicon.addPixmap(pixmap(name, color, room=room), QIcon.Normal)
        qicon.addPixmap(pixmap(name, FAINT, room=room), QIcon.Disabled)
        button.setIcon(qicon)
        button.setIconSize(QSize(16 + room, 16))


class Mark(QWidget):
    """The round mark of a step, with the line to the step below it."""

    SIZE = 22

    def __init__(self, number, last=False):
        super().__init__()
        self.number, self.last, self.state = number, last, IDLE
        self.setFixedWidth(26)
        self.setMinimumHeight(self.SIZE + 2)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)

    def set_state(self, state):
        if state != self.state:
            self.state = state
            self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        size = self.SIZE
        middle = 1 + size / 2
        if not self.last:
            p.setPen(QPen(QColor(GREEN if self.state == DONE else LINE), 2))
            p.drawLine(QPointF(middle, size + 3), QPointF(middle, self.height()))
        circle = QRectF(1, 1, size, size)
        fill = {DONE: GREEN, RUNNING: BLUE, NEXT: BLUE, FAILED: RED}.get(self.state)
        if fill:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(fill))
        else:
            p.setPen(QPen(QColor("#b6bcc4"), 1.4))
            p.setBrush(QColor("#ffffff"))
        p.drawEllipse(circle)
        if self.state == DONE:
            check = QPainterPath()
            check.moveTo(middle - 4.6, middle + 0.3)
            check.lineTo(middle - 1.4, middle + 3.4)
            check.lineTo(middle + 4.8, middle - 3.2)
            p.setPen(QPen(QColor("#ffffff"), 1.9, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            p.drawPath(check)
            return
        font = QFont(self.font())
        font.setPixelSize(12)
        font.setBold(True)
        p.setFont(font)
        p.setPen(QColor("#ffffff" if fill else ("#8b929a" if self.state == WAITING else MUTED)))
        p.drawText(circle.adjusted(0, -1, 0, -1), Qt.AlignCenter, "!" if self.state == FAILED else str(self.number))


def _bold_width(button):
    """The width that a button needs when it is the next thing to do, with its text in bold (see STYLE). The text is
    measured as Qt does for the size of a button: otherwise the width differs by a pixel once the button is bold."""
    button.ensurePolished()
    font = QFont(button.font())
    font.setWeight(QFont.DemiBold)
    plain, bold = (metrics.size(Qt.TextShowMnemonic, button.text()).width()
                   for metrics in (button.fontMetrics(), QFontMetrics(font, button)))
    return button.sizeHint().width() + max(bold - plain, 0)


class Step(QWidget):
    """One step of the rail: mark, title, status, its button, and a list of buttons below."""
    SPACING, HEAD_SPACING = 10, 6       # between mark and content, and between title and button

    def __init__(self, number, title):
        super().__init__()
        self.action = None
        self._list_end = 0          # buttons of the list from here on stay at its end
        line = QHBoxLayout(self)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(self.SPACING)
        self.mark = Mark(number)
        line.addWidget(self.mark)

        self.content = QWidget()
        box = QVBoxLayout(self.content)
        box.setContentsMargins(0, 0, 0, 14)
        box.setSpacing(3)
        head = QHBoxLayout()
        head.setSpacing(self.HEAD_SPACING)
        self.title_label = QLabel(title)
        self.title_label.setProperty("role", "title")
        font = QFont(self.title_label.font())
        font.setPointSizeF(font.pointSizeF() + 1)
        self.title_label.setFont(font)
        self.title_label.setMinimumHeight(self.mark.SIZE + 2)
        head.addWidget(self.title_label, 1)
        self.slot = QHBoxLayout()           # the button of the step, or Stop
        self.slot.setContentsMargins(0, 0, 0, 0)
        head.addLayout(self.slot)
        box.addLayout(head)
        self.status_label = QLabel()
        self.status_label.setProperty("role", "status")
        self.status_label.setWordWrap(True)
        self.status_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        font = QFont(self.status_label.font())
        font.setPointSizeF(font.pointSizeF() - 0.5)
        self.status_label.setFont(font)
        self.status_label.setVisible(False)
        box.addWidget(self.status_label)
        self.list_layout = QVBoxLayout()
        self.list_layout.setContentsMargins(0, 2, 0, 0)
        self.list_layout.setSpacing(2)
        box.addLayout(self.list_layout)
        line.addWidget(self.content, 1)

    def set_action(self, button, icon=None):
        """The button of the step, right of its title."""
        self.action = button
        dress(button, icon, "plain", "head")
        self.slot.addWidget(button)

    def add_to_list(self, button, icon=None, at_end=False):
        """A button in the list below the step. at_end: it stays below the ones that are added later."""
        dress(button, icon, "plain", "list")
        if at_end:
            self.list_layout.addWidget(button)
        else:
            self.list_layout.insertWidget(self._list_end, button)
            self._list_end += 1

    def needed_width(self, stop_button=None):
        """The width that the texts of this step need: the title with its button beside it, or with Stop, and the
        list. In every state: the button of the next thing to do is bold."""
        beside = [_bold_width(button) for button in (self.action, stop_button) if button is not None]
        needed = self.title_label.sizeHint().width()
        if self.action is not None:
            needed += self.HEAD_SPACING + max(beside)
        return self.mark.width() + self.SPACING + max([needed] + [_bold_width(b) for b in self.list_buttons()])

    def list_buttons(self):
        return [self.list_layout.itemAt(i).widget() for i in range(self.list_layout.count())]

    def show_state(self, state, status="", tone="", title=None):
        """Where the step stands, with one or two lines of status (tone: '', 'running', 'done', 'failed')."""
        self.mark.set_state(state)
        if title is not None and title != self.title_label.text():
            self.title_label.setText(title)
        _restyle(self.title_label, dim="true" if state == WAITING else "false")
        if status != self.status_label.text():
            self.status_label.setText(status)
        self.status_label.setVisible(bool(status))
        _restyle(self.status_label, tone=tone)
        self.setToolTip(self.title_label.text() + (": " + status.replace("\n", ", ") if status else "")
                        if not self.content.isVisibleTo(self) else "")

    def set_folded(self, folded, last):
        self.content.setVisible(not folded)
        if folded:
            self.setFixedHeight(self.mark.SIZE + (4 if last else 22))
        else:
            self.setMinimumHeight(0)
            self.setMaximumHeight(16777215)


class StepRail(QFrame):
    folded_changed = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("stepRail")
        self.setStyleSheet(STYLE)
        self.steps = {}
        self.stop_button = None
        self._running = None
        self._folded = False
        self._width = WIDTH         # not folded. It only grows, so that the log beside it stays where it is

        self.box = QVBoxLayout(self)
        self.box.setSpacing(0)
        self.head = QHBoxLayout()
        self.caption = QLabel("STEPS")
        self.caption.setProperty("role", "caption")
        font = QFont(self.caption.font())
        font.setPointSizeF(font.pointSizeF() - 1.5)
        self.caption.setFont(font)
        self.head.addWidget(self.caption, 1)
        self.fold_button = QPushButton()
        self.fold_button.setFixedSize(26, 24)
        self.fold_button.setFocusPolicy(Qt.NoFocus)
        self.fold_button.clicked.connect(lambda: self.set_folded(not self._folded))
        self.head.addWidget(self.fold_button)
        self.box.addLayout(self.head)
        self.box.addSpacing(8)
        self.steps_layout = QVBoxLayout()
        self.steps_layout.setSpacing(0)
        self.box.addLayout(self.steps_layout)
        # Stop of the folded rail, where the buttons of the steps are not shown
        self.folded_stop = QPushButton()
        self.folded_stop.setFixedSize(26, 24)
        self.folded_stop.setToolTip("Stop")
        dress(self.folded_stop, "stop", "stop", "icon")
        self.folded_stop.clicked.connect(lambda: self.stop_button.click() if self.stop_button else None)
        self.folded_stop.setVisible(False)
        self.box.addSpacing(8)
        self.box.addWidget(self.folded_stop)
        self.box.addStretch(1)
        self._apply_fold()

    def add_step(self, key, title):
        for step in self.steps.values():
            step.mark.last = False
        step = Step(len(self.steps) + 1, title)
        step.mark.last = True
        self.steps[key] = step
        self.steps_layout.addWidget(step)
        self._apply_fold()
        return step

    def set_stop_button(self, button):
        """The button that ends what is going on. It is shown in the step that set_running() names."""
        self.stop_button = button
        dress(button, "stop", "stop", "head")
        button.setVisible(False)

    def set_running(self, key):
        """Stop takes the place of the button of this step. None: nothing is going on."""
        self._running = key if key in self.steps else None
        for name, step in self.steps.items():
            if step.action is not None:
                step.action.setVisible(name != self._running)
        if self.stop_button is not None:
            if self._running is not None:
                self.steps[self._running].slot.addWidget(self.stop_button)
            self.stop_button.setVisible(self._running is not None)
        self.folded_stop.setVisible(self._folded and self._running is not None)

    def running(self):
        return self._running

    def is_folded(self):
        return self._folded

    def set_folded(self, folded):
        folded = bool(folded)
        if folded == self._folded:
            return
        self._folded = folded
        self._apply_fold()
        self.folded_changed.emit(folded)

    def event(self, event):
        # LayoutRequest: a text or a button has changed, or the font
        if event.type() in (QEvent.LayoutRequest, QEvent.Show):
            self._fit_width()
        return super().event(event)

    def _fit_width(self):
        """Wide enough for all titles and buttons: with the fonts of some screens, WIDTH is not."""
        if self._folded or not self.steps:
            return
        margins = self.box.contentsMargins()
        needed = max(step.needed_width(self.stop_button) for step in self.steps.values())
        needed += margins.left() + margins.right() + 2          # 2: the border
        if needed > self._width:
            self._width = needed
            self.setFixedWidth(needed)

    def _apply_fold(self):
        folded = self._folded
        self.setFixedWidth(FOLDED_WIDTH if folded else self._width)
        self.box.setContentsMargins(9 if folded else 12, 8, 9 if folded else 10, 8)
        self.caption.setVisible(not folded)
        dress(self.fold_button, "unfold" if folded else "fold", "plain", "icon")
        self.fold_button.setToolTip("Show the steps with their buttons" if folded
                                    else "Fold the steps to a narrow strip: more room for the log")
        steps = list(self.steps.values())
        for step in steps:
            step.set_folded(folded, last=step is steps[-1])
            status = step.status_label.text()
            step.setToolTip(step.title_label.text() + (": " + status.replace("\n", ", ") if status else "")
                            if folded else "")
        self.folded_stop.setVisible(folded and self._running is not None)
