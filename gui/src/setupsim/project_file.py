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
analysis is a change for all. An analysis that was added from a settings file with another layout keeps that one.

A project is written only when the designer asks for it: File > Save Project As, and then File > Save. A model that
was opened from a settings file is saved to that settings file, as before. Create Model writes the model script and
its settings copy for the open analysis, as before.

An analysis can come from the export of a layout tool (*.simcfg, *.tsimcfg): when a model that was opened from such a
file is saved as a project, or with Analysis > Add from Settings File. The project stays linked to that file:

- It remembers what the export had. A new export with other ports, heat sources or layout settings is offered in the
  bar at the top ("Update from it"), and Create Model asks. The other settings of the analysis stay.
- Save writes the name of the project into the file ("project"), so that opening the file opens the project.
- Save also writes the heat sources with their powers, the fixed temperatures and the purposes back into it: the
  layout tool takes them from there for its next export. The ports come from the layout only.

The project that is open is kept here, not in a window, because a window is replaced when the kind of model changes.
"""

import copy
import glob
import json
import os

from gds2sim.core import project as project_io
from gds2sim.core import settings as settings_description
from gds2sim.core.messages import ModelError

if __package__ in (None, ""):
    import one_window
    import simulator_choice
    from config_update import FILE_KEYS, file_differences, join_path, linked_scripts, same_path
    from setup_common import RECENT_PROJECT_KEY, resolve_missing_file_paths, shorten_path_for_display
else:
    from . import one_window
    from . import simulator_choice
    from .config_update import FILE_KEYS, file_differences, join_path, linked_scripts, same_path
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
    for message in found + _export_lines(project, analysis):
        _log(window, message)
    _log(window, "")
    _refresh(window)
    window.refresh_config_notice()
    window.show_stackup_bar()
    return window


def open_project(window, file_path, name=None):
    """Open a project file and show an analysis, None: the one that was open last. The caller has asked about unsaved
    changes. Returns the window that shows it, or None if the file can't be opened."""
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
    first = project.analysis(name)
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
    if _write_exports(window):
        try:
            project_io.write(_open.project, file_path)      # with the new state of these files
        except ModelError as error:
            _warn(window, "Project file", error)
            return False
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
            other = project.take_settings_file(left["settings"], simulator=left.get("simulator"))
        except ModelError:
            continue
        _link(other, left.get("config"))
    # last, so that layout and stackup are the ones of this window
    analysis = project.take_settings_file(data, FIRST_NAMES[physics], simulator=window.simulator.name)
    project.analyses.remove(analysis)
    project.analyses.insert(0 if physics == "em" else len(project.analyses), analysis)
    project.current = analysis.name
    # as it was when it was opened or saved: it can have changed since
    file_path, known = getattr(window, "_config_on_disk", None) or (None, None)
    if file_path and same_path(file_path, window._current_config_file() or ""):
        _link(analysis, file_path, known)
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


# ---------------------------------------------------------------- the settings files that the analyses came from

class _Changed(dict):
    """The content of a settings file that has changed."""
    state = None        # its export_state()


def _read(file_path):
    """The content of a settings file, None if it can't be read."""
    try:
        with open(file_path, encoding="utf-8") as file:
            data = json.load(file)
        project_io.old_physics(data)
    except (OSError, ValueError, ModelError):
        return None
    return data


def _link(analysis, file_path, data=None):
    """The analysis came from this settings file. data: what it took from it, None: what is in the file now."""
    data = data or (_read(file_path) if file_path else None)
    if data is not None:
        analysis.export = os.path.abspath(file_path).replace("\\", "/")
        analysis.export_state = project_io.export_state(data)


def _changed(analysis, now, simulator=None):
    """(content, differences) of the settings file of an analysis, if its ports, heat sources or layout settings have
    changed since the analysis took them, and the analysis has others; else (None, []). now: the analysis as a
    settings file holds it, with this simulator (None: its own). A stackup that is named for the other kind of simulator is left out: the analysis keeps its own.
    """
    raw = _read(analysis.export) if analysis.export else None
    if raw is None or project_io.old_physics(raw) != analysis.physics:
        return None, []
    state = project_io.export_state(raw)
    if state == analysis.export_state:
        return None, []
    data = _Changed(copy.deepcopy(raw))
    data.state = state
    folder = os.path.dirname(analysis.export)
    values = data.setdefault("saved_values", {})
    if simulator_choice.stackup_note(simulator or simulator_choice.get(analysis.simulator),
                                     values.get("SubstrateFile")):
        del values["SubstrateFile"]
    for key in FILE_KEYS:
        if values.get(key):
            values[key] = join_path(folder, values[key])
    resolve_missing_file_paths(values, folder)
    differences = file_differences(now, data, folder)
    if not differences:
        analysis.export_state = state       # the analysis has all of it already
        return None, []
    return data, differences


