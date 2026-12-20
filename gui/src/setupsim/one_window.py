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
"""One program for EM and thermal models.

setupSim has the window of setupEM and the window of setupThermal: the same frame, menus and Input Files tab, and
their own tabs for ports or heat sources, for the mesh and for the model. A model is of one kind, so one of the two
is open. When the designer chooses a simulator of the other kind, or opens a file of it, the other window takes the
place of this one (change_window): same position and size, same layout and stackup.

What was entered for a kind stays while the program runs: each kind keeps its values in its module. Coming back to
a kind shows them again, as long as the layout is the same; a settings file or a script edited in place is opened
again. With another layout, the kind starts as a new model of that layout.

The two window classes stay as they are in setupEM, so that fixes from there still merge. Nothing here knows a tab.
"""

import importlib
import json
import os
import re
import sys

if __package__ in (None, ""):
    import simulator_choice
    from cli_common import CONFIG_APPS
    from script_model import ScriptModel
    from setup_common import MODEL_KIND_APPS, MODEL_KIND_EM, MODEL_KIND_THERMAL, detect_model_script_kind
else:
    from . import simulator_choice
    from .cli_common import CONFIG_APPS
    from .script_model import ScriptModel
    from .setup_common import MODEL_KIND_APPS, MODEL_KIND_EM, MODEL_KIND_THERMAL, detect_model_script_kind

# the module with the window of a kind of model, and what simulator_choice calls the kind
MODULES = {MODEL_KIND_EM: "setupEM", MODEL_KIND_THERMAL: "setupThermal"}
KIND_OF_PHYSICS = {"em": MODEL_KIND_EM, "thermal": MODEL_KIND_THERMAL}

# what a kind had open when its window was replaced: {kind: {"gds": ..., "config": ..., "script": ...}}
_left = {}


def module_of(kind):
    """The module with the window of a kind of model."""
    main = sys.modules.get("__main__")
    if getattr(getattr(main, "MainWindow", None), "MODEL_KIND", None) == kind:
        return main         # the program was started as a plain script (python setupEM.py)
    if __package__ in (None, ""):
        return importlib.import_module(MODULES[kind])
    return importlib.import_module("." + MODULES[kind], __package__)


def kind_of_simulator(name):
    """The kind of model that a simulator solves."""
    return next(KIND_OF_PHYSICS[physics] for physics, names in simulator_choice.OFFERED.items() if name in names)


def simulator_names():
    """The simulators that setupSim offers, EM first."""
    return [name for names in simulator_choice.OFFERED.values() for name in names]


def kind_of_file(path):
    """The kind of model of a settings file (by its file name ending) or of a model script (by what it calls).
    None: can't be told."""
    suffix = os.path.splitext(path)[1].lower().lstrip(".")
    if suffix in CONFIG_APPS:
        return next(kind for kind, app in MODEL_KIND_APPS.items() if app == CONFIG_APPS[suffix])
    return kind_of_script(path) if suffix == "py" else None


def kind_of_script(path):
    """The kind of model of a model script: by what its text calls, else by the function that builds its model.
    None: can't be told (no such file, not a model script, an openEMS model)."""
    if not os.path.isfile(path):
        return None
    kind = detect_model_script_kind(path)
    if kind is None:
        try:
            tool = ScriptModel.from_file(path).tool
        except (SyntaxError, ValueError, OSError, UnicodeDecodeError):
            tool = None
        if tool in simulator_names():
            kind = kind_of_simulator(tool)
    return kind


def config_suffixes(own=None):
    """The file name endings of settings files, the one of a window first."""
    return sorted(CONFIG_APPS, key=lambda suffix: suffix != own)


def models_in_folder(folder):
    """The models in a folder, for the Models menu: its settings files, as [(path, simulator, GDSII file)] by name.
    The pieces of a split region are not listed, they open with the file of the region."""
    found = []
    try:
        names = sorted(os.listdir(folder), key=str.lower) if folder else []
    except OSError:
        names = []
    for name in names:
        app = CONFIG_APPS.get(os.path.splitext(name)[1].lower().lstrip("."))
        if app is None:
            continue
        path = os.path.join(folder, name)
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            continue
        if not isinstance(data, dict) or data.get("application") != app or data.get("piece_of"):
            continue
        kind = next(kind for kind, its_app in MODEL_KIND_APPS.items() if its_app == app)
        physics = next(physics for physics, its_kind in KIND_OF_PHYSICS.items() if its_kind == kind)
        gds = (data.get("saved_values") or {}).get("GdsFile") or ""
        found.append((path, simulator_choice.from_config(data, physics), os.path.join(folder, gds) if gds else ""))
    return found


def model_label(path, simulator):
    """One model in a list: its file and its simulator"""
    return f"{os.path.basename(path)}   ({simulator.label})"


NEW_MODEL = "New model of the layout in this window"


def choose_model(window, kind, simulator):
    """The designer has chosen a simulator of the other kind of model, e.g. thermal in an EM window: which model?

    Returns:
        the path of a settings file of that kind in the folder of this model, "" for a new model with the layout of this
        window, or for the one that was open before for the same layout, None if the designer cancelled
    """
    from PySide6.QtWidgets import QInputDialog
    gds = window.saved_values.get("GdsFile")
    before = _left.get(kind, {})
    if _same_file(gds, before.get("gds")):
        return ""                       # back to the model that was open before: change_window() has it
    models = [model for model in models_in_folder(window.model_folder_path())
              if kind_of_simulator(model[1].name) == kind]
    if not models:
        return ""
    # first the one that was open before, then those of the same layout and of the chosen simulator
    models.sort(key=lambda model: (not _same_file(model[0], before.get("config")), not _same_file(model[2], gds),
                                   model[1].name != simulator))
    labels = [model_label(path, its_simulator) for path, its_simulator, _gds in models] + [NEW_MODEL]
    label, ok = QInputDialog.getItem(window, "Open a model",
                                     "There are models of this kind in the same folder. Open one of them, or start a "
                                     "new one:", labels, 0, False)
    if not ok:
        return None
    return "" if label == NEW_MODEL else models[labels.index(label)][0]


