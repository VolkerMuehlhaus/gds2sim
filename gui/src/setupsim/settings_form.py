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

"""A form for the settings of a simulator, made from their description in gds2sim (core/settings.py).

The description gives each setting a type, a label, a unit, a help text, a group and a level. The form shows the
groups as boxes, one row per setting: a field for a number or a text, a list for a setting with choices or a switch
(with a first entry that sets nothing, where the setting can be left open), one list per box side for a setting with choices that has a value per side, and a check box per choice for a setting whose value is a list of choices. Another setting with a list or a
dictionary as value that has no window of its own is a text field, written as in a model script. So the settings of
a new simulator always get a field.

The form knows no setting by name. What a tab adds for single settings (a button, a note) goes behind the field of
the row: Field.add().
"""

import ast
import numbers
import textwrap

from PySide6.QtCore import QPoint
from PySide6.QtWidgets import (QCheckBox, QComboBox, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QScrollArea,
                               QVBoxLayout, QWidget)

from gds2sim.core import settings as described

try:
    import simulator_choice
    from setup_common import COMBO_STYLE_OPTIONAL, COMBO_STYLE_REQUIRED, EDIT_STYLE_OPTIONAL, EDIT_STYLE_REQUIRED
except ImportError:
    from . import simulator_choice
    from .setup_common import COMBO_STYLE_OPTIONAL, COMBO_STYLE_REQUIRED, EDIT_STYLE_OPTIONAL, EDIT_STYLE_REQUIRED


# ---------------------------------------------------------------- values and their text, no Qt

class FormError(ValueError):
    """A field has no valid value. The text is for the designer."""

    def __init__(self, text, field=None):
        super().__init__(text)
        self.field = field


def is_literal(setting):
    """The value is written as in a model script: a list, a dictionary, or one value per box side."""
    return setting.type in ("list", "dict") or bool(setting.per_side)


def to_text(setting, value):
    """The text of a value in a field. None: no value, an empty field."""
    if value is None:
        return ""
    if is_literal(setting):
        return repr(value)
    whole = isinstance(value, numbers.Real) and not isinstance(value, bool) and float(value).is_integer()
    if setting.type == "int" and whole:
        return str(int(value))
    return str(value)


def from_text(setting, text):
    """The value of the text in a field, None for an empty field. Raises ValueError for a text that is no value of
    this type. The limits of the setting are not checked here."""
    text = str(text).strip()
    if text == "":
        return None
    if is_literal(setting):
        try:
            return ast.literal_eval(text)
        except (ValueError, SyntaxError):
            if setting.type == "text":
                return text        # one word for all sides
            raise ValueError(text) from None
    if setting.type == "int":
        try:
            return int(text)
        except ValueError:
            number = float(text)     # 2e6
            if not number.is_integer():
                raise
            return int(number)
    if setting.type == "float":
        return float(text)
    if setting.type == "bool":
        if text.lower() in ("1", "true", "yes", "on"):
            return True
        if text.lower() in ("0", "false", "no", "off"):
            return False
        raise ValueError(text)
    return text


def label_text(setting):
    """The label of a row: the name of the setting, with the unit of the value. A name that ends with a note in
    brackets, as in "... (optional)", gets the unit into the same brackets: "... (µm, optional)"."""
    name = setting.label or setting.key
    if not setting.gui_unit:
        return name
    if name.endswith(")") and " (" in name:
        name, note = name[:-1].rsplit(" (", 1)
        return f"{name} ({setting.gui_unit}, {note})"
    return f"{name} ({setting.gui_unit})"


def error_text(setting):
    text = f"Not a valid value for {setting.label or setting.key}: it must be {described.allowed_text(setting)}."
    return text + (" " + setting.limit_note if setting.limit_note else "")


def start_value(setting, preference=None):
    """The value of a setting in a new project: the stored preference, else the start value of the description.
    preference: a function that returns the stored preference of a key, or None."""
    stored = preference(setting.key) if preference else None
    if stored is not None and str(stored).strip() != "":
        try:
            value = stored if isinstance(stored, bool) else from_text(setting, stored)
        except ValueError:
            value = None
        if value is not None and described.is_allowed(setting, value):
            return value
    return setting.default if setting.gui_default is None else setting.gui_default


