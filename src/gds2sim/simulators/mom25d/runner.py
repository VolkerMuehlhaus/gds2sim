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
"""Solves a model file with mom25d. The only file of gds2sim that calls mom25d.

    <python of the mom25d environment> runner.py <model file>
    <python of the mom25d environment> runner.py <model file> --mesh <mesh file>    mesh only, for the preview
    <python of the mom25d environment> runner.py --installed      one line of JSON: what is installed there

It runs as a file in the Python environment of mom25d, which is not the one of gds2sim: nothing of gds2sim is
imported here, only the standard library, numpy, shapely and mom25d. run.py starts it.

The model file is the one that the simulator writes (MODEL_FILE in __init__.py): the flat layers of
mesh/planar/layers.py and, under "solve", the mesh sizes and the frequencies. The result is two files next to it:

    <name>.result.npz     freqs (F), S (F, P, P), z0 (P): S refers to z0 of each port; solved (F): not interpolated
    <name>.result.json    mesh numbers, the estimated error, the warnings of mom25d, versions

With --mesh the model is meshed as for a run, but not solved: the mesh file has the cells of the conductors as plain
data (mesh_data() below), for mesh_file.py of gds2sim, which makes the file for the viewer from it.

Exit code 0: solved. 2: mom25d refuses the model, the last line says why. 3: the mom25d of this environment doesn't
have the interface that this file was written for (see CALLS, and MESH for the preview).

mom25d changes fast. What this file uses of it is listed in CALLS and checked before the model is built, so that a
change there gives one clear message and no wrong result. A new mom25d is taken only after the reference models
were solved with it (see doc/architecture).
"""

import inspect
import json
import os
import re
import sys
import time
import warnings

FORMAT = 1          # of the model file that this runner reads
# What is called of mom25d.skeleton, with the arguments that are passed by name
CALLS = {
    "Slab": ("t", "eps_r", "tand", "sigma"),
    "Structure": ("slabs", "bottom"),
    "Structure.add_metal": ("name", "z", "t", "sigma", "sheets", "ground"),
    "Structure.add_via_layer": ("name", "lower", "upper", "sigma"),
    "Structure.add_polygon": ("layer", "polygon"),
    "Structure.add_port": ("name", "plus", "minus", "line", "minus_line", "z_ref"),
    "Structure.mesh": ("edge", "cell", "largest", "aspect"),
    "Structure.sweep": ("freqs", "accuracy", "mesh"),
    "SkeletonSolver": ("threads", "verbose"),       # options of sweep() go to it
}
RESULT = ("freqs", "S", "z0", "solved", "error", "reason")      # attributes of the result of a sweep
GROUND = "GROUND"   # the ideal ground at the bottom in the model file; mom25d calls it "gnd"

# What the preview reads of a mesh of mom25d: attributes, which mom25d promises to nobody. A mom25d that has them
# differently gives no preview, with a message, and solves the model all the same.
MESH_FORMAT = 1     # of the mesh file that --mesh writes
MESH = ("nodes", "tris", "tri_layer", "layer_names", "cell", "vias", "n_unknowns")
MESH_BARREL = ("xy", "drill", "top", "bottom")      # of each entry of vias
MESH_SHEETS = ("levels", "heights")                 # of each metal of the structure: its sheets as the mesh names them

REFUSED, OTHER_INTERFACE = 2, 3


class Refused (Exception):
    """The model can't be solved, with the text for the designer."""


class OtherInterface (Exception):
    """This mom25d is not the one that this file was written for, with the text for the designer."""


def say (text):
    print(text, flush=True)


# ------------------------------------------------------------------------------------------------ what is installed

def installed ():
    """What identifies the mom25d of this environment: version, and the commit where that can be told."""
    from importlib import metadata
    found = {"version": "", "commit": "", "source": ""}
    try:
        distribution = metadata.distribution("mom25d")
    except metadata.PackageNotFoundError:
        return found
    found["version"] = distribution.version
    try:
        origin = json.loads(distribution.read_text("direct_url.json") or "{}")
    except ValueError:
        origin = {}
    found["source"] = origin.get("url", "")
    found["commit"] = (origin.get("vcs_info") or {}).get("commit_id", "")
    if not found["commit"] and found["source"].startswith("file:"):
        found["commit"] = _commit_of_folder(found["source"])
    if not found["commit"]:
        # installed from the archive of a commit, as environment.py does: .../archive/<commit>.zip
        archive = re.search(r"/archive/([0-9a-f]{40})\.(?:zip|tar\.gz)$", found["source"])
        found["commit"] = archive.group(1) if archive else ""
    return found


