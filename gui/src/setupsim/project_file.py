########################################################################
#
# Copyright 2025-2026 Volker Muehlhaus and IHP PDK Authors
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
"""The project file in setupSim: one layout, several analyses (*.simproj, file format 2.0).

The file itself is read and written by the library (gds2sim.core.project). Here is what the window does with it.

The tabs show one analysis of the project, as they show a settings file (*.simcfg, *.tsimcfg): an analysis goes into
the tabs as the content of such a file, and comes back the same way. So no tab knows the project. The menu Analysis
lists the analyses: choosing another one stores the tabs in the project and shows the other one, in the window of
its kind (one_window.py). Layout, stackup, cell and stackup variables are the ones of the project: a change in one
analysis is a change for all.

A project is written only when the designer asks for it: File > Save Project As, and then File > Save. A model that
was opened from a settings file is saved to that settings file, as before. Create Model writes the model script and
its settings copy for the open analysis, as before.

The project that is open is kept here, not in a window, because a window is replaced when the kind of model changes.
"""

import copy
import json
import os

from gds2sim.core import project as project_io
from gds2sim.core import settings as settings_description
from gds2sim.core.messages import ModelError

if __package__ in (None, ""):
    import one_window
    import simulator_choice
    from setup_common import RECENT_PROJECT_KEY, resolve_missing_file_paths, shorten_path_for_display
else:
    from . import one_window
    from . import simulator_choice
    from .setup_common import RECENT_PROJECT_KEY, resolve_missing_file_paths, shorten_path_for_display

SUFFIX = project_io.SUFFIX
# the name of the first analysis of a kind
FIRST_NAMES = {"em": "em", "thermal": "thermal"}


class _Open:
    """The project that is open."""
    path = None         # its file
    project = None      # gds2sim.core.project.Project, None: no project is open
    baseline = None     # the tabs as they were when the analysis was shown or saved (window._config_fingerprint())
    changed = False     # something else than the tabs differs from the file: another analysis, the list of analyses


_open = _Open()


def is_open():
    return _open.project is not None


def path():
    return _open.path


def current():
    """The name of the analysis in the tabs, None without a project."""
    return _open.project.current if is_open() else None


def close(window=None):
    """The window gets another model: no project is open any more. The file is not written."""
    was_open = is_open()
    _open.path = _open.project = _open.baseline = None
    _open.changed = False
    if was_open and window is not None:
        _refresh(window)


def title_part():
    """What the title of the window says about the project: "coil.simproj: em". None without a project."""
    return f"{os.path.basename(_open.path)}: {current()}" if is_open() else None


def label_of(simulator):
    """The name of a simulator as the designer reads it."""
    return settings_description.SIMULATORS.get(simulator, simulator)


def can_show(analysis):
    """True if setupSim has a window for the simulator of the analysis."""
    return analysis.simulator in one_window.simulator_names()


def _physics_of(window):
    return next(physics for physics, kind in one_window.KIND_OF_PHYSICS.items() if kind == window.MODEL_KIND)


def _tabs(window):
    """The tabs as a settings file holds them, and the same as text for comparing. Without the warnings of the tabs:
    an invalid field keeps its last valid value."""
    text = window._config_fingerprint()
    return json.loads(text), text


def _log(window, text):
    window.create_model_tab.log_area.appendPlainText(text)


def _warn(window, title, error):
    from PySide6.QtWidgets import QMessageBox
    QMessageBox.warning(window, title, str(error))


def _refresh(window):
    window._refresh_title()
    window._update_in_place_menu()
    fill_menu(window)


# ---------------------------------------------------------------- the tabs and the project

def _put(window, data, simulator=None):
    """The content of a settings file into the tabs, as a model without a file of its own (the project is its
    file). Returns the messages about files that were found in another place."""
    window.hide_info_bar()
    window._stop_preserve_mode()
    window.protected_source_model_path = None
    window.backup_before_overwrite = None
    if getattr(window, "piece_set", None) is not None:
        window.piece_set = None             # a project is not a split region
        window.current_piece = None
        window.script_runs = []
        window.create_model_tab.refresh_runs_table()
    window.user_inputs_file = None
    window.config_file = None
    window._config_baseline = None
    window._relative_file_paths = {}
    values = window.saved_values
    values.clear()
    values.update(copy.deepcopy(data.get("saved_values") or {}))
    messages = resolve_missing_file_paths(values, os.path.dirname(os.path.abspath(_open.path))) if _open.path else []
    messages = list(messages) + simulator_choice.drop_unsupported(values)
    window.apply_native_config_data(data)
    if simulator and window.simulator.name != simulator:
        window.set_simulator(simulator)
    window.load_all_tabs()
    return messages


