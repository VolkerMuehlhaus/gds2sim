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

"""Update a script edited in place from a settings file (*.simcfg) of the same layout.

A layout tool such as the KLayout plug-in klayout_em_export writes the GDS file and a *.simcfg next to it. When the
layout changes, it exports again: same GDS file name, new ports (numbered 1..N without gaps, so they can shift).
A model script made before, maybe edited by hand, still has the old ports. setupEM's edit-in-place mode can update
it: the settings that belong to the layout (LAYOUT_KEYS and the ports) come from the *.simcfg, everything else
(frequencies, mesh, the script's own code) stays.

No Qt in here, so the module can be tested on its own.
"""

import ast
import glob
import hashlib
import json
import os
import pathlib
import re

if __package__ in (None, ""):
    import simulator_choice
else:
    from . import simulator_choice

__all__ = ["LAYOUT_KEYS", "port_differences", "layout_differences", "newer_configs", "model_scripts",
           "same_path", "linked_scripts", "text_checksum", "script_of_settings", "EDITED", "objects_differences", "file_differences", "variant_differences", "purposes_of", "port_wall_note", "is_absolute_path",
           "join_path", "FILE_KEYS", "relative_file_paths", "portable_file_paths", "own_stackup_path"]


def is_absolute_path(path):
    """True for an absolute path of this or the other OS: a script or settings file written on Windows names
    D:/... or a UNC path, which os.path.isabs() on Linux takes as relative (and a join with the file's folder
    gives /mnt/.../D:/...)."""
    path = str(path)
    return os.path.isabs(path) or bool(pathlib.PureWindowsPath(path).drive) or path.startswith(("/", "\\"))


def join_path(base_dir, path):
    """path taken from base_dir if it is relative (of either OS, see is_absolute_path), else path itself."""
    return path if is_absolute_path(path) else os.path.join(base_dir, path)


# the stackups that come with setupSim: those for all simulators. legacy/ has the earlier ones of setupEM and setupSim
# (for one kind of simulator, or another chip height), for models that use them
STACKUP_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
LEGACY_STACKUP_DIR = os.path.join(STACKUP_DIR, "legacy")


def own_stackup_path(path):
    """Where a stackup that came with setupEM or setupSim is now, or None. path: as a model or settings file names it,
    in the data folder of setupEM or setupSim before an update, or of another installation (another Python, the other OS). A file
    that only has the same name, from any other folder, is not taken: it can be the user's changed copy."""
    *folder, name = str(path or "").replace("\\", "/").split("/")
    if folder and folder[-1].lower() in ("previous", "legacy"):     # setupEM: previous, setupSim: legacy
        folder.pop()
    if [part.lower() for part in folder[-2:]] not in (["setupem", "data"], ["setupsim", "data"]):
        return None
    for directory in (STACKUP_DIR, LEGACY_STACKUP_DIR):
        candidate = os.path.join(directory, name)
        if os.path.isfile(candidate):
            return candidate
    return None


FILE_KEYS = ("GdsFile", "SubstrateFile")


def relative_file_paths(stored, values, folder):
    """{key: path} of the files a settings file names relative to its folder (stored: its GdsFile/SubstrateFile as
    written) that were found there (values: after resolve_missing_file_paths). Saving writes them relative again
    (portable_file_paths), so that a set of folders sharing one stackup stays portable."""
    return {key: values[key] for key, path in stored.items()
            if path and not is_absolute_path(path) and values.get(key)
            and same_path(values[key], str(path).replace("\\", "/"), folder)}


def portable_file_paths(values, relative, folder):
    """A copy of values for a settings file in folder: the files of relative (relative_file_paths) that are still the
    ones loaded named relative to folder, as the loaded file had them. A file chosen since, or one on another drive,
    stays absolute."""
    values = dict(values)
    for key, path in (relative or {}).items():
        if values.get(key) and same_path(values[key], path):
            try:
                values[key] = os.path.relpath(os.path.abspath(path), os.path.abspath(folder)).replace("\\", "/")
            except ValueError:          # another drive (Windows)
                pass
    return values