def report_installed ():
    """For environment.py: one line of JSON with what is installed here, and what is missing to solve a model."""
    found = dict(installed(), python=sys.version.split()[0], problem="", missing=[])
    try:
        from mom25d import skeleton
    except Exception as error:      # also what a package that mom25d needs raises when it doesn't load
        found["problem"] = f"{type(error).__name__}: {error}"
    else:
        found["missing"] = check_interface(skeleton)
    say(json.dumps(found))
    return 0


def _commit_of_folder (url):
    """The commit that a source folder is at, read from its .git folder without git. "" if it can't be told."""
    from urllib.parse import urlparse
    from urllib.request import url2pathname
    folder = url2pathname(urlparse(url).path)
    for _ in range(4):      # the package can be in a folder of the repository
        git = os.path.join(folder, ".git")
        if os.path.isdir(git):
            break
        folder = os.path.dirname(folder)
    else:
        return ""
    try:
        with open(os.path.join(git, "HEAD"), encoding="utf-8") as f:
            head = f.read().strip()
        if not head.startswith("ref:"):
            return head
        name = head[4:].strip()
        path = os.path.join(git, *name.split("/"))
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as f:
                return f.read().strip()
        with open(os.path.join(git, "packed-refs"), encoding="utf-8") as f:
            for line in f:
                if line.strip().endswith(" " + name):
                    return line.split()[0]
    except OSError:
        pass
    return ""


def check_interface (skeleton):
    """Lines that say what of CALLS this mom25d doesn't have. Empty: it fits."""
    missing = []
    for name, arguments in CALLS.items():
        target = skeleton
        try:
            for part in name.split("."):
                target = getattr(target, part)
            known = inspect.signature(target).parameters
        except (AttributeError, TypeError, ValueError):
            missing.append(f"mom25d.skeleton.{name} is not there")
            continue
        for argument in arguments:
            if argument not in known:
                missing.append(f"mom25d.skeleton.{name} has no argument '{argument}'")
    return missing


# ------------------------------------------------------------------------------------------------------- the model

def build (skeleton, data, solve):
    """The Structure of mom25d for the flat layers of a model file."""
    from shapely.geometry import Polygon

    def metal_name (name):
        return "gnd" if name == GROUND else name

    structure = skeleton.Structure(
        slabs=[skeleton.Slab(t=slab["thickness"], eps_r=slab["eps_r"], tand=slab["tand"], sigma=slab["sigma"])
               for slab in data["slabs"]],
        bottom="gnd" if data["bottom"] == "ground" else "air")
    sheets = solve.get("sheets") or {}
    for metal in data["metals"]:
        structure.add_metal(name=metal["name"], z=metal["z"], t=metal["thickness"],
                            sigma=float("inf") if metal["sigma"] is None else metal["sigma"],
                            sheets=sheets.get(metal["name"]), ground=bool(metal["plane"]))
    for via in data["vias"]:
        structure.add_via_layer(name=via["name"], lower=metal_name(via["lower"]), upper=metal_name(via["upper"]),
                                sigma=via["sigma"])
    for layer in data["metals"] + data["vias"]:
        for polygon in layer["polygons"]:
            structure.add_polygon(layer=layer["name"], polygon=Polygon(polygon["outer"], polygon["holes"]))
    for port in sorted(data["ports"], key=lambda port: port["number"]):
        structure.add_port(name=f"P{port['number']}", plus=metal_name(port["plus"]), minus=metal_name(port["minus"]),
                           line=port["line"], minus_line=port["minus_line"], z_ref=port["z0"])
    return structure


def start (path):
    """Read a model file and load mom25d's solver for chips, with the check of its interface.

    Returns:
        the data of the model file, the module mom25d.skeleton, and what installed() says

    Raises Refused, OtherInterface.
    """
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if data.get("format") != FORMAT or "solve" not in data:
        raise Refused(f"{path} is not a model file that this version can read (format {data.get('format')!r}, "
                      f"this runner reads {FORMAT}). Build the model again.")
    try:
        from mom25d import skeleton
    except ImportError as error:
        raise OtherInterface("mom25d's solver for chips could not be loaded in this Python environment "
                             f"({error}).") from error
    version = installed()
    say(f"mom25d {version['version']}" + (f", commit {version['commit'][:10]}" if version["commit"] else ""))
    missing = check_interface(skeleton)
    if missing:
        raise OtherInterface("\n  ".join(["this mom25d does not have the interface that gds2sim was written for:"]
                                         + missing))
    return data, skeleton, version


def make_mesh (skeleton, data):
    """The Structure of a model and its mesh, as a run solves it."""
    solve = data["solve"]
    structure = build(skeleton, data, solve)
    say("Meshing the conductors")
    # a model file of an earlier version doesn't say these two: the defaults of mom25d then
    more = {name: solve[name] for name in ("largest", "aspect") if name in solve}
    return structure, structure.mesh(edge=solve["edge_cell"], cell=solve["cell"], **more)