def preference_values(simulator, preference=None):
    """The settings that are not part of a project, but preferences of the user on this computer (e.g. the limits of
    Palace's linear solver): {key: value}, from the stored preference or the default."""
    return {key: start_value(setting, preference) for key, setting in simulator.settings.items()
            if setting.scope == "preference"}


is_active = described.is_active


# ---------------------------------------------------------------- the form

class ListBox(QComboBox):
    """A list that leaves the mouse wheel to the scroll area around it: scrolling over the rows must not change a
    setting."""

    def wheelEvent(self, event):
        event.ignore()


class RowsArea(QScrollArea):
    """The place for the boxes of a tab, with a scroll bar when the window is too low for them. Boxes go into the
    layout `rows`."""

    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QScrollArea.Shape.NoFrame)
        content = QWidget()
        outer = QVBoxLayout(content)
        outer.setContentsMargins(0, 0, 0, 0)
        self.rows = QVBoxLayout()
        outer.addLayout(self.rows)
        outer.addStretch()
        self.setWidget(content)
        # the background of the tab, not that of a window
        content.setAutoFillBackground(False)
        self.viewport().setAutoFillBackground(False)

    def show_widget(self, widget):
        """Scroll until a field is in view, all of it: Qt takes a line edit as visible when its text cursor is."""
        self.widget().layout().activate()
        self.ensureWidgetVisible(widget)
        top = widget.mapTo(self.viewport(), QPoint(0, 0)).y()
        bar = self.verticalScrollBar()
        if top < 0:
            bar.setValue(bar.value() + top)
        elif top + widget.height() > self.viewport().height():
            bar.setValue(bar.value() + top + widget.height() - self.viewport().height())


