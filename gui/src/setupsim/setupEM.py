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


import sys, json, os, ast, webbrowser, argparse, shutil, re, glob, subprocess, textwrap
import numpy as np
import importlib.util
from scipy.interpolate import interp1d
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QHBoxLayout, QVBoxLayout,
    QLabel, QLineEdit,QComboBox,QTableWidget,QHeaderView,
    QPushButton, QFileDialog, QTabWidget, QMessageBox, QGroupBox,
    QCheckBox, QAbstractItemView,QStyleFactory,QTableWidgetItem, QPlainTextEdit, QDialog,
    QDialogButtonBox, QSplitter, QStyle, QStyledItemDelegate,
    )
from PySide6.QtGui import QAction, QColor, QTextCharFormat, QFont, QFontMetrics, QSyntaxHighlighter, QPainter, QPen, QActionGroup, \
    QIntValidator, QPalette
from PySide6.QtCore import Qt, QRegularExpression, QProcess, QRect, QStandardPaths, QTimer


from gds2sim.palace import *
from gds2sim import run as solver_run       # the run plan that a build leaves in the folder of a model
from gds2sim.core.messages import ModelError
from gds2sim.core import ports as core_ports
from gds2sim.core import settings as settings_description
from gds2sim.core import temperature as model_temperature

# shared building blocks used by both setupEM.py and setupThermal.py
# __package__ is None/"" when this file is run directly (e.g. `python setupEM.py`)
# rather than imported as part of the setupEM package, so relative import fails.
if __package__ in (None, ""):
    from setup_common import (
        MERGE_POLYGON_SIZE_DEFAULT,
        stackup_gds_layer_numbers, EDIT_STYLE_OPTIONAL, EDIT_STYLE_REQUIRED, COMBO_STYLE_REQUIRED, COMBO_STYLE_OPTIONAL,
        SECONDARY_BUTTON_WIDTH,
        FileDropLineEdit, FileInputTab, PythonHighlighter, CodeEditor, CodePane,
        VectorWidget, PopUpWindow, CreateModelTabBase, MainWindowBase, RefinedCellsizeOverrideDialog,
        MARGIN_SIDES, as_side_values, format_number_text, most_common_value, margin_from_saved, margin_to_saved,
        epsilon_to_color, default_stackup_dielectric_label, default_stackup_metal_label,
        next_available_source_layer, update_missing_layer_column, ensure_table_rows, TABLE_MIN_ROWS,
        get_preference, get_preference_bool, set_preference, clear_preferences, simulator_preference,
        TEMPERATURE_UNITS, TEMPERATURE_UNIT_PREFERENCE,
        eval_simple_python_expression, collect_module_level_constants,
        find_paraview_exe, FILL_FACTOR_CORRECTION_SOLVERS, PALACE_LINEAR_SOLVER_SETTINGS,
        GDS2PALACE_CONDUCTOR_MODELS, MODEL_KIND_EM,
    )
    from palace_results import build_results_summary, find_output_dir, find_paraview_files
    from script_model import ScriptModel
    from config_update import layout_differences, port_differences
    from cli_common import (add_version_argument, start_file_errors, app_of_start_file, add_settings_file_argument,
                             use_settings_file_argument)
    import one_window
    from script_writer import em_script_text
    import simulator_choice
    from settings_form import ListBox, RowsArea, SettingsForm, FormError, preference_values, start_value
    from start_values import StartValuesTab
else:
    from .setup_common import (
        MERGE_POLYGON_SIZE_DEFAULT,
        stackup_gds_layer_numbers, EDIT_STYLE_OPTIONAL, EDIT_STYLE_REQUIRED, COMBO_STYLE_REQUIRED, COMBO_STYLE_OPTIONAL,
        SECONDARY_BUTTON_WIDTH,
        FileDropLineEdit, FileInputTab, PythonHighlighter, CodeEditor, CodePane,
        VectorWidget, PopUpWindow, CreateModelTabBase, MainWindowBase, RefinedCellsizeOverrideDialog,
        MARGIN_SIDES, as_side_values, format_number_text, most_common_value, margin_from_saved, margin_to_saved,
        epsilon_to_color, default_stackup_dielectric_label, default_stackup_metal_label,
        next_available_source_layer, update_missing_layer_column, ensure_table_rows, TABLE_MIN_ROWS,
        get_preference, get_preference_bool, set_preference, clear_preferences, simulator_preference,
        TEMPERATURE_UNITS, TEMPERATURE_UNIT_PREFERENCE,
        eval_simple_python_expression, collect_module_level_constants,
        find_paraview_exe, FILL_FACTOR_CORRECTION_SOLVERS, PALACE_LINEAR_SOLVER_SETTINGS,
        GDS2PALACE_CONDUCTOR_MODELS, MODEL_KIND_EM,
    )
    from .palace_results import build_results_summary, find_output_dir, find_paraview_files
    from .script_model import ScriptModel
    from .config_update import layout_differences, port_differences
    from .cli_common import (add_version_argument, start_file_errors, app_of_start_file, add_settings_file_argument,
                             use_settings_file_argument)
    from . import one_window
    from .script_writer import em_script_text
    from . import simulator_choice
    from .settings_form import ListBox, RowsArea, SettingsForm, FormError, preference_values, start_value
    from .start_values import StartValuesTab


'''
Ubuntu 24.04 Notice:

Error message:
qt.qpa.plugin: From 6.5.0, xcb-cursor0 or libxcb-cursor0 is needed to load the Qt xcb platform plugin. qt.qpa.plugin: Could not load the Qt platform plugin "xcb" in "" even though it was found.

Solution:
sudo apt update
sudo apt install libxcb-cursor0 libxcb-xinerama0 libxcb-xkb1 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-randr0 libxcb-render-util0 libxcb-render0 libxcb-shape0 libxcb-shm0 libxcb-sync1 libxcb-xfixes0 libxcb-xinput0 libxcb-xv0 libxcb-util1 libxkbcommon-x11-0

'''


CONFIG_SUFFIX = "simcfg"  # file suffix for native config file used here
APP_NAME = "setupEM" # name of this application in settings files (.simcfg) and stored preferences
PROGRAM_NAME = "setupSim"   # what the user sees


saved_values = {} # dictionary of user input in this application
simulation_ports = simulation_setup.all_simulation_ports() # store port settings

# the column of the port number in the port table: the last one of the model, shown first. A port number twice is
# one port with the shapes of all its rows in parallel (e.g. the two halves of a GSG pad)
PORT_COLUMN = 9


class PortGroupDelegate(QStyledItemDelegate):
    """the port table: a line above the first row of each port after the first, so that the rows of a port of
    several parts read as one"""

    def __init__(self, tab):
        super().__init__(tab.portslist)
        self.tab = tab

    def paint(self, painter, option, index):
        super().paint(painter, option, index)
        if index.row() in self.tab._port_starts:
            painter.save()
            color = QColor(option.palette.color(QPalette.ColorRole.Text))
            color.setAlpha(130)
            painter.setPen(QPen(color, 2))
            painter.drawLine(option.rect.left(), option.rect.top() + 1, option.rect.right(), option.rect.top() + 1)
            painter.restore()



def simulation_ports_to_struct (simulation_ports):
    # convert simulation ports to a strcuture that can be serialized to JSON output
    all_ports_list = []
    # a port on several layers: one entry for each layer, with the same number
    for sim_port in sorted(simulation_ports.ports + getattr(simulation_ports, "elements", []),
                           key=lambda p: p.portnumber):
        port = {}
        port['portnumber'] = sim_port.portnumber
        port['source_layernum'] = sim_port.source_layernum
        port['target_layername'] = sim_port.target_layername
        port['from_layername'] = sim_port.from_layername
        port['to_layername'] = sim_port.to_layername
        port['direction'] = sim_port.direction
        port['port_Z0'] = sim_port.port_Z0
        port['voltage'] = sim_port.voltage
        all_ports_list.append(port)
    return all_ports_list



# Palace peak memory against the unknowns: the fits are in the library, with the runs that they come from
# (gds2sim/simulators/palace/estimate.py), so that the estimate of a model and this note use the same numbers
from gds2sim.simulators.palace.estimate import MEMORY_TYPICAL as _RAM_TYPICAL, MEMORY_UPPER as _RAM_UPPER  # noqa: E402
_RAM_NOTE_TOOLTIP = ("Estimated peak RAM of Palace at this number of degrees of freedom, summed over all MPI ranks.\n"
                     "Typical: Palace 0.20, the version that setupSim installs. Up to: Palace 0.19, the\n"
                     "version of the pip package palace-solver, which needs about 1.6 times as much.\n"
                     "Measured with 16 MPI ranks; fewer ranks usually need somewhat less.")

# readable on both the light and the dark Windows palette; the note also starts with a
# warning sign so the over-limit state isn't signalled by color alone. The normal style
# is explicit rather than "": clearing a widget's stylesheet doesn't reliably undo the
# color/bold it had set, so the note stayed orange after the warning went away.
_RAM_NOTE_STYLE_OVER_LIMIT = "color: #d35400; font-weight: bold;"
_RAM_NOTE_STYLE_NORMAL = "color: palette(window-text); font-weight: normal;"

def amr_ram_estimate_gb(max_dof_text, order=2):
    """(typical, upper bound) estimated Palace peak RAM in GB for an AMR maximum DOF value at FEM order 1, 2 or 3,
    or None if max_dof_text isn't an integer. See _RAM_TYPICAL and _RAM_UPPER."""
    try:
        mdof = int(max_dof_text) / 1e6
    except ValueError:
        return None
    (a, b), (c, d) = _RAM_TYPICAL.get(order, _RAM_TYPICAL[2]), _RAM_UPPER.get(order, _RAM_UPPER[2])
    return a + b * mdof, c + d * mdof


def amr_ram_note_text(max_dof_text, order=2):
    """Short one-line RAM estimate for an AMR maximum DOF value ("" if not an integer)."""
    estimate = amr_ram_estimate_gb(max_dof_text, order)
    if estimate is None:
        return ""
    typical, worst = estimate
    return f"~{typical:.0f} GB RAM (up to {worst:.0f} GB)"


def update_amr_ram_estimate(max_dof_text, ram_limit_text, note_label, order=2):
    """Show the estimated Palace peak RAM for an AMR maximum DOF value in note_label,
    as a warning if the upper bound exceeds the "Stop the solver if memory exceeds" limit."""
    estimate = amr_ram_estimate_gb(max_dof_text, order)
    try:
        limit = float(ram_limit_text)
    except ValueError:
        limit = None
    over_limit = estimate is not None and limit is not None and estimate[1] > limit

    note = amr_ram_note_text(max_dof_text, order)
    if over_limit:
        note = f"⚠ {note} - above {limit:g} GB memory stop limit"
    note_label.setText(note)
    note_label.setToolTip(_RAM_NOTE_TOOLTIP if note else "")
    note_label.setStyleSheet(_RAM_NOTE_STYLE_OVER_LIMIT if over_limit else _RAM_NOTE_STYLE_NORMAL)


def palace_solver_preferences(app_name):
    """(solver_maxits, solver_tol) from Preferences > Palace, each falling back to
    gds2palace's default (400, 1e-6) if the stored value is not valid."""
    try:
        maxits = int(get_preference(app_name, "solver_maxits", "400"))
        if maxits < 1:
            raise ValueError
    except (TypeError, ValueError):
        maxits = 400
    try:
        tol = float(get_preference(app_name, "solver_tol", "1e-6"))
        if not (0 < tol < 1):
            raise ValueError
    except (TypeError, ValueError):
        tol = 1e-6
    return maxits, tol


# ---------- OTHER TABS ----------


_WARNING_ICON = None


def _warning_icon():
    """An amber warning triangle with '!', the same on every platform."""
    global _WARNING_ICON
    if _WARNING_ICON is None:
        from PySide6.QtCore import QPointF
        from PySide6.QtGui import QIcon, QPixmap, QPolygonF, QBrush
        pixmap = QPixmap(32, 32)
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(QColor("#9a6700"), 1.5))
        painter.setBrush(QBrush(QColor("#f2b01e")))
        painter.drawPolygon(QPolygonF([QPointF(16, 3), QPointF(30, 28), QPointF(2, 28)]))
        painter.setPen(QPen(QColor("#3d2a00"), 3.2))
        painter.drawLine(QPointF(16, 11), QPointF(16, 19))
        painter.drawPoint(QPointF(16, 24))
        painter.end()
        _WARNING_ICON = QIcon(pixmap)
    return _WARNING_ICON

class FrequenciesTab(QWidget):
    def __init__(self, MainWindow):
        super().__init__()

        self.MainWindow = MainWindow # parent = MainWindow

        self.main_layout = QVBoxLayout()
        self.main_layout.setAlignment(Qt.AlignTop)

        # ---------- SWEEP GROUP ----------
        self.sweep_group = QGroupBox("Adaptive frequency sweep")
        self.sweep_layout = QHBoxLayout()
        # other frequency settings of the simulator of the window (the number of frequency points of openEMS):
        # rows made from the description of the settings, see simulator_changed()
        self.more_layout = QVBoxLayout()
        self.more_form = None

        self.start_layout = QVBoxLayout()
        self.start_layout.addWidget(QLabel("fstart [GHz]"))
        self.start_edit = QLineEdit("0")
        self.start_edit.setStyleSheet(EDIT_STYLE_REQUIRED)
        self.start_layout.addWidget(self.start_edit)
        self.sweep_layout.addLayout(self.start_layout)

        self.stop_layout = QVBoxLayout()
        self.stop_layout.addWidget(QLabel("fstop [GHz]"))
        self.stop_edit = QLineEdit("50")
        self.stop_edit.setStyleSheet(EDIT_STYLE_REQUIRED)
        self.stop_layout.addWidget(self.stop_edit)
        self.sweep_layout.addLayout(self.stop_layout)

        self.step_layout = QVBoxLayout()
        self.step_label = QLabel("fstep [GHz], optional")
        self.step_layout.addWidget(self.step_label)
        self.step_edit = QLineEdit("")
        self.step_edit.setStyleSheet(EDIT_STYLE_OPTIONAL)
        self.step_layout.addWidget(self.step_edit)
        self.sweep_layout.addLayout(self.step_layout)

        self.sweep_box_layout = QVBoxLayout()
        self.sweep_box_layout.addLayout(self.sweep_layout)
        self.sweep_box_layout.addLayout(self.more_layout)
        self.sweep_group.setLayout(self.sweep_box_layout)


        # ---------- DISCRETE GROUP ----------
        self.discrete_group = QGroupBox("Optional list of fixed frequencies")
        self.discrete_layout = QHBoxLayout()

        self.fpoint_layout = QVBoxLayout()
        self.fpoint_layout.addWidget(QLabel("fpoint [GHz], values separated by comma"))
        self.fpoint_edit = QLineEdit("")
        self.fpoint_edit.setStyleSheet(EDIT_STYLE_OPTIONAL)
        self.fpoint_layout.addWidget(self.fpoint_edit)
        self.discrete_layout.addLayout(self.fpoint_layout)

        self.discrete_group.setLayout(self.discrete_layout)


        # ---------- DUMP GROUP ----------
        self.dump_group = QGroupBox("Optional list of fixed frequencies creating field dump data for visualization (Paraview files))")
        self.dump_layout = QHBoxLayout()

        self.fdump_layout = QVBoxLayout()
        self.fdump_label = QLabel("fdump [GHz], values separated by comma")
        self.fdump_layout.addWidget(self.fdump_label)
        self.fdump_edit = QLineEdit("")
        self.fdump_edit.setStyleSheet(EDIT_STYLE_OPTIONAL)
        self.fdump_layout.addWidget(self.fdump_edit)

        # Elmer has no per-sample SaveStep like Palace - any fdump value turns on
        # field-dump output at every solved frequency (sweep + fpoint together), so a
        # per-frequency list is misleading there. A simulator with field output at all
        # solved frequencies shows this checkbox instead of fdump_edit; only one of the
        # two is ever visible, see simulator_changed(). Both widgets always exist so a
        # change of the simulator is just a visibility flip, no rebuilding.
        self.fdump_enabled_checkbox = QCheckBox("Enable field dump at all frequencies")
        self.fdump_layout.addWidget(self.fdump_enabled_checkbox)
        # what else the simulator of the window has for its field output (the fields that openEMS writes): rows
        # made from the description of the settings, group "Field output", see simulator_changed()
        self.dump_more_layout = QVBoxLayout()
        self.fdump_layout.addLayout(self.dump_more_layout)
        self.fdump_edit.textChanged.connect(self._fdump_changed)

        self.dump_layout.addLayout(self.fdump_layout)
        self.dump_group.setLayout(self.dump_layout)

        self.main_layout.addWidget(self.sweep_group)
        self.main_layout.addSpacing(20)
        self.main_layout.addWidget(self.discrete_group)
        self.main_layout.addSpacing(20)
        self.main_layout.addWidget(self.dump_group)
        self.main_layout.addStretch()
        self.setLayout(self.main_layout)


    def fields_at_all_frequencies(self):
        """The simulator of the window writes fields at all solved frequencies or not at all: the checkbox. Else at
        the frequencies of a list: fdump."""
        return simulator_choice.fields_at_all_frequencies(self.MainWindow.simulator)

    # The groups of settings in this tab: rows for settings without a field of their own go into the box of the
    # sweep, and into the box of the field output
    GROUPS = ("Frequencies", "Field output")

    def _fdump_changed(self):
        """Grey the rows of the field output while there is no frequency for it."""
        if self.more_form is not None:
            given = self.fields_at_chosen_frequencies() and self.fdump_edit.text().strip() != ""
            self.more_form.set_outside({"fdump": [1] if given else []})

    # The frequency settings that have fields of their own in this tab. A simulator that doesn't have one of them
    # doesn't show its field; any other frequency setting of a simulator gets a generated row.
    OWN_FIELDS = ("fstart", "fstop", "fstep", "fpoint", "fdump")

    def has(self, key):
        return simulator_choice.has_setting(self.MainWindow.simulator, key)

    def fields_at_chosen_frequencies(self):
        return simulator_choice.fields_at_chosen_frequencies(self.MainWindow.simulator)

    def simulator_changed(self):
        """Show the frequencies and the field output as the simulator of the window has them."""
        simulator = self.MainWindow.simulator
        entered = self.more_form.raw() if self.more_form is not None else {}
        if self.more_form is not None:
            self.more_form.remove()
        others = tuple({setting.group for setting in simulator.settings.values()} - set(self.GROUPS))
        self.more_form = SettingsForm(simulator, skip_groups=others, taken=self.OWN_FIELDS,
                                      hosted={"Frequencies": self.more_layout, "Field output": self.dump_more_layout},
                                      preference=simulator_preference(self.MainWindow.APP_NAME, simulator),
                                      label_width=160, edit_width=120)
        self.more_form.set_advanced(True)
        self.more_form.load(saved_values)
        self.more_form.set_raw(entered)
        self._fdump_changed()
        self.sweep_group.setTitle("Adaptive frequency sweep" if self.has("fstep") else "Frequency range")
        self.step_label.setVisible(self.has("fstep"))
        self.step_edit.setVisible(self.has("fstep"))
        self.discrete_group.setVisible(self.has("fpoint"))

        at_all = self.fields_at_all_frequencies()
        self.dump_group.setVisible(at_all or self.fields_at_chosen_frequencies())
        self.dump_group.setTitle("Create field dump data for visualization (Paraview files)" if at_all else
                                 "Optional list of fixed frequencies creating field dump data for visualization "
                                 "(Paraview files)")
        self.fdump_label.setVisible(not at_all)
        self.fdump_edit.setVisible(not at_all)
        self.fdump_enabled_checkbox.setVisible(at_all)
        note = self._fit_fstart()
        tab = getattr(self.MainWindow, "create_model_tab", None)
        if note and tab is not None:
            tab.log_area.appendPlainText(note + "\n")

    def _fstart_problem(self, text):
        """What is wrong with a first frequency (the text of its field, in GHz) for the simulator of the window,
        "" if nothing is. Some simulators need one above 0."""
        setting = self.MainWindow.simulator.settings.get("fstart")
        try:
            value = float(text)
        except ValueError:
            return ""       # empty, or no number: save_values() says it
        if setting is None or settings_description.is_allowed(setting, value * 1e9):
            return ""
        return (f"fstart must be {settings_description.allowed_text(setting)} for "
                f"{self.MainWindow.simulator.label}.")

    def _fstart_start_value(self):
        """The first frequency of a new model of the window's simulator, as text in GHz."""
        setting = self.MainWindow.simulator.settings["fstart"]
        return f"{(setting.default if setting.gui_default is None else setting.gui_default) / 1e9:g}"

    note_of_loading = ""    # what load_values() changed, for the log of the file that was opened

    def _fit_fstart(self):
        """The simulator of the window doesn't take the first frequency of the model (0 for MoM 2.5D), after
        another simulator was chosen or a file was opened: the field gets the start value of this simulator.
        Returns the line for the log, "" if the field stays as it is."""
        before = self.start_edit.text()
        if not self._fstart_problem(before):
            return ""
        self.start_edit.setText(self._fstart_start_value())
        return (f"fstart was {before} GHz. {self.MainWindow.simulator.label} needs a first frequency above 0: it "
                f"is {self.start_edit.text()} GHz now (Frequencies tab).")

    def setting_widgets(self, key):
        """The fields that show a setting which has a generated row, for the main window."""
        widget = self.more_form.widget(key) if self.more_form is not None else None
        return [] if widget is None else [widget]

    def save_values(self):
        # fstart/fstop may be left empty only if fpoint or fdump supplies at least
        # one frequency instead (gds2palace treats fstart/fstop as fully optional)
        fdump_given = (self.fdump_enabled_checkbox.isChecked() if self.fields_at_all_frequencies()
                       else self.fields_at_chosen_frequencies() and self.fdump_edit.text() != "")
        discrete_freqs_given = ((self.has("fpoint") and self.fpoint_edit.text() != "") or fdump_given)
        # a field that the simulator of the window doesn't show keeps what the model had for another simulator
        try:
            more = self.more_form.values() if self.more_form is not None else {}
        except FormError as error:
            QMessageBox.warning(self, "Error", str(error))
            error.field.reset()
            return False
        for key, value in more.items():
            if value is None:
                saved_values.pop(key, None)
            else:
                saved_values[key] = value

        fstart = None
        if self.start_edit.text() == "":
            if discrete_freqs_given:
                saved_values.pop("fstart", None) # don't leave stale sweep data behind
            else:
                QMessageBox.warning(self, "Error", "Not a valid value for fstart")
                self.start_edit.setText(str(get_preference(self.MainWindow.APP_NAME, "fstart", "0")))
                return False
        else:
            try:
                fstart = float(self.start_edit.text())
            except Exception:
                QMessageBox.warning(self, "Error", "Not a valid value for fstart")
                self.start_edit.setText(str(get_preference(self.MainWindow.APP_NAME, "fstart", "0")))
                return False
            problem = self._fstart_problem(self.start_edit.text())
            if problem:
                QMessageBox.warning(self, "Error", problem)
                self.start_edit.setText(self._fstart_start_value())
                return False
            saved_values ["fstart"] = fstart

        fstop = None
        if self.stop_edit.text() == "":
            if discrete_freqs_given:
                saved_values.pop("fstop", None) # don't leave stale sweep data behind
            else:
                QMessageBox.warning(self, "Error", "Not a valid value for fstop")
                self.stop_edit.setText(str(get_preference(self.MainWindow.APP_NAME, "fstop", "50")))
                return False
        else:
            try:
                fstop = float(self.stop_edit.text())
            except Exception:
                QMessageBox.warning(self, "Error", "Not a valid value for fstop")
                self.stop_edit.setText(str(get_preference(self.MainWindow.APP_NAME, "fstop", "50")))
                return False
            saved_values ["fstop"] = fstop

        if not self.has("fstep"):
            pass
        elif self.step_edit.text() != "":
            try:
                fstep = float(self.step_edit.text())
                zerocheck = 1 / fstep # raise an exception if zero
            except Exception:
                QMessageBox.warning(self, "Error", "Not a valid value for fstep")
                self.step_edit.setText("")
                return False
            saved_values ["fstep"] = float(fstep)
        else:
            saved_values.pop("fstep",None) # delete key

        text = self.fpoint_edit.text()
        if not self.has("fpoint"):
            pass
        elif text != "":
            # save as list of comma separated values
            saved_values ["fpoint"] = ast.literal_eval('['+text+']')
        else:
            saved_values.pop("fpoint",None) # delete key

        if self.fields_at_all_frequencies():
            saved_values["fdump_enabled"] = self.fdump_enabled_checkbox.isChecked()
            # don't touch saved_values["fdump"] here - it's data of the other kind of field
            # output (a real frequency list) and must survive a round-trip through this one untouched
            have_sweep = ("fstart" in saved_values and "fstop" in saved_values)
            have_fpoint = bool(saved_values.get("fpoint"))
            if self.fdump_enabled_checkbox.isChecked() and not have_sweep and not have_fpoint:
                QMessageBox.warning(self, "Error",
                    "Field dump needs at least one frequency: set fstart/fstop or fpoint first.")
                self.fdump_enabled_checkbox.setChecked(False)
                saved_values["fdump_enabled"] = False
                return False
        elif self.fields_at_chosen_frequencies():
            text = self.fdump_edit.text()
            if text != "":
                saved_values ["fdump"] = ast.literal_eval('['+text+']')
            else:
                saved_values.pop("fdump",None)
            # don't touch saved_values["fdump_enabled"] here either, same reasoning
        # "View fields ..." is only relevant once fdump is set
        self.MainWindow.create_model_tab._update_viewer_button()

        # if fstart == fstop == fdump or fstart == fstop == fstep, then remove fstart, fstop
        if fstart is not None and fstop is not None and fstart == fstop and self.has("fpoint"):
            discrete_list1 = saved_values.get("fpoint", [])
            # fdump no longer holds real per-frequency data in Elmer mode, and collapsing
            # the sweep away here would remove the very fstop value the field-dump
            # checkbox's generated code depends on (see ModelEditorTab.create_model_text)
            discrete_list2 = [] if self.fields_at_all_frequencies() else saved_values.get("fdump", [])
            if fstart in discrete_list1 or fstart in discrete_list2:
                saved_values.pop("fstart", None)
                saved_values.pop("fstop", None)
                saved_values.pop("fstep", None)
                self.start_edit.setText("")
                self.stop_edit.setText("")
                self.step_edit.setText("")


        return True  # Tab change only possible when returning True

    def load_values(self):
        # if fstart/fstop were intentionally omitted in favor of fpoint/fdump, keep the
        # fields blank on reload instead of repopulating the "0"/"50" sweep defaults
        fdump_given = saved_values.get("fdump_enabled", False) if self.fields_at_all_frequencies() \
                      else (self.fields_at_chosen_frequencies() and "fdump" in saved_values)
        discrete_freqs_given = (self.has("fpoint") and "fpoint" in saved_values) or fdump_given
        if self.more_form is not None:
            self.more_form.load(saved_values, **self.MainWindow.start_values_to_show())
        fstart_default = "" if discrete_freqs_given else str(get_preference(self.MainWindow.APP_NAME, "fstart", "0"))
        fstop_default  = "" if discrete_freqs_given else str(get_preference(self.MainWindow.APP_NAME, "fstop", "50"))
        self.start_edit.setText(str(saved_values.get("fstart",fstart_default)))
        note = self._fit_fstart()
        self.note_of_loading = note if "fstart" in saved_values else ""     # a new model just starts with it
        self.stop_edit.setText(str(saved_values.get("fstop",fstop_default)))
        self.step_edit.setText(str(saved_values.get("fstep","")))

        float_list  = saved_values.get("fpoint","")
        self.fpoint_edit.setText(','.join(map(str, float_list)))

        float_list  = saved_values.get("fdump","")
        self.fdump_edit.setText(','.join(map(str, float_list)))
        self.fdump_enabled_checkbox.setChecked(bool(saved_values.get("fdump_enabled", False)))