def mesh_numbers (mesh):
    """Cells and unknowns of a mesh, None for one that this mom25d names differently: numbers for the designer only."""
    found = {}
    for name, value in (("cells", lambda: int(mesh.cell.max()) + 1), ("unknowns", lambda: int(mesh.n_unknowns))):
        try:
            found[name] = value()
        except Exception:
            found[name] = None
    return found


def solve_model (path):
    """Mesh and solve the model of a model file, and write the two result files."""
    import numpy as np

    data, skeleton, version = start(path)
    solve = data["solve"]
    frequencies = np.asarray(solve["frequencies"], float)
    options = {"verbose": True}
    if solve.get("threads"):
        options["threads"] = int(solve["threads"])
    record = {"format": FORMAT, "name": data["name"], "mom25d": version, "python": sys.version.split()[0],
              "numpy": np.__version__, "ports": len(data["ports"]), "frequencies": int(frequencies.size)}
    caught = []
    try:
        with warnings.catch_warnings(record=True) as raised:
            warnings.simplefilter("always")
            started = time.perf_counter()
            structure, mesh = make_mesh(skeleton, data)
            meshed = time.perf_counter()
            record.update(mesh_numbers(mesh))
            say(f"Mesh: {record['cells']} cells, {record['unknowns']} unknowns, {meshed - started:.1f} s")
            _tell(raised, caught)
            say(f"Solving {frequencies.size} frequencies from {frequencies[0] / 1e9:g} to {frequencies[-1] / 1e9:g} GHz")
            result = structure.sweep(freqs=frequencies, accuracy=solve["accuracy"], mesh=mesh, **options)
            done = time.perf_counter()
            _tell(raised, caught)
    except (ValueError, NotImplementedError) as error:
        # mom25d says with these what it can't do with a model
        raise Refused(f"mom25d can't solve this model: {error}") from error
    absent = [name for name in RESULT if not hasattr(result, name)]
    if absent:
        raise OtherInterface(f"the result of this mom25d has no {', '.join(absent)}: not the interface that gds2sim "
                             "was written for.")

    S = np.asarray(result.S)
    z0 = np.asarray(result.z0, float)
    if S.shape != (frequencies.size, len(data["ports"]), len(data["ports"])) or not np.isfinite(S).all():
        raise Refused("mom25d returned no usable S-parameters (wrong size, or values that are not numbers).")
    if z0.ndim == 2:
        if np.ptp(z0, axis=0).max() > 1e-9 * z0.max():
            raise Refused("mom25d returned reference impedances that change with the frequency.")
        z0 = z0[0]
    solved = np.asarray(result.solved if result.solved is not None else np.ones(frequencies.size), bool)
    error = float(np.max(result.error)) if result.error is not None else None
    record.update(seconds_mesh=round(meshed - started, 2), seconds_solve=round(done - meshed, 2),
                  solved=int(solved.sum()), estimated_error=error, accuracy=solve["accuracy"],
                  reason=str(result.reason), warnings=caught)
    base = os.path.splitext(path)[0]
    np.savez(base + ".result.npz", freqs=np.asarray(result.freqs, float), S=S, z0=z0, solved=solved)
    with open(base + ".result.json", "w", encoding="utf-8") as f:
        json.dump(record, f, indent=1)
    say(f"Solved {record['solved']} of {frequencies.size} frequencies, the others are interpolated. Estimated error "
        f"of the S-parameters: {error:.1e} (asked for: {solve['accuracy']:g}), ended by: {record['reason']}. "
        f"{done - meshed:.1f} s")
    return 0


# ------------------------------------------------------------------------------------------- the mesh, for the preview

def mesh_model (path, target):
    """Mesh the model of a model file as a run does, without solving it, and write the mesh file `target`."""
    data, skeleton, version = start(path)
    caught = []
    try:
        with warnings.catch_warnings(record=True) as raised:
            warnings.simplefilter("always")
            started = time.perf_counter()
            structure, mesh = make_mesh(skeleton, data)
            seconds = time.perf_counter() - started
            _tell(raised, caught)
    except (ValueError, NotImplementedError) as error:
        raise Refused(f"mom25d can't mesh this model: {error}") from error
    try:
        record = mesh_data(structure, mesh)
    except (AttributeError, LookupError, TypeError, ValueError) as error:
        raise OtherInterface("the mesh of this mom25d can't be read for the preview "
                             f"({type(error).__name__}: {error}). The model can be solved all the same.") from error
    numbers = mesh_numbers(mesh)
    say(f"Mesh: {numbers['cells']} cells, {numbers['unknowns']} unknowns, {seconds:.1f} s")
    record = {"format": MESH_FORMAT, "name": data["name"], "mom25d": version, **numbers, "seconds": round(seconds, 2),
              "edge_cell": data["solve"]["edge_cell"], "cell": data["solve"]["cell"], "warnings": caught, **record}
    with open(target + ".new", "w", encoding="utf-8") as f:
        json.dump(record, f)
    os.replace(target + ".new", target)
    return 0


