########################################################################
#
# Copyright 2026 Volker Muehlhaus and IHP PDK Authors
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

"""What a GDSII file says about its model: ports, port walls, GDS datatypes and the name of the stackup.

The KLayout plug-in klayout_em_export stores them as GDS properties, a number and a short text on a shape:

  200  port shape, layers 201..299/0   port:dir=-Z;from=Metal3;to=TopMetal2;z0=50;v=1   or   port:dir=X;target=Metal5;...
  206  port shape                      number:12
  203  region box, 800/0               p1, p2, ... (piece of a split region)
  209  region box                      model:v=1;kind=em;purpose=0;walls=xmin,xmax;needs=walls
  210  region box                      stackup:SG13G2_FEM_200um.xml

Number 209 is the seal. Only an export writes it: the ports in this file are final and complete, numbered 1..N in the
order of their layers. Without it (a design layout, an older export), the port settings are a proposal: a via port can
have the opposite direction there, because older exports turned it around only in the settings file.

Whoever changes the file after the export can leave the seal in it. So the numbers and settings are compared, and if
they don't fit, the seal doesn't count. Numbers and keys that are not known here are ignored, except a word in needs:
then the model must not be built.
"""

import dataclasses

import gdstk

from .. import messages
from ..messages import ModelError
from .gds_reader import select_design_cell

SETTINGS_KEY, PIECE_KEY, NUMBER_KEY, MODEL_KEY, STACKUP_KEY = 200, 203, 206, 209, 210
VERSION = 1                             # the entries of a file with a higher one are not used
KNOWN_NEEDS = {"walls"}
PORT_LAYERS = range(201, 300)           # datatype 0
REGION_LAYER = (800, 0)
WALL_SIDES = ("xmin", "xmax", "ymin", "ymax")
DIRECTIONS = ("X", "Y", "Z", "-X", "-Y", "-Z")


@dataclasses.dataclass
class LayoutEntries:
    """What read_entries() found."""
    cell: str = ""                      # the cell that was read
    ports: list = dataclasses.field(default_factory=list)       # as "ports" of a settings file (.simcfg) has them
    left_out: dict = dataclasses.field(default_factory=dict)    # {port layer: why its shapes are not in ports}
    sealed: bool = False                # an export says that the ports are final and complete. Only then:
    kind: str = ""                      #   "em" or "thermal"
    purposes: list = dataclasses.field(default_factory=list)    # GDS datatypes to read
    walls: list = dataclasses.field(default_factory=list)       # sides with a port wall: "xmin", ...
    stackup: str = ""                   #   file name without folder, "" if the export couldn't store it
    boxes: dict = dataclasses.field(default_factory=dict)       # {piece or "": (xmin, ymin, xmax, ymax) in um}
    changed: str = ""                   # why the seal doesn't count: what was changed after the export
    too_new: str = ""                   # why the entries can't be used: they are newer than this version of gds2sim
    unknown_needs: list = dataclasses.field(default_factory=list)   # the model must not be built


def _texts (polygon):
    """{number: text} of the GDS properties of a shape"""
    found = {}
    for entry in polygon.properties or []:
        if len(entry) == 3 and entry[0] == "S_GDS_PROPERTY":
            value = entry[2]
            text = value.decode("utf-8", errors="replace") if isinstance(value, bytes) else str(value)
            found[entry[1]] = text.rstrip("\0").strip()
    return found


def _values (text, prefix):
    """{key: value} of an entry like model:v=1;kind=em, None if the text is no entry with this prefix"""
    if not text or not text.startswith(prefix):
        return None
    return dict(item.split("=", 1) for item in text[len(prefix):].split(";") if "=" in item)


def _words (text):
    return [word.strip() for word in (text or "").split(",") if word.strip()]


def _port_settings (text):
    """(direction, from, to, target, Z0, voltage) of a port entry. None if there is none, or if it is not complete."""
    values = _values(text, "port:")
    if values is None:
        return None
    direction = values.get("dir", "").upper()
    try:
        impedance, voltage = float(values.get("z0", 50)), float(values.get("v", 1))
    except ValueError:
        return None
    if "Z" in direction:
        layers = (values.get("from") or None, values.get("to") or None, None)
        complete = layers[0] and layers[1]
    else:
        layers = (None, None, values.get("target") or None)
        complete = layers[2]
    if direction not in DIRECTIONS or not complete or not impedance > 0:
        return None
    return (direction, *layers, impedance, voltage)