def store(window):
    """The tabs into the analysis that they show. The file is not written."""
    data, text = _tabs(window)
    if _open.baseline is not None and text != _open.baseline:
        _open.changed = True
    _open.project.take_settings_file(data, current(), simulator=window.simulator.name)
    _open.baseline = text


def show(window, name=None, note=None):
    """Show an analysis of the open project in the tabs, in the window of its kind. The tabs must be stored already.
    Returns the window that shows it, or None if it can't be shown."""
    from PySide6.QtWidgets import QMessageBox
    project = _open.project
    analysis = project.analysis(name)
    if not can_show(analysis):
        QMessageBox.information(
            window, "Analysis",
            f"Analysis '{analysis.name}' is for {label_of(analysis.simulator)}. setupSim has no window for this "
            "simulator yet. The analysis stays in the project file as it is.")
        return None
    data = project.settings_file(analysis.name)
    kind = one_window.kind_of_simulator(analysis.simulator)
    found = []
    if window.MODEL_KIND != kind:
        window = one_window.change_window(
            window, kind, ask_unsaved=False,
            then=lambda new: found.extend(_put(new, data, analysis.simulator)))
        if window is None:
            return None         # a model is being built, or a run is going on that the designer doesn't leave
    else:
        found.extend(_put(window, data, analysis.simulator))
    project.current = analysis.name
    _open.baseline = _tabs(window)[1]
    log_area = window.create_model_tab.log_area
    log_area.clear()
    window.create_model_tab._reset_live_status()
    _log(window, note or f"Analysis '{analysis.name}' of project {shorten_path_for_display(_open.path)}")
    for message in found:
        _log(window, message)
    _log(window, "")
    _refresh(window)
    return window


def open_project(window, file_path):
    """Open a project file and show the analysis that was open last. The caller has asked about unsaved changes.
    Returns the window that shows it, or None if the file can't be opened."""
    try:
        project = project_io.read(file_path)
    except ModelError as error:
        _warn(window, "Project file", error)
        return None
    shown = [analysis for analysis in project.analyses if can_show(analysis)]
    if not shown:
        _warn(window, "Project file",
              f"{file_path}: setupSim has no window for the simulators of this project "
              f"({', '.join(label_of(analysis.simulator) for analysis in project.analyses)}).")
        return None
    first = project.analysis()
    if not can_show(first):
        first = shown[0]
    before = (_open.path, _open.project, _open.baseline, _open.changed)
    _open.path, _open.project, _open.baseline, _open.changed = os.path.abspath(file_path), project, None, False
    names = ", ".join(project.names())
    note = f"Project loaded from {shorten_path_for_display(file_path)}\n" + \
        (f"Analyses: {names}. Shown: '{first.name}' (menu Analysis)" if len(project.analyses) > 1
         else f"Analysis: '{first.name}'")
    new = show(window, first.name, note)
    if new is None:
        _open.path, _open.project, _open.baseline, _open.changed = before
        return None
    new._add_recent_file(RECENT_PROJECT_KEY, file_path)
    return new


# ---------------------------------------------------------------- saving

def has_unsaved_changes(window):
    if not is_open():
        return False
    return _open.changed or (_open.baseline is not None and _tabs(window)[1] != _open.baseline)


def confirm_unsaved(window):
    """Before another model is opened or the program ends: offer to save the changes to the project file. Returns
    False to stay."""
    from PySide6.QtWidgets import QMessageBox
    if not has_unsaved_changes(window):
        return True
    answer = QMessageBox.question(
        window, "Unsaved changes", f"Save the changes to {os.path.basename(_open.path)}?",
        QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel, QMessageBox.Save)
    if answer == QMessageBox.Save:
        return save(window)
    return answer == QMessageBox.Discard


def save(window, file_path=None):
    """File > Save: write the open project, with the tabs as its current analysis. Returns True when written."""
    store(window)
    file_path = os.path.abspath(file_path or _open.path)
    try:
        project_io.write(_open.project, file_path)
    except ModelError as error:
        _warn(window, "Project file", error)
        return False
    _open.path = file_path
    _open.changed = False
    window._add_recent_file(RECENT_PROJECT_KEY, file_path)
    _log(window, f"Project saved to {shorten_path_for_display(file_path)}")
    for first, second, model in _open.project.same_models():
        _log(window, f"Note: the analyses '{first}' and '{second}' have the same model name '{model}' in the same "
                     "folder. Create Model of one overwrites the model script of the other: give one of them "
                     "another model name.")
    _log(window, "")
    _refresh(window)
    return True


