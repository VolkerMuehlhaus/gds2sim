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

"""A settings file (.simcfg, .tsimcfg) as the model, without a window: read it, and write the model script that
setupSim writes from it with Create Model.

    found = settings_file.read("coil.simcfg")           # the settings, the ports, the simulator
    text = settings_file.script_text(found)             # the model script
    written = settings_file.write_script("coil.simcfg") # ... written next to the model, as Create Model does
    settings_file.change("coil.simcfg", {"fstop": 60e9}) # other values for some settings, checked

    python -m gds2sim.scripting.settings_file coil.simcfg [--json]

The script is the same that setupSim writes, with two differences. setupSim gives a setting that the file doesn't
have the start value from its Preferences; here it gets the start value that setupSim comes with, and read() says
which settings these were (filled). And setupSim writes how the solver runs on this computer (the engine of openEMS,
the number of threads) into the script; here the script names none, so the choice for the computer holds.

A settings file is data: reading it runs no code.
"""

import dataclasses
import hashlib
import json
import os
import pathlib
import sys

from ..core import messages as core_messages, settings as settings_description, utilities as core_utilities
from ..core.messages import ModelError
from . import script_writer, simulator_offer

FILE_KEYS = ("GdsFile", "SubstrateFile")
SUFFIXES = {".simcfg": "em", ".tsimcfg": "thermal"}

# script_state of a settings file whose script is edited in place by setupSim
EDITED = "edited in place"


def is_settings_file (path):
    """Is this the name of a settings file (and not of a model script)?"""
    return os.path.splitext(str(path))[1].lower() in SUFFIXES


# ---------------------------------------------------------------------------------------------- the files it names

def is_absolute_path (path):
    """True for an absolute path of this or the other OS: a settings file written on Windows names D:/... or a UNC
    path, which os.path.isabs() on Linux takes as relative."""
    path = str(path)
    return os.path.isabs(path) or bool(pathlib.PureWindowsPath(path).drive) or path.startswith(("/", "\\"))


def shorten_path_for_display (path, head_len=14):
    # A full network path can run to 100+ characters, unreadable crammed into a
    # dialog box next to a second equally long path. Keep just enough of the head
    # to hint at the drive/share, plus the filename - drop the unreadable middle.
    path = path.replace('\\', '/')
    filename = path.rsplit('/', 1)[-1]
    if len(path) <= head_len + len(filename) + 5:
        return path  # already short enough, don't bother truncating
    return f"{path[:head_len]}.../{filename}"


def resolve_missing_file_paths (saved_values, reference_dir, keys=FILE_KEYS, own_stackup_path=None,
                                legacy_folders=()):
    """After loading a model (.py) or settings (.simcfg/.tsimcfg) file, GdsFile/
    SubstrateFile paths stored for one OS/network-drive mapping often don't exist
    verbatim on another (e.g. a Windows drive letter vs. a Linux mount point for
    the same network share) - saved_values still holds the old, unreachable path.

    For each key whose stored path doesn't resolve, look for a same-named file in
    reference_dir (the folder the just-loaded file itself came from) and, if found,
    switch saved_values to point at that instead. Returns a list of human-readable
    messages describing each substitution made, for the caller to show the user -
    silently swapping in a different file (even same-named) without saying so could
    be confusing if it's actually a stale/different copy.

    own_stackup_path: a function of a program that comes with stackups of its own (setupSim). It gets the path as
    the file names it and returns where that stackup is now, or None. It is asked first. legacy_folders: the folders
    with the legacy stackups of that program.

    A stackup not found there is looked up among the stackups that ship with gds2palace (the same name): a
    script written on Windows names D:/.../XML_stackup/latest/IHP/<name>, the same file is elsewhere on Linux.

    A relative path (also ../../stackup.xml) is relative to reference_dir, never to setupEM's working directory;
    found there, it becomes that absolute path without a message (it is the file the settings file names).
    """
    messages = []
    for key in keys:
        old_path = saved_values.get(key)
        if not old_path:
            continue
        if not is_absolute_path(old_path):
            here = os.path.normpath(os.path.join(reference_dir, str(old_path).replace('\\', '/')))
            if os.path.isfile(here):
                saved_values[key] = here.replace('\\', '/')
                continue
        elif os.path.isfile(old_path):
            continue
        name = os.path.basename(str(old_path).replace('\\', '/'))
        candidate = own_stackup_path(old_path) if own_stackup_path and key == "SubstrateFile" else None
        if not candidate:
            candidate = os.path.join(reference_dir, name)
            if not os.path.isfile(candidate) and key == "SubstrateFile":
                candidate = bundled_stackup_path(name)
        if candidate and os.path.isfile(candidate):
            saved_values[key] = candidate.replace('\\', '/')
            if is_legacy_stackup(candidate, legacy_folders):
                messages.append(legacy_stackup_message(name, candidate))
                continue
            messages.append(
                f"{key}: {shorten_path_for_display(old_path)} not found, "
                f"using {shorten_path_for_display(candidate)} instead"
            )
    return messages