def export_path():
    """The settings file that the analysis in the tabs came from, None: none."""
    return _open.project.analysis().export if is_open() else None


def export_changes(window):
    """(content, differences) of the settings file of the analysis in the tabs, if it has other ports, heat sources or
    layout settings since the analysis took them; else (None, [])."""
    if _open.baseline is None:
        return None, []         # the analysis is on its way into the tabs
    analysis = _open.project.analysis()
    if _physics_of(window) != analysis.physics:
        return None, []         # the same, with a window of the other kind
    return _changed(analysis, _Tabs(window), window.simulator)


class _Tabs:
    """The tabs as a settings file holds them, read only when they are asked for: this is looked at whenever the
    window gets the focus."""
    def __init__(self, window):
        self.window, self.data = window, None

    def get(self, key, default=None):
        if self.data is None:
            self.data = _tabs(self.window)[0]
        return self.data.get(key, default)


def export_taken(data):
    """The analysis in the tabs has the ports and layout settings of its settings file now, or the designer keeps the
    ones that it had: not asked again for this export."""
    _open.project.analysis().export_state = data.state
    _open.changed = True


def config_written(file_path, before):
    """Create Model has written a settings file, which can be the one that analyses came from. before: its content
    until then."""
    if not is_open() or before is None:
        return
    state, data = project_io.export_state(before), _read(file_path)
    for analysis in _open.project.analyses:
        if data is not None and analysis.export and same_path(analysis.export, file_path) \
                and analysis.export_state == state:
            analysis.export_state = project_io.export_state(data)


def _export_lines(project, shown):
    """For the log, when an analysis is shown: a settings file that is not there any more, and the other analyses whose
    layout was exported again."""
    lines = []
    if shown.export and not os.path.isfile(shown.export):
        lines.append(f"The analysis came from {shorten_path_for_display(shown.export)}, which is not there any more: "
                     "a new export of the layout is not noticed.")
    for analysis in project.analyses:
        if analysis is shown or not can_show(analysis):
            continue
        if _changed(analysis, project.settings_file(analysis.name))[1]:
            lines.append(f"{os.path.basename(analysis.export)} has other ports, heat sources or layout settings than "
                         f"analysis '{analysis.name}', which came from it. To update it, open it in the menu Analysis.")
    return lines


def _write_exports(window):
    """After the project was written: its name into the settings files that its analyses came from, and what the layout
    tool takes from there for its next export (see above). A file that was exported again, and whose changes were not
    taken, only gets the name. Returns True if the project has to be written again."""
    again, done = False, set()
    for analysis in _open.project.analyses:
        key = os.path.normcase(analysis.export or "")
        if not key or key in done:
            continue            # several analyses of one export: the first one
        done.add(key)
        data = _read(analysis.export)
        if data is None or project_io.old_physics(data) != analysis.physics:
            continue
        before, state = copy.deepcopy(data), project_io.export_state(data)
        folder = os.path.dirname(analysis.export)
        try:
            data["project"] = os.path.relpath(_open.path, folder).replace("\\", "/")
        except ValueError:          # another drive (Windows)
            data["project"] = _open.path.replace("\\", "/")
        if state == analysis.export_state:
            if "thermal" in analysis.more:
                data["thermal"] = copy.deepcopy(analysis.more["thermal"])
            if analysis.settings.get("purpose"):
                data.setdefault("saved_values", {})["purpose"] = copy.deepcopy(analysis.settings["purpose"])
        if data == before:
            continue
        try:
            with open(analysis.export, "w", encoding="utf-8") as file:
                json.dump(data, file, indent=4)
        except OSError as error:
            _log(window, f"{shorten_path_for_display(analysis.export)} can't be written ({error.strerror}): opening it "
                         "doesn't open this project.")
            continue
        new_state = project_io.export_state(data)
        for other in _open.project.analyses:
            if other.export and same_path(other.export, analysis.export) and other.export_state == state != new_state:
                other.export_state = new_state
                again = True
    return again


def open_linked(window, file_path, data):
    """A settings file that names its project ("project") is opened: open the project, with the analysis that came from
    this file. Returns (the window that shows it or None, a line for the log if the project can't be used)."""
    name = data.get("project")
    if not name or not isinstance(name, str):
        return None, _other_projects_note(file_path, data)
    project_path = os.path.normpath(join_path(os.path.dirname(os.path.abspath(file_path)), name))
    shown = shorten_path_for_display(project_path)
    if not os.path.isfile(project_path):
        return None, f"The project of this file, {shown}, is not there: the settings file is opened by itself."
    try:
        project = project_io.read(project_path)
    except ModelError as error:
        return None, f"The project of this file can't be opened, the settings file is opened by itself. {error}"
    found = [analysis for analysis in project.analyses
             if analysis.export and same_path(analysis.export, file_path) and can_show(analysis)]
    if not found:
        return None, f"No analysis of the project {shown} came from this file: the settings file is opened by itself."
    first = next((analysis for analysis in found if project_io._same_name(analysis.name, project.current)), found[0])
    new = open_project(window, project_path, first.name)
    if new is not None:
        _log(new, f"{os.path.basename(file_path)} belongs to this project: analysis '{first.name}' came from it.")
        scripts = [os.path.basename(script) for script, _written_with in linked_scripts(file_path, data)]
        if scripts:
            _log(new, f"The settings are the ones of the project, not of the model script {scripts[0]}. To work on the "
                      "script: File > Edit *.py model in place.")
        _log(new, "")
    return new, ""


