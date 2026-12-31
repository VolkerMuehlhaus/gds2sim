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
"""The mesh of a MoM 2.5D model as a file for gmsh, for the preview.

The solver meshes the conductors itself. runner.py, in the Python environment of mom25d, writes what it made as
plain data (the mesh record: runner.mesh_data()), and this module, in the Python of gds2sim, makes a mesh file of
it that gmsh shows: no mom25d and no gmsh are loaded here.

What the file has, in um:

    the cells of each sheet of a metal, at the height of the sheet. The solver replaces a metal by several sheets
    of current above each other, and solves quadrilaterals: two triangles of one cell are one quadrilateral here
    the vertical currents as lines: vias, ports between two metals, and the joints between the sheets of a metal
    the two lines of a port within a layer, from the model file

Each of them is a group with a name (Tools > Visibility in gmsh): "<metal>, sheet 1 of 4", the name of a via layer,
"<metal>, joints of its sheets", "Port 1".
"""

import json
import os

from ...core.messages import ModelError

FORMAT = 1          # of the mesh record, MESH_FORMAT in runner.py
UM = 1e6
LINE, TRIANGLE, QUADRILATERAL = 1, 2, 3     # element types of the MSH format
GROUND = "GROUND"

# how gmsh shows the file: filled cells with their edges, lines that can be seen, and one colour for each conductor
# of a metal, the same on all its sheets (ColorCarousel 1: by entity). The solver makes the sheets wider than the
# metal, so two conductors with a narrow gap can touch in the picture: in one colour they would look like one
VIEW = {"Mesh.SurfaceFaces": 1, "Mesh.SurfaceEdges": 1, "Mesh.ColorCarousel": 1, "Mesh.Lines": 1, "Mesh.LineWidth": 2,
        "General.Axes": 0}
COLOURS = 20        # of gmsh: an entity has the colour of its number modulo this


def read (path):
    """The mesh record that the runner wrote.

    Raises ModelError for a file that is not one.
    """
    try:
        with open(path, encoding="utf-8") as f:
            record = json.load(f)
        if record["format"] != FORMAT:
            raise ValueError(f"format {record['format']!r}, this version reads {FORMAT}")
        for name in ("points", "sheets", "barrels"):
            if not isinstance(record[name], list):
                raise ValueError(f"no list of {name}")
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise ModelError(f"{path} is not a mesh of a MoM 2.5D model that this version can read "
                         f"({type(error).__name__}: {error}).") from error
    return record


def cells (sheet):
    """The cells of a sheet as lists of point numbers: four for the two triangles of one cell that share a side, in
    the order around the quadrilateral, else the three of a triangle."""
    of_cell = {}
    for triangle, cell in zip(sheet["triangles"], sheet["cells"]):
        of_cell.setdefault(cell, []).append(triangle)
    found = []
    for triangles in of_cell.values():
        joined = _joined(*triangles) if len(triangles) == 2 else None
        found.extend([joined] if joined else triangles)
    return found


def _joined (first, second):
    shared = [point for point in first if point in second]
    other = [point for point in second if point not in first]
    if len(shared) != 2 or len(other) != 1:
        return None
    start = next(k for k, point in enumerate(first) if point not in shared)
    return [first[start], first[(start + 1) % 3], other[0], first[(start + 2) % 3]]


def conductors (sheet):
    """For each point that a triangle of the sheet uses: the number of its conductor in the sheet, from 1, in the
    order of the triangles. A conductor is what is connected through the cells; cells that only lie on top of each
    other are not. The sheets of a metal are copies of one mesh, so a conductor has the same number on all of them."""
    root = {}

    def find (point):
        while root.setdefault(point, point) != point:
            root[point] = root[root[point]]
            point = root[point]
        return point

    for triangle in sheet["triangles"]:
        for point in triangle[1:]:
            root[find(point)] = find(triangle[0])
    numbers = {}
    return {point: numbers.setdefault(find(point), len(numbers) + 1) for point in list(root)}


def sheet_name (sheet):
    return sheet["metal"] if sheet["of"] == 1 else f"{sheet['metal']}, sheet {sheet['sheet']} of {sheet['of']}"