# saved_values that belong to the layout export, besides the ports
LAYOUT_KEYS = ("GdsFile", "SubstrateFile", "cellname", "purpose")
LAYOUT_LABELS = {"GdsFile": "GDSII file", "SubstrateFile": "stackup", "cellname": "cell", "purpose": "purpose"}

_PORT_KEYS = ("source_layernum", "direction", "from_layername", "to_layername", "target_layername")


def _port_signature(port):
    """(source layer, direction, from, to, target) of a port dict; Z0 and excitation are not part of it."""
    values = []
    for key in _PORT_KEYS:
        value = port.get(key)
        if key == "source_layernum" and value not in (None, ""):
            value = int(value)
        elif key == "direction" and isinstance(value, str):
            value = value.upper()
        values.append(value or None)
    layer, direction, frm, to, target = values
    if direction and "Z" in direction:
        target = None
    else:
        frm = to = None
    return layer, direction, frm, to, target


def _describe(signature):
    layer, direction, frm, to, target = signature
    if direction and "Z" in direction:
        return f"via {frm} -> {to} ({direction}) on layer {layer}"
    return f"in-plane {direction} on {target}, layer {layer}"


def port_differences(old_ports, new_ports):
    """Readable differences from old_ports to new_ports (lists of port dicts), [] if they match. Compared per port
    number: layer, direction, from/to/target layer; not Z0 or excitation."""
    def by_number(ports):
        # a port on several layers has one entry for each layer, with the same number
        found = {}
        for p in ports:
            if p.get("portnumber") not in (None, ""):
                found.setdefault(int(p["portnumber"]), []).append(_port_signature(p))
        return {number: sorted(signatures, key=str) for number, signatures in found.items()}

    def describe(signatures):
        return " and ".join(_describe(signature) for signature in signatures)

    old, new = by_number(old_ports), by_number(new_ports)
    out = []
    for number in sorted(set(old) | set(new)):
        if number not in new:
            out.append(f"port {number}: removed")
        elif number not in old:
            out.append(f"port {number}: new, {describe(new[number])}")
        elif old[number] != new[number]:
            out.append(f"port {number}: was {describe(old[number])}, now {describe(new[number])}")
    return out


def same_path(a, b, base_dir=""):
    """True if the paths a and b name the same file; relative paths are taken from base_dir."""
    return _same_path(a, b, base_dir)


def _same_path(a, b, base_dir=""):
    if not a or not b:
        return a == b
    norm = lambda p: os.path.normcase(os.path.abspath(join_path(base_dir, p)))
    return norm(a) == norm(b)


def layout_differences(old_values, new_values, new_base_dir=""):
    """Readable differences of the LAYOUT_KEYS from old_values to new_values (saved_values dicts); file paths in
    new_values relative to new_base_dir."""
    out = []
    for key in LAYOUT_KEYS:
        if key not in new_values:
            continue
        old, new = old_values.get(key), new_values.get(key)
        if key in ("GdsFile", "SubstrateFile"):
            if not _same_path(old, new, new_base_dir):
                out.append(f"{LAYOUT_LABELS[key]}: {os.path.basename(old or '-')} -> {os.path.basename(new or '-')}")
        elif key == "purpose":
            if [int(p) for p in old or []] != [int(p) for p in new or []]:
                out.append(f"{LAYOUT_LABELS[key]}: {old} -> {new}")
        elif old != new:
            out.append(f"{LAYOUT_LABELS[key]}: {old} -> {new}")
    return out


def objects_differences(old_objects, new_objects, values=("power", "temp")):
    """Readable differences between two lists of heat sources and temperature boundaries (setupThermal), [] if they
    match. A changed power counts: a layout tool keeps it, so it was changed on purpose. (values=(): it doesn't.)"""
    def by_layer(objects):
        found = {}
        for entry in objects:
            found.setdefault(str(entry.get("source_layernum")), []).append(
                tuple(str(entry.get(key) or "") for key in ("target_layername", "type") + tuple(values)))
        return found
    old, new = by_layer(old_objects), by_layer(new_objects)
    out = []
    for layer in sorted(set(old) | set(new), key=lambda number: (len(number), number)):
        if layer not in new:
            out.append(f"heat source or boundary on layer {layer}: removed")
        elif layer not in old:
            out.append(f"heat source or boundary on layer {layer}: new")
        elif old[layer] != new[layer]:
            out.append(f"heat source or boundary on layer {layer}: changed")
    return out