def _from_window(window):
    """A project of what the program has now: the model of the window, and the model of the other kind if it was
    worked on for the same layout while the program runs."""
    project = project_io.Project()
    data, _text = _tabs(window)
    physics = _physics_of(window)
    for other_kind, left in one_window._left.items():
        if other_kind == window.MODEL_KIND or not left.get("settings"):
            continue
        if not one_window._same_file(left.get("gds"), window.saved_values.get("GdsFile")):
            continue
        try:
            project.take_settings_file(left["settings"], simulator=left.get("simulator"))
        except ModelError:
            pass
    # last, so that layout and stackup are the ones of this window
    analysis = project.take_settings_file(data, FIRST_NAMES[physics], simulator=window.simulator.name)
    project.analyses.remove(analysis)
    project.analyses.insert(0 if physics == "em" else len(project.analyses), analysis)
    project.current = analysis.name
    return project


def save_as(window, file_path=None):
    """File > Save Project As: write the model of the window as a project file, or the open project to another
    file. From then on the window works on that project. Returns True when written."""
    from PySide6.QtWidgets import QFileDialog, QMessageBox
    if not is_open() and (getattr(window, "script_model", None) is not None
                          or getattr(window, "piece_set", None) is not None):
        what = "a model script that is edited in place: its settings are in the script" \
            if window.script_model is not None else "a split region, which is a set of settings files"
        QMessageBox.information(window, "Save Project As",
                                f"The window shows {what}. This can't be saved as a project.")
        return False
    if file_path is None:
        start = _open.path or os.path.splitext(window.saved_values.get("GdsFile") or "project")[0] + "." + SUFFIX
        file_path, _ = QFileDialog.getSaveFileName(window, "Save Project As", start,
                                                   filter=f"setupSim project (*.{SUFFIX})")
        if not file_path:
            return False
    if not file_path.lower().endswith("." + SUFFIX):
        file_path += "." + SUFFIX
    if is_open():
        return save(window, file_path)
    try:
        project = _from_window(window)
    except ModelError as error:
        _warn(window, "Save Project As", error)
        return False
    _open.path, _open.project, _open.baseline, _open.changed = os.path.abspath(file_path), project, None, False
    if not save(window, file_path):
        close()
        return False
    # the window works on the project from now on, not on the settings file that it was opened from
    window.user_inputs_file = None
    window.config_file = None
    window._config_baseline = None
    window._relative_file_paths = {}
    if len(project.analyses) > 1:
        _log(window, f"Its analyses: {', '.join(project.names())} (menu Analysis)\n")
    _refresh(window)
    return True


def export_settings_file(window, file_path):
    """File > Save Config while a project is open: the analysis of the tabs as a settings file in format 1.0, for
    setupEM, the KLayout plug-in or EMStudio. A copy: the window stays with the project."""
    from PySide6.QtWidgets import QMessageBox
    data, _text = _tabs(window)
    try:
        with open(file_path, "w", encoding="utf-8") as file:
            json.dump(data, file, indent=4)
    except OSError as error:
        QMessageBox.warning(window, "Error", f"Failed to save config to {file_path}: {error}")
        return False
    QMessageBox.information(window, "Saved",
                            f"Analysis '{current()}' saved as a copy to {file_path}.\n\n"
                            f"The window stays with the project {os.path.basename(_open.path)}.")
    return True


# ---------------------------------------------------------------- the list of analyses

def switch(window, name):
    """Menu Analysis: show another analysis of the project. Returns the window that shows it."""
    if not is_open() or project_io._same_name(name, current()):
        return window
    store(window)
    new = show(window, name)
    if new is None:
        fill_menu(window)       # the check mark back to the analysis that stays
        return window
    return new


def choose_simulator(window, simulator):
    """Simulator menu, a simulator of the other kind of model while a project is open: its first analysis of that
    kind, or a new one for the layout of the project. Returns the window, None if this one stays."""
    kind = one_window.kind_of_simulator(simulator)
    physics = next(physics for physics, a_kind in one_window.KIND_OF_PHYSICS.items() if a_kind == kind)
    store(window)
    project = _open.project
    for analysis in project.analyses:
        if analysis.physics == physics and can_show(analysis):
            new = show(window, analysis.name)
            if new is not None and new.simulator.name != simulator:
                new.set_simulator(simulator)
            return new
    # none yet: a new model of that kind for the layout of the project
    layout = {"saved_values": {key: copy.deepcopy(value) for key, value in project.layout.items()
                               if key in project_io.LAYOUT_KEYS}}
    name = project.free_name(FIRST_NAMES[physics])
    new = one_window.change_window(window, kind, ask_unsaved=False,
                                   then=lambda other: _put(other, layout, simulator))
    if new is None:
        return None
    project.take_settings_file(_tabs(new)[0], name, simulator=new.simulator.name)
    project.current = name
    _open.changed = True
    _open.baseline = _tabs(new)[1]
    new.create_model_tab.log_area.clear()
    _log(new, f"New analysis '{name}' of project {shorten_path_for_display(_open.path)}\n")
    _refresh(new)
    return new