def bundled_stackup_path (name):
    """Path of the stackup of that name that ships with gds2sim, else None: also a legacy one, for FEM or FDTD."""
    for fdtd in (False, True):
        try:
            with core_messages.collect():       # the caller tells what it took, see legacy_stackup_message()
                path = core_utilities.stackup_path(name, fdtd=fdtd)
        except Exception:       # noqa: BLE001 - no stackup of that name
            continue
        if path and os.path.isfile(str(path)):
            return str(path)
    return None


def is_legacy_stackup (path, more_folders=()):
    """Is path one of the legacy stackups of gds2sim (XML_stackups/legacy), or in one of more_folders?"""
    folder = os.path.dirname(str(path or ""))
    same = lambda a, b: os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))
    return bool(folder) and any(directory and same(folder, directory)
                                for directory in tuple(more_folders) + (core_utilities.get_legacy_stackup_dir(),))


def legacy_stackup_message (name, path):
    """The log line for a model that uses a legacy stackup: it keeps working, new models take the unified one."""
    text = (f"Stackup {name} is a legacy stackup: using the copy in {shorten_path_for_display(path)}, "
            "the model stays the same.")
    replacement = core_utilities.unified_replacement(name)
    if replacement:
        text += f" For new models: {replacement}, the stackup for all simulators."
    return text


# ---------------------------------------------------------------------------------------------- start values

def start_value (setting):
    """The value of a setting in a new model of setupSim, without the Preferences of the user."""
    return setting.default if setting.gui_default is None else setting.gui_default


def with_start_values (values, simulator):
    """Give the settings that a settings file doesn't have their start values, in place: the settings of a model that
    setupSim shows, and the limits of the solver. Not how the solver runs on this computer. Returns their names.

    values: the saved_values of a settings file, with frequencies in GHz."""
    filled = []
    # what decides whether a setting is used: the values of the file, and the start values of the others
    all_values = {key: values.get(key, start_value(setting)) for key, setting in simulator.settings.items()}
    for key, setting in simulator.settings.items():
        shown = setting.scope == "preference" or (setting.scope == "model" and setting.level in ("basic", "advanced"))
        if key in values or not shown or not simulator_offer.offers(simulator, key):
            continue
        value = start_value(setting)
        unset = value is None or value == [] or value == {}
        if unset or not settings_description.is_active(setting, all_values):
            continue        # the script names none: the default of the simulator, or the setting is not used
        if key in script_writer._GHZ_VALUES:
            value = value / 1e9
        values[key] = value
        filled.append(key)
    return filled


# ---------------------------------------------------------------------------------------------- reading

@dataclasses.dataclass
class SettingsFile:
    """What a settings file says."""
    path: str
    data: dict                  # the content of the file, as it is
    physics: str                # "em" or "thermal"
    simulator: object           # the Simulator
    values: dict                # the settings (saved_values): files found, start values filled in
    filled: list                # the settings that the file doesn't have, and that got their start value
    notes: list                 # lines for the designer: files taken from another place, settings left out

    @property
    def folder (self):
        return os.path.dirname(self.path)

    @property
    def script (self):
        """The path of the model script of this file: where Create Model of setupSim writes it."""
        target = self.values.get("sim_path") or ""
        folder = target if is_absolute_path(target) else os.path.join(self.folder, target)
        name = self.values.get("model_basename") or os.path.splitext(os.path.basename(self.path))[0]
        return os.path.normpath(os.path.join(folder, name + ".py"))