class PortsTab(QWidget):
    def __init__(self, MainWindow):
        super().__init__()

        self.MainWindow = MainWindow # parent = MainWindow
        self.main_layout = QVBoxLayout()


        self.top_group = QGroupBox("Port settings")
        self.top_layout = QVBoxLayout()

        self.bottom_group = QGroupBox("Port overview")
        # self.left_group.setFixedWidth(100)
        self.bottom_layout = QVBoxLayout()


        # port list is bottom group

        self.portslist = QTableWidget()
        self.portslist.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.portslist.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.portslist.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.bottom_layout.addWidget(self.portslist)

        self.portslist.setColumnCount(10)
        self.portslist.setHorizontalHeaderLabels(["Z0", "Voltage", "Source layer", "Target layer", "From layer", "To layer","Direction","",
                                                  "De-embedding", "Port"])
        header = self.portslist.horizontalHeader()
        for col in range(self.portslist.columnCount()):
            if col != 8:
                header.setSectionResizeMode(col, QHeaderView.ResizeToContents)
        header.moveSection(PORT_COLUMN, 0)      # the port number first; the code keeps the columns of setupEM
        header.setStretchLastSection(True)      # De-embedding, the last one on the screen
        self.portslist.verticalHeader().hide()  # the Port column has the numbers
        self._port_starts = set()
        self.portslist.setItemDelegate(PortGroupDelegate(self))

        self.portslist.setRowCount(32)
        self.portslist.selectRow(0)


        # details rigis top group
        self.details_layout = QVBoxLayout()

        left_label_width = 230

        self.portnumber_layout = QHBoxLayout()
        label = QLabel("Port number")
        self.portnumber_layout.addWidget(label)
        label.setFixedWidth(left_label_width)
        self.portnumber_edit = QLineEdit("1")
        self.portnumber_edit.setFixedWidth(80)
        self.portnumber_edit.setStyleSheet(EDIT_STYLE_OPTIONAL)
        self.portnumber_edit.setValidator(QIntValidator(1, 9999, self))
        self.portnumber_edit.setToolTip(
            "The number of an existing port makes this row one more part of that port, in parallel, e.g. the second "
            "half of a GSG pad.\nAll parts of a port have the same impedance and voltage. Palace and openEMS.")
        self.portnumber_layout.addWidget(self.portnumber_edit)
        self.portnumber_layout.addStretch()
        self.details_layout.addLayout(self.portnumber_layout)
        self.portnumber_edit.textEdited.connect(self._port_number_edited)
        self._own_port_values = None    # impedance and voltage before those of another port were shown

        self.sourcelayer_layout =  QHBoxLayout()
        label = QLabel("Port geometry on layer number")
        self.sourcelayer_layout.addWidget(label)
        label.setFixedWidth(left_label_width)
        # no hardcoded "201" default - selectRow(0) below fires before the
        # itemSelectionChanged connection even exists, so this would otherwise
        # sit unrefreshed (looking like a real suggestion) until the user
        # happens to select a different row and back; update_layers() below
        # recomputes it for real once a GDS file is actually loaded
        self.sourcelayer_edit = QLineEdit("")
        self.sourcelayer_edit.setFixedWidth(80)
        self.sourcelayer_edit.setStyleSheet(EDIT_STYLE_REQUIRED)
        self.sourcelayer_layout.addWidget(self.sourcelayer_edit)
        label = QLabel(" in GDSII file")
        self.sourcelayer_layout.addWidget(label)
        self.sourcelayer_layout.addStretch()
        self.details_layout.addLayout(self.sourcelayer_layout)

        self.direction_layout =  QHBoxLayout()
        label = QLabel("Port direction")
        self.direction_layout.addWidget(label)
        label.setFixedWidth(left_label_width)
        self.direction_box = QComboBox()
        self.direction_box.setFixedWidth(80)
        self.direction_box.setStyleSheet(COMBO_STYLE_REQUIRED)
        self.direction_box.addItems(["X", "Y", "Z", "-X", "-Y", "-Z"])
        self.direction_layout.addWidget(self.direction_box)
        self.direction_note = QLabel(" (negative for reversed polarity)")
        self.direction_layout.addWidget(self.direction_note)
        self.direction_layout.addStretch()
        self.details_layout.addLayout(self.direction_layout)

        self.targetlayer_layout =  QHBoxLayout()
        self.target_label = QLabel("Target layer for in-plane port ")
        self.targetlayer_layout.addWidget(self.target_label)
        self.target_label.setFixedWidth(left_label_width)
        self.target_box = QComboBox()
        self.target_box.setFixedWidth(150)
        self.target_box.setStyleSheet(COMBO_STYLE_REQUIRED)
        self.target_box.addItems(["XML stackup missing"])
        self.targetlayer_layout.addWidget(self.target_box)

        self.targetlayer_layout.addStretch()
        self.details_layout.addLayout(self.targetlayer_layout)


        self.viaport_layout =  QHBoxLayout()
        self.from_label = QLabel("Via port from layer")
        self.viaport_layout.addWidget(self.from_label)
        self.from_label.setFixedWidth(left_label_width)
        self.from_box = QComboBox()
        self.from_box.setFixedWidth(150)
        self.from_box.setStyleSheet(COMBO_STYLE_REQUIRED)
        self.from_box.addItems(["XML stackup missing"])
        self.viaport_layout.addWidget(self.from_box)
        self.to_label = QLabel(" to layer")
        self.viaport_layout.addWidget(self.to_label)
        # label2.setFixedWidth(200)
        self.to_box = QComboBox()
        self.to_box.setFixedWidth(150)
        self.to_box.setStyleSheet(COMBO_STYLE_REQUIRED)
        self.viaport_layout.addWidget(self.to_box)


        self.viaport_layout.addStretch()
        self.details_layout.addLayout(self.viaport_layout)


        self.impedance_layout =  QHBoxLayout()
        label = QLabel("Port impedance")
        self.impedance_layout.addWidget(label)
        label.setFixedWidth(left_label_width)
        self.impedance_edit = QLineEdit("50")
        self.impedance_edit.setFixedWidth(80)
        self.impedance_edit.setStyleSheet(EDIT_STYLE_OPTIONAL)
        self.impedance_layout.addWidget(self.impedance_edit)
        # for a port of several parts: the impedance is the one of the whole port
        self.impedance_note = QLabel("")
        self.impedance_layout.addWidget(self.impedance_note)

        self.impedance_layout.addStretch()
        self.details_layout.addLayout(self.impedance_layout)

        self.voltage_layout =  QHBoxLayout()
        label = QLabel("Port voltage")
        self.voltage_layout.addWidget(label)
        label.setFixedWidth(left_label_width)
        self.voltage_edit = QLineEdit("1")
        self.voltage_edit.setFixedWidth(80)
        self.voltage_edit.setStyleSheet(EDIT_STYLE_OPTIONAL)
        self.voltage_layout.addWidget(self.voltage_edit)

        self.voltage_layout.addWidget(QLabel(" (1=active, 0=passive)"))
        self.details_layout.addLayout(self.voltage_layout)

        self.buttons_layout = QHBoxLayout()

        button_width = 100

        self.apply_button = QPushButton(text="Apply ↓")
        self.buttons_layout.addWidget(self.apply_button)
        self.buttons_layout.setAlignment(Qt.AlignRight)
        self.apply_button.setFixedWidth(button_width)
        self.apply_button.clicked.connect(self.apply_port_values_to_table)
        # Return in a text field of the form applies it, like the button. Not the combo boxes (Return there also
        # confirms an open list), and not on focus loss (a click on another row would write into the old one).
        self.apply_button.setToolTip("Write these settings into the selected row. Return in a text field does the same.")
        for edit in (self.portnumber_edit, self.sourcelayer_edit, self.impedance_edit, self.voltage_edit):
            edit.returnPressed.connect(self.apply_from_return)
        for edit in (self.impedance_edit, self.voltage_edit):
            edit.textEdited.connect(self._forget_own_port_values)

        self.remove_button = QPushButton(text="Remove")
        self.buttons_layout.addWidget(self.remove_button)
        self.remove_button.setFixedWidth(button_width)
        self.remove_button.clicked.connect(self.remove_port_values_from_table)

        self.details_layout.addLayout(self.buttons_layout)

        self.top_layout.addLayout(self.details_layout)

        self.bottom_group.setLayout(self.bottom_layout)
        self.top_group.setLayout(self.top_layout)

        self.main_layout.addWidget(self.top_group)
        self.main_layout.addSpacing(20)

        # Port overview and Port walls share the rest of the height; drag the handle between them
        self.lists_splitter = QSplitter(Qt.Vertical)
        self.lists_splitter.setObjectName("ports_lists")      # its position is kept between sessions
        self.lists_splitter.setChildrenCollapsible(False)
        # a visible grip: Qt's default handle is a few invisible pixels
        self.lists_splitter.setHandleWidth(9)
        self.lists_splitter.setStyleSheet("QSplitter::handle:vertical { margin: 3px 8px; background: #c8c8c8; "
                                          "border-radius: 1px; } QSplitter::handle:vertical:hover { background: #909090; }")
        self.lists_splitter.addWidget(self.bottom_group)
        self.main_layout.addWidget(self.lists_splitter, 1)

        # port walls: box sides set to Port wall on the Mesh and Boundaries tab. The ports on them are
        # calibrated; this group shows what the last check found, and holds the reference plane shift
        self._wall_of_port = {}         # port number -> side, from the last check
        self._converted_port = {}       # port number -> the line's metal, for a via port used as a gap port
        self._port_wall_shift = {}      # side -> reference plane shift (um)
        self._port_wall_result = {}     # side -> cells and status of the last check
        self._keep_sides = set()        # sides the user chose to keep (not a port wall), this session
        self._port_wall_extension = {}  # side -> 'auto' or a length (um): the port wall moved outward
        self.portwall_group = QGroupBox("Port walls")
        portwall_layout = QVBoxLayout()
        self.portwall_table = QTableWidget()
        self.portwall_table.setColumnCount(9)
        self.portwall_table.setHorizontalHeaderLabels(["Side", "Ports", "Ground at cut", "D (µm)", "Standards L, 2L (µm)",
                                                       "Valid to (GHz)", "Reference plane shift (µm)", "Extension (µm)",
                                                       "Status"])
        self.portwall_table.verticalHeader().setVisible(False)
        self.portwall_table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.portwall_table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        portwall_header = self.portwall_table.horizontalHeader()
        for col in range(8):
            portwall_header.setSectionResizeMode(col, QHeaderView.ResizeToContents)
        portwall_header.setStretchLastSection(True)
        self.portwall_table.setWordWrap(False)
        self.portwall_table.setToolTip("Hover over a status for the full text, double-click to show it")
        self.portwall_table.cellDoubleClicked.connect(self._show_port_wall_status)
        portwall_layout.addWidget(self.portwall_table)
        portwall_buttons = QHBoxLayout()
        self.check_portwall_button = QPushButton("Check port walls")
        self.check_portwall_button.setToolTip("Reads the layout, no meshing. A port on a layout edge that is not a port "
                                              "wall gets the question whether to make it one. A port wall without ground "
                                              "metal at the cut stops model creation.")
        self.check_portwall_button.clicked.connect(lambda: self.check_port_walls(ask=True))
        portwall_buttons.addWidget(self.check_portwall_button)
        # only without a port wall: where to set one
        self.portwall_hint = QLabel(" No port wall: set one per side in Mesh and Boundaries > Advanced...")
        self.portwall_hint.setToolTip("A port wall is a PEC wall at the layout edge. The ports drawn on it are "
                                      "calibrated instead of getting the estimated port inductance.")
        portwall_buttons.addWidget(self.portwall_hint)
        portwall_buttons.addStretch()
        portwall_layout.addLayout(portwall_buttons)
        self.portwall_group.setLayout(portwall_layout)
        self.lists_splitter.addWidget(self.portwall_group)
        self.lists_splitter.setStretchFactor(0, 3)
        self.lists_splitter.setStretchFactor(1, 1)
        self.lists_splitter.setSizes([600, 160])
        self.lists_splitter.handle(1).setToolTip("Drag to share the height between the port list and the port walls")
        self.portwall_group.setVisible(util_calibration is not None)

        self.setLayout(self.main_layout)


        # callback when direction changed, so that we can show/hide layer choices
        def on_direction_changed(direction):
            if "Z" in direction:
                # hide target layer label and edit
                self.target_label.hide()
                self.target_box.hide()
                self.from_label.show()
                self.from_box.show()
                self.to_label.show()
                self.to_box.show()
            else:
                # show target layer label and edit
                self.target_label.show()
                self.target_box.show()
                self.from_label.hide()
                self.from_box.hide()
                self.to_label.hide()
                self.to_box.hide()


        self.direction_box.currentTextChanged.connect(on_direction_changed)
        self.direction_box.setCurrentIndex(2)

        # set this AFTER apply_port_values_to_table(), not earlier!
        self.portslist.itemSelectionChanged.connect(self.portslist_selection_changed)


    def apply_from_return(self):
        """Return in a text field of the form: apply, or say why nothing happens."""
        if not self.portslist.selectedIndexes():
            self.MainWindow.statusBar().showMessage("Select a row in the table first, then Apply.", 5000)
            return
        self.apply_port_values_to_table()


    # callback when applying changes to the selected port
    def apply_port_values_to_table(self):
        selected_indexes = self.portslist.selectedIndexes()
        if selected_indexes:
            selected_row = selected_indexes[0].row()  # row of the first selected cell
            # "Z0", "Voltage", "Source layer", "Target layer", "From layer", "To layer","Direction"

            if "Z" in self.direction_box.currentText():
                target_layer = ""
                from_layer = self.from_box.currentText()
                to_layer = self.to_box.currentText()
            else:
                target_layer = self.target_box.currentText()
                from_layer = ""
                to_layer = ""

            data = [self.impedance_edit.text(),
                    self.voltage_edit.text(),
                    self.sourcelayer_edit.text(),
                    target_layer,
                    from_layer,
                    to_layer,
                    self.direction_box.currentText()]

            try:
                number = int(self.portnumber_edit.text())
            except ValueError:
                number = 0
            if number < 1:
                self.MainWindow.statusBar().showMessage("The port number must be 1 or more.", 5000)
                return
            self._forget_own_port_values()
            for col, value in enumerate(data):
                self.portslist.setItem(selected_row, col, QTableWidgetItem(str(value)))
            self.portslist.setItem(selected_row, PORT_COLUMN, QTableWidgetItem(str(number)))
            # one port, one impedance and voltage: the ones just applied go to all parts of the port
            for row in self._rows_of_port(number):
                for col in (0, 1):
                    self.portslist.item(row, col).setText(str(data[col]))
            selected_row = self._keep_parts_together(selected_row)
            ensure_table_rows(self.portslist, selected_row + 1)     # empty rows below for the next ports
            self.refresh_port_numbers()
            self.portslist.selectRow(selected_row)

            self.refresh_missing_layer_annotations()


    # callback when applying changes to the selected port
    def get_port_values_from_table(self):
        selected_indexes = self.portslist.selectedIndexes()
        if selected_indexes:
            selected_row = selected_indexes[0].row()  # row of the first selected cell
            # "Z0", "Voltage", "Source layer", "Target layer", "From layer", "To layer","Direction"

            def safe_get_for_lineedit (index, target, default):
                item =  self.portslist.item(selected_row, index)
                if item is None:
                    itemvalue = default
                else:
                    itemvalue = item.text()
                target.setText(itemvalue)

            def safe_get_for_combobox (index, target, default):
                item =  self.portslist.item(selected_row, index)
                if item is None:
                    index = default
                else:
                    index = target.findText(item.text())
                    if not index >= 0:
                        index = default
                target.setCurrentIndex(index)

            safe_get_for_lineedit(0,self.impedance_edit,"50")
            safe_get_for_lineedit(1,self.voltage_edit,"1")
            safe_get_for_lineedit(2,self.sourcelayer_edit,"")

            # a via port row has no target: show the topmost metal (not the first layer in the list), so that
            # switching such a port to in-plane doesn't pick an unrelated layer
            safe_get_for_combobox(3,self.target_box,max(self.target_box.findText(getattr(self, "_top_metal", None) or ""), 0))
            safe_get_for_combobox(4,self.from_box,0)
            safe_get_for_combobox(5,self.to_box,0)
            safe_get_for_combobox(6,self.direction_box,2)
            safe_get_for_lineedit(PORT_COLUMN, self.portnumber_edit, str(self._free_port_number()))


    # callback when removing selected port settings
    def remove_port_values_from_table(self):
        selected_indexes = self.portslist.selectedIndexes()
        if selected_indexes:
            selected_row = selected_indexes[0].row()  # row of the first selected cell

            data = ["","","","","","",""]

            for col, value in enumerate(data):
                # self.portslist.setItem(selected_row, col, QTableWidgetItem(str(value)))
                self.portslist.setItem(selected_row, col, None)
            self.portslist.setItem(selected_row, 7, None)  # clear any "(missing in layout)" note too
            self.portslist.setItem(selected_row, 8, None)
            self.portslist.setItem(selected_row, PORT_COLUMN, None)
            self.refresh_port_numbers()

    @staticmethod
    def _add_port_of_row(via, portnumber, voltage, Z0, source_layer_num, target_name, from_name, to_name, direction):
        """one row of the table into simulation_ports; ModelError for a row that doesn't fit the port above it"""
        if via:
            port = simulation_setup.simulation_port(portnumber=portnumber, voltage=voltage, port_Z0=Z0,
                                                    source_layernum=source_layer_num, from_layername=from_name,
                                                    to_layername=to_name, direction=direction)
        else:
            port = simulation_setup.simulation_port(portnumber=portnumber, voltage=voltage, port_Z0=Z0,
                                                    source_layernum=source_layer_num, target_layername=target_name,
                                                    direction=direction)
        # the library's add_port(): ModelError, where the one for model scripts would end the program
        core_ports.all_simulation_ports.add_port(simulation_ports, port)

    # ---------------------------------------------------------------- port numbers of the rows

    def _row_has_port(self, row):
        item = self.portslist.item(row, 0)
        return item is not None and item.text() != ""

    def _row_number(self, row):
        """the port number in a row with a port; a row from before the Port column: its row number, as in setupEM"""
        item = self.portslist.item(row, PORT_COLUMN)
        try:
            return int(item.text())
        except (AttributeError, ValueError):
            return row + 1

    def row_port_numbers(self):
        """the port number of each row, None for an empty row"""
        return [self._row_number(row) if self._row_has_port(row) else None for row in range(self.portslist.rowCount())]

    def port_number_of_row(self, row):
        return self.row_port_numbers()[row]

    def _rows_of_port(self, number):
        return [row for row, n in enumerate(self.row_port_numbers()) if n == number]

    def _free_port_number(self):
        """the smallest number that no port has: the number of a new port"""
        used = set(self.row_port_numbers())
        number = 1
        while number in used:
            number += 1
        return number

    def _keep_parts_together(self, row):
        """the rows of a port below each other, in the order of their first rows; empty rows stay where they are.
        Returns where the given row is now"""
        table = self.portslist
        filled = [r for r in range(table.rowCount()) if self._row_has_port(r)]
        numbers = {r: self._row_number(r) for r in filled}
        first = {}
        for r in filled:
            first.setdefault(numbers[r], r)
        order = sorted(filled, key=lambda r: (first[numbers[r]], r))
        if order == filled:
            return row
        table.clearSpans()
        contents = {r: [table.takeItem(r, col) for col in range(table.columnCount())] for r in filled}
        for target, source in zip(filled, order):
            for col, item in enumerate(contents[source]):
                table.setItem(target, col, item)
        return filled[order.index(row)] if row in order else row

    def _port_groups(self):
        """(first row, number of rows) of each run of rows with the same port number"""
        groups = []
        for row, number in enumerate(self.row_port_numbers()):
            if number is None:
                continue
            if groups and groups[-1][0] + groups[-1][1] == row and groups[-1][2] == number:
                groups[-1][1] += 1
            else:
                groups.append([row, 1, number])
        return [tuple(group) for group in groups]

    def refresh_port_numbers(self):
        """a port of several rows: one Port cell over all its rows, also one Z0 and Voltage cell when they are the
        same, and a line above the first row of each port"""
        self.portslist.clearSpans()
        groups = self._port_groups()
        self._port_starts = {first for first, _, _ in groups[1:]}
        for first, count, number in groups:
            for col in (PORT_COLUMN, 0, 1):
                item = self.portslist.item(first, col)
                same = all(self.portslist.item(row, col) is not None and item is not None
                           and self.portslist.item(row, col).text() == item.text()
                           for row in range(first, first + count))
                if count > 1 and same:
                    self.portslist.setSpan(first, col, count, 1)
                if item is not None:
                    item.setToolTip(self._parallel_text(number, count, item.text()) if count > 1 and col == 0 else "")
        self.portslist.viewport().update()
        self._update_impedance_note()

    @staticmethod
    def _parallel_text(number, count, z0):
        """what the impedance of a port of several rows means"""
        try:
            each = f" (like {count} × {float(z0) * count:g} ohm in parallel)"
        except ValueError:
            each = ""
        return f"Port {number} has {count} parts in parallel. {z0} ohm is for the whole port, not for each part{each}."

    def _port_number_edited(self, text):
        """the number of another port: the row becomes a part of it, with its impedance and voltage. Typing on to a
        number that no other port has (1 on the way to 12) brings back what was there before."""
        selected = self.portslist.selectedIndexes()
        row = selected[0].row() if selected else -1
        try:
            number = int(text)
        except ValueError:
            number = None
        others = [r for r in self._rows_of_port(number) if r != row] if number is not None else []
        if others:
            if self._own_port_values is None:
                self._own_port_values = (self.impedance_edit.text(), self.voltage_edit.text())
            self.impedance_edit.setText(self.portslist.item(others[0], 0).text())
            self.voltage_edit.setText(self.portslist.item(others[0], 1).text())
        elif self._own_port_values is not None:
            self.impedance_edit.setText(self._own_port_values[0])
            self.voltage_edit.setText(self._own_port_values[1])
            self._own_port_values = None
        self._update_impedance_note()

    def _forget_own_port_values(self, *_):
        """impedance or voltage typed, or another row: _port_number_edited() has nothing to bring back"""
        self._own_port_values = None

    def _update_impedance_note(self):
        """next to the impedance field: for a port of several parts, that it is the impedance of the whole port"""
        selected = self.portslist.selectedIndexes()
        row = selected[0].row() if selected else -1
        try:
            number = int(self.portnumber_edit.text())
        except ValueError:
            number = None
        count = len([r for r in self._rows_of_port(number) if r != row]) + 1 if number is not None else 1
        self.impedance_note.setText(f" (whole port {number}: {count} parts in parallel)" if count > 1 else "")
        self.impedance_note.setToolTip(self._parallel_text(number, count, self.impedance_edit.text()) if count > 1
                                       else "")


    def portslist_selection_changed(self):
        self._forget_own_port_values()
        selected_indexes = self.portslist.selectedIndexes()
        if selected_indexes:
            selected_row = selected_indexes[0].row()  # row of the first selected cell
            item =  self.portslist.item(selected_row, 0) # first item is Z0
            if item is not None:
                # assume that we have an line that is not empty, so get port details from this line
                if item.text() != "":
                    self.get_port_values_from_table()
            if not self._row_has_port(selected_row):
                self.portnumber_edit.setText(str(self._free_port_number()))
            self._update_direction_lock(selected_row)
            self._update_impedance_note()
            if item is None:
                suggestion = self._suggest_source_layer()
                if suggestion is not None:
                    self.sourcelayer_edit.setText(str(suggestion))
                else:
                    # no GDS-backed candidate - don't fabricate a number that
                    # may not exist in the layout, leave it visibly empty
                    self.sourcelayer_edit.clear()
                    self.sourcelayer_edit.setPlaceholderText("no unused GDS layer found")

    def _used_source_layers(self):
        """Layer numbers (column 2) already entered in the table, across all
        rows - used to avoid suggesting a layer another port already uses.
        """
        used = set()
        for row in range(self.portslist.rowCount()):
            item = self.portslist.item(row, 2)
            if item is not None and item.text():
                try:
                    used.add(int(item.text()))
                except ValueError:
                    pass
        return used

    def _port_layer_range(self):
        """Auto-assign source layer range, configurable via File > Preferences
        > Ports (falls back to the historical 201-299 range if unset/invalid).
        """
        app_name = self.MainWindow.APP_NAME
        try:
            layer_min = int(get_preference(app_name, "port_layer_min", "201"))
        except (TypeError, ValueError):
            layer_min = 201
        try:
            layer_max = int(get_preference(app_name, "port_layer_max", "299"))
        except (TypeError, ValueError):
            layer_max = 299
        return layer_min, layer_max

    def _suggest_source_layer(self):
        """Next GDS layer number in the auto-assign range that actually has
        geometry and isn't already a stackup layer or another port's source
        layer, or None if no such layer can be determined (e.g. no GDS file
        loaded yet, or every present layer is already spoken for).
        """
        layer_min, layer_max = self._port_layer_range()
        gds_layers = self.MainWindow.get_gds_layers_in_range(layer_min, layer_max)
        xml_layers = stackup_gds_layer_numbers(self.MainWindow.metals_list)
        excluded = xml_layers | self._used_source_layers()
        return next_available_source_layer(gds_layers, excluded, start=layer_min)

    def refresh_missing_layer_annotations(self):
        """Flag any port row whose source layer has no geometry in the
        currently loaded GDS - see update_missing_layer_column()."""
        layer_min, layer_max = self._port_layer_range()
        gds_layers = self.MainWindow.get_gds_layers_in_range(layer_min, layer_max)
        update_missing_layer_column(self.portslist, source_col=2, comment_col=7, gds_layers_present=gds_layers)

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh_missing_layer_annotations()
        self.refresh_port_wall_rows()
        # a port wall without a result (e.g. after loading a settings file): check it once the tab is drawn
        sides = self.MainWindow.mesh_tab.port_wall_sides() if util_calibration is not None else []
        if sides and self.MainWindow.simulator.capabilities.port_walls and any(side not in self._port_wall_result for side in sides):
            QTimer.singleShot(0, lambda: self.check_port_walls(quiet=True))

    # ---------------------------------------------------------------- port walls

    def _update_direction_lock(self, row):
        """a port on a port wall points into the layout: its direction is set by the side, not by the user"""
        number = self.port_number_of_row(row)
        side = self._wall_of_port.get(number)
        self.direction_box.setEnabled(side is None)
        if side and number in self._converted_port:
            self.direction_note.setText(f" on port wall {side}: used as a gap port on {self._converted_port[number]}, "
                                        f"pointing into the layout")
        elif side:
            self.direction_note.setText(f" on port wall {side}: points into the layout")
        else:
            self.direction_note.setText(" (negative for reversed polarity)")

    def _set_port_wall_shift(self, side, edit):
        text = edit.text().strip() or "0"
        try:
            value = float(text)
        except ValueError:
            QMessageBox.warning(self, "Error", f"Not a valid reference plane shift for port wall {side}")
            edit.setText(format_number_text(self._port_wall_shift.get(side, 0.0)))
            return
        if value:
            self._port_wall_shift[side] = value
        else:
            self._port_wall_shift.pop(side, None)
        preview = getattr(self.MainWindow, "layout_preview_window", None)
        if preview is not None:
            preview._draw_simulation_box()

    def _set_port_wall_extension(self, side, edit):
        text = edit.text().strip().lower()
        if text in ("", "0", "none"):
            self._port_wall_extension.pop(side, None)
        elif text == "auto":
            self._port_wall_extension[side] = "auto"
        else:
            try:
                value = float(text)
                if value < 0:
                    raise ValueError
            except ValueError:
                QMessageBox.warning(self, "Error", f"Extension for port wall {side}: a length in µm (0 or more) or auto")
                edit.setText(str(self._port_wall_extension.get(side, "")))
                return
            self._port_wall_extension[side] = value
        self._port_wall_result.pop(side, None)          # the check's numbers no longer hold
        self.refresh_port_wall_rows()

    def refresh_port_wall_rows(self):
        """one row per port wall, with the result of the last check"""
        if util_calibration is None:
            return
        self.portwall_group.setVisible(self.MainWindow.simulator.capabilities.port_walls)
        sides = self.MainWindow.mesh_tab.port_wall_sides()
        for side in list(self._port_wall_result):
            if side not in sides:
                self._port_wall_result.pop(side)
        self.portwall_hint.setVisible(not sides)
        self.portwall_table.setVisible(bool(sides))
        # without a port wall the panel is just its button row; the port list gets the rest of the height
        self.portwall_group.setMaximumHeight(16777215 if sides else self.portwall_group.minimumSizeHint().height())
        table = self.portwall_table
        table.setRowCount(len(sides))
        for row, side in enumerate(sides):
            result = self._port_wall_result.get(side)
            cells = [side] + (result["cells"] if result else ["", "", "", "", ""])
            for col, value in enumerate(cells):
                item = QTableWidgetItem(value)
                item.setFlags(Qt.ItemFlag.ItemIsEnabled)
                table.setItem(row, col, item)
            holder = table.cellWidget(row, 6)
            if holder is not None and holder.property("side") == side:
                # keep the field: a new one per refresh would sit on top of the old until Qt deletes it
                holder.findChild(QLineEdit).setText(format_number_text(self._port_wall_shift.get(side, 0.0)))
            else:
                edit = QLineEdit(format_number_text(self._port_wall_shift.get(side, 0.0)))
                edit.setStyleSheet(EDIT_STYLE_OPTIONAL)
                edit.setFixedWidth(70)
                edit.setToolTip("Moves the reference plane into the layout along the feed (µm). Exact only if the feed "
                                "is the standards' line, including how its ground is connected at the far end.")
                edit.editingFinished.connect(lambda s=side, e=edit: self._set_port_wall_shift(s, e))
                holder = QWidget()
                holder.setProperty("side", side)
                holder_layout = QHBoxLayout(holder)
                holder_layout.setContentsMargins(4, 1, 4, 1)
                holder_layout.addWidget(edit)
                holder_layout.addStretch()
                table.setCellWidget(row, 6, holder)
            # the extension: blank (none), a length, or auto; after a check, auto shows the length it chose
            text = str(self._port_wall_extension.get(side, ""))
            holder = table.cellWidget(row, 7)
            if holder is not None and holder.property("side") == side:
                edit = holder.findChild(QLineEdit)
            else:
                edit = QLineEdit()
                edit.setStyleSheet(EDIT_STYLE_OPTIONAL)
                edit.setFixedWidth(70)
                edit.setPlaceholderText("none")
                edit.editingFinished.connect(lambda s=side, e=edit: self._set_port_wall_extension(s, e))
                holder = QWidget()
                holder.setProperty("side", side)
                holder_layout = QHBoxLayout(holder)
                holder_layout.setContentsMargins(4, 1, 4, 1)
                holder_layout.addWidget(edit)
                holder_layout.addStretch()
                table.setCellWidget(row, 7, holder)
            edit.setText(text if text != "0" else "")
            chosen = result.get("extension") if result else None
            edit.setToolTip((f"auto chose {chosen:g} µm in the last check.\n\n" if text == "auto" and chosen is not None else "")
                            + EXTENSION_TOOLTIP)
            # a cut of a split region: no shift, no extension (the reference plane stays on the cut for the join)
            why = (getattr(self.MainWindow.mesh_tab, "_split_locked_sides", None) or {}).get(side, "")
            on_cut = why.startswith("cut")
            shift_edit = table.cellWidget(row, 6).findChild(QLineEdit)
            for field in (shift_edit, edit):
                field.setEnabled(not on_cut)
                if on_cut:
                    field.setText("")
                    field.setToolTip(f"{why}: no shift or extension here, the reference plane stays on the cut "
                                     "for the join")
            full = result["status"] if result else 'not checked yet: "Check port walls"'
            status = QTableWidgetItem(result.get("short", full) if result else full)
            status.setFlags(Qt.ItemFlag.ItemIsEnabled)
            if result and result.get("error"):
                status.setForeground(QColor("#b00020"))
                status.setIcon(self.style().standardIcon(QStyle.SP_MessageBoxCritical))
            elif result and result.get("warning"):
                status.setForeground(QColor("#8a5a00"))
                # an amber triangle of our own: some desktop themes (Ubuntu's Yaru) draw the standard warning icon as
                # a red circle, which reads as an error next to the error rows
                status.setIcon(_warning_icon())
            # a tooltip is one line per line of text: wrap long texts, one bullet per warning
            status.setToolTip(result.get("tooltip") or textwrap.fill(full, 70) if result else full)
            status.setData(Qt.UserRole, full)
            table.setItem(row, 8, status)
        table.resizeRowsToContents()

    def _show_port_wall_status(self, row, col):
        item = self.portwall_table.item(row, 8)
        side = self.portwall_table.item(row, 0)
        if item is not None and side is not None:
            QMessageBox.information(self, f"Port wall {side.text()}", item.data(Qt.UserRole) or item.text())

    def _read_layout_for_port_walls(self, quiet=False):
        """the layout as gds2palace reads it, or None after a message (in the Status column when quiet)"""
        import io, contextlib
        mw = self.MainWindow
        layernumbers = mw.metals_list.getlayernumbers() + list(simulation_ports.portlayers)
        captured = io.StringIO()
        try:
            with contextlib.redirect_stdout(captured):
                return gds_reader.read_gds(saved_values["GdsFile"], layernumbers, cellname=saved_values["cellname"],
                                           purposelist=saved_values["purpose"], metals_list=mw.metals_list,
                                           preprocess=saved_values["preprocess_gds"],
                                           merge_polygon_size=saved_values["merge_polygon_size"],
                                           gds_boundary_layers=mw.dielectrics_list.get_boundary_layers())
        except (Exception, SystemExit) as e:
            details = captured.getvalue().strip() or str(e)
            if quiet:
                for side in self.MainWindow.mesh_tab.port_wall_sides():
                    self._port_wall_result[side] = {"cells": ["", "", "", "", ""], "short": "could not read the layout",
                                                    "status": f"Could not read the GDSII layout: {details}", "error": True}
                self.refresh_port_wall_rows()
            else:
                QMessageBox.critical(self, "Port walls", f"Could not read the GDSII layout:\n\n{details}")
            return None

    def check_port_walls(self, ask=True, only_with_port_walls=False, quiet=False):
        """Check the ports on the layout edge against the port walls. Reads the layout, no meshing. Offers to make a
        side a port wall when a port lies on it, fills the Port walls rows and the De-embedding column. Returns False
        when the model must not be created (an error at a port wall). With only_with_port_walls (model creation),
        nothing is read unless a port wall is set. quiet (the tab shows itself): no message boxes, no questions,
        the files as already saved; problems show in the Status column."""
        mw = self.MainWindow
        if util_calibration is None or not mw.simulator.capabilities.port_walls:
            return True
        if quiet:
            ask = False
            only_with_port_walls = True
            if not os.path.isfile(str(saved_values.get("GdsFile", ""))):
                return True
        if only_with_port_walls and not mw.mesh_tab.port_wall_sides():
            self._wall_of_port = {}
            self._update_deembedding_column({}, [], None)
            return True
        if mw.metals_list is None or mw.dielectrics_list is None or mw.materials_list is None:
            if not only_with_port_walls:
                QMessageBox.warning(self, "Port walls", "Load a GDSII file and XML stackup first")
            return not only_with_port_walls
        if not ((quiet or mw.file_tab.save_values()) and mw.frequencies_tab.save_values() and mw.mesh_tab.save_values()
                and self.save_values()):
            return False
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            allpolygons = self._read_layout_for_port_walls(quiet)
        finally:
            QApplication.restoreOverrideCursor()
        if allpolygons is None:
            return False

        # ports on a layout edge that is not a port wall: ask once per side and session
        edge = util_calibration.ports_on_layout_edge(allpolygons, simulation_ports)
        changed = False
        for side in sorted(set(edge.values()), key=util_calibration.WALL_SIDES.index):
            if side in mw.mesh_tab.port_wall_sides() or side in self._keep_sides or not ask:
                continue
            ports = [p for p, s in sorted(edge.items()) if s == side]
            names = ", ".join(str(p) for p in ports)
            box = QMessageBox(self)
            box.setWindowTitle("Port walls")
            box.setIcon(QMessageBox.Question)
            box.setText(f"Port{'s' if len(ports) > 1 else ''} {names} {'lie' if len(ports) > 1 else 'lies'} on the "
                        f"layout edge at {side}, which is not a port wall. Set {side} to port wall?")
            box.setInformativeText("A port wall calibrates the ports on it. Otherwise they get the estimated port "
                                   "inductance.")
            set_button = box.addButton("Set port wall", QMessageBox.AcceptRole)
            box.addButton("Keep as is", QMessageBox.RejectRole)
            box.exec()
            if box.clickedButton() is set_button:
                mw.mesh_tab.set_port_wall(side)
                changed = True
            else:
                self._keep_sides.add(side)
        if changed and not mw.mesh_tab.save_values():
            return False

        walls = mw.mesh_tab.port_wall_sides()
        result, error = None, None
        if walls:
            # only frequencies that this simulator has: the others are from a look at another simulator
            fmax = [saved_values.get("fstop")]
            for key in ("fpoint", "fdump"):
                if simulator_choice.has_setting(mw.simulator, key):
                    fmax += list(saved_values.get(key) or [])
            fmax = max(float(f) for f in fmax if f not in (None, "")) * 1e9
            try:
                result = util_calibration.analyze_port_walls(
                    allpolygons, mw.metals_list, mw.materials_list, mw.dielectrics_list, simulation_ports,
                    saved_values[mw.mesh_tab._bc_key], fmax, float(saved_values.get("unit", 1e-6)),
                    reference_plane_shift=dict(self._port_wall_shift), deembedding_length=saved_values.get("deembedding_length"),
                    collect_errors=True, port_wall_extension=dict(self._port_wall_extension))
            except util_calibration.PortWallError as e:
                error = str(e)
        errors = dict((result or {}).get("errors", {}))
        if result is not None and errors:
            error = "\n".join(f"{side}: {text}" for side, text in errors.items())
        self._show_port_wall_result(result, error, walls, errors)
        self._update_deembedding_column(edge, walls, error)
        selected = self.portslist.selectedIndexes()
        if selected:
            self._update_direction_lock(selected[0].row())
        if error and ask:
            QMessageBox.critical(self, "Port walls", f"The ports can't be calibrated at the port walls:\n\n{error}")
            return False
        return True

    def _show_port_wall_result(self, result, error, walls, errors=None):
        self._wall_of_port = {}
        self._converted_port = {}
        self._port_wall_result = {}
        groups = {g["side"]: g for g in (result or {}).get("groups", [])}
        errors = errors or {}
        for side in walls:
            g = groups.get(side)
            if g is None:
                if side in errors:
                    text = f"ERROR: {errors[side]}"
                else:
                    text = f"ERROR: {error}" if error and (side in error or not any(w in error for w in walls)) else ""
                self._port_wall_result[side] = {"cells": ["", "", "", "", ""], "status": text or "not checked",
                                                "short": (text if len(text) <= 70 else text[:70] + "...") if text else "not checked",
                                                "error": bool(text)}
                continue
            valid = f"{g['valid_to_GHz']:.3g}" + (" (all)" if g["valid_to_GHz"] >= 0.9999 * g["fmax_GHz"] else "")
            status = "OK" + ((": " + "; ".join(g["warnings"])) if g["warnings"] else "")
            n = len(g["warnings"])
            u, size, E = g.get("uniform_from_wall"), g.get("device_size"), g.get("extension", 0.0)
            distance = (f"device {u + E:.0f} µm from the port wall" if u is not None else "no device within the checked range")
            if E:
                distance = f"port wall moved {E:g} µm out, " + distance
            if n:
                first = g["warnings"][0]
                short = (f"{n} warning{'s' if n > 1 else ''}: " + (first if len(first) <= 70 else first[:70] + "..."))
            else:
                short = "OK" + (f", port wall moved {E:g} µm out" if E else "")
            lines = ["OK" + (f", {n} warning{'s' if n > 1 else ''}:" if n else "")]
            lines += [textwrap.fill(w, 70, initial_indent="• ", subsequent_indent="   ") for w in g["warnings"]]
            lines.append(distance[0].upper() + distance[1:])
            lines += [textwrap.fill(note, 70) for note in g.get("notes", [])]
            self._port_wall_result[side] = {"short": short, "warning": bool(n), "tooltip": "\n\n".join(lines),
                "uniform": u, "extension": g.get("extension", 0.0), "profile": g.get("profile") or [],
                # for the Layout Preview: the gap of each port, and D of each group of coupled lines
                "port_details": g["port_details"], "clusters": g.get("clusters") or [],
                "cells": [", ".join(str(p) for p in g["ports"]), ", ".join(g["ground_layers"]), f"{g['D']:.4g}",
                          f"{g['L']:g}, {2 * g['L']:g}", valid], "status": status, "error": False}
            for p in g["ports"]:
                self._wall_of_port[p] = side
            for detail in g["port_details"]:
                if detail.get("converted"):
                    self._converted_port[detail["portnumber"]] = detail["target_layer"]
        self.refresh_port_wall_rows()
        preview = getattr(self.MainWindow, "layout_preview_window", None)
        if preview is not None:
            preview._draw_simulation_box()

    def _update_deembedding_column(self, edge, walls, error):
        """per port in words: calibrated at a port wall, or the estimated port inductance"""
        numbers = self.row_port_numbers()
        for row in range(self.portslist.rowCount()):
            first = self.portslist.item(row, 0)
            if first is None or first.text() == "":
                self.portslist.setItem(row, 8, None)
                continue
            port = numbers[row]
            color = None
            if port in self._wall_of_port and port in self._converted_port:
                # the row stays the via port as defined; the library makes it a gap port when writing the model
                side = self._wall_of_port[port]
                text = f"port wall {side}, calibrated (via port used as a gap port on {self._converted_port[port]})"
            elif port in self._wall_of_port:
                side = self._wall_of_port[port]
                text = f"port wall {side}, calibrated"
                self.portslist.setItem(row, 6, QTableWidgetItem(util_calibration.INWARD[side].upper()))
            elif port in edge and edge[port] in walls:
                text, color = f"port wall {edge[port]}: not calibrated, see the error below", "#b00020"
            elif port in edge:
                text, color = f"touches box side {edge[port]}, which is not a port wall: estimated port inductance", "#8a6d00"
            else:
                text = "estimated port inductance" if edge or walls else ""
            item = QTableWidgetItem(text)
            item.setToolTip(text)
            if color:
                item.setForeground(QColor(color))
            self.portslist.setItem(row, 8, item)


    def save_values(self):
        # clear previous port data in simulation_ports instance
        simulation_ports.ports.clear()
        simulation_ports.elements.clear()
        simulation_ports.portlayers.clear()
        # loop over rows in ports table
        numbers = self.row_port_numbers()
        for row in range(self.portslist.rowCount()):
            portnumber = numbers[row]
            testvalue = self.portslist.item(row, 0)
            if testvalue != None: # not an empty port line
                if testvalue.text() != "":
                    try:
                        Z0 = float(testvalue.text())
                        voltage = float(self.portslist.item(row, 1).text())
                        source_layer_num = int(self.portslist.item(row, 2).text())
                        target_name = self.portslist.item(row, 3).text()
                        from_name = self.portslist.item(row, 4).text()
                        to_name = self.portslist.item(row, 5).text()
                        direction = self.portslist.item(row, 6).text()
                    except Exception:
                        QMessageBox.warning(self, "Error", "Invalid input for port " + str(portnumber))
                        return False
                    # gds2palace's simulation_port() exits the whole program on a direction that does not
                    # match its layers, so check here and warn instead (e.g. an incomplete port from a .simcfg)
                    via = "Z" in direction.upper()
                    if direction.strip().upper() not in ("X", "Y", "Z", "-X", "-Y", "-Z") or \
                            not ((from_name and to_name) if via else target_name):
                        QMessageBox.warning(self, "Error",
                                            f"Port {portnumber} is incomplete: direction X, Y, -X or -Y needs a "
                                            "target layer (in-plane port), Z or -Z needs a from and a to layer "
                                            "(via port).")
                        return False
                    # create port (a port number twice: one more element of that port)
                    try:
                        self._add_port_of_row(via, portnumber, voltage, Z0, source_layer_num, target_name, from_name,
                                              to_name, direction)
                    except ModelError as error:
                        QMessageBox.warning(self, "Error", str(error))
                        return False

        # reference plane shift per port wall (only sides that are port walls, only values other than 0)
        walls = self.MainWindow.mesh_tab.port_wall_sides() if util_calibration is not None else []
        shift = {side: value for side, value in self._port_wall_shift.items() if side in walls and value}
        if shift:
            saved_values["reference_plane_shift"] = shift
        else:
            saved_values.pop("reference_plane_shift", None)
        extension = {side: value for side, value in self._port_wall_extension.items() if side in walls and value}
        if extension:
            saved_values["port_wall_extension"] = extension
        else:
            saved_values.pop("port_wall_extension", None)
        return True

    def load_values(self):
        shift = saved_values.get("reference_plane_shift") or {}
        try:
            self._port_wall_shift = {side: float(value) for side, value in dict(shift).items()}
        except (TypeError, ValueError):
            self._port_wall_shift = {}
        extension = saved_values.get("port_wall_extension") or {}
        self._port_wall_extension = {}
        for side, value in dict(extension).items():
            if str(value).lower() == "auto":
                self._port_wall_extension[side] = "auto"
            else:
                try:
                    self._port_wall_extension[side] = float(value)
                except (TypeError, ValueError):
                    pass
        self._port_wall_result = {}
        self._wall_of_port = {}
        self._keep_sides = set()

    def update_layers(self, metals_list):
        self.target_box.clear()
        self.from_box.clear()
        self.to_box.clear()
        if metals_list is None:
            return
        for metal in metals_list.metals:
            # an in-plane port sits on a metal: no via layers and no drawn dielectrics (e.g. LBE) as its target
            if not (metal.is_via or metal.is_dielectric):
                self.target_box.addItems([metal.name])
            self.from_box.addItems([metal.name])
            self.to_box.addItems([metal.name])
        # preset the topmost metal of the stackup (TopMetal2 in SG13G2, TopMetal1 in SG13CMOS5L, the top copper of
        # a PCB) as target and as the via port's upper end. Each box by its own index: the target box leaves out
        # via and dielectric layers, so its indices differ from the via port boxes'
        conductors = [metal for metal in metals_list.metals if metal.is_metal]
        self._top_metal = max(conductors, key=lambda metal: metal.zmax).name if conductors else None
        if self._top_metal is not None:
            self.target_box.setCurrentIndex(max(self.target_box.findText(self._top_metal), 0))
            self.to_box.setCurrentIndex(max(self.to_box.findText(self._top_metal), 0))
        # the via port's lower end: Metal1 for the IHP technologies (the lowest conductor there is Activ)
        index = self.from_box.findText('Metal1')  # returns -1 if not found
        if index != -1:
            self.from_box.setCurrentIndex(index)
        self.refresh_missing_layer_annotations()
        # re-evaluate the currently selected row's source-layer suggestion too -
        # a GDS/XML (re)load is exactly when a stale/unset suggestion (e.g. an
        # unapplied new row selected before any file was loaded) needs it most
        self.portslist_selection_changed()


    def update_port_from_import (self, ports):
        # update ports from imported model code in our native JSON format
        # Returns a message for each port that can't be in the table: port numbers start at 1
        left_out = [port for port in ports if port.get("portnumber") is not None and int(port["portnumber"]) < 1]
        ports = [port for port in ports if port not in left_out]

        self.portslist.clearContents()
        self.portslist.clearSpans()
        # port n in row n-1, and a port on several layers in rows below each other, with the rows of the ports after
        # it one further down
        # (without the empty rows of missing numbers if a number is so high that there would be a lot of them)
        rows, extra = [], 0
        highest = max((int(p["portnumber"]) for p in ports if p.get("portnumber") is not None), default=0)
        leave_gaps = highest <= TABLE_MIN_ROWS + len(ports)
        for port in sorted((p for p in ports if p.get("portnumber") is not None), key=lambda p: int(p["portnumber"])):
            portnum = int(port["portnumber"])
            if rows and rows[-1][0] == portnum:
                extra += 1
            rows.append((portnum, portnum - 1 + extra if leave_gaps else len(rows), port))
        ensure_table_rows(self.portslist, max((row + 1 for _, row, _ in rows), default=0))
        for portnum, row, port in rows:
            self.portslist.setItem(row, PORT_COLUMN, QTableWidgetItem(str(portnum)))
            self.portslist.setItem(row, 0, QTableWidgetItem(str(port.get("port_Z0",50))))
            self.portslist.setItem(row, 1, QTableWidgetItem(str(port.get("voltage",1.0))))
            self.portslist.setItem(row, 2, QTableWidgetItem(str(port.get("source_layernum",""))))

            direction = str(port.get("direction","")).upper()
            if "Z" in direction:
                self.portslist.setItem(row, 4, QTableWidgetItem(str(port.get("from_layername",""))))
                self.portslist.setItem(row, 5, QTableWidgetItem(str(port.get("to_layername",""))))
                self.portslist.setItem(row, 3, QTableWidgetItem(""))
            else:
                self.portslist.setItem(row, 4, QTableWidgetItem(""))
                self.portslist.setItem(row, 5, QTableWidgetItem(""))
                self.portslist.setItem(row, 3, QTableWidgetItem(str(port.get("target_layername",""))))
            self.portslist.setItem(row, 6, QTableWidgetItem(direction))
        self.refresh_port_numbers()


        self.portslist.selectRow(1)
        self.portslist.selectRow(0)
        return [f"WARNING: Port {int(port['portnumber'])} (layer {port.get('source_layernum', '?')}) is left out: "
                "port numbers start at 1." for port in left_out]