def _port_number (text):
    digits = text[len("number:"):] if text and text.startswith("number:") else ""
    return int(digits) if digits.isdecimal() else None


def _port (number, layer, settings):
    direction, from_layer, to_layer, target, impedance, voltage = settings
    return {"portnumber": number, "source_layernum": layer, "target_layername": target, "from_layername": from_layer,
            "to_layername": to_layer, "direction": direction, "port_Z0": impedance, "voltage": voltage}


def _changed_ports (shapes):
    """Why the ports are not those of an export any more, "" if they are. shapes: {layer: [(settings, number)]}"""
    numbers = []
    for layer, found in shapes.items():
        if not any(settings or number is not None for settings, number in found):
            continue            # a layer of the stackup, or a port without complete settings: not in the model
        if len(set(found)) > 1:
            return f"the shapes on layer {layer} have different port settings"
        settings, number = found[0]
        if number is None:
            return f"the port on layer {layer} has no port number"
        if settings is None:
            return f"the port on layer {layer} has no complete settings"
        numbers.append(number)
    if numbers != list(range(1, len(numbers) + 1)):
        return ("the port numbers are not 1, 2, 3, ... in the order of the port layers: "
                + ", ".join(str(number) for number in numbers))
    return ""


def _read_seal (entries, regions):
    """Fill in what the region boxes say. regions: the texts of each box"""
    seals = {texts.get(MODEL_KEY): None for texts in regions}       # a dict keeps the order of the boxes
    values = next((_values(text, "model:") for text in seals if _values(text, "model:")), None)
    if values is None:
        return
    entries.unknown_needs = [word for word in _words(values.get("needs")) if word not in KNOWN_NEEDS]
    version = values.get("v", "")
    if version.isdecimal() and int(version) > VERSION:
        entries.too_new = f"its entries have the version {version}, and only version {VERSION} is known here"
        return
    if entries.unknown_needs:
        entries.too_new = "it needs something that is not known here: " + ", ".join(entries.unknown_needs)
        return
    purposes, walls = _words(values.get("purpose")), _words(values.get("walls"))
    if len(seals) > 1 or len({texts.get(STACKUP_KEY) for texts in regions}) > 1:
        entries.changed = "the region boxes on layer 800 have different entries"
    elif not version.isdecimal() or not values.get("kind") or not purposes \
            or not all(word.isdecimal() for word in purposes) or not set(walls) <= set(WALL_SIDES):
        entries.changed = "the entry of the region box on layer 800 is not complete"
    if entries.changed:
        return
    entries.sealed, entries.kind = True, values["kind"]
    entries.purposes, entries.walls = [int(word) for word in purposes], walls
    stackup = regions[0].get(STACKUP_KEY) or ""
    entries.stackup = stackup[len("stackup:"):] if stackup.startswith("stackup:") else ""


def read_entries (layout, cellname=""):
    """Read what a GDSII file says about its model. Nothing is printed, and nothing is changed.

    Args:
        layout (string or gdstk.Library): file name, or a library that was read with gdstk
        cellname (string, optional): the cell, default is the design cell, as for gds_reader.read_gds()

    Returns:
        LayoutEntries: .sealed is True for an export whose entries can be used. Otherwise, .ports has the port settings
        of the shapes (none, if they were drawn without the plug-in), numbered in the order of the layers.
    """
    library = layout if isinstance(layout, gdstk.Library) else gdstk.read_gds(layout)
    cell = select_design_cell(library, cellname)
    present = library.layers_and_datatypes()
    entries = LayoutEntries(cell=cell.name)

    regions = []
    if REGION_LAYER in present:
        to_um = library.unit / 1e-6
        for box in cell.get_polygons(layer=REGION_LAYER[0], datatype=REGION_LAYER[1]):
            texts = _texts(box)
            if texts.get(MODEL_KEY):
                (x1, y1), (x2, y2) = box.bounding_box()
                entries.boxes[texts.get(PIECE_KEY, "")] = tuple(round(value * to_um, 6) for value in (x1, y1, x2, y2))
            regions.append(texts)
    _read_seal(entries, regions)
    if entries.too_new:
        return entries

    shapes = {}         # {layer: [(settings, number)]}
    for layer in PORT_LAYERS:
        if (layer, 0) in present:
            texts = [_texts(shape) for shape in cell.get_polygons(layer=layer, datatype=0)]
            if texts:
                shapes[layer] = [(_port_settings(t.get(SETTINGS_KEY)), _port_number(t.get(NUMBER_KEY))) for t in texts]
    if entries.sealed:
        entries.changed = _changed_ports(shapes)
        if entries.changed:
            entries.sealed, entries.kind, entries.purposes, entries.walls, entries.stackup = False, "", [], [], ""

    for layer, found in shapes.items():
        settings = {own for own, _ in found if own is not None}
        if len(settings) == 1:
            entries.ports.append(_port(len(entries.ports) + 1, layer, settings.pop()))
        else:
            entries.left_out[layer] = "shapes with different port settings" if settings else "no complete port settings"
    return entries