def read (path, own_stackup_path=None, legacy_folders=()):
    """Read a settings file.

    Args:
        path: the .simcfg or .tsimcfg file
        own_stackup_path, legacy_folders: see resolve_missing_file_paths()

    Returns:
        SettingsFile

    Raises ModelError if it is no settings file.
    """
    path = os.path.abspath(path)
    physics = SUFFIXES.get(os.path.splitext(path)[1].lower())
    if physics is None:
        raise ModelError(f"{os.path.basename(path)} is no settings file: its name ends with neither .simcfg nor "
                         ".tsimcfg.")
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except OSError as error:
        raise ModelError(f"The settings file {path} can't be read: {error}") from None
    except ValueError as error:
        raise ModelError(f"{os.path.basename(path)} is no settings file: {error}") from None
    if not isinstance(data, dict) or not isinstance(data.get("saved_values"), dict):
        raise ModelError(f"{os.path.basename(path)} is no settings file: it has no saved_values.")
    values = dict(data["saved_values"])
    notes = resolve_missing_file_paths(values, os.path.dirname(path), own_stackup_path=own_stackup_path,
                                       legacy_folders=legacy_folders)
    notes += simulator_offer.drop_unsupported(values)
    simulator = simulator_offer.from_config(data, physics)
    filled = with_start_values(values, simulator)
    return SettingsFile(path, data, physics, simulator, values, filled, notes)


def script_text (found):
    """The model script of a settings file (found: from read()), as setupSim writes it.

    Raises ModelError if the ports or the thermal objects of the file can't be used."""
    try:
        if found.physics == "thermal":
            objects = script_writer.thermal_objects_from_struct(found.data.get("thermal") or [])
            return script_writer.thermal_script_text(found.values, objects, app_name="setupSim")
        ports = script_writer.ports_from_struct(found.data.get("ports") or [])
    except ValueError as error:     # what the tables of setupSim refuse: a port without its layers
        raise ModelError(f"{os.path.basename(found.path)}: {error}") from None
    return script_writer.em_script_text(found.values, ports, found.simulator, app_name="setupSim")


# ---------------------------------------------------------------------------------------------- the script on disk

def text_checksum (text):
    """The checksum of a script for "script_state", the same with the line endings of every system."""
    return "sha256:" + hashlib.sha256(text.replace("\r\n", "\n").encode("utf-8")).hexdigest()