def file_differences(old_data, new_data, base_dir=""):
    """What another program changed in a settings file: readable differences of the ports, the heat sources and the
    layout settings between two contents of the same file (in base_dir), [] if none. Its other settings and keys don't count."""
    return (port_differences(old_data.get("ports") or [], new_data.get("ports") or [])
            + objects_differences(old_data.get("thermal") or [], new_data.get("thermal") or [])
            + layout_differences(old_data.get("saved_values") or {}, new_data.get("saved_values") or {}, base_dir))


def purposes_of(values):
    """The GDS datatypes that a model reads (values: its saved_values), however they are written: "0, 20" or [0, 20]"""
    return {int(number) for number in re.findall(r"\d+", str(values.get("purpose") or ""))}


def variant_differences(own, exported):
    """What a new export changed for a variant, that is another model of the same layout file: readable differences of
    the ports, the places of the heat sources and boundaries, the cell, and purposes that the variant doesn't read. own,
    exported: contents of settings files. Not compared: what makes a variant, such as its stackup or its powers."""
    purposes = [purposes_of(data.get("saved_values") or {}) for data in (own, exported)]
    cells = [(data.get("saved_values") or {}).get("cellname") or "" for data in (own, exported)]
    return (port_differences(own.get("ports") or [], exported.get("ports") or [])
            + objects_differences(own.get("thermal") or [], exported.get("thermal") or [], values=())
            + ([f"cell: {cells[0]} -> {cells[1]}"] if all(cells) and cells[0] != cells[1] else [])
            + [f"purpose {number}: not read by this model" for number in sorted(purposes[1] - purposes[0])])


def port_wall_note(values, new_values):
    """A sentence for the user if a settings file (new_values: its saved_values) has its port walls at other sides of the
    layout than the model (values), else "". The boundaries are not taken over with the ports: they are set by hand,
    and a port wall also changes the margins of its side."""
    if "boundary" not in new_values and "Boundaries" not in new_values:
        return ""
    old, new = simulator_choice.port_wall_sides(values), simulator_choice.port_wall_sides(new_values)
    parts = [text.format(", ".join(sides)) for text, sides in (
        ("the file has a port wall at {} that this model doesn't have", [side for side in new if side not in old]),
        ("this model has a port wall at {} that the file doesn't have", [side for side in old if side not in new]))
        if sides]
    return f"Check the boundaries on the Mesh tab: {', and '.join(parts)}." if parts else ""


def newer_configs(script_path, gds_path, folders, suffix=".simcfg", application="setupEM"):
    """[(path, data)] of the settings files in folders that belong to gds_path (their GdsFile is that file) and are
    newer than script_path, newest first."""
    try:
        script_time = os.path.getmtime(script_path)
    except OSError:
        return []
    seen, out = set(), []
    for folder in folders:
        if not folder or not os.path.isdir(folder):
            continue
        for path in glob.glob(os.path.join(folder, "*" + suffix)):
            key = os.path.normcase(os.path.abspath(path))
            if key in seen:
                continue
            seen.add(key)
            try:
                if os.path.getmtime(path) <= script_time:
                    continue
                with open(path, encoding="utf-8") as f:
                    data = json.load(f)
            except (OSError, ValueError):
                continue
            if not isinstance(data, dict) or data.get("application") != application:
                continue
            gds = (data.get("saved_values") or {}).get("GdsFile")
            if gds and _same_path(gds, gds_path, os.path.dirname(path)):
                out.append((path, data))
    out.sort(key=lambda item: os.path.getmtime(item[0]), reverse=True)
    return out