def _ask_name(window, title, text, start):
    from PySide6.QtWidgets import QInputDialog
    name, ok = QInputDialog.getText(window, title, text, text=start)
    return name.strip() if ok and name.strip() else None


def add_analysis(window, name=None):
    """Menu Analysis > Add: a copy of the analysis in the tabs under a new name, with a model name of its own.
    Returns the window that shows it, None if nothing was added."""
    if not is_open():
        return None
    project = _open.project
    if name is None:
        name = _ask_name(window, "Add Analysis",
                         f"The new analysis starts as a copy of '{current()}'.\nIts name:",
                         project.free_name(current()))
        if name is None:
            return None
    store(window)
    try:
        new = project.add(project.analysis().copy(name))
    except ModelError as error:
        _warn(window, "Add Analysis", error)
        return None
    # its own model name: with the same one it would overwrite the model script of the analysis it was copied from
    model = new.settings.get("model_basename")
    if model:
        new.settings["model_basename"] = f"{model}_{new.name}".replace(" ", "_")
    _open.changed = True
    return show(window, new.name)


def rename_analysis(window, new_name=None):
    """Menu Analysis > Rename: the analysis in the tabs. Returns True when renamed."""
    if not is_open():
        return False
    if new_name is None:
        new_name = _ask_name(window, "Rename Analysis", f"New name of analysis '{current()}':", current())
        if new_name is None:
            return False
    if new_name == current():
        return False
    try:
        _open.project.rename(current(), new_name)
    except ModelError as error:
        _warn(window, "Rename Analysis", error)
        return False
    _open.changed = True
    _refresh(window)
    return True


def remove_analysis(window, ask=True):
    """Menu Analysis > Remove: the analysis in the tabs. Its model files stay. Returns the window that shows the
    analysis that is open then, None if nothing was removed."""
    from PySide6.QtWidgets import QMessageBox
    if not is_open():
        return None
    project = _open.project
    name = current()
    others = [analysis for analysis in project.analyses
              if not project_io._same_name(analysis.name, name) and can_show(analysis)]
    if not others:
        QMessageBox.information(window, "Remove Analysis",
                                "This is the only analysis of the project that setupSim can show: it stays.")
        return None
    if ask and QMessageBox.question(
            window, "Remove Analysis",
            f"Remove analysis '{name}' from the project?\n\nIts settings are removed from the project when it is "
            "saved. Model files that were built for it stay.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
        return None
    removed = project.analysis(name)
    new = show(window, others[0].name)
    if new is None:
        return None             # the window of the other kind can't open now: nothing is removed
    project.analyses.remove(removed)
    _open.changed = True
    _refresh(new)
    return new


def fill_menu(window):
    """The menu Analysis of a window: the analyses of the open project, and what can be done with them."""
    from PySide6.QtGui import QAction, QActionGroup
    menu = getattr(window, "analysis_menu", None)
    if menu is None:
        return
    menu.clear()
    window.analysis_actions = {}
    if not is_open():
        hint = QAction("No project is open (File > Save Project As ...)", window)
        hint.setEnabled(False)
        menu.addAction(hint)
        return
    group = QActionGroup(window)
    for analysis in _open.project.analyses:
        action = QAction(f"{analysis.name}   ({label_of(analysis.simulator)})", window)
        action.setCheckable(True)
        action.setChecked(project_io._same_name(analysis.name, current()))
        action.setEnabled(can_show(analysis))
        action.triggered.connect(lambda checked=False, name=analysis.name: switch(one_window.current(window), name))
        group.addAction(action)
        menu.addAction(action)
        window.analysis_actions[analysis.name] = action
    menu.addSeparator()
    for text, function in (("Add Analysis ...", add_analysis), ("Rename Analysis ...", rename_analysis),
                           ("Remove Analysis ...", remove_analysis)):
        action = QAction(text, window)
        action.triggered.connect(lambda checked=False, function=function: function(one_window.current(window)))
        menu.addAction(action)