def _script_on_disk (path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except (OSError, UnicodeDecodeError):
        return None


@dataclasses.dataclass
class Written:
    """What write_script() did."""
    script: str                 # the model script
    state: str                  # "written", "unchanged" (it was as the file says already) or "kept"
    found: SettingsFile
    note: str = ""              # for "kept": why the script was not written


def write_script (path, own_stackup_path=None, legacy_folders=()):
    """Write the model script of a settings file to where Create Model of setupSim writes it, and note in the
    settings file that this is its script ("written_with", "script_state"), so setupSim opens the two as one model.

    A script that was changed since it was written from the settings file, by hand or by another program, is the
    model then: it is kept as it is (state "kept"), and so is the settings file.

    Returns:
        Written

    Raises ModelError as read() and script_text() do, or if the script can't be written.
    """
    found = read(path, own_stackup_path, legacy_folders)
    text = script_text(found)
    script = found.script
    on_disk = _script_on_disk(script) if os.path.isfile(script) else None
    linked = found.data.get("written_with") == os.path.basename(script)
    state = found.data.get("script_state")
    if on_disk is not None:
        if text_checksum(on_disk) == text_checksum(text):
            if not linked or state != text_checksum(text):
                _link(found, script, text)
            return Written(script, "unchanged", found)
        if not linked:
            return Written(script, "kept", found, f"{os.path.basename(script)} is there already and was not written "
                                                  f"from {os.path.basename(found.path)}.")
        if state != text_checksum(on_disk):
            return Written(script, "kept", found, _changed_script_note(found))
    try:
        os.makedirs(os.path.dirname(script), exist_ok=True)
        with open(script, "w", encoding="utf-8") as f:
            f.write(text)
    except OSError as error:
        raise ModelError(f"The model script {script} can't be written: {error}") from None
    _link(found, script, text)
    return Written(script, "written", found)


def _changed_script_note (found):
    """Why the script of a settings file is the model and not the file, or "": it is the script of this file and
    was changed since it was written from it."""
    script = found.script
    on_disk = _script_on_disk(script) if os.path.isfile(script) else None
    state = found.data.get("script_state")
    if on_disk is None or found.data.get("written_with") != os.path.basename(script) or state == text_checksum(on_disk):
        return ""
    reason = ("is edited in place in setupSim" if state == EDITED else
              f"was changed since it was written from {os.path.basename(found.path)}")
    return f"{os.path.basename(script)} {reason}: the script is the model."


def _link (found, script, text):
    """the two entries of the settings file that name its script; everything else in the file stays"""
    data = dict(found.data, written_with=os.path.basename(script), script_state=text_checksum(text))
    try:
        with open(found.path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4)
    except OSError as error:
        raise ModelError(f"The settings file {found.path} can't be written: {error}") from None
    found.data = data


# ---------------------------------------------------------------------------------------------- changing it

def _for_the_file (setting, value):
    """a value in the units of a model script (Hz) as a settings file has it (GHz)"""
    if setting.key in script_writer._GHZ_VALUES:
        return value / 1e9
    if setting.key in script_writer._GHZ_LISTS:
        return [item / 1e9 for item in value]
    return value


def _for_a_script (setting, value):
    if value is None:
        return None
    if setting.key in script_writer._GHZ_VALUES:
        return value * 1e9
    if setting.key in script_writer._GHZ_LISTS:
        return [item * 1e9 for item in value]
    return value


def _setting_to_change (simulator, key, value):
    """The Setting for settings[key] of a settings file, and the value as the file has it. Raises ModelError for a
    name that is no setting of the simulator, a setting that is not for a settings file, or a value that is not
    allowed."""
    kind, name, meant = settings_description.look_up(key, simulator.name)
    if kind != "setting":
        text = f"{simulator.label} has no setting {key!r}."
        if kind == "other":
            text = f"{key!r} is a setting of another simulator, {simulator.label} doesn't read it."
        raise ModelError(text + (f" Did you mean {meant!r}?" if meant else ""), setting=key)
    setting = simulator.settings[name]
    if setting.scope == "control":
        raise ModelError(f"settings['{name}'] says what a model script does when it runs. It is no setting of a "
                         "model, and a settings file doesn't have it.", setting=name)
    held_back = simulator_offer.NOT_OFFERED.get(simulator.name, {}).get(name)
    if held_back:
        raise ModelError(f"settings['{name}'] is not offered for {simulator.label} in a settings file: {held_back}.",
                         setting=name)
    if value is None:
        return setting, None
    if setting.type == "bool" and not isinstance(value, bool):
        raise ModelError(f"settings['{name}'] must be true or false, not {value!r}.", setting=name)
    if setting.type in ("float", "int", "bool") or setting.choices:
        if not settings_description.is_allowed(setting, value):
            text = f"settings['{name}'] must be {settings_description.allowed_text(setting)}, not {value!r}."
            raise ModelError(text + (" " + setting.limit_note if setting.limit_note else ""), setting=name)
    if setting.type == "int" and not setting.per_side:
        value = int(value)
    try:
        return setting, _for_the_file(setting, value)
    except TypeError:
        raise ModelError(f"settings['{name}'] can't be {value!r}.", setting=name) from None


@dataclasses.dataclass
class Changed:
    """What change() did."""
    path: str
    simulator: object           # the Simulator of the file, after the change
    changes: dict               # {setting: (value before, value now)}, as a model script has them. None: not in the file


def change (path, values=None, simulator=None):
    """Write other values for some settings into a settings file, checked against the description of the settings.
    Nothing is written if one of them can't be used. The model script is not written: write_script() does that.

    Args:
        path: the .simcfg or .tsimcfg file
        values (dict): {setting: value}, in the units of a model script (frequencies in Hz). None takes a setting
            out of the file: the model gets the start value of setupSim then.
        simulator (str): another simulator for the model, e.g. 'openems'. The settings that only the simulator
            before reads stay in the file, for the way back.

    Returns:
        Changed

    Raises ModelError as read() does, for a setting or value that can't be used, and if the script of the file was
    changed since it was written from it: the script is the model then, and a change of the file would not reach it.
    """
    found = read(path)
    note = _changed_script_note(found)
    if note:
        raise ModelError(f"{note} A change of {os.path.basename(found.path)} would not reach the model: change the "
                         "script.")
    data = dict(found.data)
    chosen = found.simulator
    if simulator and simulator != chosen.name:
        if simulator not in simulator_offer.OFFERED[found.physics]:
            kind = "a thermal model" if found.physics == "thermal" else "an EM model"
            raise ModelError(f"{os.path.basename(found.path)} is {kind}: its simulator can be "
                             f"{' or '.join(simulator_offer.OFFERED[found.physics])}, not {simulator!r}.")
        chosen = simulator_offer.get(simulator)
        entry = simulator_offer.config_entry(chosen)
        data = {**simulator_offer.kept_entries(data, entry), **entry}
    saved = dict(data["saved_values"])
    changes = {}
    for key, value in (values or {}).items():
        setting, in_file = _setting_to_change(chosen, key, value)
        before = _for_a_script(setting, saved.get(setting.key))
        if in_file is None:
            saved.pop(setting.key, None)
        else:
            saved[setting.key] = in_file
        if before != value:
            changes[setting.key] = (before, value)
    data["saved_values"] = saved
    if data != found.data:
        try:
            with open(found.path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=4)
        except OSError as error:
            raise ModelError(f"The settings file {found.path} can't be written: {error}") from None
    return Changed(found.path, chosen, changes)


PORT_KEYS = ("portnumber", "source_layernum", "target_layername", "from_layername", "to_layername", "direction",
             "port_Z0", "voltage")


def new (path, layout, stackup, simulator=None, cellname=""):
    """Write a new settings file for a layout: the model that setupSim has after New, with layout and stackup
    chosen, without ports. Every other setting gets its start value when the file is read.

    Args:
        path: the file to write, .simcfg for an EM model or .tsimcfg for a thermal one. An existing file is refused.
        layout, stackup: the GDSII file and the stackup file
        simulator (str): default: the first one that is offered for the kind of model
        cellname: the cell of the layout; default: its design cell

    Returns:
        SettingsFile, as read() returns it

    Raises ModelError.
    """
    path = os.path.abspath(path)
    physics = SUFFIXES.get(os.path.splitext(path)[1].lower())
    if physics is None:
        raise ModelError(f"{os.path.basename(path)}: the name of a settings file ends with .simcfg (EM model) or "
                         ".tsimcfg (thermal model).")
    if os.path.exists(path):
        raise ModelError(f"{path} exists already. A model has one settings file: choose another name, or change "
                         "this file.")
    for file, kind in ((layout, "layout"), (stackup, "stackup")):
        if not os.path.isfile(file):
            raise ModelError(f"The {kind} file {file} is not a file.")
    offered = simulator_offer.OFFERED[physics]
    if simulator and simulator not in offered:
        kind = "a thermal model" if physics == "thermal" else "an EM model"
        raise ModelError(f"{os.path.basename(path)} is {kind}: its simulator can be {' or '.join(offered)}, not "
                         f"{simulator!r}.")
    chosen = simulator_offer.get(simulator or offered[0])
    data = {"application": "setupEM" if physics == "em" else "setupThermal", "data_format": "1.0",
            **(simulator_offer.config_entry(chosen) if physics == "em" else {}),
            "saved_values": {"GdsFile": os.path.abspath(layout).replace("\\", "/"),
                             "SubstrateFile": os.path.abspath(stackup).replace("\\", "/"), "cellname": cellname}}
    if physics == "em":
        data["ports"] = []
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4)
    except OSError as error:
        raise ModelError(f"The settings file {path} can't be written: {error}") from None
    return read(path)