def _reads_gds(script_path, gds_path):
    """True if one of the script's string literals, taken relative to the script's folder, is gds_path (the script
    is read with ast, never run)."""
    try:
        with open(script_path, encoding="utf-8", errors="replace") as f:
            text = f.read()
    except OSError:
        return False
    if os.path.basename(gds_path) not in text:          # cheap test before parsing
        return False
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return False
    folder = os.path.dirname(os.path.abspath(script_path))
    return any(isinstance(n, ast.Constant) and isinstance(n.value, str) and n.value.lower().endswith(".gds")
               and _same_path(n.value, gds_path, folder) for n in ast.walk(tree))


def model_scripts(gds_path, folders):
    """Model scripts (*.py) in folders that read gds_path, newest first. Their age says nothing against a settings
    file of the same layout: a layout tool writes that file again on every export, also after the script was made."""
    seen, out = set(), []
    for folder in folders:
        if not folder or not os.path.isdir(folder):
            continue
        for path in glob.glob(os.path.join(folder, "*.py")):
            key = os.path.normcase(os.path.abspath(path))
            if key in seen:
                continue
            seen.add(key)
            if _reads_gds(path, gds_path):
                out.append(path)
    out.sort(key=os.path.getmtime, reverse=True)
    return out


# ---------- Which model script a settings file belongs to ----------
#
# The settings file is the model, the script is what Create Model makes of it:
#   "written_with": "<model>.py"   the script that Create Model wrote from this settings file (its file name)
#   "script_state": "<checksum>"   the text of that script, or EDITED if the script itself is edited in place
#   "model_script": "<path>.py"    setupEM only: the script of a model that was opened from this settings file and got
#                                  another name; the path is relative to the settings file's folder
# The layout tool keeps these keys when it writes the file again. A script that only reads the same GDS file is not
# linked: it can be any script (an older copy, a hand-written one).

EDITED = "edited in place"


def text_checksum(text):
    """The checksum of a script for "script_state", the same with the line endings of every system."""
    return "sha256:" + hashlib.sha256(text.replace("\r\n", "\n").encode("utf-8")).hexdigest()


def file_checksum(path):
    """text_checksum() of a file, None if it can't be read."""
    try:
        with open(path, encoding="utf-8") as f:
            return text_checksum(f.read())
    except (OSError, UnicodeDecodeError):
        return None


def script_of_settings(config_path, data):
    """(script, state) for the model in a settings file (data: its content). state:
        "created"   the script is as Create Model wrote it from this settings file
        "changed"   it was changed since then, by hand or by another program, or it is edited in place
        "unknown"   this settings file was saved with it, but without a checksum (by setupEM)
        "other"     setupEM made the script from this settings file, under another name
        None        there is no script"""
    folder = os.path.dirname(os.path.abspath(config_path))
    name = data.get("written_with")
    if isinstance(name, str) and name.lower().endswith(".py") and os.path.basename(name) == name:
        target = (data.get("saved_values") or {}).get("sim_path")
        for place in ([join_path(folder, target)] if target else []) + [folder]:
            path = os.path.normpath(os.path.join(place, name))
            if os.path.isfile(path):
                state = data.get("script_state")
                return path, ("unknown" if not state else "created" if state == file_checksum(path) else "changed")
    for path, written_with in linked_scripts(config_path, data):
        if not written_with:
            return path, "other"
    return None, None


def linked_scripts(config_path, data):
    """[(script path, written_with)] of the existing model scripts the settings file names, written_with first."""
    folder = os.path.dirname(os.path.abspath(config_path))
    out = []
    for key in ("written_with", "model_script"):
        name = data.get(key) if isinstance(data, dict) else None
        if not isinstance(name, str) or not name.lower().endswith(".py"):
            continue
        if key == "written_with" and os.path.basename(name) != name:
            continue                                    # written_with is a file name in the same folder
        path = os.path.normpath(os.path.join(folder, name))
        if os.path.isfile(path) and not any(_same_path(path, p) for p, _ in out):
            out.append((path, key == "written_with"))
    return out