def current(window):
    """The window that is open now, for a caller that still has the one it started with."""
    while getattr(window, "replaced_by", None) is not None:
        window = window.replaced_by
    return window


def _same_file(a, b):
    return bool(a) and bool(b) and os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def _numbers(purposes):
    """The numbers of a list of purposes, however it is written: "0, 20", "[0, 20]", [0, 20]"""
    return re.findall(r"\d+", str(purposes))


def _own_windows(window):
    """The other windows that a main window or one of its tabs has opened (viewers, previews, checks)."""
    from PySide6.QtWidgets import QWidget
    found = []
    owners = [window] + [window.tabs_widget.widget(i) for i in range(window.tabs_widget.count())]
    for owner in owners:
        for value in list(vars(owner).values()):
            try:
                if isinstance(value, QWidget) and value is not window and value.isWindow() and value not in found:
                    found.append(value)
            except RuntimeError:        # already deleted by Qt
                pass
    return found


def _remember(window):
    script = getattr(window, "script_model", None)
    config = getattr(window, "config_file", None)
    # the tabs as a settings file holds them, with ports or heat sources: these are in the tables of their tab
    settings = json.loads(window._config_fingerprint())
    _left[window.MODEL_KIND] = {"gds": window.saved_values.get("GdsFile"), "settings": settings,
                                "script": script.path if script is not None else None,
                                "config": config if config and os.path.isfile(config) else None,
                                "simulator": window.simulator.name}


def _take_over_layout(window, values):
    """Layout and stackup of the window that is left, into the values of the other kind. Returns True if that kind
    starts as a new model: it had another layout."""
    here = window.saved_values
    gds = here.get("GdsFile")
    new_model = bool(gds) and bool(values.get("GdsFile")) and not _same_file(gds, values["GdsFile"])
    if new_model:
        values.clear()
    for key in ("GdsFile", "SubstrateFile", "cellname", "variable_overrides"):
        if here.get(key):
            values[key] = here[key]
    # the purposes: each kind has its own start value (thermal also reads Activ.mask), so only a choice of the
    # designer goes over
    if here.get("purpose") and _numbers(here["purpose"]) != _numbers(window.DEFAULT_PURPOSE):
        values["purpose"] = here["purpose"]
    return new_model


def change_window(window, kind, simulator=None, open_path=None, then=None, ask_unsaved=True, **open_options):
    """The window of another kind of model takes the place of this one.

    Args:
        window: the main window that is open
        kind: MODEL_KIND_EM or MODEL_KIND_THERMAL
        simulator: the name of the simulator to set there. None: the one that this kind had last, or its first
        open_path: a settings file or model script of that kind to open there. None: layout and stackup of this
            window go over, and what the kind had before is shown again
        then: called with the new window, to open something there in another way than open_path
        ask_unsaved: offer to save changes of this window first (False: the caller has asked)
        open_options: for load_configuration_from_file() of the new window (in_place, quiet)

    Returns:
        the new window, or None if this one stays (a model is being built, or the designer cancelled)
    """
    from PySide6.QtCore import QProcess
    from PySide6.QtWidgets import QMessageBox
    tab = window.create_model_tab
    if tab.process.state() != QProcess.NotRunning:
        QMessageBox.information(window, "Model is being built",
                                "A model is being built in this window. Wait until it has ended, or stop it, and "
                                "try again.")
        return None
    if not tab.confirm_close_with_run():
        return None
    if ask_unsaved and not window.confirm_unsaved_script():
        return None

    module = module_of(kind)
    _remember(window)
    before = _left.get(kind, {})
    new_model = False
    fresh = open_path is not None or then is not None      # what is opened there replaces everything
    if not fresh:
        new_model = _take_over_layout(window, module.saved_values)

    new = module.MainWindow()
    new.setGeometry(window.geometry())
    if window.isMaximized():
        new.showMaximized()
    else:
        new.show()
    for other in _own_windows(window):
        other.close()
    window.replaced_by = new
    window.close()          # closeEvent() asks nothing: the window is replaced
    window.deleteLater()

    if open_path is not None:
        new.load_configuration_from_file(open_path, ask_unsaved=False, **open_options)
    elif then is not None:
        then(new)
    elif new_model:
        new.apply_native_config_data({})        # no ports or heat sources of the other layout
        new.load_all_tabs()
    elif not _same_file(before.get("gds"), new.saved_values.get("GdsFile")):
        pass                                    # the kind is here for the first time, or had no layout
    elif before.get("script") and os.path.isfile(before["script"]):
        new.load_configuration_from_file(before["script"], in_place=True, ask_unsaved=False)
    elif before.get("config"):
        new.load_configuration_from_file(before["config"], ask_unsaved=False)
    elif before.get("settings"):
        new.apply_native_config_data(before["settings"])    # its ports or heat sources again
        new.load_all_tabs()
    new = current(new)
    if getattr(new, "script_model", None) is None and new.MODEL_KIND == kind:
        # a script that is edited in place keeps its own simulator
        name = simulator or (before.get("simulator") if not fresh and not new_model else None)
        if name and name != new.simulator.name and kind_of_simulator(name) == kind:
            new.set_simulator(name)
    return new
