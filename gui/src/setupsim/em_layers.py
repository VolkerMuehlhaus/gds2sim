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
"""The conductors of an EM model with their heights, for the layer menu of the field viewer.

The field files of Palace, Elmer EM and openEMS have no layer names. The model files next to them do:

    Palace      config.json (which mesh, which groups are conductors) and the gmsh mesh (*.msh)
    Elmer EM    physics.sif (which groups are conductors) and the gmsh mesh
    openEMS     sub-<port>/<model>.xml

So this also works for older results, and for models of setupEM and gds2palace, as long as the model files are there.
Metals, vias and resistors are listed, no dielectrics, substrate, ports or outer boundaries. Knows no Qt.
"""

import functools
import glob
import json
import os
import re
import xml.etree.ElementTree as ET

import numpy as np

PALACE, ELMER_EM, OPENEMS = "palace", "elmer_em", "openems"     # the sources of field_viewer.py

# S/m: a volume that conducts better is a metal or via. The silicon in the stackups is far below, metals far above.
CONDUCTOR = 1e4
OUTER_BOUNDARIES = ("Absorbing_boundary", "PEC_boundary", "PMC_boundary")
_LEVELS_UP = 7      # from <model>/output/<name>/paraview/driven/excitation_1/Cycle000001 to <model>
# gmsh element types: number of nodes (lines, triangles, tetrahedra, ... of first and second order, and points)
_NODES = {1: 2, 2: 3, 3: 4, 4: 4, 5: 8, 6: 6, 7: 5, 8: 3, 9: 6, 10: 9, 11: 10, 15: 1}


def conductor_ranges(source, result_file):
    """[(layer name, zmin, zmax)] in um from the top down, for the model that this field file is from. [] if its model
    files are not there or can't be read."""
    read = {PALACE: _palace, ELMER_EM: _elmer, OPENEMS: _openems}.get(source)
    if read is None or not result_file:
        return []
    folder = os.path.dirname(os.path.abspath(result_file))
    for _ in range(_LEVELS_UP + 1):
        found = read(folder, os.path.abspath(result_file))
        if found is not None:
            return sorted(set(found), key=lambda r: (-r[2], -r[1], r[0]))
        folder = os.path.dirname(folder)
    return []


def conductivities(source, result_file):
    """{body number: conductivity in S/m} of the model that this field file is from: one value, or three for x, y, z
    (a via array). Bodies that don't conduct are left out. {} if the model files are not there, or for a simulator
    whose field files don't have the body number of each cell (only Palace has it)."""
    if source != PALACE or not result_file:
        return {}
    folder = os.path.dirname(os.path.abspath(result_file))
    for _ in range(_LEVELS_UP + 1):
        found = _palace_config(folder, os.path.abspath(result_file))
        if found is not None:
            values = {}
            for material in found[0].get("Domains", {}).get("Materials", []):
                value = material.get("Conductivity", 0.0)
                if np.max(value) > 0:
                    values.update({int(body): value for body in material.get("Attributes", [])})
            return values
        folder = os.path.dirname(folder)
    return {}


# ------------------------------------------------------------------------------------------------------ Palace, Elmer EM

def _palace_config(folder, result_file):
    """(config, mesh file) of the model in this folder that the result file is from, None if there is none."""
    for path in sorted(glob.glob(os.path.join(folder, "config*.json"))):
        try:
            with open(path, encoding="utf-8") as f:
                config = json.load(f)
            mesh = os.path.join(folder, config["Model"]["Mesh"])
            output = os.path.abspath(os.path.join(folder, config["Problem"]["Output"]))
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if not os.path.isfile(mesh) or not result_file.startswith(output + os.sep):
            continue        # the mesh of another model, or of a calibration line
        return config, mesh
    return None


def _palace(folder, result_file):
    """None if this is not the folder of the model."""
    found = _palace_config(folder, result_file)
    if found is None:
        return None
    config, mesh = found
    volumes, surfaces = set(), set()
    for material in config.get("Domains", {}).get("Materials", []):
        if np.max(material.get("Conductivity", 0.0)) >= CONDUCTOR:
            volumes.update(material["Attributes"])
    boundaries = config.get("Boundaries", {})
    for kind in ("Conductivity", "RationalImpedance", "Impedance"):     # RationalImpedance: conductor model 'hybrid'
        for entry in boundaries.get(kind, []):
            surfaces.update(entry.get("Attributes", []))
    surfaces.update(boundaries.get("PEC", {}).get("Attributes", []))
    return _from_mesh(mesh, lambda dim, tag, name: tag in (volumes if dim == 3 else surfaces))
def _elmer(folder, result_file):
    path = os.path.join(folder, "physics.sif")
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8", errors="replace") as f:
        text = f.read()
    blocks = {"Material": {}, "Body": {}, "Boundary Condition": {}}
    for kind, number, block in re.findall(r"^\s*(Material|Body|Boundary Condition) (\d+)\n(.*?)^\s*End\s*$", text,
                                          re.MULTILINE | re.DOTALL):
        blocks[kind][number] = block

    def value(block, key):
        found = re.search(rf"^\s*{key}\s*=\s*(?:String |Integer |Real )?\s*\"?([^\"\n]*)", block, re.MULTILINE | re.IGNORECASE)
        return found[1].strip() if found else ""
    conducts = {number for number, block in blocks["Material"].items()
                if float(value(block, "electric conductivity") or 0) >= CONDUCTOR}
    volumes = {value(block, "Name") for block in blocks["Body"].values() if value(block, "material") in conducts}
    surfaces = {value(block, "Name") for block in blocks["Boundary Condition"].values()
                if "Layer Electric Conductivity" in block or "E re {e}" in block}
    meshes = sorted(glob.glob(os.path.join(folder, "*.msh")))
    name = os.path.basename(folder)
    own = [mesh for mesh in meshes if os.path.basename(mesh) == re.sub("_data$", "", name) + ".msh"] or meshes
    if len(own) != 1:
        return []
    return _from_mesh(own[0], lambda dim, tag, group: group in (volumes if dim == 3 else surfaces))