# the 6 sides of the simulation box, in the order of gds2palace's 6-value
# settings['boundary'] and settings['air_around'] lists, with their dialog labels
BOX_SIDES = [("xmin", "xmin"), ("xmax", "xmax"), ("ymin", "ymin"), ("ymax", "ymax"),
             ("zmin", "zmin (bottom)"), ("zmax", "zmax (top)")]

# boundary condition names shown in the GUI <-> values in settings['boundary'];
# dict order is also the tie-break order when picking the tab default on load
BOUNDARY_DISPLAY_TO_SETTING = {"Absorbing": "ABC", "PEC": "PEC", "PMC": "PMC"}
BOUNDARY_SETTING_TO_DISPLAY = {v: k for k, v in BOUNDARY_DISPLAY_TO_SETTING.items()}

# Port wall: a box side type for calibrated ports at the layout edge (PEC, no dielectric oversize,
# no air), offered per side in the Simulation Box Sides dialog only, never as the tab default.
# gds2palace 0.10.0 and later; with an older gds2palace the choice is not offered.
try:
    from gds2sim.palace import util_calibration
except ImportError:
    util_calibration = None
PORTWALL = "PORTWALL"
PORTWALL_DISPLAY = "Port wall"
PORTWALL_TOOLTIP = "A port wall is PEC at the layout edge: no dielectric oversize, no air"
EXTENSION_TOOLTIP = ("Moves the port wall outward: the feed is extended by the cross-section at the wall,\n"
                     "and the reference plane is shifted back to the layout edge.\n"
                     "A length in µm, or auto (until the device is D and half its size from the wall).\n"
                     "Exact where the return current flows in a plane under the lines;\n"
                     "not with ground strips that end open before the device.")