class SideChoices(QWidget):
    """One list per box side, for a setting with choices and one value per side: xmin and xmax in the first line,
    then y and z."""

    def __init__(self, setting, style):
        super().__init__()
        self.setting = setting
        self.boxes = []
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(4)
        labels = setting.choice_labels or [str(choice) for choice in setting.choices]
        for index, side in enumerate(described.SIDES[:setting.per_side]):
            box = ListBox()
            for value, text in zip(setting.choices, labels):
                box.addItem(text, value)
            box.setStyleSheet(style)
            widest = max(box.fontMetrics().horizontalAdvance(text) for text in labels)
            box.setFixedWidth(widest + 40)      # room for the arrow and the frame
            box.setAccessibleName(f"{setting.label or setting.key} {side}")
            name = QLabel(side)
            grid.addWidget(name, index // 2, 3 * (index % 2))
            grid.addWidget(box, index // 2, 3 * (index % 2) + 1)
            self.boxes.append(box)
        grid.setColumnMinimumWidth(2, 12)       # between the two sides of an axis

    def on_change(self, function):
        for box in self.boxes:
            box.currentIndexChanged.connect(lambda *_: function())

    def values(self):
        return [box.currentData() for box in self.boxes]

    def set_values(self, values):
        """Show one value per side, or one for all sides. Returns False for values that the lists don't have."""
        if isinstance(values, str):
            if values.strip()[:1] in "[(":
                try:
                    values = ast.literal_eval(values)       # the text of a text field
                except (ValueError, SyntaxError):
                    return False
            else:
                values = [values.strip()] * len(self.boxes)
        if not isinstance(values, (list, tuple)) or len(values) != len(self.boxes):
            return False
        places = [box.findData(value) for box, value in zip(self.boxes, values)]
        if min(places) < 0:
            return False
        for box, place in zip(self.boxes, places):
            box.setCurrentIndex(place)
        return True

    def setToolTip(self, text):
        super().setToolTip(text)
        for box in self.boxes:
            box.setToolTip(text)


class CheckChoices(QWidget):
    """One check box per choice, for a setting whose value is a list of its choices. None checked: no value, the
    default of the setting is used."""

    def __init__(self, setting):
        super().__init__()
        self.setting = setting
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        labels = setting.choice_labels or [str(choice) for choice in setting.choices]
        self.boxes = {}
        for value, text in zip(setting.choices, labels):
            self.boxes[value] = QCheckBox(text)
            self.boxes[value].setAccessibleName(f"{setting.label or setting.key}: {text}")
            layout.addWidget(self.boxes[value])

    def on_change(self, function):
        for box in self.boxes.values():
            box.toggled.connect(lambda *_: function())

    def values(self):
        """The checked choices, in the order of the choices. None if no box is checked."""
        return [value for value, box in self.boxes.items() if box.isChecked()] or None

    def set_values(self, values):
        """Check these choices. Returns False for a value that is not a choice."""
        if isinstance(values, str):
            text = values.strip()
            if text[:1] in "[(":
                try:
                    values = ast.literal_eval(text)     # the text of a text field
                except (ValueError, SyntaxError):
                    return False
            else:
                values = [text] if text else []
        values = [] if values is None else values
        if not isinstance(values, (list, tuple)) or any(value not in self.boxes for value in values):
            return False
        for value, box in self.boxes.items():
            box.setChecked(value in values)
        return True

    def setToolTip(self, text):
        super().setToolTip(text)
        for box in self.boxes.values():
            box.setToolTip(text)


class Field:
    """One setting in a form: a row with its label and its field."""

    def __init__(self, setting, label_width, edit_width, preference=None):
        self.setting = setting
        self.preference = preference
        self.row = QWidget()
        self.layout = QHBoxLayout(self.row)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.label = QLabel(label_text(setting))
        self.label.setFixedWidth(label_width)
        self.layout.addWidget(self.label)

        if setting.choices and setting.per_side:
            self.widget = SideChoices(setting, COMBO_STYLE_REQUIRED if setting.required else COMBO_STYLE_OPTIONAL)
        elif setting.choices and setting.type == "list":
            self.widget = CheckChoices(setting)
        elif setting.type == "bool" and not is_literal(setting):
            self.widget = ListBox()
            for value, text in ((False, "No"), (True, "Yes")):
                self.widget.addItem(text, value)
        elif setting.choices and not is_literal(setting):
            self.widget = ListBox()
            if not setting.required and setting.default is None and setting.gui_default is None:
                # a choice that can be left open: the first entry says what happens then, and saves no value
                self.widget.addItem(setting.default_text or "not set", None)
            labels = setting.choice_labels or [str(choice) for choice in setting.choices]
            for value, text in zip(setting.choices, labels):
                self.widget.addItem(text, value)
        else:
            self.widget = QLineEdit()
        if isinstance(self.widget, (SideChoices, CheckChoices)):
            pass
        elif isinstance(self.widget, QComboBox):
            self.widget.setStyleSheet(COMBO_STYLE_REQUIRED if setting.required else COMBO_STYLE_OPTIONAL)
            texts = [self.widget.itemText(index) for index in range(self.widget.count())]
            widest = max(self.widget.fontMetrics().horizontalAdvance(text) for text in texts)
            self.widget.setFixedWidth(max(edit_width, widest + 40))     # room for the arrow and the frame
        else:
            self.widget.setStyleSheet(EDIT_STYLE_REQUIRED if setting.required else EDIT_STYLE_OPTIONAL)
            self.widget.setFixedWidth(edit_width)
        if setting.help:
            # Qt doesn't wrap a plain tool tip by itself
            for widget in (self.widget, self.label):
                widget.setToolTip("\n".join(textwrap.wrap(setting.help, 80)))
        self.layout.addWidget(self.widget)
        self.layout.addStretch()
        self._kept = None       # not None: the field can't be used now (set_available()), and this is what it had
        self._reason = None
        self.reset()

    def set_available(self, available, reason=""):
        """A text field that can't be used with what the window has now (a model temperature with a stackup
        without temperature coefficients): greyed and empty, with the reason behind it, and without a value. What it
        had comes back when it can be used again."""
        if not isinstance(self.widget, QLineEdit) or available == (self._kept is None):
            return
        if available:
            text, self._kept = self._kept, None
            self.widget.setText(text)
        else:
            self._kept = self.widget.text()
            self.widget.clear()
            if self._reason is None:
                self._reason = QLabel()
                self._reason.setEnabled(False)      # the grey of the field
                self.add(self._reason)
            self._reason.setText(reason)
        self.widget.setEnabled(available)
        # the style of the fields fixes their background, which hides Qt's look of a field that is off
        style = EDIT_STYLE_REQUIRED if self.setting.required else EDIT_STYLE_OPTIONAL
        self.widget.setStyleSheet(style if available else style + self.OFF_STYLE)
        self._reason.setVisible(not available)

    OFF_STYLE = "QLineEdit { background-color: #E6E6E6; color: #7A7A7A; }"

    def add(self, widget):
        """Put a widget behind the field: a button for a window, a unit, a note."""
        self.layout.insertWidget(self.layout.count() - 1, widget)

    def on_change(self, function):
        """Call function() when the designer changes the field."""
        if isinstance(self.widget, (SideChoices, CheckChoices)):
            self.widget.on_change(function)
        elif isinstance(self.widget, QComboBox):
            self.widget.currentIndexChanged.connect(lambda *_: function())
        else:
            self.widget.textChanged.connect(lambda *_: function())

    def raw(self):
        """What is in the field now, checked or not: for set_raw()."""
        if isinstance(self.widget, (SideChoices, CheckChoices)):
            return self.widget.values()
        if self._kept is not None:
            return self._kept
        return self.widget.currentData() if isinstance(self.widget, QComboBox) else self.widget.text()

    def set_raw(self, raw):
        """Show what another field of the same setting had. Returns False if this field can't show it."""
        if isinstance(self.widget, (SideChoices, CheckChoices)):
            return self.widget.set_values(raw)
        if isinstance(self.widget, QComboBox):
            index = self._index_of(raw)
            if index < 0:
                return False
            self.widget.setCurrentIndex(index)
        elif self._kept is not None:
            self._kept = raw if isinstance(raw, str) else to_text(self.setting, raw)
        else:
            self.widget.setText(raw if isinstance(raw, str) else to_text(self.setting, raw))
        return True

    def _index_of(self, value):
        """The entry of a list with this value, -1 if there is none. None is the entry for "not set"."""
        if value is not None:
            return self.widget.findData(value)
        return next((index for index in range(self.widget.count()) if self.widget.itemData(index) is None), -1)

    def value(self):
        """The value of the field, None for an empty one. Raises FormError if it is not a value of the setting."""
        if isinstance(self.widget, (SideChoices, CheckChoices)):
            return self.widget.values()
        if isinstance(self.widget, QComboBox):
            return self.widget.currentData()
        if self._kept is not None:
            return None         # the field can't be used now
        try:
            value = from_text(self.setting, self.widget.text())
        except ValueError:
            raise FormError(error_text(self.setting), self) from None
        if value is None:
            if self.setting.required:
                raise FormError(f"{self.setting.label or self.setting.key} needs a value.", self)
            return None
        if not described.is_allowed(self.setting, value):
            raise FormError(error_text(self.setting), self)
        return value

    def set_value(self, value):
        """Show a value. One that the field can't show (not one of the choices) gives the start value."""
        if isinstance(self.widget, (QComboBox, SideChoices, CheckChoices)):
            if not self.set_raw(value):
                self.set_raw(start_value(self.setting, self.preference))
        else:
            self.set_raw(to_text(self.setting, value))

    def reset(self):
        """Show the start value: the stored preference, else the one of the description."""
        self.set_value(start_value(self.setting, self.preference))


class SettingsForm(QWidget):
    """The settings of a simulator as boxes with rows, see the top of this file.

    skip_groups: groups of settings that have their own tab. taken: settings that have their own fields or window.
    hosted: {group: layout} for groups whose rows go into a box of the caller instead of a box of their own.
    preference: a function that returns the stored preference of a key, or None.
    scopes: which settings (simulator_choice.settings_to_show()). always_active: no row is greyed because of the
    value of another one (start values: a value can be set before the setting that switches it on)."""

    def __init__(self, simulator, skip_groups=(), taken=(), hosted=None, preference=None, label_width=250,
                 edit_width=170, parent=None, scopes=simulator_choice.SCOPES_IN_A_FORM, always_active=False):
        super().__init__(parent)
        self.simulator = simulator
        self._always_active = always_active
        self.fields = {}
        self.boxes = {}
        self._hosted = {}
        self._outside = {}      # values of settings that have fields outside the form, for active_if
        self._advanced = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(20)
        hosted = hosted or {}
        for group, settings in simulator_choice.settings_to_show(simulator, skip_groups, taken, scopes).items():
            if group in hosted:
                rows = hosted[group]
            else:
                self.boxes[group] = QGroupBox(group)
                rows = QVBoxLayout(self.boxes[group])
                layout.addWidget(self.boxes[group])
            for setting in settings:
                field = Field(setting, label_width, edit_width, preference)
                rows.addWidget(field.row)
                self.fields[setting.key] = field
                if group in hosted:
                    self._hosted[setting.key] = field
        for field in self.fields.values():
            field.on_change(self.update_active)
        self.set_advanced(False)
        self.update_active()

    @property
    def has_hosted_rows(self):
        """Does the form have rows in a box of the caller?"""
        return bool(self._hosted)

    def remove(self):
        """Take the form out of its window, also its rows in the boxes of the caller."""
        for field in self._hosted.values():
            field.row.setParent(None)
            field.row.deleteLater()
        self.setParent(None)
        self.deleteLater()

    def widget(self, key):
        """The field of a setting, None if the form doesn't have it."""
        return self.fields[key].widget if key in self.fields else None

    def labels(self):
        return [field.label for field in self.fields.values()]

    def has_advanced(self):
        return any(field.setting.level != "basic" for field in self.fields.values())

    def set_advanced(self, show):
        """Show or hide the settings that are rarely changed. A box without a row to show is hidden."""
        self._advanced = bool(show)
        for field in self.fields.values():
            field.row.setVisible(self._advanced or field.setting.level == "basic")
        for group, box in self.boxes.items():
            box.setVisible(any(not field.row.isHidden() for field in self.fields.values()
                               if field.setting.group == group))

    def set_outside(self, values):
        """The values of settings that the caller shows in fields of its own ({key: value}), for the rows that
        depend on them (active_if)."""
        self._outside.update(values)
        self.update_active()

    def update_active(self):
        """Grey the rows of settings that are not used with the values of the others (active_if)."""
        if self._always_active:
            return
        values = dict(self._outside)
        for key, field in self.fields.items():
            try:
                values[key] = field.value()
            except FormError:
                pass
        for field in self.fields.values():
            field.row.setEnabled(is_active(field.setting, values))

    def values(self):
        """{key: value} of all fields, None for an empty field. Raises FormError for the first field that has no
        valid value."""
        return {key: field.value() for key, field in self.fields.items()}

    def load(self, values, start_values=True, start_values_for_run=False):
        """Show these values. A setting without a value gets its start value, or with start_values=False the default
        of the simulator: what a model script that doesn't set it gets, so the field shows what the script does.
        start_values_for_run: the settings that say how the solver runs on this computer (engine, threads) get their
        start value also then."""
        for key, field in self.fields.items():
            if values.get(key) is not None:
                field.set_value(values[key])
            elif start_values or (start_values_for_run and field.setting.scope == "run"):
                field.reset()
            else:
                field.set_value(field.setting.default)
        self.update_active()

    def raw(self):
        return {key: field.raw() for key, field in self.fields.items()}

    def set_raw(self, raw):
        """Show what the fields of another form had, for the settings that both have."""
        for key, field in self.fields.items():
            if key in raw:
                field.set_raw(raw[key])
        self.update_active()