def _from_mesh(path, is_conductor):
    """The heights of the groups for which is_conductor(dimension, tag, name) is true."""
    found = []
    for (dim, tag), (name, zmin, zmax) in _groups(path, os.path.getmtime(path)).items():
        if dim >= 2 and name not in OUTER_BOUNDARIES and is_conductor(dim, tag, name):
            if dim == 2 and zmax > zmin:
                # TopMetal1_2: the surface of the second piece of TopMetal1. TopMetal1_width_3.5: hybrid conductor model
                name = re.sub(r"(_width_[\d.e+-]+|_\d+)$", "", name)
            found.append((name, zmin, zmax))
    return found


@functools.lru_cache(maxsize=4)
def _groups(path, _changed):
    """{(dimension, tag): (name, zmin, zmax)} of the named groups in a gmsh mesh, file format 2.2 as text (what
    gds2sim and gds2palace write; {} for another format)."""
    with open(path, "rb") as f:
        data = f.read()

    def section(name):
        start = data.index(b"$" + name) + len(name) + 1
        return data[start:data.index(b"$End" + name, start)]
    if not section(b"MeshFormat").split()[:2] == [b"2.2", b"0"]:
        return {}
    names = {(int(dim), int(tag)): name.decode() for dim, tag, name
             in re.findall(rb'^(\d+) (\d+) "(.*?)"', section(b"PhysicalNames"), re.MULTILINE)}
    nodes = np.fromstring(section(b"Nodes"), sep=" ")[1:].reshape(-1, 4)
    z = np.empty(int(nodes[:, 0].max()) + 1)
    z[nodes[:, 0].astype(np.int64)] = nodes[:, 3]
    numbers = np.fromstring(section(b"Elements"), sep=" ", dtype=np.int64)[1:]
    ranges = {}
    at = 0
    while at < len(numbers):
        # a row: number, type, count of tags, tags (the first is the group), nodes. Rows of one type follow each other
        kind, tags = int(numbers[at + 1]), int(numbers[at + 2])
        width = 3 + tags + _NODES[kind]
        rows = numbers[at:at + (len(numbers) - at) // width * width].reshape(-1, width)
        other = (rows[:, 1] != kind) | (rows[:, 2] != tags)
        if other.any():
            rows = rows[:int(other.argmax())]
        at += rows.size
        dim = 3 if kind in (4, 5, 6, 7, 11) else 2 if kind in (2, 3, 9, 10) else 1
        if dim == 1 or not tags:
            continue
        heights = z[rows[:, 3 + tags:]]
        low, high = heights.min(axis=1), heights.max(axis=1)
        for tag in np.unique(rows[:, 3]):
            in_group = rows[:, 3] == tag
            lo, hi = float(low[in_group].min()), float(high[in_group].max())
            before = ranges.get((dim, int(tag)), (lo, hi))
            ranges[(dim, int(tag))] = (min(lo, before[0]), max(hi, before[1]))
    return {key: (names[key], *heights) for key, heights in ranges.items() if key in names}


# -------------------------------------------------------------------------------------------------------------- openEMS

def _openems(folder, result_file):
    files = sorted(glob.glob(os.path.join(folder, "sub-*", "*.xml")))
    if not files:
        return None
    for path in files:
        properties = ET.parse(path).getroot().find(".//ContinuousStructure/Properties")
        if properties is None:
            continue
        found = []
        for entry in properties:
            if entry.tag == "Material":
                values = entry.find("Property")
                kappa = values.get("Kappa", "0") if values is not None else "0"
                if max(float(k) for k in kappa.split(",")) < CONDUCTOR:
                    continue
            elif entry.tag not in ("Metal", "ConductingSheet"):
                continue
            # each shape on its own: layers of the same material are one entry in the file
            for shape in entry.iter():
                heights = _shape_heights(shape)
                if heights:
                    found.append((_openems_layer(entry.get("Name", ""), entry.tag), *heights))
        return found
    return []


def _shape_heights(shape):
    if shape.tag in ("Polygon", "LinPoly") and shape.get("NormDir", "2") == "2":
        low = float(shape.get("Elevation", 0))
        return tuple(sorted((low, low + float(shape.get("Length", 0)))))
    if shape.tag == "Box" and shape.find("P1") is not None:
        return tuple(sorted(float(shape.find(corner).get("Z")) for corner in ("P1", "P2")))
    return None


def _openems_layer(name, kind):
    """The layer for the name in the model file: sheets are named <layer>_<material>, and most of their materials have
    the name of the layer (RSIL_RSIL), or are PEC."""
    if kind == "Material":
        return name
    half = len(name) // 2
    if name[half:half + 1] == "_" and name[:half] == name[half + 1:]:
        return name[:half]
    return name[:-len("_PEC")] if name.endswith("_PEC") else name