if util_calibration is not None:
    BOUNDARY_SETTING_TO_DISPLAY[PORTWALL] = PORTWALL_DISPLAY


class BoxSidesOverrideDialog(QDialog):
    """Popup editor for per-side boundary conditions, dielectric oversize and air
    layer thickness, opened from MeshTab's "Advanced..." button in the Boundary
    settings group. Each side either uses the default from the tab (blank /
    "default") or overrides it. All are edited together, since they usually go
    together, e.g. PEC with 0 air at zmin is a backside ground plane at the box
    boundary. The dielectric oversize has no z sides: the stackup sets the z range.
    overrides: {side: {'bc': 'PEC', 'margin': 10.0, 'air': 0.0}}, all keys optional.
    margin_editable: False if a script edited in place sets the margin itself.
    boundary_names: {text in the lists: value of the setting}, the boundaries of the window's simulator
    (default: the ones of settings['boundary'], for Palace and Elmer).
    """

    def __init__(self, parent, default_bc_display, default_air_text, current_overrides,
                 default_margin_text="", margin_editable=True, allow_port_wall=False, locked_sides=None,
                 boundary_names=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setWindowTitle("Simulation Box Sides")
        self.setModal(True)

        boundary_names = dict(BOUNDARY_DISPLAY_TO_SETTING if boundary_names is None else boundary_names)
        self._default_bc = boundary_names.get(default_bc_display, next(iter(boundary_names.values())))
        try:
            self._default_air = float(default_air_text)
        except ValueError:
            self._default_air = None
        try:
            self._default_margin = float(default_margin_text)
        except ValueError:
            self._default_margin = None
        self._margin_editable = margin_editable
        self._current_overrides = current_overrides
        self._result = {}
        self._locked_by_port_wall = set()
        # a piece of a split region: {side: why}, the sides the split sets (setupEM piece_set.locked_sides)
        self._locked_sides = dict(locked_sides or {})

        layout = QVBoxLayout()

        info = QLabel("Override the boundary condition, dielectric oversize or air layer thickness\n"
                      "for single sides of the simulation box (blank = default from the tab).")
        layout.addWidget(info)

        self.table = QTableWidget()
        self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels(["Side", "Boundary", "Dielectric oversize (µm)", "Air layer (µm)"])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        # only the cell widgets take focus - no focus highlight on the Side column
        self.table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self.table)

        self._bc_boxes = {}
        self._margin_edits = {}
        self._air_edits = {}
        self.table.setRowCount(len(BOX_SIDES))
        for row, (side, label) in enumerate(BOX_SIDES):
            side_item = QTableWidgetItem(label)
            side_item.setFlags(Qt.ItemFlag.ItemIsEnabled)
            self.table.setItem(row, 0, side_item)

            combo = QComboBox()
            combo.setStyleSheet(COMBO_STYLE_OPTIONAL)
            combo.addItem(f"default ({default_bc_display})", None)
            for display, setting in boundary_names.items():
                combo.addItem(display, setting)
            if (allow_port_wall or current_overrides.get(side, {}).get("bc") == PORTWALL) and side in MARGIN_SIDES:
                combo.addItem(PORTWALL_DISPLAY, PORTWALL)
            bc = current_overrides.get(side, {}).get("bc")
            if bc is not None:
                combo.setCurrentIndex(max(combo.findData(bc), 0))
            self.table.setCellWidget(row, 1, combo)
            self._bc_boxes[side] = combo

            if side in MARGIN_SIDES:
                margin_edit = QLineEdit()
                margin_edit.setStyleSheet(EDIT_STYLE_OPTIONAL)
                margin_edit.setPlaceholderText(default_margin_text)
                margin = current_overrides.get(side, {}).get("margin")
                if margin is not None:
                    margin_edit.setText(format_number_text(margin))
                margin_edit.setEnabled(margin_editable)
                self.table.setCellWidget(row, 2, margin_edit)
                self._margin_edits[side] = margin_edit
            else:
                no_margin_item = QTableWidgetItem("")
                no_margin_item.setFlags(Qt.ItemFlag.NoItemFlags)
                no_margin_item.setToolTip("The stackup sets the z range of the dielectrics")
                self.table.setItem(row, 2, no_margin_item)

            air_edit = QLineEdit()
            air_edit.setStyleSheet(EDIT_STYLE_OPTIONAL)
            air_edit.setPlaceholderText(default_air_text)
            air = current_overrides.get(side, {}).get("air")
            if air is not None:
                air_edit.setText(format_number_text(air))
            self.table.setCellWidget(row, 3, air_edit)
            self._air_edits[side] = air_edit
            combo.currentIndexChanged.connect(lambda _index, s=side: self._apply_port_wall_state(s))
            self._apply_port_wall_state(side)
            if side in self._locked_sides:
                why = self._locked_sides[side]
                for widget in (combo, self._margin_edits.get(side), air_edit):
                    if widget is not None:
                        widget.setEnabled(False)
                        widget.setToolTip(f"Set by the split: {why}")
                side_item.setText(f"{label} (split)")
                side_item.setToolTip(f"Set by the split: {why}")
        self.table.resizeRowsToContents()
        # fixed 6 rows: size the table to fit them exactly, no empty area or scrollbar
        self.table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.table.setFixedHeight(self.table.horizontalHeader().sizeHint().height()
                                  + sum(self.table.rowHeight(r) for r in range(self.table.rowCount()))
                                  + 2 * self.table.frameWidth())
        self.table.setMinimumWidth(600)

        if self._locked_sides:
            split_note = QLabel("Set by the split, the same as in the whole region:\n"
                                + "\n".join(f"  {side}: {why}" for side, why in self._locked_sides.items()))
            split_note.setWordWrap(True)
            layout.addWidget(split_note)

        if allow_port_wall:
            note = QLabel("Port wall: a PEC wall at the layout edge where lines are cut. Ports drawn on that edge are "
                          "calibrated with standards (see the Ports tab). Needs ground metal reaching the edge next "
                          "to each cut line.")
            note.setWordWrap(True)
            layout.addWidget(note)

        button_layout = QHBoxLayout()
        reset_btn = QPushButton("Reset all")
        reset_btn.clicked.connect(self._reset_all)
        button_layout.addWidget(reset_btn)
        button_layout.addStretch()
        ok_btn = QPushButton("OK")
        ok_btn.clicked.connect(self._on_ok)
        button_layout.addWidget(ok_btn)
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        button_layout.addWidget(cancel_btn)
        layout.addLayout(button_layout)

        self.setLayout(layout)

    def _apply_port_wall_state(self, side):
        """a port wall has no dielectric oversize and no air: both cells show 0 and are locked"""
        if side in getattr(self, "_locked_sides", {}):
            return      # set by the split
        is_wall = self._bc_boxes[side].currentData() == PORTWALL
        edits = [self._margin_edits.get(side), self._air_edits[side]]
        for edit in edits:
            if edit is None:
                continue
            if is_wall:
                edit.setText("0")
                edit.setEnabled(False)
                edit.setToolTip(PORTWALL_TOOLTIP)
            elif side in self._locked_by_port_wall:
                edit.clear()
                edit.setEnabled(edit is not self._margin_edits.get(side) or self._margin_editable)
                edit.setToolTip("")
        if is_wall:
            self._locked_by_port_wall.add(side)
        else:
            self._locked_by_port_wall.discard(side)

    def _reset_all(self):
        for side, _ in BOX_SIDES:
            if side in self._locked_sides:
                continue
            self._bc_boxes[side].setCurrentIndex(0)
            self._air_edits[side].clear()
            if self._margin_editable and side in self._margin_edits:
                self._margin_edits[side].clear()

    def _on_ok(self):
        overrides = {}
        for side, label in BOX_SIDES:
            override = {}
            bc = self._bc_boxes[side].currentData()
            if bc == PORTWALL:
                # no dielectric oversize and no air on a port wall (gds2palace sets the same)
                override = {"bc": PORTWALL, "margin": 0.0, "air": 0.0}
                if not self._margin_editable:
                    override.pop("margin")
                    if "margin" in self._current_overrides.get(side, {}):
                        override["margin"] = self._current_overrides[side]["margin"]
                overrides[side] = override
                continue
            # an explicit choice equal to the default is the same as "default"
            if bc is not None and bc != self._default_bc:
                override["bc"] = bc

            if not self._margin_editable:
                # set by the script: keep what the script has
                if "margin" in self._current_overrides.get(side, {}):
                    override["margin"] = self._current_overrides[side]["margin"]
            elif side in self._margin_edits:
                margin_text = self._margin_edits[side].text().strip()
                if margin_text:
                    try:
                        margin = float(margin_text)
                        if margin < 0:
                            raise ValueError
                    except ValueError:
                        QMessageBox.warning(self, "Error", f"Not a valid dielectric oversize for side '{label}'")
                        return
                    if margin != self._default_margin:
                        override["margin"] = margin

            air_text = self._air_edits[side].text().strip()
            if air_text:
                try:
                    air = float(air_text)
                    if air < 0:
                        raise ValueError
                except ValueError:
                    QMessageBox.warning(self, "Error", f"Not a valid air layer thickness for side '{label}'")
                    return
                if air != self._default_air:
                    override["air"] = air

            if override:
                overrides[side] = override

        self._result = overrides
        self.accept()

    def get_overrides(self):
        return self._result



def _default_without_port_walls(text, overrides, sides, port_walls):
    """(default text, overrides) of a per-side value, the default chosen among the sides that are not port walls"""
    try:
        default = float(text)
    except ValueError:
        return text, overrides
    values = {side: overrides.get(side, default) for side in sides}
    others = [v for side, v in values.items() if side not in port_walls]
    if not others:
        return text, overrides
    new_default = most_common_value(others)
    return format_number_text(new_default), {side: v for side, v in values.items() if v != new_default}