def port_wall_sides (given):
    """The sides with a port wall in the settings that a model script has, None if it has no boundaries"""
    boundary = given.get("Boundaries", given.get("boundary"))
    if boundary is None:
        return None
    values = [boundary] * 6 if isinstance(boundary, str) else boundary
    return [side for side, value in zip(WALL_SIDES, values) if str(value).upper() == "PORTWALL"]


def add_ports (filename, given, cellname, simulation_ports, simulation_port):
    """The ports of an export for a model script, see ports_from_gds() of simulation_setup. given: the settings that the
    script has so far, or None. simulation_ports gets one simulation_port (the class) for each port. Raises ModelError if
    the layout is no export that says what its ports are."""
    given = given or {}
    try:
        entries = read_entries(filename, cellname or given.get("cellname") or "")
    except (OSError, ValueError, RuntimeError) as error:
        raise ModelError(f"The layout {filename} can't be read: {error}", setting="GdsFile") from error
    problem = ""
    if entries.too_new:
        problem = f"It was exported by a newer version of the KLayout plug-in: {entries.too_new}. Update gds2sim."
    elif entries.changed:
        problem = f"It was changed after the export: {entries.changed}. Export the layout again."
    elif not entries.sealed:
        problem = ("It is no export of the KLayout plug-in klayout_em_export, or one of an older version. Export the "
                   "layout again, or write the ports into the script.")
    elif entries.kind != "em":
        problem = f"It is the export for another kind of model ({entries.kind})."
    elif not entries.ports:
        problem = "The export has no ports."
    if problem:
        raise ModelError(f"The ports can't be taken from the layout {filename}. {problem}", setting="GdsFile")

    print(f"Ports of the layout {filename}:")
    for port in entries.ports:
        layers = port["target_layername"] or f"{port['from_layername']} to {port['to_layername']}"
        print(f"  port {port['portnumber']}: layer {port['source_layernum']}, direction {port['direction']}, {layers}, "
              f"{port['port_Z0']:g} ohm" + ("" if port["voltage"] else ", not excited"))
        simulation_ports.add_port(simulation_port(**port))
    print(f"  exported with the GDS datatype{'s' if len(entries.purposes) > 1 else ''} "
          + ", ".join(str(purpose) for purpose in entries.purposes)
          + (f" and the stackup {entries.stackup}" if entries.stackup else ""))

    # the rest of the model is in the script: say where it differs from what the layout was exported for
    walls = port_wall_sides(given)
    if entries.walls and walls is None:
        messages.tell(f"Note: the layout was exported with port walls at {', '.join(entries.walls)}: these sides need "
                      "the boundary 'PORTWALL' in the script.", setting="boundary")
    elif set(entries.walls) - set(walls or []):
        messages.tell(f"WARNING: the layout was exported with port walls at {', '.join(entries.walls)}, but the script "
                      f"has {', '.join(walls) or 'none'}. The ports at such a side need the boundary 'PORTWALL' there.",
                      setting="boundary")
    purposes = given.get("purpose", entries.purposes)
    missing = sorted(set(entries.purposes) - set(purposes if isinstance(purposes, (list, tuple)) else [purposes]))
    if missing:
        messages.tell(f"WARNING: the setting purpose doesn't have all GDS datatypes that the layout was exported with, "
                      f"missing: {', '.join(str(purpose) for purpose in missing)}", setting="purpose")
    stackup = str(given.get("SubstrateFile") or "").replace("\\", "/").split("/")[-1]
    if stackup and entries.stackup and stackup != entries.stackup:
        messages.tell(f"Note: the layout was exported with the stackup {entries.stackup}, and the script uses {stackup}.",
                      setting="SubstrateFile")
    return simulation_ports