def mesh_data (structure, mesh):
    """The cells of a mesh of mom25d as plain data, in m:

        points      [[x, y], ...]. A point belongs to one sheet
        sheets      [{"name", "metal", "sheet", "of", "z", "triangles", "cells"}, ...] from bottom to top. sheet: 1 is
                    the lowest of the `of` sheets of its metal. triangles: three numbers of points each. cells: for
                    each triangle the number of its cell: mom25d solves quadrilaterals, each made of two triangles
        barrels     [{"x", "y", "drill", "upper", "z_upper", "lower", "z_lower"}, ...]: the vertical currents, of
                    vias, of ports between two metals, and those that join the sheets of one metal (upper and lower
                    are the same metal then). lower is GROUND, at height 0, for the ideal ground
        ports       {"P1": [numbers of barrels], ...} for the ports between two metals

    Raises AttributeError, LookupError, TypeError or ValueError for a mesh that is not as MESH says.
    """
    import numpy as np
    points = np.asarray(mesh.nodes, float)
    triangles, sheet_of, cell_of = (np.asarray(values, int) for values in (mesh.tris, mesh.tri_layer, mesh.cell))
    if points.ndim != 2 or points.shape[1] != 2 or triangles.ndim != 2 or triangles.shape[1] != 3 \
            or sheet_of.shape != triangles.shape[:1] or cell_of.shape != triangles.shape[:1] \
            or (triangles.size and not 0 <= triangles.min() <= triangles.max() < len(points)):
        raise ValueError("points and triangles of another form")
    where = {}      # name of a sheet in the mesh: its metal, its place in it, and its height
    for name, metal in structure.metals.items():
        names, heights = list(metal.levels), [float(z) for z in metal.heights]
        if len(names) != len(heights):
            raise ValueError(f"metal {name}: {len(names)} sheets, {len(heights)} heights")
        for number, (sheet, z) in enumerate(zip(names, heights)):
            where[sheet] = (name, number + 1, len(names), z)
    sheets = []
    for number, name in enumerate(mesh.layer_names):
        metal, place, count, z = where[name]
        own = sheet_of == number
        sheets.append({"name": str(name), "metal": metal, "sheet": place, "of": count, "z": z,
                       "triangles": triangles[own].tolist(), "cells": cell_of[own].tolist()})
    sheets.sort(key=lambda sheet: sheet["z"])

    def end (name):
        return (GROUND, 0.0) if name == "gnd" else (where[name][0], where[name][3])

    barrels = []
    for via in mesh.vias:
        (upper, z_upper), (lower, z_lower) = end(via.top), end(via.bottom)
        barrels.append({"x": float(via.xy[0]), "y": float(via.xy[1]), "drill": float(via.drill),
                        "upper": upper, "z_upper": z_upper, "lower": lower, "z_lower": z_lower})
    ports = {}
    try:        # which barrels are a port: nothing depends on it but the name of their group in the picture
        for source in mesh.sources:
            own = sorted({int(mesh.via_segments[segment]["via"]) for segment in source.segments})
            if own and all(0 <= number < len(barrels) for number in own):
                ports[str(source.name)] = own
    except (AttributeError, LookupError, TypeError, ValueError):
        ports = {}
    return {"points": points.tolist(), "sheets": sheets, "barrels": barrels, "ports": ports}


def _tell (raised, caught):
    """Print the warnings of mom25d that are new, in the form that gds2sim reads from a log."""
    for warning in raised[len(caught):]:
        text = " ".join(str(warning.message).split())
        caught.append(text)
        say(f"WARNING: mom25d: {text}")
        if "ground=True" in text:
            say("Note: in a model of gds2sim, such a layer is named in settings['ground_plane_layers'].")


def main (arguments):
    mesh_only = len(arguments) == 3 and arguments[1] == "--mesh"
    if len(arguments) != 1 and not mesh_only:
        print(__doc__)
        return 1
    if arguments[0] == "--installed":
        return report_installed()
    try:
        return mesh_model(arguments[0], arguments[2]) if mesh_only else solve_model(arguments[0])
    except Refused as refusal:
        say(f"ERROR: {refusal}")
        return REFUSED
    except OtherInterface as other:
        say(f"ERROR: {other}")
        return OTHER_INTERFACE


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