class MeshTab(QWidget):
    def __init__(self, MainWindow):
        super().__init__()

        self.MainWindow = MainWindow # parent = MainWindow

        # at the top, always in view: the bar of a split region (show_piece()) and "Show advanced settings". The boxes
        # below scroll when the window is too low for them
        self.main_layout = QVBoxLayout()
        self.rows_area = RowsArea()

        label_width = 250
        edit_width = 170
        self._label_width, self._edit_width = label_width, edit_width

        # the row labels of the boundary group below are appended here as they are created; _fit_labels()
        # widens them and the labels of the generated rows to fit the longest one's actual
        # rendered text - label_width above is only a starting point during
        # construction; a fixed pixel guess doesn't survive different
        # fonts/DPI scaling (labels were truncating on Linux at high DPI)
        self._mesh_labels = []

        # ---------- THE SETTINGS OF THE SIMULATOR ----------
        # Mesh, solver and run settings are not written out here: the rows are made from the description of the
        # settings in gds2sim, for the simulator of the window (settings_form.py, build_form() below). Settings of
        # the level "advanced" (AMR goal and maximum DOF, the complex coarse solve of Palace, ...) are rarely tuned
        # away from their defaults - hidden until this is ticked, to keep the common case uncluttered. It is a
        # display toggle, not a simulation setting: not stored, and the values are saved and loaded either way.
        self.show_advanced_check = QCheckBox("Show advanced settings")
        self.show_advanced_check.toggled.connect(lambda on: self.form.set_advanced(on))
        self.main_layout.addWidget(self.show_advanced_check)
        self.main_layout.addSpacing(8)
        self.main_layout.addWidget(self.rows_area, 1)
        self.form_area = QVBoxLayout()
        self.rows_area.rows.addLayout(self.form_area)
        self.rows_area.rows.addSpacing(20)
        self.form = None
        self._entered = {}      # simulator name: what its fields had when the designer changed to another one

        # What this tab adds to single rows of the form, when the simulator has the setting:
        # - settings['refined_cellsize_override'] (list of [layername, value] pairs) has a window, opened from the
        #   row of the mesh refinement; the in-memory copy is harvested into saved_values by save_values()
        self.refined_override_btn = QPushButton("Advanced...")
        self.refined_override_btn.clicked.connect(self.open_refined_cellsize_override_dialog)
        self._refined_cellsize_override = []
        # - the memory that Palace needs at the AMR maximum DOF, behind that field
        self.amr_ram_note = QLabel()

        # ---------- BOUNDARY GROUP ----------

        self.mesh_group = QGroupBox("Boundary settings")
        self.mesh_layout = QVBoxLayout()
        # The boundary of the box sides is settings['boundary'] for Palace and Elmer and settings['Boundaries'] for
        # openEMS, each with its own boundaries: build_form() asks the simulator of the window. One list sets all
        # six sides, single sides get another boundary in the "Advanced..." window.
        self._bc_setting = None
        self._bc_key = "boundary"
        self._bc_names = dict(BOUNDARY_DISPLAY_TO_SETTING)      # text in the lists: value of the setting
        self._bc_display = dict(BOUNDARY_SETTING_TO_DISPLAY)    # and back, with the port wall
        # (setting of the boundary, kind of mesh): what the box fields had when the designer changed to a simulator
        # with another box. Palace and Elmer have the same one.
        self._entered_box = {}

        self.boundary_layout = QHBoxLayout()
        self.label6 = QLabel("Boundary conditions")
        self.label6.setFixedWidth(label_width)
        self._mesh_labels.append(self.label6)
        self.boundary_layout.addWidget(self.label6)
        self.boundary_box = ListBox()
        self.boundary_box.setFixedWidth(edit_width)
        self.boundary_box.setStyleSheet(COMBO_STYLE_OPTIONAL)
        self.boundary_box.addItems(list(self._bc_names))
        self.boundary_layout.addWidget(self.boundary_box)
        self.boundary_override_btn = QPushButton("Advanced...")
        self.boundary_override_btn.clicked.connect(self.open_box_sides_override_dialog)
        self.boundary_layout.addWidget(self.boundary_override_btn)
        self.boundary_layout.addStretch()
        self.mesh_layout.addLayout(self.boundary_layout)

        self.margins_layout = QHBoxLayout()
        self.label7 = QLabel("Dielectric stackup: oversize by")
        self.label7.setFixedWidth(label_width)
        self._mesh_labels.append(self.label7)
        self.margins_layout.addWidget(self.label7)
        self.margins_edit = QLineEdit("200")
        self.margins_edit.setFixedWidth(edit_width)
        self.margins_edit.setStyleSheet(EDIT_STYLE_REQUIRED)
        self.margins_layout.addWidget(self.margins_edit)
        self.label8 = QLabel(" µm from metal drawing")
        self.margins_layout.addWidget(self.label8)
        self.margins_layout.addStretch()
        self.mesh_layout.addLayout(self.margins_layout)


        # default air layer thickness for all sides; single sides can be
        # overridden in the "Advanced..." dialog on the Boundary conditions row
        self.airaround_layout = QHBoxLayout()
        self.label9 = QLabel("Air layer thickness around stackup")
        self.label9.setFixedWidth(label_width)
        self._mesh_labels.append(self.label9)
        self.airaround_layout.addWidget(self.label9)
        self.airaround_edit = QLineEdit("200")
        self.airaround_edit.setFixedWidth(edit_width)
        self.airaround_edit.setStyleSheet(EDIT_STYLE_REQUIRED)
        self.airaround_layout.addWidget(self.airaround_edit)
        self.label10 = QLabel(" µm")
        self.airaround_layout.addWidget(self.label10)
        self.airaround_layout.addStretch()
        self.mesh_layout.addLayout(self.airaround_layout)

        # in-memory per-side overrides of the boundary condition and air layer
        # thickness ({side: {'bc': ..., 'air': ...}}), edited via the
        # "Advanced..." dialog; merged into the 6-value settings['boundary'] /
        # settings['air_around'] lists by save_values()
        self._box_side_overrides = {}
        self._update_boundary_override_button_label()

        self.mesh_group.setLayout(self.mesh_layout)
        self.rows_area.rows.addWidget(self.mesh_group)
        self._box_side_widgets = [self.label6, self.boundary_box, self.boundary_override_btn, self.label7,
                                  self.margins_edit, self.label8, self.label9, self.airaround_edit, self.label10]

        # first the layout: a widget that is made visible before it has a parent is a window of its own for a moment,
        # and the GNOME desktop then shows the busy cursor for 15 s
        self.setLayout(self.main_layout)
        self.build_form()

    # Groups of settings that are not in this tab: they have the Files, Frequencies and Ports tabs, or are set by
    # the program when it builds a model.
    GROUPS_ELSEWHERE = ("Layout and stackup", "Frequencies", "Field output", "Port walls and de-embedding",
                        "Script control")
    # Settings with fields and a window of their own in this tab, when the simulator has all of them: the boundary,
    # dielectric oversize and air layer of each box side (the boundary group and its "Advanced..." window). The
    # setting of the boundary has the name that the simulator gives it (simulator_choice.box_boundary()).
    BOX_SIZE_SETTINGS = ("margin", "air_around")
    # The names that the fields have in setupEM, for its code and tests: the field of the setting, None if the
    # simulator of the window doesn't have it
    SETUPEM_FIELD_NAMES = {
        "refined_cellsize": "refinement_edit", "cells_per_wavelength": "cells_lambda_edit",
        "meshsize_max": "cells_maxsize_edit", "order": "mesh_order_box", "conductor_model": "conductor_model_box",
        "adaptive_mesh_iterations": "AMR_iterations_edit", "amr_tol": "amr_goal_edit",
        "amr_max_dof": "amr_maxdof_edit", "adaptive_mesh_conformal": "amr_conformal_box",
        "complex_coarse_solve": "complex_coarse_box", "iterative": "solver_box", "ELMER_MPI_THREADS": "threads_box"}

    def _preference(self, key):
        """The stored start value of a setting for the simulator of the window, None if there is none."""
        return simulator_preference(self.MainWindow.APP_NAME, self.MainWindow.simulator)(key)

    def _stored(self, key, fallback):
        value = self._preference(key)
        return fallback if value is None else value

    def build_form(self):
        """Make the rows for the settings of the window's simulator. The values are not set here: load_values()."""
        simulator = self.MainWindow.simulator
        for widget in (self.refined_override_btn, self.amr_ram_note):
            widget.setParent(None)      # they are in a row of the form that goes
        if self.form is not None:
            self.form.remove()
        has = lambda key: simulator_choice.has_setting(simulator, key)
        boundary = simulator_choice.box_boundary(simulator)
        self._has_box_sides = boundary is not None and all(has(key) for key in self.BOX_SIZE_SETTINGS)
        if self._has_box_sides:
            self._set_boundaries(boundary)
        self._has_cellsize_override = has("refined_cellsize") and has("refined_cellsize_override")
        taken = ((self._bc_key,) + self.BOX_SIZE_SETTINGS if self._has_box_sides else ()) + \
                (("refined_cellsize_override",) if self._has_cellsize_override else ())
        self.form = SettingsForm(simulator, skip_groups=self.GROUPS_ELSEWHERE, taken=taken,
                                 hosted={"Simulation box": self.mesh_layout}, preference=self._preference,
                                 label_width=self._label_width, edit_width=self._edit_width)
        self.form_area.addWidget(self.form)
        for widget in self._box_side_widgets:
            widget.setVisible(self._has_box_sides)
        # a simulator without a box (MoM 2.5D) has nothing in this box
        self.mesh_group.setVisible(self._has_box_sides or self.form.has_hosted_rows)

        fields = self.form.fields
        if self._has_cellsize_override:
            fields["refined_cellsize"].add(self.refined_override_btn)
        if "amr_max_dof" in fields:
            fields["amr_max_dof"].add(self.amr_ram_note)
            for key in ("amr_max_dof", "order"):
                if key in fields:
                    fields[key].on_change(self.update_amr_ram_note)
            self.update_amr_ram_note()
        for key, name in self.SETUPEM_FIELD_NAMES.items():
            setattr(self, name, self.form.widget(key))

        self.show_advanced_check.setVisible(self.form.has_advanced())
        self.form.set_advanced(self.show_advanced_check.isChecked())
        self._fit_labels()
        self.fit_to_stackup()

    NO_COEFFICIENTS = "The stackup has no temperature coefficients"

    def fit_to_stackup(self):
        """The model temperature needs temperature coefficients in the stackup: without them the field is greyed,
        and the model gets no temperature. Called when the stackup was read, and for a new form."""
        field = self.form.fields.get("temperature") if self.form is not None else None
        if field is None:
            return
        materials = getattr(self.MainWindow, "materials_list", None)
        field.set_available(materials is None or model_temperature.has_coefficients(materials), self.NO_COEFFICIENTS)

    def _fit_labels(self):
        # widen every row label to fit the longest one's own rendered text.
        # sizeHint() is no use here - once a label has an explicit
        # setFixedWidth() (already applied above) and sits in a layout, Qt
        # reports that fixed value back as its sizeHint() instead of the
        # text's natural width, so every label would appear identically
        # "already wide enough". Measure the actual glyph width directly via
        # QFontMetrics instead, which reflects the real font/DPI regardless
        # of any size already imposed on the widget - a fixed pixel guess
        # doesn't survive different fonts/DPI scaling (labels were
        # truncating on Linux at high DPI).
        labels = self._mesh_labels + self.form.labels()
        widest = max(QFontMetrics(lbl.font()).horizontalAdvance(lbl.text()) for lbl in labels)
        for lbl in labels:
            lbl.setFixedWidth(widest + 10)

    def setting_widgets(self, key):
        """The fields that show a setting which has a generated row, for the main window. Also the list of the
        boundary, when its setting has another name than the one in the table of the window."""
        if self._has_box_sides and key == self._bc_key and key not in self.MainWindow.SETTING_WIDGETS:
            return [self.boundary_box]
        widget = self.form.widget(key)
        return [] if widget is None else [widget]

    def _set_boundaries(self, setting):
        """The lists offer the boundaries of this setting, the one that the simulator of the window has for the
        sides of its box."""
        same = self._bc_setting is not None and setting.key == self._bc_key
        self._bc_setting, self._bc_key = setting, setting.key
        if same:
            return
        self._bc_names = simulator_choice.box_boundary_names(setting)
        self._bc_display = {value: text for text, value in self._bc_names.items()}
        if setting.key == "boundary":
            self._bc_display = dict(BOUNDARY_SETTING_TO_DISPLAY)
        elif PORTWALL in setting.choices:
            self._bc_display[PORTWALL] = PORTWALL_DISPLAY       # not in the list for all sides, only for single ones
        self._fill_boundary_box()

    def _fill_boundary_box(self):
        chosen = self.boundary_box.currentText()
        self.boundary_box.blockSignals(True)
        self.boundary_box.clear()
        self.boundary_box.addItems(list(self._bc_names))
        if chosen in self._bc_names:
            self.boundary_box.setCurrentText(chosen)
        self.boundary_box.blockSignals(False)

    def _boundary_values(self, saved):
        """The boundary of the six sides from a saved value (a list, its text, or one word for all sides), written
        as the lists have them."""
        values = as_side_values(saved)
        if values is None:
            values = [str(saved).strip("[]() '\"")] * 6
        known = {value.upper(): value for value in self._bc_display}
        if "ABC" in known:
            # gds2palace treats PML the same as ABC; missing/unknown -> default Absorbing
            return [known.get(str(v).upper(), "ABC") for v in values]
        # a boundary that the lists don't have, e.g. a PML of another thickness from a script: it gets an entry
        values = [known.get(str(v).upper(), str(v)) for v in values]
        new = [v for v in dict.fromkeys(values) if v not in self._bc_display]
        if new:
            for value in new:
                self._bc_names[value] = self._bc_display[value] = value
            self._fill_boundary_box()
        return values

    def _box_state(self):
        return (self.boundary_box.currentText(), self.margins_edit.text(), self.airaround_edit.text(),
                {side: dict(override) for side, override in self._box_side_overrides.items()})

    def _set_box_state(self, state):
        boundary, margin, air, overrides = state
        # a boundary that only the model had (_boundary_values()) has its entry again
        new = [value for value in [boundary] + [override.get("bc") for override in overrides.values()]
               if value is not None and value not in self._bc_names and value not in self._bc_display]
        if new:
            for value in new:
                self._bc_names[value] = self._bc_display[value] = value
            self._fill_boundary_box()
        self.boundary_box.setCurrentText(boundary)
        self.margins_edit.setText(margin)
        self.airaround_edit.setText(air)
        self._box_side_overrides = {side: dict(override) for side, override in overrides.items()}
        self._update_boundary_override_button_label()


    def _update_refined_override_button_label(self):
        n = len(self._refined_cellsize_override)
        self.refined_override_btn.setText(f"Advanced... ({n})" if n > 0 else "Advanced...")

    def open_refined_cellsize_override_dialog(self):
        metals_list = self.MainWindow.metals_list
        if metals_list is None:
            QMessageBox.warning(self, "Error", "Load a GDSII file and XML stackup first")
            return

        layer_choices = [metal.name for metal in metals_list.getallplanarmetals()]
        dialog = RefinedCellsizeOverrideDialog(self, layer_choices, self._refined_cellsize_override)
        if dialog.exec() == QDialog.Accepted:
            self._refined_cellsize_override = dialog.get_overrides()
            self._update_refined_override_button_label()

    def _update_boundary_override_button_label(self):
        overrides = self._box_side_overrides
        n = len(overrides)
        self.boundary_override_btn.setText(f"Advanced... ({n})" if n > 0 else "Advanced...")
        lines = []
        for side, label in BOX_SIDES:
            override = overrides.get(side, {})
            parts = []
            if "bc" in override:
                parts.append(self._bc_display.get(override["bc"], override["bc"]))
            if "margin" in override:
                parts.append(f"oversize {format_number_text(override['margin'])} µm")
            if "air" in override:
                parts.append(f"air {format_number_text(override['air'])} µm")
            if parts:
                lines.append(f"{label}: " + ", ".join(parts))
        if lines:
            self.boundary_override_btn.setToolTip("Per-side overrides:\n" + "\n".join(lines))
        else:
            self.boundary_override_btn.setToolTip(
                "Set the boundary condition, dielectric oversize and air layer thickness per side of the simulation box")
        # a default field applies to the sides without their own value: with none left, it would change nothing
        for widget, key, sides in ((self.boundary_box, "bc", [side for side, _ in BOX_SIDES]),
                                   (self.margins_edit, "margin", list(MARGIN_SIDES)),
                                   (self.airaround_edit, "air", [side for side, _ in BOX_SIDES])):
            free = [side for side in sides if key not in overrides.get(side, {})]
            widget.setEnabled(bool(free))
            widget.setToolTip("" if free else "Every side has its own value: set them in Advanced...")

    def open_box_sides_override_dialog(self):
        dialog = BoxSidesOverrideDialog(self, self.boundary_box.currentText(),
                                        self.airaround_edit.text().strip(), self._box_side_overrides,
                                        default_margin_text=self.margins_edit.text().strip(),
                                        margin_editable=self.margins_edit.isEnabled(),
                                        allow_port_wall=util_calibration is not None and self.MainWindow.simulator.capabilities.port_walls,
                                        locked_sides=getattr(self, "_split_locked_sides", None),
                                        boundary_names=self._bc_names)
        if dialog.exec() == QDialog.Accepted:
            self._box_side_overrides = dialog.get_overrides()
            self._update_boundary_override_button_label()
            self.MainWindow.ports_tab.refresh_port_wall_rows()

    def show_piece(self, piece_set, row):
        """A piece of a split region is loaded (piece_set None: no split region): the bar at the top says which
        settings are shared, offers the piece's own mesh, and the box sides the split sets are locked."""
        if not hasattr(self, "piece_bar"):
            self.piece_bar = QGroupBox("Split region")
            bar = QVBoxLayout()
            self.piece_bar_label = QLabel()
            self.piece_bar_label.setWordWrap(True)
            bar.addWidget(self.piece_bar_label)
            self.piece_own_check = QCheckBox()
            self.piece_own_check.setToolTip("Mesh settings for this piece only, e.g. a finer mesh in one difficult "
                                            "piece. Unticked: the mesh settings of the whole region.")
            self.piece_own_check.toggled.connect(lambda on: self.MainWindow.set_piece_own_mesh(on))
            bar.addWidget(self.piece_own_check)
            self.piece_bar.setLayout(bar)
            self.main_layout.insertWidget(0, self.piece_bar)
        if piece_set is None or row is None:
            self.piece_bar.setVisible(False)
            self._split_locked_sides = None
            return
        locked = piece_set.locked_sides(row)
        self._split_locked_sides = locked
        name = row.get("piece")
        own = bool(piece_set.own(row))
        text = (f"{piece_set.name}: these settings apply to all pieces, the boundaries are those of the whole "
                "region. ")
        if locked:
            text += "Set by the split for " + name + ": " + "; ".join(f"{s} {w}" for s, w in locked.items()) + ". "
        if own:
            text += f"The mesh settings below are {name}'s own."
        self.piece_bar_label.setText(text)
        self.piece_own_check.blockSignals(True)
        self.piece_own_check.setText(f"Own mesh settings for {name}")
        self.piece_own_check.setChecked(own)
        self.piece_own_check.setVisible(not row.get("full"))
        self.piece_own_check.blockSignals(False)
        self.piece_bar.setVisible(True)

    def box_sides_for_preview(self):
        """per side: boundary (display name), port wall or not, dielectric oversize (None for z) and air, for the box
        drawn in the layout preview"""
        default_bc = self._bc_names.get(self.boundary_box.currentText(), next(iter(self._bc_names.values())))
        try:
            default_margin = float(self.margins_edit.text())
        except ValueError:
            default_margin = 0.0
        try:
            default_air = float(self.airaround_edit.text())
        except ValueError:
            default_air = default_margin
        out = {}
        for side, _ in BOX_SIDES:
            override = self._box_side_overrides.get(side, {})
            bc = override.get("bc", default_bc)
            out[side] = {"bc": self._bc_display.get(bc, bc), "portwall": bc == PORTWALL,
                         "margin": override.get("margin", default_margin) if side in MARGIN_SIDES else None,
                         "air": override.get("air", default_air),
                         "shift": self.MainWindow.ports_tab._port_wall_shift.get(side, 0.0) if bc == PORTWALL else 0.0,
                         "uniform": (self.MainWindow.ports_tab._port_wall_result.get(side) or {}).get("uniform")
                                    if bc == PORTWALL else None,
                         "extension": self._extension_for_preview(side) if bc == PORTWALL else 0.0,
                         "profile": (self.MainWindow.ports_tab._port_wall_result.get(side) or {}).get("profile") or []
                                    if bc == PORTWALL else []}
            if bc == PORTWALL:
                # what the last check found, for the 3D view: None if the side was not checked
                result = self.MainWindow.ports_tab._port_wall_result.get(side)
                out[side]["status"] = result.get("status") if result else None
                out[side]["port_details"] = (result or {}).get("port_details") or []
                out[side]["clusters"] = (result or {}).get("clusters") or []
        return out

    def _extension_for_preview(self, side):
        ports = self.MainWindow.ports_tab
        value = ports._port_wall_extension.get(side, 0.0)
        if value == "auto":
            return (ports._port_wall_result.get(side) or {}).get("extension") or 0.0
        return float(value or 0.0)

    def port_wall_sides(self):
        """the box sides set to Port wall"""
        return [side for side, _ in BOX_SIDES if self._box_side_overrides.get(side, {}).get("bc") == PORTWALL]

    def set_port_wall(self, side):
        """make one side a port wall (the Ports tab offers this for a port on that edge)"""
        self._box_side_overrides[side] = {"bc": PORTWALL, "margin": 0.0, "air": 0.0}
        self._update_boundary_override_button_label()

    def _take_port_walls(self, sides):
        """Port walls at these sides and at no other: they belong to the layout, not to the simulator."""
        for side in self.port_wall_sides():
            if side not in sides:
                del self._box_side_overrides[side]
        for side in sides:
            if side not in self.port_wall_sides():
                self.set_port_wall(side)
        self._update_boundary_override_button_label()

    def update_amr_ram_note(self, *_):
        # the memory stop limit is a preference, so re-read it on every update
        # (MainWindow also calls this after the Preferences dialog closes). The estimate is measured with the
        # complex coarse solve; without it, Palace never needed more, so the setting doesn't change the estimate.
        fields = self.form.fields
        if "amr_max_dof" not in fields:
            return
        update_amr_ram_estimate(
            fields["amr_max_dof"].widget.text(),
            get_preference(self.MainWindow.APP_NAME, "palace_max_ram_gb", "100"),
            self.amr_ram_note,
            order=fields["order"].raw() if "order" in fields else 2)

    def simulator_changed(self):
        """Show the settings that the simulator of the window has, with the values that the fields had: the ones of
        settings that both simulators have are kept, and the ones that only the other simulator has are there again
        when the designer changes back."""
        entered = self.form.raw()
        before = self.form.simulator
        self._entered[before.name] = entered
        box_before = (self._bc_key, before.mesh_kind) if self._has_box_sides else None
        port_walls = self.port_wall_sides()
        if self._has_box_sides:
            self._entered_box[box_before] = self._box_state()
        self.build_form()
        simulator = self.MainWindow.simulator
        box = (self._bc_key, simulator.mesh_kind)
        if self._has_box_sides and box != box_before:
            # other boundaries, or a box for another kind of mesh: what a simulator with this box had before in
            # this window, else the start values
            if box in self._entered_box:
                self._set_box_state(self._entered_box[box])
            else:
                self._load_box_sides({})
            if box_before is not None and PORTWALL in self._bc_display:
                self._take_port_walls(port_walls)
        if simulator.mesh_kind == before.mesh_kind:
            self.load_form_values()
            self.form.set_raw(self._entered.get(simulator.name, {}))
            self.form.set_raw(entered)
        else:
            # another kind of mesh (tetrahedra, or a grid of boxes): a cell size or a box size that suits the one is
            # a poor choice for the other, so the rows show their start values. Only what a simulator of this kind
            # had before in this window stays. (A file that is opened shows its values: load_values() comes later.)
            same_kind = [name for name in self._entered if simulator_choice.get(name).mesh_kind == simulator.mesh_kind]
            self.form.load({})
            for name in same_kind:
                self.form.set_raw(self._entered[name])
            self.form.set_raw(self._entered.get(simulator.name, {}))

    def save_values(self):
        try:
            values = self.form.values()
        except FormError as error:
            self.rows_area.show_widget(error.field.widget)
            QMessageBox.warning(self, "Error", str(error))
            error.field.reset()
            return False
        for key, value in values.items():
            if value is None:
                saved_values.pop(key, None)     # an empty field: the default of the library
            else:
                saved_values[key] = value
        if self._has_cellsize_override:
            saved_values ["refined_cellsize_override"] = self._refined_cellsize_override
        if "conductor_model" in values:
            saved_values.pop("filled_metals", None)   # older name, would conflict in gds2palace
        # e.g. the iteration limit and tolerance of Palace's linear solver are user preferences, not project
        # settings (Preferences > Palace validates them; the default of the library is used should the stored
        # value still be unusable)
        saved_values.update(preference_values(self.MainWindow.simulator, self._preference))
        if not self._has_box_sides:
            return True

        # one value per side (xmin, xmax, ymin, ymax, zmin, zmax): the tab
        # default, unless overridden for that side in the "Advanced..." dialog
        default_bc = self._bc_names[self.boundary_box.currentText()]
        saved_values [self._bc_key] = [self._box_side_overrides.get(side, {}).get("bc", default_bc)
                                       for side, _ in BOX_SIDES]
        simulator_choice.same_port_walls(saved_values, self._bc_key)

        try:
            value = float(self.margins_edit.text())
            if value < 0:
                raise ValueError
        except Exception:
            QMessageBox.warning(self, "Error", "Not a valid value for dielectric oversize margin")
            self.margins_edit.setText(str(self._stored("margin", self._margin_start())))
            return False
        # a single value unless some side is overridden, then one value per side
        saved_values ["margin"] = margin_to_saved(value, {side: override["margin"]
                                                          for side, override in self._box_side_overrides.items()
                                                          if "margin" in override})

        try:
            value = float(self.airaround_edit.text())
            if value < 0:
                raise ValueError
        except ValueError:
            QMessageBox.warning(self, "Error", "Not a valid value for air layer thickness")
            # default air thickness =  margins
            self.airaround_edit.setText(self.margins_edit.text())
            return False
        # a single value unless some side is overridden, then one value per side
        if any("air" in override for override in self._box_side_overrides.values()):
            saved_values ["air_around"] = [self._box_side_overrides.get(side, {}).get("air", value)
                                           for side, _ in BOX_SIDES]
        else:
            saved_values ["air_around"] = value

        # all saved
        return True


    def load_form_values(self):
        """Show the values of the settings that have a generated row; one without a value gets its start value."""
        values = dict(saved_values)
        # older .simcfg files and model scripts have filled_metals (True = 'solve_inside') instead
        if "conductor_model" not in values and values.get("filled_metals", False):
            values["conductor_model"] = "solve_inside"
        self.form.load(values, **self.MainWindow.start_values_to_show())
        self._refined_cellsize_override = list(saved_values.get("refined_cellsize_override", []))
        self._update_refined_override_button_label()

    def _margin_start(self):
        """the dielectric oversize of a new model of the window's simulator, as text"""
        setting = self.MainWindow.simulator.settings["margin"]
        return format_number_text(setting.default if setting.gui_default is None else setting.gui_default)

    def load_values(self):
        self._entered = {}
        self._entered_box = {}
        self.load_form_values()
        if not self._has_box_sides:
            return
        self._load_box_sides(saved_values)

    def load_start_values(self):
        """Show what a new model of the window's simulator starts with."""
        self._entered = {}
        self._entered_box = {}
        self.form.load({})
        if self._has_box_sides:
            self._load_box_sides({})

    def _load_box_sides(self, saved_values):
        """Show boundary, dielectric oversize and air layer of the box sides. saved_values: the settings of a model;
        what it doesn't have gets its start value."""
        app_name = self.MainWindow.APP_NAME
        settings = self.MainWindow.simulator.settings
        # The boundary and air_around are 6-value lists (xmin, xmax, ymin, ymax, zmin,
        # zmax) or a single value. The most common value becomes the tab default,
        # the other sides become overrides in the "Advanced..." dialog.
        self._box_side_overrides = {}
        boundary = saved_values.get(self._bc_key, "")
        if boundary in ("", None):
            # the start value: one boundary for all sides from the Preferences, else the one of the description
            boundary = self._preference(self._bc_key)
            if boundary is None or str(boundary).upper() not in {value.upper() for value in self._bc_names.values()}:
                boundary = start_value(self._bc_setting) or ""
        bc_values = self._boundary_values(boundary)
        if PORTWALL in self._bc_display:
            # the port walls of a new export are not in the setting of openEMS
            bc_values = simulator_choice.with_port_walls(
                bc_values, simulator_choice.port_wall_sides(saved_values), next(iter(self._bc_names.values())))
        # a port wall is never the tab default, only a side override
        first = next(iter(self._bc_names.values()))
        default_bc = most_common_value([v for v in bc_values if v != PORTWALL] or [first],
                                       preferred_order=list(self._bc_names.values()))
        self.boundary_box.setCurrentText(self._bc_display[default_bc])
        for (side, _), bc in zip(BOX_SIDES, bc_values):
            if bc != default_bc:
                self._box_side_overrides.setdefault(side, {})["bc"] = bc

        # margin: a single value or 4 values (xmin, xmax, ymin, ymax), same scheme. A port wall always has 0 and is
        # its own override: it does not take part in choosing the default, else two port walls make 0 the default
        # and the other sides overrides, and the default field would set nothing
        port_walls = {side for (side, _), bc in zip(BOX_SIDES, bc_values) if bc == PORTWALL}
        margin_text, margin_overrides = margin_from_saved(
            saved_values.get("margin", self._stored("margin", self._margin_start())))
        if port_walls and margin_overrides is not None:
            margin_text, margin_overrides = _default_without_port_walls(margin_text, margin_overrides, MARGIN_SIDES,
                                                                        port_walls)
        self.margins_edit.setText(margin_text)
        for side, value in margin_overrides.items():
            self._box_side_overrides.setdefault(side, {})["margin"] = value

        air = saved_values.get("air_around", "")
        if str(air).strip() == "" and settings["air_around"].default is not None \
                and str(self._stored("air_around", "")) == "":
            air = settings["air_around"].default    # a simulator with a fixed default, e.g. no air for openEMS
        if str(air).strip() == "" and margin_overrides and str(self._stored("air_around", "")) == "":
            # no air_around with a margin per side: gds2palace's default, the margin
            # of each side and the largest one for the z sides
            margin_values = [margin_overrides.get(side, float(margin_text)) for side in MARGIN_SIDES]
            air = margin_values + [max(margin_values)] * 2
        air_values = as_side_values(air)
        if air_values is not None:
            try:
                air_values = [float(v) for v in air_values]
            except ValueError:
                air_values = None
                air = ""
        if air_values is not None:
            others = [v for (side, _), v in zip(BOX_SIDES, air_values) if side not in port_walls]
            default_air = most_common_value(others or air_values)
            self.airaround_edit.setText(format_number_text(default_air))
            for (side, _), value in zip(BOX_SIDES, air_values):
                if value != default_air:
                    self._box_side_overrides.setdefault(side, {})["air"] = value
        elif str(air).strip() == "":
            # no value defined: an explicit air_around preference wins, otherwise
            # fall back to the (also preference-aware) dielectric margin value -
            # this mirrors the tab's original "same as margins" convenience default
            air_pref = self._stored("air_around", "")
            if str(air_pref) != "":
                self.airaround_edit.setText(str(air_pref))
            else:
                self.airaround_edit.setText(self.margins_edit.text())
        else:
            # we have air_around defined as a single value
            self.airaround_edit.setText(str(air).strip("[]() "))
        self._update_boundary_override_button_label()