def set_ports (path, ports):
    """Write the ports of an EM model into its settings file, in place of those it has.

    Args:
        path: the .simcfg file
        ports (list of dict): one per port, as the Ports tab of setupSim saves them: portnumber, source_layernum
            (the GDS layer with the shape of the port), direction ('X', 'Y', '-X', '-Y' with target_layername for
            a port in the plane of a metal layer; 'Z' or '-Z' with from_layername and to_layername for a port
            between two layers), port_Z0 (default 50) and voltage (default 1; 0: the port is not excited).
            Several entries with one portnumber: a port of several shapes.

    Returns:
        SettingsFile, as read() returns it, with the ports written

    Raises ModelError for a port that can't be used, a layer name that the stackup doesn't have, and a file whose
    script was changed by hand.
    """
    found = read(path)
    if found.physics != "em":
        raise ModelError(f"{os.path.basename(found.path)} is a thermal model: it has heat sources, no ports.")
    note = _changed_script_note(found)
    if note:
        raise ModelError(f"{note} A change of {os.path.basename(found.path)} would not reach the model: change the "
                         "script.")
    if not isinstance(ports, list) or not all(isinstance(port, dict) for port in ports):
        raise ModelError("ports is a list with one entry per port.")
    written = []
    for port in ports:
        unknown = sorted(set(port) - set(PORT_KEYS))
        if unknown:
            raise ModelError(f"A port has no entry {', '.join(unknown)}. Its entries: {', '.join(PORT_KEYS)}.")
        if "portnumber" not in port:
            raise ModelError("A port needs its portnumber.")
        entry = {key: port.get(key) for key in PORT_KEYS}
        entry["port_Z0"] = 50.0 if entry["port_Z0"] is None else entry["port_Z0"]
        entry["voltage"] = 1.0 if entry["voltage"] is None else entry["voltage"]
        written.append(entry)
    try:
        script_writer.ports_from_struct(written)
    except (ValueError, TypeError) as error:
        raise ModelError(str(error)) from None
    stackup = found.values.get("SubstrateFile") or ""
    if os.path.isfile(stackup):
        from ..core import stackup_summary
        names = [layer["name"] for layer in stackup_summary.describe(stackup)["layers_bottom_to_top"]]
        for entry in written:
            for key in ("target_layername", "from_layername", "to_layername"):
                if entry[key] and entry[key] not in names:
                    raise ModelError(f"Port {entry['portnumber']}: the stackup has no layer {entry[key]!r}. Its "
                                     f"layers: {', '.join(names)}.")
    data = dict(found.data)
    data["ports"] = written
    try:
        with open(found.path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4)
    except OSError as error:
        raise ModelError(f"The settings file {found.path} can't be written: {error}") from None
    return read(found.path)


def report (path):
    """write_script() as plain data, for another program."""
    written = write_script(path)
    found = written.found
    return {"settings_file": found.path, "script": written.script, "state": written.state, "note": written.note,
            "simulator": found.simulator.name, "start_values": found.filled, "notes": found.notes}


def main (argv=None):
    import argparse
    parser = argparse.ArgumentParser(prog="python -m gds2sim.scripting.settings_file",
                                     description="Write the model script of a settings file of setupSim.")
    parser.add_argument("settings_file", help="the .simcfg or .tsimcfg file")
    parser.add_argument("--json", action="store_true", help="print the result as JSON")
    args = parser.parse_args(argv)
    try:
        result = report(args.settings_file)
    except ModelError as error:
        if args.json:
            print(json.dumps({"error": str(error.message.text)}))
        else:
            print(error.message.text, file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(result, indent=2))
        return 0
    print({"written": "Written: ", "unchanged": "Up to date: ", "kept": "Kept: "}[result["state"]] + result["script"])
    for line in [result["note"]] + result["notes"]:
        if line:
            print(line)
    if result["start_values"]:
        print("Not in the file, start values taken: " + ", ".join(result["start_values"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