def _other_projects_note(file_path, data):
    """A line for the log if projects in the folder of a settings file use the same layout file, but the settings file
    names no project: it is opened without them."""
    folder = os.path.dirname(os.path.abspath(file_path))
    gds = (data.get("saved_values") or {}).get("GdsFile")
    names = []
    for path in sorted(glob.glob(os.path.join(glob.escape(folder), "*." + SUFFIX))) if gds else ():
        try:
            project = project_io.read(path)
        except ModelError:
            continue
        files = [project.layout.get("GdsFile")] + [analysis.own_layout for analysis in project.analyses]
        if any(file and same_path(file, gds, folder) for file in files):
            names.append(os.path.basename(path))
    if not names:
        return ""
    return (f"{', '.join(names)} in this folder {'use' if len(names) > 1 else 'uses'} the same layout file, but "
            f"{'they are' if len(names) > 1 else 'it is'} not linked to {os.path.basename(file_path)} and "
            f"{'do' if len(names) > 1 else 'does'} not get its new ports or heat sources.")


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


def add_from_settings_file(window, file_path=None):
    """Menu Analysis > Add from Settings File: a new analysis from a *.simcfg or *.tsimcfg, e.g. the thermal export of
    the layout next to its EM export. The other analyses keep their layout: what differs is the new one's own.
    Returns the window that shows it, None if nothing was added."""
    from PySide6.QtWidgets import QFileDialog
    if not is_open():
        return None
    title = "Add Analysis from Settings File"
    if file_path is None:
        endings = " ".join("*." + suffix for suffix in one_window.config_suffixes(window.CONFIG_SUFFIX))
        file_path, _ = QFileDialog.getOpenFileName(window, title, os.path.dirname(_open.path),
                                                   filter=f"Settings files ({endings})")
        if not file_path:
            return None
    data = _read(file_path)
    if data is None:
        _warn(window, title, f"{file_path} is not a settings file of an EM or a thermal model.")
        return None
    project = _open.project
    linked = next((a for a in project.analyses if a.export and same_path(a.export, file_path)), None)
    if linked is not None:
        _log(window, f"{os.path.basename(file_path)} is in the project already: analysis '{linked.name}'.\n")
        return switch(window, linked.name)
    store(window)
    values, folder = data.setdefault("saved_values", {}), os.path.dirname(os.path.abspath(file_path))
    original = copy.deepcopy(data)
    for key in FILE_KEYS:
        if values.get(key):
            values[key] = join_path(folder, values[key]).replace("\\", "/")
    found = resolve_missing_file_paths(values, folder)
    before = project.current
    try:
        new = project.take_settings_file(data, project.free_name(FIRST_NAMES[project_io.old_physics(data)]),
                                         own_layout=True)
    except ModelError as error:
        _warn(window, title, error)
        return None
    _link(new, file_path, original)
    shown = show(window, new.name, f"New analysis '{new.name}' of project {shorten_path_for_display(_open.path)}, from "
                                   f"{shorten_path_for_display(file_path)}")
    if shown is None:
        project.analyses.remove(new)
        project.current = before
        return None
    _open.changed = True
    for message in found:
        _log(shown, message)
    if new.own_layout:
        _log(shown, f"It has a layout of its own: {os.path.basename(new.own_layout)}. The other analyses keep "
                    f"{os.path.basename(project.layout.get('GdsFile') or 'theirs')}.\n")
    _refresh(shown)
    return shown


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
        own = f", {os.path.basename(analysis.own_layout)}" if analysis.own_layout else ""
        action = QAction(f"{analysis.name}   ({label_of(analysis.simulator)}{own})", window)
        action.setCheckable(True)
        action.setChecked(project_io._same_name(analysis.name, current()))
        action.setEnabled(can_show(analysis))
        action.triggered.connect(lambda checked=False, name=analysis.name: switch(one_window.current(window), name))
        group.addAction(action)
        menu.addAction(action)
        window.analysis_actions[analysis.name] = action
    menu.addSeparator()
    for text, function in (("Add Analysis ...", add_analysis),
                           ("Add from Settings File ...", add_from_settings_file), ("Rename Analysis ...", rename_analysis),
                           ("Remove Analysis ...", remove_analysis)):
        action = QAction(text, window)
        action.triggered.connect(lambda checked=False, function=function: function(one_window.current(window)))
        menu.addAction(action)