def describe (record, model=None):
    """Points and elements of the picture.

    Args:
        record: from read()
        model: the data of the model file, for the names of the via layers and the lines of the ports within a
            layer. Without it, vias have the names of their two metals, and those ports are not shown.

    Returns:
        points [(x, y, z), ...] in um, and groups [(name, element type, [point numbers of each element], conductor)],
        the sheets from bottom to top first. A sheet has a group for each of its conductors and kind of element, all
        with the name of the sheet. conductor is (metal, number of the conductor in it, from 1), and None for lines
    """
    model = model or {}
    points, groups = [], []
    try:
        number = {}     # of a point of the record here. A point that no cell uses is left out
        for sheet in record["sheets"]:
            z = sheet["z"] * UM
            conductor_of, found = conductors(sheet), {}
            for cell in cells(sheet):
                for point in cell:
                    if point not in number:
                        number[point] = len(points)
                        points.append((record["points"][point][0] * UM, record["points"][point][1] * UM, z))
                kind = QUADRILATERAL if len(cell) == 4 else TRIANGLE
                found.setdefault((conductor_of[cell[0]], -kind), []).append([number[point] for point in cell])
            for (conductor, kind), elements in sorted(found.items()):       # quadrilaterals first
                groups.append((sheet_name(sheet), -kind, elements, (sheet["metal"], conductor)))

        lines = {}      # name of a group: its lines

        def add_line (name, start, end):
            lines.setdefault(name, []).append([len(points), len(points) + 1])
            points.extend([start, end])

        via_layers = {(via["lower"], via["upper"]): via["name"] for via in model.get("vias", [])}
        port_of = {barrel: name for name, barrels in (record.get("ports") or {}).items() for barrel in barrels}
        for count, barrel in enumerate(record["barrels"]):
            lower, upper = barrel["lower"], barrel["upper"]
            if count in port_of:
                name = _port_name(port_of[count])
            elif lower == upper:
                name = f"{upper}, joints of its sheets"
            else:
                name = via_layers.get((lower, upper), f"Vertical current, {lower} to {upper}")
            x, y = barrel["x"] * UM, barrel["y"] * UM
            add_line(name, (x, y, barrel["z_lower"] * UM), (x, y, barrel["z_upper"] * UM))

        top = {}        # of each metal: the height of its highest sheet
        for sheet in record["sheets"]:
            top[sheet["metal"]] = max(top.get(sheet["metal"], sheet["z"]), sheet["z"])
        for port in model.get("ports", []):
            if port.get("minus_line") is None or port["plus"] not in top:
                continue        # between two metals: its barrels are in the record
            z = top[port["plus"]] * UM
            for line in (port["line"], port["minus_line"]):
                add_line(f"Port {port['number']}", *[(x * UM, y * UM, z) for x, y in line])
    except (KeyError, IndexError, TypeError, ValueError) as error:
        raise ModelError("The mesh of the MoM 2.5D model is not what this version reads "
                         f"({type(error).__name__}: {error}).") from error
    groups.extend((name, LINE, elements, None) for name, elements in lines.items())
    return points, groups


def _port_name (name):
    """"P1" of the solver's model is port 1 of the designer's."""
    return f"Port {name[1:]}" if name[:1] == "P" and name[1:].isdigit() else f"Port {name}"


def write (record, path, model=None):
    """Write the mesh as a file for gmsh (MSH 2.2, text).

    Returns:
        the names of the groups in the file
    """
    points, groups = describe(record, model)
    tags = {}       # one group for each name, also when it has triangles and quadrilaterals
    entities = {}   # (name, conductor): the number of its entity, which gmsh colours by
    colours = {}    # conductor of a metal: its colour, the same on all sheets of the metal
    used = {}       # colour: how many entities have it
    for name, kind, _, conductor in groups:
        tags.setdefault(name, (1 if kind == LINE else 2, len(tags) + 1))
        if (name, conductor) in entities:
            continue
        if kind == LINE:
            entities[name, conductor] = tags[name][1]
        else:
            colour = colours.setdefault(conductor, len(colours) % COLOURS + 1)
            entities[name, conductor] = colour + COLOURS * used.get(colour, 0)
            used[colour] = used.get(colour, 0) + 1
    out = ["$MeshFormat", "2.2 0 8", "$EndMeshFormat", "$PhysicalNames", str(len(tags))]
    out += [f'{dimension} {tag} "{name}"' for name, (dimension, tag) in tags.items()]
    out += ["$EndPhysicalNames", "$Nodes", str(len(points))]
    out += [f"{count} {x:.9g} {y:.9g} {z:.9g}" for count, (x, y, z) in enumerate(points, 1)]
    out += ["$EndNodes", "$Elements", str(sum(len(group[2]) for group in groups))]
    count = 0
    for name, kind, elements, conductor in groups:
        tag, entity = tags[name][1], entities[name, conductor]
        for element in elements:
            count += 1
            out.append(f"{count} {kind} 2 {tag} {entity} " + " ".join(str(point + 1) for point in element))
    out.append("$EndElements")
    with open(path + ".new", "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out) + "\n")
    os.replace(path + ".new", path)
    return list(tags)


def view_arguments ():
    """The command line arguments of gmsh for VIEW."""
    arguments = []
    for name, value in VIEW.items():
        arguments += ["-setnumber", name, str(value)]
    return arguments
