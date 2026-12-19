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

"""The start values of a new model in the Preferences window: one tab per simulator, made from the description of
its settings (settings_form.py). Every setting that the Mesh tab shows has a row, and so have the solver settings
that are preferences of the user.

A start value is stored for one simulator (setup_common.simulator_preference()), and only when it differs from the
built-in one: a row that was never changed follows a later change of the built-in value.
"""

from PySide6.QtGui import QFontMetrics
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QLineEdit, QScrollArea, QVBoxLayout, QWidget

try:
    import simulator_choice
    from settings_form import FormError, ListBox, SettingsForm, to_text
    from setup_common import (COMBO_STYLE_OPTIONAL, remove_preference, set_preference, simulator_preference,
                              start_value_key)
except ImportError:
    from . import simulator_choice
    from .settings_form import FormError, ListBox, SettingsForm, to_text
    from .setup_common import (COMBO_STYLE_OPTIONAL, remove_preference, set_preference, simulator_preference,
                               start_value_key)

# also the settings that are preferences of the user (the limits of Palace's linear solver)
SCOPES = ("model", "run", "preference")


def built_in(setting):
    """the start value of a setting without a stored one"""
    return setting.default if setting.gui_default is None else setting.gui_default


class StartValuesTab(QScrollArea):
    """The start values of one simulator. skip_groups: the groups whose settings have their own tab in the program
    and one start value for all simulators. taken: settings without a start value."""

    def __init__(self, app_name, simulator, skip_groups=(), taken=(), label_width=260, edit_width=170):
        super().__init__()
        self.app_name = app_name
        self.simulator = simulator
        self.stored = simulator_preference(app_name, simulator)
        self.setWidgetResizable(True)
        self.setFrameShape(QScrollArea.Shape.NoFrame)
        inner = QWidget()
        layout = QVBoxLayout(inner)
        note = QLabel(f"What a new {simulator.label} model starts with. An open model keeps its values.")
        note.setWordWrap(True)
        layout.addWidget(note)

        # one boundary for all box sides (single sides are set in the model, Mesh tab > Advanced...)
        self.boundary = simulator_choice.box_boundary(simulator)
        self.boundary_box = None
        labels = []
        if self.boundary is not None:
            taken = tuple(taken) + (self.boundary.key,)
        self.form = SettingsForm(simulator, skip_groups=skip_groups, taken=taken, preference=self.stored,
                                 label_width=label_width, edit_width=edit_width, scopes=SCOPES, always_active=True)
        self.form.set_advanced(True)
        self.form.load({})
        for field in self.form.fields.values():
            if isinstance(field.widget, QLineEdit) and field.setting.default_text:
                field.widget.setPlaceholderText(field.setting.default_text)     # what an empty row means
        layout.addWidget(self.form)
        if self.boundary is not None:
            row = QHBoxLayout()
            label = QLabel(f"{self.boundary.label or self.boundary.key} (all sides)")
            row.addWidget(label)
            labels.append(label)
            self.boundary_box = ListBox()
            self.boundary_box.setStyleSheet(COMBO_STYLE_OPTIONAL)
            self.boundary_box.setFixedWidth(edit_width)
            for text, value in simulator_choice.box_boundary_names(self.boundary).items():
                self.boundary_box.addItem(text, value)
            row.addWidget(self.boundary_box)
            row.addStretch()
            box = self.form.boxes.get(self.boundary.group)
            (box.layout() if box is not None else layout).addLayout(row)
            self._show_boundary()
        layout.addStretch()
        labels += self.form.labels()
        widest = max([QFontMetrics(lbl.font()).horizontalAdvance(lbl.text()) for lbl in labels] or [label_width])
        for lbl in labels:
            lbl.setFixedWidth(widest + 10)
        self.setWidget(inner)

    def _built_in_boundary(self):
        sides = built_in(self.boundary)
        return sides[0] if isinstance(sides, (list, tuple)) and sides else sides

    def _show_boundary(self):
        stored = self.stored(self.boundary.key)
        for value in (stored, self._built_in_boundary()):
            index = self.boundary_box.findData(value)
            if index >= 0:
                self.boundary_box.setCurrentIndex(index)
                return

    def _values(self):
        """{key: value} of the rows, None for an empty row. Raises FormError."""
        values = {}
        for key, field in self.form.fields.items():
            if isinstance(field.widget, QLineEdit) and field.widget.text().strip() == "":
                values[key] = None      # the built-in start value, also for a setting that a model must have
            else:
                values[key] = field.value()
        return values

    def problem(self):
        """the message for the first row that has no valid value, "" if there is none"""
        try:
            self._values()
        except FormError as error:
            return f"{self.simulator.label}: {error}"
        return ""

    def save(self):
        for key, value in self._values().items():
            setting = self.form.fields[key].setting
            name = start_value_key(self.simulator, key)
            if value is None or value == built_in(setting):
                remove_preference(self.app_name, name)
            else:
                set_preference(self.app_name, name, to_text(setting, value))
        if self.boundary_box is not None:
            name = start_value_key(self.simulator, self.boundary.key)
            if self.boundary_box.currentData() == self._built_in_boundary():
                remove_preference(self.app_name, name)
            else:
                set_preference(self.app_name, name, self.boundary_box.currentData())

    def reset(self):
        """Show the start values again, after the stored ones were removed."""
        self.form.load({})
        if self.boundary_box is not None:
            self._show_boundary()