class CreateModelTab(CreateModelTabBase):
    """Model building and results of EM models.

    UI construction, log panel, preview/create-mesh, the QProcess plumbing
    and Start Simulation (the run plan of the model, run by gds2sim.run) all
    live in CreateModelTabBase (setup_common.py). Here: the "is the model
    complete?" check, the question about results of an earlier run, and what
    is shown of the results (S-parameters, model fit, fields, run summary).
    Which files these are is asked from the simulator (simulator.results()).
    """

    def __init__(self, MainWindow):
        super().__init__(MainWindow)

        # The results of an EM model, in the list of the last step: S-parameters, model fit, fields. Not in the
        # shared CreateModelTabBase: a thermal model has other results.
        self.view_results_btn = QPushButton("S-parameters")
        self.view_results_btn.setToolTip("View S-parameters: of this model, also while its simulation runs, and of "
                                         "other models and files to compare")
        self.view_results_btn.clicked.connect(self.MainWindow.open_result_viewer)
        self.add_result_button(self.view_results_btn, "chart")
        self.model_fit_btn = QPushButton("Model fit")
        self.model_fit_btn.setToolTip("Fit an equivalent circuit to the S-parameters of the model (snp2le)")
        self.model_fit_btn.clicked.connect(self.open_model_fit)
        self.add_result_button(self.model_fit_btn, "fit")

        # "Fields" opens field-dump data (Palace fdump / Elmer EM fields*.vtu) in whichever viewer
        # Preferences > Viewer > "3D field viewer" selects - built-in (embedded PyVista) or external
        # ParaView, see open_viewer(). Only meaningful when fdump is set (otherwise there's never any
        # field data to open), so it's hidden rather than shown greyed-out - kept in sync with
        # saved_values['fdump'] via _update_viewer_button(), called from here, from load_values()
        # (project/model import), and from FrequenciesTab.save_values() (live edits to the fdump
        # field). Its tooltip names the viewer, kept in sync there and in apply_preference_visibility()
        # (Preferences dialog live-update).
        self.viewer_btn = QPushButton("Fields")
        self.viewer_btn.clicked.connect(self.open_viewer)
        self.add_result_button(self.viewer_btn, "cube")
        self._update_viewer_button()

        self.apply_preference_visibility()

    def apply_preference_visibility(self):
        # Called from __init__, from MainWindow.set_simulator(), and from MainWindow's
        # Preferences dialog on accept (live update, no restart needed).
        enable_fit = get_preference_bool(self.MainWindow.APP_NAME, "enable_model_fit_button", True)
        self.model_fit_btn.setVisible(enable_fit)
        enable_status = get_preference_bool(self.MainWindow.APP_NAME, "enable_status_bar", True)
        self.status_line.setVisible(enable_status)
        self._update_viewer_button_label()
        self.refresh_steps()

    def results_there(self, folder):
        """S-parameters can always be viewed (other models, files to compare). Model fit needs the S-parameters of
        this model, Fields its field output."""
        there = super().results_there(folder)
        piece_set = getattr(self.MainWindow, "piece_set", None)
        there[self.model_fit_btn] = (bool(folder) and self._run_status({"sim_path": folder}) == "results") \
            or bool(piece_set is not None and piece_set.joined_results())
        there[self.viewer_btn] = bool(folder) and bool(self.model_results('fields'))
        return there

    def results_time(self, folder):
        """The newest S-parameter file of the model"""
        times = [os.path.getmtime(os.path.join(dirpath, name)) for dirpath, _dirs, files in os.walk(folder)
                 for name in files if re.search(r"\.s\d+p$", name, re.IGNORECASE)]
        return max(times) if times else None

    def live_result_buttons(self):
        return [self.view_results_btn]      # the result viewer shows the ports that are solved so far

    def _after_run_log(self):
        self._append_results_summary()

    def memory_limit_gb(self):
        """Preferences: the solver is stopped when it uses more memory (the library measures and stops it)."""
        try:
            limit = float(get_preference(self.MainWindow.APP_NAME, "palace_max_ram_gb", "100"))
        except (TypeError, ValueError):
            limit = 100.0
        return limit if limit > 0 else None

    def _warnings_hint(self):
        """What to change after a linear solve that did not converge, for a simulator with these settings."""
        warnings = self.progress.warnings if self.progress is not None else []
        simulator = self._run_simulator or self.MainWindow.simulator
        if not any("did not converge" in text for text in warnings) \
                or not simulator_choice.has_setting(simulator, "complex_coarse_solve"):
            return ""
        if saved_values.get("complex_coarse_solve", True) or not PALACE_LINEAR_SOLVER_SETTINGS:
            return ('Raise "Maximum solver iterations" (File > Preferences > Palace) and run again,'
                    " or check the model and mesh.\n")
        return ('Set "Complex coarse solve" to Yes (Mesh and Boundaries tab, with "Show advanced settings")'
                " and run again: it usually converges in far fewer iterations.\n")

    def open_model_fit(self):
        SNP2LE_URL = "https://github.com/iic-jku/snp2le"
        if self.refuse_while_busy():
            return

        # invalidate_caches(): after a just-completed "pip install snp2le" run (see
        # on_finished() below), the import system's directory-listing cache for
        # site-packages can still be stale in this same process, so a find_spec()
        # right after install could still report "not found" without this.
        importlib.invalidate_caches()
        if importlib.util.find_spec("snp2le") is None:
            box = QMessageBox(self)
            box.setIcon(QMessageBox.Question)
            box.setWindowTitle("Model Fit")
            box.setText("snp2le is not installed. Install it now with pip?")
            install_btn = box.addButton("Install", QMessageBox.AcceptRole)
            box.addButton("Cancel", QMessageBox.RejectRole)
            box.setDefaultButton(install_btn)
            box.exec()

            if box.clickedButton() is install_btn:
                self.log_area.appendPlainText("Installing snp2le with pip ...")
                self._process_purpose = "install_snp2le"
                # Reset any stale working directory left over from a previous
                # run_model()/open_model_fit() call - see create_model()'s comment.
                self.process.setWorkingDirectory("")
                self.process.start(sys.executable, ["-m", "pip", "install", "snp2le"])
            else:
                self.log_area.appendPlainText("⚠️ snp2le is not installed. Install it with: pip install snp2le")
                self.log_area.appendPlainText(SNP2LE_URL)
            return

        # local import: only needed once snp2le is actually launched, same lazy-import
        # style used by open_result_viewer() for its own heavy imports.
        if __package__ in (None, ""):
            from result_viewer import find_touchstone_files, is_amr_iteration_snapshot
        else:
            from .result_viewer import find_touchstone_files, is_amr_iteration_snapshot

        piece_set = getattr(self.MainWindow, "piece_set", None)
        if piece_set is not None:
            # a split region: the joined result of all pieces (calibrated, the only kind joined; with the DC point
            # when the sweep did not start at 0 Hz)
            joined = piece_set.joined_results()
            if not joined:
                QMessageBox.warning(self, "Model Fit", f"No joined result of {piece_set.name} yet. Start Simulation "
                                    "runs the pieces and joins them.")
                return
            self._start_snp2le(joined[0], SNP2LE_URL)
            return

        run_path = self.model_folder()

        raw_files = [
            path for path in find_touchstone_files(run_path)
            if '_dc' not in os.path.basename(path) and '_deembedded' not in os.path.basename(path)
        ]

        if not raw_files:
            QMessageBox.warning(self, "Model Fit",
                                 f"No raw S-parameter result file found in {run_path}.\nRun a simulation first.")
            return

        # adaptive mesh refinement leaves one snapshot touchstone file per
        # iteration<N>/ subfolder alongside the final, fully-refined result
        # directly in run_path - prefer that final result over the snapshots.
        final_candidates = [p for p in raw_files if not is_amr_iteration_snapshot(p)] or raw_files
        if len(final_candidates) > 1:
            self.log_area.appendPlainText("⚠️ Multiple raw S-parameter result files found, using the newest one:")
            for path in final_candidates:
                self.log_area.appendPlainText("  " + path)
        raw_file = max(final_candidates, key=os.path.getmtime)
        if __package__ in (None, ""):
            from result_viewer import has_calibrated_ports
        else:
            from .result_viewer import has_calibrated_ports
        if has_calibrated_ports(self.MainWindow.saved_values):
            # port walls or a moved reference plane: the calibrated result, with the DC point if there is one
            stem, ext = os.path.splitext(raw_file)
            for candidate in (stem + "_dc_deembedded" + ext, stem + "_deembedded" + ext):
                if os.path.isfile(candidate):
                    self.log_area.appendPlainText("Port walls / reference plane shift: fitting the calibrated result "
                                                  f"{os.path.basename(candidate)}, not the raw one.")
                    raw_file = candidate
                    break
        self._start_snp2le(raw_file, SNP2LE_URL)

    def _start_snp2le(self, raw_file, SNP2LE_URL):
        # naming a .sNp file on the command line opens snp2le's GUI on it directly
        # (see https://github.com/iic-jku/snp2le/blob/main/doc/architecture.md);
        # still start it in that file's directory, so any relative paths it uses
        # (e.g. for exporting a fit) resolve there instead of wherever setupEM
        # happened to be launched from.
        raw_dir = os.path.dirname(raw_file)
        self.log_area.appendPlainText(f"Starting snp2le on {raw_file} ...")
        self.log_area.appendPlainText(SNP2LE_URL)
        self._process_purpose = "model_fit"
        self.process.setWorkingDirectory(raw_dir)
        self.process.start(sys.executable, ["-m", "snp2le", raw_file])

    def _append_results_summary(self):
        # time, memory, unknowns and mesh refinement of the run, for a simulator whose results have a run summary
        # (palace.json / error-indicators.csv). Called from on_finished() after a real simulation run.
        if self.model_results('run summary'):
            summary = build_results_summary(self.model_folder(), self.run_basename())
            self.log_area.appendPlainText("\n" + summary + "\n")

    def _update_viewer_button(self):
        if simulator_choice.fields_at_all_frequencies(self.MainWindow.simulator):
            visible = bool(saved_values.get('fdump_enabled'))
        elif simulator_choice.fields_at_chosen_frequencies(self.MainWindow.simulator):
            visible = bool(saved_values.get('fdump'))
        else:
            visible = False     # no field output that the window switches on (openEMS: defined in a script)
        self.viewer_btn.setVisible(visible)
        self._update_viewer_button_label()
        self.refresh_steps()

    def _update_viewer_button_label(self):
        viewer_label = "ParaView" if self._viewer_preference() == "paraview" else "Built-in"
        self.viewer_btn.setToolTip(f"View the fields of the model in the 3D viewer ({viewer_label})")

    def _viewer_preference(self):
        return get_preference(self.MainWindow.APP_NAME, "viewer_3d", "builtin")

    def load_values(self):
        super().load_values()
        self._update_viewer_button()

    def _field_files(self):
        """(file_paths, not_found_message): the field output of the model, as its simulator finds it - shared by
        launch_paraview() (external ParaView) and open_field_viewer() (in-app PyVista viewer), so both use the
        exact same files. Often more than one: a collection per kind of output, or one file per frequency."""
        run_path = self.model_folder()
        file_paths = [result.path for result in self.model_results('fields')]
        not_found = (
            f"⚠️ No field output of {self.MainWindow.simulator.label} found under {run_path}\n"
            "(switch on the field output on the Frequencies tab before running the simulation)\n"
        )
        return file_paths, not_found

    def open_viewer(self):
        """Dispatch "View fields ..." to whichever viewer applies - the single
        entry point the merged button calls (see _update_viewer_button_label()
        for how its text is kept in sync with this same logic)."""
        if self._viewer_preference() == "paraview":
            if find_paraview_exe() is not None:
                self.launch_paraview()
                return
            self.log_area.appendPlainText(
                "⚠️ ParaView is selected as the 3D viewer in Preferences, but wasn't "
                "found on this system (checked PATH and the usual install locations). "
                "Falling back to the built-in viewer. Install ParaView, add it to "
                "PATH, or switch back to \"Built-in\" under Preferences > Viewer > "
                "3D field viewer to avoid this message.\n"
            )
        self.open_field_viewer()

    def launch_paraview(self):
        file_paths, not_found = self._field_files()
        self._open_in_paraview(file_paths, not_found)

    def open_field_viewer(self):
        """Open the in-app PyVista 3D field viewer on the field output of the
        model, see _field_files()."""
        if __package__ in (None, ""):
            from field_viewer import FieldViewerWindow
        else:
            from .field_viewer import FieldViewerWindow

        if self.MainWindow.field_viewer_window is not None:
            self.MainWindow.field_viewer_window.raise_()
            self.MainWindow.field_viewer_window.activateWindow()
            return

        file_paths, not_found = self._field_files()
        source = simulator_choice.FIELD_VIEWER_SOURCE.get(self.MainWindow.simulator.name)
        if not file_paths or source is None:
            self.log_area.appendPlainText(not_found)
            return

        # More than one file is common here: Palace can write a separate
        # "driven_boundary" collection alongside the main "driven" one, and Elmer
        # has one file per solved frequency instead of Palace's single .pvd
        # collection. Neither case has an inherently "right" default, so hand the
        # whole list to the viewer and let it offer a picker rather than silently
        # guessing which one the user wants.
        self.MainWindow.field_viewer_window = FieldViewerWindow(self.MainWindow, file_paths, source)
        self.MainWindow.field_viewer_window.destroyed.connect(
            lambda: setattr(self.MainWindow, "field_viewer_window", None))
        self.MainWindow.field_viewer_window.show()

    def on_finished(self, exit_code, exit_status):
        super().on_finished(exit_code, exit_status)
        # Auto-append the results summary after a real simulation run (not after mesh creation)
        if self._process_purpose == "run_simulation":
            self._append_results_summary()
            warnings = self.run_warnings_summary()
            if warnings:
                # the warnings again, after the summary: they are far up in the log by now
                self.log_area.appendPlainText(warnings + self._warnings_hint())
        elif self._process_purpose == "install_snp2le":
            importlib.invalidate_caches()
            if exit_code == 0 and importlib.util.find_spec("snp2le") is not None:
                self.log_area.appendPlainText("snp2le installed successfully.\n")
                # re-enter open_model_fit(): this time find_spec() succeeds, so it
                # goes straight to finding the raw result file and launching snp2le.
                self.open_model_fit()
            else:
                self.log_area.appendPlainText(
                    f"⚠️ snp2le installation failed (exit code {exit_code}). "
                    f"Try manually: pip install snp2le\n"
                )
        # The run plan has ended, with its last step that writes the Touchstone files:
        # an already-open result viewer can safely rescan for them now, seamlessly
        # replacing any live preview it was showing.
        if self._process_purpose == "run_simulation" and self.MainWindow.result_viewer_window is not None:
            self.MainWindow.result_viewer_window._rescan_files()

    def on_process_error(self, error):
        super().on_process_error(error)
        # Covers QProcess.FailedToStart/Crashed, where "finished" may not fire the
        # same way - an open viewer left showing a "still running" live preview
        # should switch to the "stopped" wording rather than get stuck.
        if self.MainWindow.result_viewer_window is not None:
            self.MainWindow.result_viewer_window._rescan_files()

    def create_model(self):
        # Request all tabs to save values again,
        # which can do some update to saved_values
        self.MainWindow.save_all_tabs()
        if not self.MainWindow.check_config_on_disk("Create Model"):
            return

        # with a port wall, check the wall ports before writing anything (reads the layout, no meshing);
        # without one this costs nothing
        if not self.MainWindow.ports_tab.check_port_walls(ask=True, only_with_port_walls=True):
            return

        if simulation_ports.portcount > 0 or saved_values['preview_only']:
            # save settings on this page to internal data structure
            self.save_values()
            if not self.target_folder_exists():
                return
            # clear log
            self.log_area.clear()
            note = simulator_choice.stackup_note(self.MainWindow.simulator, saved_values.get("SubstrateFile"))
            if note:
                self.log_area.appendPlainText(note)

            # Python file to write
            pymodel_filename = os.path.abspath(os.path.join(saved_values['sim_path'], saved_values['model_basename']+'.py'))

            # generated code, or the imported script with the changes (preserve mode)
            code = self.model_code(pymodel_filename)
            if code is None:
                return
            if not code:
                self.log_area.appendPlainText("⚠️ No code to run.\n")
                return

            if not self.write_script(pymodel_filename, code):
                return

            # Run Python interpreter on that file
            python_exe = sys.executable  # Use the same Python interpreter
            self._process_purpose = "create_mesh"
            # self.process is shared with run_model()/open_model_fit(), which set a
            # working directory of their own (a model's *_data folder) and never clear
            # it afterwards - it's sticky on the QProcess instance. If that leftover
            # directory no longer exists, Windows' CreateProcess refuses to launch
            # ANY process, even python_exe given by absolute path here, and QProcess
            # reports it as the generic FailedToStart. Set it explicitly so this launch never
            # depends on what a previous, unrelated action last pointed it at.
            # Run it in the script's own folder: GdsFile / SubstrateFile in the script
            # are relative to it. Otherwise Python inherits setupEM's cwd, which is
            # unrelated when setupEM was launched from the KLayout plug-in.
            self.process.setWorkingDirectory(os.path.dirname(os.path.abspath(pymodel_filename)))
            self.process.start(python_exe, self.model_launch_args(pymodel_filename))


        else:
            QMessageBox.warning(self, "Error", "Model incomplete, there are no simulation ports defined!")



    def _confirm_clear_previous_results(self, run_path):
        """If run_path already holds solver output from a previous run, ask the user
        (default: delete) whether to remove it before starting a new simulation. Only
        ever touches solver-OUTPUT data - never the mesh/config that "Create Mesh" just
        wrote, since those are still needed to start this run. What the output is, says
        the run plan of the model: see _previous_result_targets().
        """
        targets = self._previous_result_targets(run_path)
        if not targets:
            return True

        # in a Start Simulation queue (several models of one script), the question was asked before the queue
        # started (_ask_queue_previous_results)
        delete = getattr(self, "_queue_clear_choice", None) if self._active_run is not None else None
        if delete is None:
            delete = self._ask_previous_results(f"This run's output directory already contains results from a "
                                                f"previous simulation:\n\n{run_path}")
            if delete is None:
                return False
        if delete:
            self._delete_results(targets)
        return True

    def _previous_result_targets(self, run_path):
        """Solver output of a previous run in run_path, as files and folders: what the solver steps of the run plan
        leave (Step.results), and the S-parameter files. Not the result of a calibration standard: the run solves
        it again only when the standard has changed. Never a file that a step reads. Nothing for a simulator that
        solves only what has changed and removes old results by itself (openEMS): no question then. The list is
        earlier_results() of the simulator, which programs without a window use too."""
        try:
            plan = solver_run.read_plan(run_path) if os.path.isdir(run_path) else None
        except solver_run.RunError:
            plan = None
        if not plan:
            return []
        return self._simulator_of(plan).earlier_results(run_path)

    def _ask_previous_results(self, text):
        """Delete / Keep / Cancel simulation: True, False or None (cancelled, or the dialog closed)."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Question)
        box.setWindowTitle("Previous simulation results found")
        box.setText(text + "\n\nDelete the existing results before starting?")
        delete_btn = box.addButton("Delete", QMessageBox.AcceptRole)
        keep_btn = box.addButton("Keep", QMessageBox.NoRole)
        box.addButton("Cancel simulation", QMessageBox.RejectRole)
        box.setDefaultButton(delete_btn)
        box.exec()
        if box.clickedButton() not in (delete_btn, keep_btn):
            return None
        return box.clickedButton() is delete_btn

    @staticmethod
    def _delete_results(targets):
        for target in targets:
            if os.path.isdir(target):
                shutil.rmtree(target)
            else:
                os.remove(target)

    def _ask_queue_previous_results(self, runs):
        """Before a Start Simulation queue (several models of one script): previous results of any of the ticked
        models? Asked once, before the first model starts, not between two models; a Delete removes them all
        now. False when the user cancels."""
        found = []
        try:
            for run in runs:
                self._active_run = run
                targets = self._previous_result_targets(self.model_folder())
                if targets:
                    found.append((run, targets))
        finally:
            self._active_run = None
        if not found:
            return True
        names = "\n".join(run["model_basename"] for run, _ in found)
        delete = self._ask_previous_results(f"{len(found)} of the {len(runs)} models already have results from a "
                                            f"previous simulation:\n\n{names}")
        if delete is None:
            return False
        self._queue_clear_choice = delete
        if delete:
            for _run, targets in found:
                self._delete_results(targets)
        return True

    def _run_started(self):
        # If the result viewer is already open, arm its live-preview polling
        # immediately rather than waiting for some other trigger (e.g. the window's
        # own showEvent(), which won't fire again for an already-visible window).
        if self.MainWindow.result_viewer_window is not None:
            self.MainWindow.result_viewer_window._rescan_files()



class ModelEditorTab(QWidget):
    def __init__(self, MainWindow):
        super().__init__()

        self.MainWindow = MainWindow # parent = MainWindow

        self.main_layout = QVBoxLayout()
        self.main_layout.setAlignment(Qt.AlignTop)

        self.model_edit = CodeEditor(MainWindow)
        self.model_edit.setReadOnly(True)       # except for a script edited in place (_start_preserve_mode())
        self.code_pane = CodePane(self.model_edit)
        self.main_layout.addWidget(self.code_pane)
        self.model_edit.textChanged.connect(MainWindow._on_code_typed)
        self.model_edit.focus_in.connect(lambda: MainWindow._on_code_focus(True))
        self.model_edit.focus_out.connect(lambda: MainWindow._on_code_focus(False))
        self.code_pane.discard.connect(MainWindow.discard_typed_code)
        self.code_pane.edit_in_place.connect(MainWindow.edit_generated_script)
        self.setLayout(self.main_layout)

    def create_model_text(self):
        """The model script from the tabs' values into the Code tab (script_writer.py writes it), the same text
        for the Code tab, File > Export and Create Model.
        This can look different from an imported Python model script."""
        self.MainWindow.save_all_tabs()
        self.model_edit.setPlainText(em_script_text(saved_values, simulation_ports, self.MainWindow.simulator,
                                                    app_name=APP_NAME))

    def save_values(self):
        # what was typed goes into the other tabs; if they can't show it, the Code tab stays open
        if not self.MainWindow.take_over_code():
            return False
        # preserve mode shows the imported script with the changes instead
        if not self.MainWindow.show_preserve_preview(self.model_edit):
            self.create_model_text()
        return True

    def load_values(self):
        if not self.MainWindow.show_preserve_preview(self.model_edit):
            self.create_model_text()


# ---------- PREFERENCES DIALOG ----------

# Groups of settings without a tab of start values per simulator: they have their own tab in the program, and what
# has a start value there is one for all simulators (purpose, via merge distance, frequency range)
START_VALUE_GROUPS_ELSEWHERE = ("Layout and stackup", "Port walls and de-embedding", "Script control")
# No start value: the frequency fields of the Frequencies tab, and the mesh size of single layers
START_VALUES_NOT_OFFERED = FrequenciesTab.OWN_FIELDS + ("refined_cellsize_override",)

class PreferencesDialog(QDialog):
    """File > Preferences ...: per-user defaults for fields that used to be plain
    hardcoded literals (e.g. FrequenciesTab's fstart/fstop). Persisted via
    get_preference()/set_preference() (setup_common.py) - a dedicated QSettings
    store, separate from *.simcfg project files.
    Editing a value here only changes what a brand-new/blank field starts out
    showing; it never touches the currently open project's saved_values.
    """

    def __init__(self, MainWindow):
        super().__init__(MainWindow)
        self.MainWindow = MainWindow
        self.app_name = MainWindow.APP_NAME
        self.setWindowTitle("Preferences")
        self.setMinimumWidth(420)

        outer_layout = QVBoxLayout(self)
        self.tabs = QTabWidget()
        outer_layout.addWidget(self.tabs)

        label_width = 260

        # (widget, key, default, kind) for every preference-backed field in this
        # dialog, so "Reset all to default" (see _reset_to_defaults()) can put
        # every widget back to its built-in default without hand-listing them
        # again separately - add_row() below appends "text" entries itself;
        # each standalone QCheckBox appends its own "bool" entry.
        self._reset_targets = []

        def add_row(form_layout, label_text, key, default, tooltip=None):
            row = QHBoxLayout()
            label = QLabel(label_text)
            label.setFixedWidth(label_width)
            row.addWidget(label)
            edit = QLineEdit(str(get_preference(self.app_name, key, default)))
            # every preference is a default, not a required project input, so all fields look alike
            edit.setStyleSheet(EDIT_STYLE_OPTIONAL)
            row.addWidget(edit)
            if tooltip:
                label.setToolTip(tooltip)
                edit.setToolTip(tooltip)
            form_layout.addLayout(row)
            self._reset_targets.append((edit, key, default, "text"))
            return edit

        # ---------- Files tab ----------
        files_widget = QWidget()
        files_form = QVBoxLayout(files_widget)
        files_form.setAlignment(Qt.AlignTop)

        xml_dir_row = QHBoxLayout()
        xml_dir_label = QLabel("XML file browser starts from")
        xml_dir_label.setFixedWidth(label_width)
        xml_dir_row.addWidget(xml_dir_label)
        self.xml_browse_dir_edit = QLineEdit(str(get_preference(self.app_name, "xml_browse_directory", "")))
        self.xml_browse_dir_edit.setStyleSheet(EDIT_STYLE_OPTIONAL)
        self.xml_browse_dir_edit.setPlaceholderText("(bundled with setupEM)")
        self.xml_browse_dir_edit.setToolTip(
            "Folder the XML Stackup File browse dialog starts from. "
            "Leave empty to use the XML files bundled with setupEM."
        )
        xml_dir_row.addWidget(self.xml_browse_dir_edit, 1)
        self.xml_browse_dir_btn = QPushButton("Browse ...")
        self.xml_browse_dir_btn.clicked.connect(self._browse_xml_default_dir)
        xml_dir_row.addWidget(self.xml_browse_dir_btn)
        files_form.addLayout(xml_dir_row)
        self._reset_targets.append((self.xml_browse_dir_edit, "xml_browse_directory", "", "text"))

        self.purpose_edit = add_row(files_form, "Default GDS layer purpose", "purpose", "0")
        self.viamerge_edit = add_row(files_form, "Default via array merge distance (µm)", "merge_polygon_size",
                                     MERGE_POLYGON_SIZE_DEFAULT)
        # Import from *.py model writes back into the imported script, as setupEM always did
        self.confirm_reuse_checkbox = QCheckBox("When importing a *.py model: ask before writing over it")
        self.confirm_reuse_checkbox.setChecked(get_preference_bool(self.app_name, "confirm_reuse_import_filename", False))
        files_form.addWidget(self.confirm_reuse_checkbox)
        self._reset_targets.append((self.confirm_reuse_checkbox, "confirm_reuse_import_filename", False, "bool"))
        self.in_place_save_checkbox = QCheckBox("Save a script edited in place without asking before Create Mesh")
        self.in_place_save_checkbox.setChecked(get_preference_bool(self.app_name, "in_place_save_without_asking", True))
        files_form.addWidget(self.in_place_save_checkbox)
        self._reset_targets.append((self.in_place_save_checkbox, "in_place_save_without_asking", True, "bool"))

        files_form.addStretch()
        self.tabs.addTab(files_widget, "Files")

        # ---------- Ports tab ----------
        ports_widget = QWidget()
        ports_form = QVBoxLayout(ports_widget)
        ports_form.setAlignment(Qt.AlignTop)
        self.port_layer_min_edit = add_row(ports_form, "Auto-assign source layer range: min", "port_layer_min", "201")
        self.port_layer_max_edit = add_row(ports_form, "Auto-assign source layer range: max", "port_layer_max", "299")
        ports_form.addStretch()
        self.tabs.addTab(ports_widget, "Ports")

        # ---------- Frequencies tab ----------
        freq_widget = QWidget()
        freq_form = QVBoxLayout(freq_widget)
        freq_form.setAlignment(Qt.AlignTop)
        self.fstart_edit = add_row(freq_form, "Default fstart (GHz)", "fstart", "0")
        self.fstop_edit = add_row(freq_form, "Default fstop (GHz)", "fstop", "50")
        freq_form.addStretch()
        self.tabs.addTab(freq_widget, "Frequencies")

        # ---------- the start values of a new model, one tab per simulator ----------
        # The rows are made from the description of the settings (start_values.py): every setting of the Mesh tab,
        # and the solver settings that are preferences. Stored for each simulator.
        self.start_tabs = []
        for simulator in simulator_choice.offered(MainWindow.PHYSICS):
            tab = StartValuesTab(self.app_name, simulator, skip_groups=START_VALUE_GROUPS_ELSEWHERE,
                                 taken=START_VALUES_NOT_OFFERED, label_width=label_width)
            self.start_tabs.append(tab)
            self.tabs.addTab(tab, simulator.label)

        # ---------- Run tab ----------
        run_widget = QWidget()
        run_form = QVBoxLayout(run_widget)
        run_form.setAlignment(Qt.AlignTop)
        self.palace_max_ram_edit = add_row(
            run_form, "Stop the solver if memory exceeds (GB)", "palace_max_ram_gb", "100",
            tooltip=("Stops the solver once the memory of its processes exceeds this,\n"
                     "then writes the S-parameter files from whatever results were\n"
                     "already computed, same as a normal completed run.\n"
                     "For every simulator of this program."))
        run_form.addStretch()
        self.tabs.addTab(run_widget, "Run")

        # ---------- Viewer tab ----------
        create_widget = QWidget()
        create_form = QVBoxLayout(create_widget)
        create_form.setAlignment(Qt.AlignTop)
        self.enable_model_fit_checkbox = QCheckBox('Show "Model fit" button')
        self.enable_model_fit_checkbox.setChecked(get_preference_bool(self.app_name, "enable_model_fit_button", True))
        create_form.addWidget(self.enable_model_fit_checkbox)
        self._reset_targets.append((self.enable_model_fit_checkbox, "enable_model_fit_button", True, "bool"))
        self.enable_status_bar_checkbox = QCheckBox("Show live solver status line")
        self.enable_status_bar_checkbox.setChecked(get_preference_bool(self.app_name, "enable_status_bar", True))
        create_form.addWidget(self.enable_status_bar_checkbox)
        self._reset_targets.append((self.enable_status_bar_checkbox, "enable_status_bar", True, "bool"))

        # Which viewer "View fields ..." opens - built-in (embedded PyVista, Palace
        # mode only for now) or external ParaView (works for both Palace and Elmer-
        # as-EM-solver field dumps). Falls back to the built-in viewer, with a
        # message, if ParaView is set here but isn't actually found on this system
        # (see CreateModelTab.open_viewer()) - not enforced here, since ParaView
        # availability can change without reopening Preferences.
        viewer_row = QHBoxLayout()
        viewer_label = QLabel("3D field viewer")
        viewer_label.setFixedWidth(label_width)
        viewer_row.addWidget(viewer_label)
        self.viewer_3d_combo = QComboBox()
        self.viewer_3d_combo.setStyleSheet(COMBO_STYLE_OPTIONAL)
        self.viewer_3d_combo.addItem("Built-in", "builtin")
        self.viewer_3d_combo.addItem("ParaView", "paraview")
        current_viewer = get_preference(self.app_name, "viewer_3d", "builtin")
        combo_index = self.viewer_3d_combo.findData(current_viewer)
        self.viewer_3d_combo.setCurrentIndex(combo_index if combo_index >= 0 else 0)
        viewer_row.addWidget(self.viewer_3d_combo)
        create_form.addLayout(viewer_row)
        self._reset_targets.append((self.viewer_3d_combo, "viewer_3d", "builtin", "combo"))

        create_form.addStretch()
        self.tabs.addTab(create_widget, "Viewer")

        # ---------- Units tab ----------
        units_widget = QWidget()
        units_form = QVBoxLayout(units_widget)
        units_form.setAlignment(Qt.AlignTop)
        unit_row = QHBoxLayout()
        unit_label = QLabel("Temperature unit")
        unit_label.setFixedWidth(label_width)
        unit_row.addWidget(unit_label)
        self.temperature_unit_combo = QComboBox()
        self.temperature_unit_combo.setStyleSheet(COMBO_STYLE_OPTIONAL)
        for key, text in TEMPERATURE_UNITS:
            self.temperature_unit_combo.addItem(text, key)
        self.temperature_unit_combo.setCurrentIndex(
            max(0, self.temperature_unit_combo.findData(MainWindow.temperature_unit())))
        self.temperature_unit_combo.setToolTip(
            "Unit of new thermal conductivity tables in the Stackup Editor. A table keeps its unit when this "
            "changes (Temperature unit column of the Thermal Tables tab).")
        unit_row.addWidget(self.temperature_unit_combo)
        unit_row.addStretch()
        units_form.addLayout(unit_row)
        self._reset_targets.append((self.temperature_unit_combo, TEMPERATURE_UNIT_PREFERENCE, "C", "combo"))
        units_form.addStretch()
        self.tabs.addTab(units_widget, "Units")

        # ---------- Simplify GDS tab ----------
        simplify_widget = QWidget()
        simplify_form = QVBoxLayout(simplify_widget)
        simplify_form.setAlignment(Qt.AlignTop)
        self.simplify_max_hole_area_edit = add_row(
            simplify_form, "Maximum cutout area to remove (µm²)", "simplify_max_hole_area", "1")
        self.simplify_max_hole_area_edit.setPlaceholderText("blank = remove all cutouts")
        self.simplify_fill_maxsize_edit = add_row(
            simplify_form, "Maximum floating fill size (µm)", "simplify_fill_maxsize", "20")
        self.simplify_fill_maxsize_edit.setPlaceholderText("blank = no size limit")
        self.simplify_excluded_layers_edit = add_row(
            simplify_form, "Layers excluded from simplification", "simplify_excluded_layers", "")
        self.simplify_excluded_layers_edit.setPlaceholderText("e.g. 10,11 - blank = none")
        self.simplify_merge_per_layer_checkbox = QCheckBox("Merge polygons per layer")
        self.simplify_merge_per_layer_checkbox.setChecked(
            get_preference_bool(self.app_name, "simplify_merge_per_layer", True))
        simplify_form.addWidget(self.simplify_merge_per_layer_checkbox)
        self._reset_targets.append((self.simplify_merge_per_layer_checkbox, "simplify_merge_per_layer", True, "bool"))
        simplify_form.addStretch()
        self.tabs.addTab(simplify_widget, "Simplify GDS")

        # widen enough that every tab label fits without scroll arrows - a fixed
        # pixel guess doesn't survive different fonts/DPI scaling, so measure the
        # actual tab bar instead, now that every tab has been added
        self.setMinimumWidth(max(420, self.tabs.tabBar().sizeHint().width() + 40))

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        # ResetRole: Qt places this on the opposite side from Ok/Cancel's
        # Accept/Reject roles (the left, on every style this app runs under),
        # matching the "very left side, near Ok/Cancel" placement asked for -
        # no separate layout needed, the button box's own role logic handles it
        self.reset_button = buttons.addButton("Reset all to default", QDialogButtonBox.ResetRole)
        self.reset_button.clicked.connect(self._reset_to_defaults)
        outer_layout.addWidget(buttons)

    def _browse_xml_default_dir(self):
        start = self.xml_browse_dir_edit.text() or os.path.join(os.path.dirname(__file__), "data")
        directory = QFileDialog.getExistingDirectory(self, "Select Default XML Folder", start)
        if directory:
            self.xml_browse_dir_edit.setText(directory)

    def _reset_to_defaults(self):
        confirm = QMessageBox.question(
            self, "Reset Preferences",
            "Reset all Preferences to their built-in defaults?\n\n"
            "This clears every value you've changed here - it cannot be undone.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        if confirm != QMessageBox.Yes:
            return
        clear_preferences(self.app_name)
        for widget, _key, default, kind in self._reset_targets:
            if kind == "text":
                widget.setText(str(default))
            elif kind == "bool":
                widget.setChecked(bool(default))
            elif kind == "combo":
                combo_index = widget.findData(default)
                widget.setCurrentIndex(combo_index if combo_index >= 0 else 0)
        for tab in self.start_tabs:
            tab.reset()
        # live-apply immediately (matches what accept() does), so the running
        # app reflects the reset right away rather than needing OK afterward
        self.MainWindow.create_model_tab.apply_preference_visibility()

    def accept(self):
        # the via-merge distance must parse as a number; purpose and fstart/fstop are stored as
        # free text, same tolerant convention already used by the tabs themselves
        try:
            float(self.viamerge_edit.text())
        except Exception:
            QMessageBox.warning(self, "Error", "Not a valid value for via array merge distance")
            return
        try:
            port_layer_min = int(self.port_layer_min_edit.text())
            port_layer_max = int(self.port_layer_max_edit.text())
        except Exception:
            QMessageBox.warning(self, "Error", "Not a valid value in the Ports tab")
            return
        if port_layer_min > port_layer_max:
            QMessageBox.warning(self, "Error", "Ports: min layer must not be greater than max layer")
            return
        try:
            max_ram_gb = float(self.palace_max_ram_edit.text())
            if max_ram_gb <= 0:
                raise ValueError
        except Exception:
            QMessageBox.warning(self, "Error", "Not a valid value for the memory limit")
            return
        for tab in self.start_tabs:
            problem = tab.problem()
            if problem:
                self.tabs.setCurrentWidget(tab)
                QMessageBox.warning(self, "Error", problem)
                return

        for tab in self.start_tabs:
            tab.save()
        set_preference(self.app_name, "purpose", self.purpose_edit.text())
        set_preference(self.app_name, "in_place_save_without_asking", self.in_place_save_checkbox.isChecked())
        set_preference(self.app_name, "confirm_reuse_import_filename", self.confirm_reuse_checkbox.isChecked())
        set_preference(self.app_name, "xml_browse_directory", self.xml_browse_dir_edit.text())
        set_preference(self.app_name, "merge_polygon_size", self.viamerge_edit.text())
        set_preference(self.app_name, "port_layer_min", self.port_layer_min_edit.text())
        set_preference(self.app_name, "port_layer_max", self.port_layer_max_edit.text())
        set_preference(self.app_name, "fstart", self.fstart_edit.text())
        set_preference(self.app_name, "fstop", self.fstop_edit.text())
        set_preference(self.app_name, "palace_max_ram_gb", self.palace_max_ram_edit.text())
        set_preference(self.app_name, "enable_model_fit_button", self.enable_model_fit_checkbox.isChecked())
        set_preference(self.app_name, "enable_status_bar", self.enable_status_bar_checkbox.isChecked())
        set_preference(self.app_name, "viewer_3d", self.viewer_3d_combo.currentData())
        set_preference(self.app_name, TEMPERATURE_UNIT_PREFERENCE, self.temperature_unit_combo.currentData())
        set_preference(self.app_name, "simplify_max_hole_area", self.simplify_max_hole_area_edit.text())
        set_preference(self.app_name, "simplify_fill_maxsize", self.simplify_fill_maxsize_edit.text())
        set_preference(self.app_name, "simplify_excluded_layers", self.simplify_excluded_layers_edit.text())
        set_preference(self.app_name, "simplify_merge_per_layer", self.simplify_merge_per_layer_checkbox.isChecked())

        # live update, no restart needed
        self.MainWindow.create_model_tab.apply_preference_visibility()

        super().accept()


# ---------- MAIN WINDOW ----------


class MainWindow(MainWindowBase):
    APP_NAME = APP_NAME
    MODEL_KIND = MODEL_KIND_EM
    CONFIG_SUFFIX = CONFIG_SUFFIX
    PHYSICS = "em"
    # the simulator that the window is set up for, see simulator_choice.py and set_simulator()
    simulator = simulator_choice.offered(PHYSICS)[0]

    def __init__(self):
        super().__init__()

        # this MainWindow's saved_values dict, shared with the module-level
        # saved_values global (same dict object) so both stay in sync
        self.saved_values = saved_values

        self.setWindowTitle(self.window_title())
        self.setGeometry(100, 100, 750, 700)

        # --- Menu Bar ---
        self.create_menu_bar()

        # --- Central Widget ---
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QHBoxLayout(central_widget)

        self.tabs_widget = QTabWidget()
        self.tabs_widget.setTabPosition(QTabWidget.North)
        self.tabs_widget.setMovable(False)

        # Tabs
        self.file_tab = FileInputTab(self)
        self.frequencies_tab = FrequenciesTab(self)
        self.ports_tab = PortsTab(self)
        self.mesh_tab = MeshTab(self)
        self.create_model_tab = CreateModelTab(self)
        self.modeleditor_tab = ModelEditorTab(self)

        # Add tabs
        self.tabs_widget.addTab(self.file_tab, "Input Files")
        self.tabs_widget.addTab(self.frequencies_tab, "Frequencies")
        self.tabs_widget.addTab(self.ports_tab, "Ports")
        self.tabs_widget.addTab(self.mesh_tab, "Mesh and Boundaries")
        self.tabs_widget.addTab(self.create_model_tab, "Create Model")
        self.tabs_widget.addTab(self.modeleditor_tab, "Code")

        self.apply_tab_header_colors()
        self._previous_index = 0
        self.tabs_widget.currentChanged.connect(self.on_tab_change)
        main_layout.addWidget(self.tabs_widget)

        # Stackup data from XML, used when showing stackup viewer
        self.materials_list = None
        self.dielectrics_list = None
        self.metals_list = None

        # S-parameter Result Viewer window, lazily created - see open_result_viewer()
        self.result_viewer_window = None

        # 3D Field Result Viewer window (PyVista), lazily created - see
        # CreateModelTab.open_field_viewer(). Palace mode only for now - see that
        # method's docstring.
        self.field_viewer_window = None

        # Load all saved data into tabs
        self.load_all_tabs()

        # size, position and the Ports tab's divider of the last session
        self._restore_window_layout()

    # ---------- Menu Bar (Simulator menu is EM-specific) ----------
    def create_additional_menus(self, menu_bar):
        # menu to choose simulator: all simulators of the program, see MainWindowBase.create_simulator_menu()
        self.create_simulator_menu(menu_bar)
        self._update_in_place_menu()


    # ---------- Menu actions ----------
    def _update_in_place_menu(self):
        # a script edited in place keeps its own solver: the other one is greyed out
        # (switching changes more than one line of a script, a new model from its
        # settings can use the other solver)
        super()._update_in_place_menu()
        if not hasattr(self, "simulator_actions"):
            return
        for name, action in self.simulator_actions.items():
            action.setEnabled(True)
            action.setToolTip(simulator_choice.menu_tooltip(simulator_choice.get(name)))
        if getattr(self, "script_model", None) is not None:
            for name, other in self.simulator_actions.items():
                # the simulators of the other kind of model stay: they open another window, as Open does
                if name != self.simulator.name and name in simulator_choice.OFFERED[self.PHYSICS]:
                    other.setEnabled(False)
                    other.setToolTip(f"The script edited in place is a {self.simulator_short_label()} model. Import "
                                     "it (File > Import from *.py model) to use the other solver.")

    def simulator_short_label(self):
        """'Palace', 'Elmer': the simulator in the short form of the window title and of messages."""
        return simulator_choice.SOLVER_CHECKS.get(self.simulator.name, self.simulator.label)

    def window_title(self):
        return PROGRAM_NAME + ' ' + self.simulator_short_label()

    def notes_after_loading(self):
        note, self.frequencies_tab.note_of_loading = self.frequencies_tab.note_of_loading, ""
        return [note]

    def set_simulator(self, name):
        """Set the window up for a simulator of gds2sim ('palace', 'elmer'): the tabs show what it has."""
        self.simulator = simulator_choice.get(name)
        self.simulator_actions[name].setChecked(True)
        self._name_check_action()
        self.setWindowTitle(self.window_title())
        self.frequencies_tab.simulator_changed()
        self.mesh_tab.simulator_changed()
        self.create_model_tab._update_viewer_button()
        self.create_model_tab.update_action_buttons()
        self.file_tab.show_fill_factor_correction()
        self.file_tab.show_via_merge()
        self.file_tab.update_simulator_note(getattr(self, "metals_list", None), self.stackup_simulator())
        self.create_model_tab.apply_preference_visibility()
        self.look_for_engines()

    # The two simulators by name, as setupEM has them. New code asks self.simulator, see simulator_choice.py: these
    # are for the Create Model tab, which gets the run plan of the library (step 6, item 4), and for code and tests
    # that come over from setupEM.
    PalaceMode = property(lambda self: self.simulator.name == "palace")
    ElmerMode = property(lambda self: self.simulator.name == "elmer")
    optionPalace = property(lambda self: self.simulator_actions["palace"])
    optionElmer = property(lambda self: self.simulator_actions["elmer"])

    def setPalaceMode(self):
        self.set_simulator("palace")

    def setElmerMode(self):
        self.set_simulator("elmer")


    def open_result_viewer(self):
        # local import: matplotlib/skrf are only needed once the viewer is actually
        # opened, so this keeps them off setupEM's startup path. __package__ is
        # None/"" when this module was loaded outside the setupEM package (e.g.
        # setupEM.py run directly), so relative import fails - same dual-mode
        # pattern used throughout this file/setup_common.py for sibling imports.
        if __package__ in (None, ""):
            from result_viewer import ResultViewerWindow
        else:
            from .result_viewer import ResultViewerWindow

        if self.result_viewer_window is not None:
            self.result_viewer_window.raise_()
            self.result_viewer_window.activateWindow()
            return

        self.result_viewer_window = ResultViewerWindow(self)
        self.result_viewer_window.destroyed.connect(lambda: setattr(self, "result_viewer_window", None))
        self.result_viewer_window.show()


    # show_version(): MainWindowBase (setup_common.py), for both kinds of model


    # ---------- Native config (*.simcfg) / Python import hooks ----------
    def apply_native_config_data(self, data):
        # update ports, they are separate from the other internal data
        # returns messages for the log
        messages = self.ports_tab.update_port_from_import(data.get("ports", []))
        # restore the simulator (not part of saved_values, see native_config_extra_struct)
        self.set_simulator(simulator_choice.from_config(data, self.PHYSICS).name)
        return messages

    def apply_python_import_data(self, file_path, text=None):
        # text: of a script edited in place, instead of what is in the file
        # read port assignments in workflow syntax for gds2palace Python code;
        # ScriptModel also reads ports written over several lines and is what
        # preserve mode patches, so both see the same ports
        try:
            model = ScriptModel.from_file(file_path) if text is None else ScriptModel(text, file_path)
        except (SyntaxError, ValueError, OSError, UnicodeDecodeError):
            model = None
        probe = getattr(self, "_import_probe", None)
        if probe is not None:
            # Import ran the script: every port the model has, also ones made in a loop
            ports = [dict(p) for p in probe.ports]
        elif model is not None:
            ports = [dict(c.args) for c in model.ports if c.static]
            # reported in the import message (see load_configuration_from_file())
            for c in model.ports:
                if not c.static:
                    number = c.args.get("portnumber")
                    self._import_notes.append((f"port {number}" if number is not None else "a port", c.reason))
        else:
            ports = parse_python_ports_definitions(file_path)
        for message in self.ports_tab.update_port_from_import(ports):
            port, _, reason = message.removeprefix("WARNING: ").partition(" is left out: ")
            self._import_notes.append((port, reason))

        # Elmer/Palace mode isn't captured by the general settings-dict import
        # (parse_assignments() skips lines whose value contains "settings", and
        # 'elmer' isn't in import_mapping anyway), so detect it directly from the
        # source text instead. Two valid ways a script selects Elmer mode:
        #  - calling simulation_setup.create_elmer(...) (what create_model_text()
        #    itself generates, with a space before "(" - a plain "create_elmer("
        #    substring check never matches that)
        #  - setting settings['elmer'] = True directly and calling create_model()
        #    itself (create_elmer() is only a thin wrapper that sets this same flag)
        if text is None:
            with open(file_path, encoding="utf-8", errors="replace") as f:
                text = f.read()
        self.set_simulator(simulator_choice.of_script(text, self.PHYSICS).name)

    def native_config_extra_struct(self):
        return {"ports": simulation_ports_to_struct(simulation_ports), **simulator_choice.config_entry(self.simulator)}

    # ---------- Preserve mode hooks (see MainWindowBase) ----------
    PRESERVE_TOOLS = ("palace", "elmer", "openems", "mom25d")

    # for a click on them in the Code tab: their values are in a table with a row for each port wall, which is only
    # there when the model has one
    OTHER_FIELDS = {"reference_plane_shift": ("ports_tab", ["portwall_table", "portwall_group"]),
                    "port_wall_extension": ("ports_tab", ["portwall_table", "portwall_group"])}

    # fields to grey out when the script edited in place computes the setting
    SETTING_WIDGETS = {
        "GdsFile": ("file_tab", ["gds_file_edit"]),
        "SubstrateFile": ("file_tab", ["XML_file_edit"]),
        "cellname": ("file_tab", ["cellname_box"]),
        "purpose": ("file_tab", ["purpose_edit"]),
        "merge_polygon_size": ("file_tab", ["viamerge_edit"]),
        "preprocess_gds": ("file_tab", ["preprocess_gds_checkbox"]),
        "fill_factor_correction": ("file_tab", ["fill_factor_box"]),
        "variable_overrides": ("file_tab", ["variable_overrides_table"]),
        "fstart": ("frequencies_tab", ["start_edit"]),
        "fstop": ("frequencies_tab", ["stop_edit"]),
        "fstep": ("frequencies_tab", ["step_edit"]),
        "fpoint": ("frequencies_tab", ["fpoint_edit"]),
        "fdump": ("frequencies_tab", ["fdump_edit", "fdump_enabled_checkbox"]),
        "refined_cellsize": ("mesh_tab", ["refinement_edit"]),
        "refined_cellsize_override": ("mesh_tab", ["refined_override_btn"]),
        "cells_per_wavelength": ("mesh_tab", ["cells_lambda_edit"]),
        "meshsize_max": ("mesh_tab", ["cells_maxsize_edit"]),
        "order": ("mesh_tab", ["mesh_order_box"]),
        "conductor_model": ("mesh_tab", ["conductor_model_box"]),
        # older gds2palace without conductor_model (see MeshTab.save_values())
        "filled_metals": ("mesh_tab", ["conductor_model_box"]),
        "adaptive_mesh_iterations": ("mesh_tab", ["AMR_iterations_edit"]),
        "amr_tol": ("mesh_tab", ["amr_goal_edit"]),
        "amr_max_dof": ("mesh_tab", ["amr_maxdof_edit"]),
        "adaptive_mesh_conformal": ("mesh_tab", ["amr_conformal_box"]),
        "complex_coarse_solve": ("mesh_tab", ["complex_coarse_box"]),
        "iterative": ("mesh_tab", ["solver_box"]),
        "boundary": ("mesh_tab", ["boundary_box"]),
        "margin": ("mesh_tab", ["margins_edit"]),
        "air_around": ("mesh_tab", ["airaround_edit", "airxmin_edit", "airxmax_edit", "airymin_edit",
                                    "airymax_edit", "airzmin_edit", "airzmax_edit"]),
        "ELMER_MPI_THREADS": ("mesh_tab", ["threads_box"]),
    }

    def preserve_objects(self):
        return simulation_ports_to_struct(simulation_ports)

    def preserve_object_kwargs(self, baseline_objects, current_objects):
        return {"baseline_ports": baseline_objects, "current_ports": current_objects}

    def preserve_create_call(self):
        return self.simulator.script_function

    # ---------- Update a script edited in place from a *.simcfg (see MainWindowBase) ----------
    def config_update_supported(self):
        return True

    def config_update_differences(self, data, base_dir):
        return (port_differences(self.preserve_objects(), data.get("ports", []))
                + layout_differences(self.saved_values, data.get("saved_values") or {}, base_dir))

    def apply_layout_objects(self, data):
        self.ports_tab.update_port_from_import(data.get("ports", []))

    def preserve_extra(self, baseline_values, current_values):
        # fdump_enabled is the GUI-only field dump checkbox of a simulator with field output at all
        # solved frequencies (Elmer); there it decides settings['fdump'] (see create_model_text())
        ignore, raw_values = ["fdump_enabled"], {}
        if simulator_choice.fields_at_all_frequencies(self.simulator):
            ignore.append("fdump")
            if bool(baseline_values.get("fdump_enabled")) != bool(current_values.get("fdump_enabled")):
                raw_values["fdump"] = "[settings['fstop']]" if current_values.get("fdump_enabled") else "[]"
        return ignore, raw_values

    def update_target_layer_choices(self, metals_list):
        self.ports_tab.update_layers(metals_list)

    def stackup_simulator(self):
        # the kind of simulation of the window's simulator: FDTD for openEMS, FEM_EM for Palace and Elmer EM alike
        name = getattr(getattr(self, "simulator", None), "name", "")
        if name == "mom25d":
            # a stackup for MoM or for FEM (EM) is fine: the solver itself refuses what it can't have (layers.describe())
            made_for = getattr(getattr(self, "metals_list", None), "simulators", None) or ()
            return "FEM_EM" if "FEM_EM" in made_for else "MOM"
        return "FDTD" if name == "openems" else "FEM_EM"

    def stackup_layers_for_this_model(self, metals_list):
        # layers for thermal models only (Type="thermal", stackup format 4.0) are not in EM models: not shown in the
        # Stackup Preview, not offered for ports. Older gds2palace versions don't know them.
        without = getattr(metals_list, "without_thermal_layers", None)
        return without() if without is not None else metals_list

    def refresh_source_layer_hints(self):
        self.ports_tab.refresh_missing_layer_annotations()
        self.ports_tab.portslist_selection_changed()


    # ---------- Layout Preview hook ----------
    def get_layout_preview_markers(self):
        # flush the Ports tab's current table edits into simulation_ports first,
        # so the preview reflects unsaved edits without requiring a tab switch
        self.ports_tab.save_values()
        markers = simulation_ports_to_struct(simulation_ports)
        for marker in markers:
            marker["kind"] = "port"
            marker["group"] = "Ports"
        return markers

    def box_sides_for_preview(self):
        """the simulation box per side, drawn around the layout in the layout preview"""
        return self.mesh_tab.box_sides_for_preview()

    def check_port_walls_for_preview(self):
        """The Layout Preview draws a port at a port wall with the gap that the check finds: check now, without
        messages. The Ports tab then draws the box of the preview again."""
        self.ports_tab.check_port_walls(quiet=True)

    def open_box_sides_dialog(self):
        """a click on a box side's label in the layout preview"""
        self.mesh_tab.open_box_sides_override_dialog()


    # ---------- Preferences dialog hook ----------
    def open_preferences_dialog(self):
        dialog = PreferencesDialog(self)
        dialog.exec()
        # Delete the dialog now, in the event loop, instead of leaving it as a child of the main window until
        # the interpreter shuts down: with PySide6 6.12 a Preferences dialog that was shown and lives until then
        # corrupts the heap while the main window's widgets are destroyed (segfault or abort on exit, after
        # merely opening and cancelling the dialog).
        dialog.deleteLater()
        self.mesh_tab.update_amr_ram_note()  # the memory stop limit may have changed


    # ---------- Stackup preview hooks (permittivity / sheet resistance) ----------
    def stackup_dielectric_color(self, material):
        return epsilon_to_color(material.eps, 95)

    def stackup_metal_color(self, material):
        return None  # no override - compute_stackup_layout()'s default type-based color

    def stackup_dielectric_label(self, dielectric, material):
        return default_stackup_dielectric_label(dielectric, material)

    def stackup_metal_label(self, metal, material, is_sheet):
        return default_stackup_metal_label(metal, material, is_sheet)

    def stackup_via_label_suffix(self, metal, material):
        return ""


def parse_python_ports_definitions (file_path):
    # parse the port assignment from Python code for Palace or openEMS workflow
    #
    # example input:
    # simulation_ports = simulation_setup.all_simulation_ports()
    # simulation_ports.add_port(simulation_setup.simulation_port(portnumber=1, voltage=1, port_Z0=50, source_layernum=201, from_layername='Metal3', to_layername='TopMetal2', direction='z'))
    # simulation_ports.add_port(simulation_setup.simulation_port(portnumber=2, voltage=0, port_Z0=50, source_layernum=202, from_layername='Metal3', to_layername='TopMetal2', direction='z'))
    #
    # return value is a list of dictionaries, one dict for each port
    # [{'portnumber': 1, 'voltage': 1, 'port_Z0': 50, 'source_layernum': 201,
    # 'from_layername': 'Metal3', 'to_layername': 'TopMetal2', 'direction': 'z'},
    # {'portnumber': 2, 'voltage': 0, 'port_Z0': 50, 'source_layernum': 202,
    # 'from_layername': 'Metal3', 'to_layername': 'TopMetal2', 'direction': 'z'}, ... ]
    #
    # Simple module-level constants referenced inside simulation_port(...) (e.g.
    # port_Z0=2*Z0 where "Z0 = 50" is assigned earlier at module top level) are also
    # resolved - see collect_module_level_constants(). Anything more complex (function
    # calls, values from loops/conditionals, imports) still falls through to the
    # "skipped" path below.

    known_constants = collect_module_level_constants(file_path)

    # Function to parse the arguments inside simulation_port(...)
    def parse_port_args(arg_str):
        args = {}
        # Wrap the arguments into a fake function call so AST can parse it
        expr = ast.parse(f"f({arg_str})", mode='eval')
        for kw in expr.body.keywords:
            args[kw.arg] = eval_simple_python_expression(kw.value, known_constants)
        return args

    # List to store parsed ports
    ports = []
    skipped_count = 0

    # Read your input file line by line
    with open(file_path, encoding="utf-8", errors="replace") as f:
        for line in f:
            # strip a trailing comment first (same convention as parse_assignments()
            # in setup_common.py) - otherwise a note like "# single-ended (target 80
            # ohm)" ends up inside the extracted argument text, and rstrip(") \n")
            # below stops at the first non-')'/space/newline character it hits from
            # the right (here, the 'm' in "ohm"), never reaching the real closing
            # parens right after the call's actual last argument
            line = line.split('#', 1)[0]
            if "simulation_port(" in line:
                start = line.index("simulation_port(") + len("simulation_port(")
                inside = line[start:].rstrip(") \n")  # remove trailing ')'
                try:
                    ports.append(parse_port_args(inside))
                except (SyntaxError, ValueError, TypeError, ZeroDivisionError):
                    # this is a best-effort static text parser, not a real
                    # interpreter - a port built from a variable or computed
                    # expression that eval_simple_python_expression() can't
                    # resolve (e.g. portnumber=portnumber inside a loop, as in
                    # some GDS/inductor synthesis scripts, or a function call)
                    # is skipped so the rest of the import still succeeds,
                    # rather than crashing the whole model load.
                    skipped_count += 1

    if skipped_count:
        QMessageBox.warning(
            None, "Import Model",
            f"{skipped_count} port definition(s) use variables, function calls, "
            "or computed expressions that could not be resolved automatically "
            "(only simple module-level constants and basic arithmetic like "
            "2*Z0 are supported) and could not be imported.\n\n"
            "Add them manually on the Ports tab.")

    return ports




# ---------- RUN APP ----------

def parse_arguments(argv=None):
    """The command line. Read before Qt starts, so that --help, --version and a wrong argument need no display;
    a file that cannot be opened ends here with a message on stderr and exit code 2."""
    parser = argparse.ArgumentParser(prog="setupSim", description="Set up EM models (Palace, Elmer, openEMS, "
                                     "MoM 2.5D) and thermal models (Elmer) with gds2sim")
    add_settings_file_argument(parser)
    parser.add_argument("-gdsfile",  type=str, default = '', help="GDSII file to read")
    parser.add_argument("-xmlfile",  type=str, default = '', help="XML stackup file to read")
    parser.add_argument("-simcfg",   type=str, default = '', help="*.simcfg file (EM model) or *.tsimcfg file "
                                                                  "(thermal model) that is loaded prior to reading files")
    # Optional argument --elmer to enable menu with solver choices
    parser.add_argument("--elmer",   action="store_true", help="Set Elmer as default simulator, the same as --simulator elmer")
    parser.add_argument("--simulator", choices=one_window.simulator_names(), default=None,
                        help="the simulator to start with (default: %s, or the one of the settings file)"
                             % simulator_choice.OFFERED[MainWindow.PHYSICS][0])
    add_version_argument(parser)
    args = parser.parse_args(argv)
    if args.elmer:
        if args.simulator not in (None, "elmer"):
            parser.error("--elmer and --simulator %s don't go together" % args.simulator)
        args.simulator = "elmer"
    use_settings_file_argument(parser, args)
    # a settings file of the other kind of model is opened by its own window (one_window.py)
    errors = start_file_errors(app_of_start_file(args.simcfg, APP_NAME), args.simcfg, args.gdsfile, args.xmlfile)
    if errors:
        parser.error("\n".join(errors))
    return args


def open_main_window(args):
    """The main window with the files of the command line loaded."""
    win = MainWindow()
    win.show()
    default_simulator = simulator_choice.OFFERED[win.PHYSICS][0]

    if args.simcfg != '':
        # read configuration first, before reading the other files
        win.set_simulator(default_simulator)  # the file's own simulator is set by the load
        win.load_configuration_from_file(args.simcfg)
        win = one_window.current(win)       # a file of a thermal model has opened the thermal window in its place

    if args.xmlfile !=  '':
        win.file_tab.set_XML_file(args.xmlfile)
        win.read_XML()

    if args.gdsfile !=  '':
        win.file_tab.set_gds_file(args.gdsfile)

    if args.simulator:
        # start with this simulator (instead of the default choice); one of the other kind of model opens its window
        win.choose_simulator(args.simulator)
        win = one_window.current(win)
        if args.simcfg == '':
            # a new model of this simulator: its own start values. (Changing the simulator of an open model keeps
            # what the fields have, between simulators with the same kind of mesh.)
            if hasattr(win.mesh_tab, "load_start_values"):
                win.mesh_tab.load_start_values()
    elif args.simcfg == '':
        win.set_simulator(default_simulator)
    # else: the simulator of the loaded file stays (a settings file or model script of an Elmer model)

    return win


def main():
    args = parse_arguments()

    app = QApplication(sys.argv)

    # Pin a light color scheme so the explicit light backgrounds set on
    # QLineEdit/QComboBox fields elsewhere aren't fighting an inherited dark
    # auto-palette on accounts where Windows' per-user dark-mode setting is
    # on (PySide6 6.5+ only; older versions just skip this and rely on the
    # explicit "color:" rules already set on those field stylesheets).
    try:
        app.styleHints().setColorScheme(Qt.ColorScheme.Light)
    except AttributeError:
        pass

    if sys.platform.startswith("win"):
        app.setStyle(QStyleFactory.create("Windows"))

    win = open_main_window(args)  # noqa: F841 (kept alive until the event loop ends)

    sys.exit(app.exec())

if __name__ == "__main__":
    main()
