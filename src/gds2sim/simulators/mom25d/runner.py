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

mom25d changes fast, and environment.py installs its newest release. What this file uses of it is listed in CALLS and
checked before the model is built, so that a change there gives one clear message and no wrong result. What it reads
besides (MESH, the names below) can be missing: then only the preview or that check is left out.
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

# What the check of narrow gaps reads of mom25d, again promised to nobody. Without it that part of the check is left out
JOINED_GAP = "SMALLEST_GAP"     # of the module of the structure: narrower gaps within one metal are closed, in um
GRID = 0.01                     # um: a gap this little below the metal thickness is as wide as the metal is thick.
                                # The corners of oblique edges lie on the layout grid: a gap drawn as 3 um is 2.998
# Thin films. Up to 0.3.0, mom25d gave too little capacitance for two metals with a thin film between them, on every mesh
# (RF MIM capacitor of SG13G2, 0.024 um: 11 to 35 % by the mesh), so it doesn't get such a model. From 0.3.1 on, each
# metal has the outline of the other one in its mesh, but only for a film below FILM_LIMIT x the inner cell size
FILMS_FROM = (0, 3, 1)          # the first release that solves thin films
SHARED_CELLS = "FILM_GAP"       # of the module of the structure, in the 0.3.0 that gds2sim 0.1.0b13 installed: it
                                # solves thin films too, up to 0.5 um whatever the cell size is
THIN_FILM = 0.2                 # um: two metals closer than this are a thin film
FILM_LIMIT = "FILM"             # of the module of the structure, from 0.3.1 on
FILM_TOLD_TO = 0.5              # um: thicker films above the limit are not named
PLANE_SETTING = "Layers with ground planes"     # what setupSim calls settings['ground_plane_layers']; a test compares
EDGE_CELLS_FROM = 1.3           # um: mom25d gives a narrower conductor no edge cells, whatever the mesh size. The one
                                # number of mom25d that is copied here (it has no name there); a test with the solver
                                # checks it

REFUSED, OTHER_INTERFACE = 2, 3


class Refused (Exception):
    """The model can't be solved, with the text for the designer."""


class OtherInterface (Exception):
    """This mom25d is not the one that this file was written for, with the text for the designer."""


def say (text):
    print(text, flush=True)


# ------------------------------------------------------------------------------------------------ what is installed

def installed ():
    """What identifies the mom25d of this environment: version, and release or commit where that can be told.

    "release" is the tag that it was installed from, as environment.py does (.../archive/refs/tags/v0.3.1.zip). It
    counts before the version, which the author could forget to change for a release."""
    from importlib import metadata
    found = {"version": "", "release": "", "commit": "", "source": ""}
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
        # installed from the archive of a commit, as gds2sim did up to 0.1.0b13: .../archive/<commit>.zip
        archive = re.search(r"/archive/([0-9a-f]{40})\.(?:zip|tar\.gz)$", found["source"])
        found["commit"] = archive.group(1) if archive else ""
    release = re.search(r"/archive/refs/tags/([^/]+)\.(?:zip|tar\.gz)$", found["source"])
    found["release"] = release.group(1) if release else ""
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
    refuse_thin_films(skeleton, data, version["release"] or version["version"])
    return data, skeleton, version


def thin_films (data):
    """The metals of a model file that are closer than THIN_FILM in height: (lower, upper, distance in um) each."""
    metals = sorted((metal for metal in data["metals"] if metal["polygons"]), key=lambda metal: metal["z"])
    found = []
    for lower, upper in zip(metals, metals[1:]):
        distance = (upper["z"] - lower["z"] - lower["thickness"]) * 1e6
        if distance < THIN_FILM:
            found.append((lower["name"], upper["name"], distance))
    return found


def solves_thin_films (module, release):
    """Whether this mom25d does: by what its module of the structure has, else by its number."""
    if hasattr(module, SHARED_CELLS) or hasattr(module, FILM_LIMIT):
        return True
    number = re.match(r"v?(\d+(?:\.\d+)*)", release or "")
    return bool(number) and tuple(int(part) for part in number.group(1).split(".")) >= FILMS_FROM


def refuse_thin_films (skeleton, data, release=""):
    """Raises Refused for a model with a thin film, if this mom25d can't solve it."""
    if solves_thin_films(sys.modules.get(getattr(skeleton.Structure, "__module__", None)), release):
        return
    for lower, upper, distance in thin_films(data):
        raise Refused(f"The layers {lower} and {upper} are only {distance:.3g} um apart in height: a thin film "
                      "between two metals, as in a MIM capacitor. The mom25d of this computer gives too little "
                      "capacitance for such a film, its newest release does not: setupSim installs it (Simulator > "
                      "Check MoM 2.5D Installation), or "
                      "`python -m gds2sim.simulators.mom25d.environment --install`.")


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
            told = _tell(raised, caught)
            tell_notes(structure, mesh, data, caught)
            say(f"Solving {frequencies.size} frequencies from {frequencies[0] / 1e9:g} to {frequencies[-1] / 1e9:g} GHz")
            result = structure.sweep(freqs=frequencies, accuracy=solve["accuracy"], mesh=mesh, **options)
            done = time.perf_counter()
            _tell(raised, caught, told)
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
    tell_notes(structure, mesh, data, caught)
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


# ------------------------------------------------------------------------------ gaps that the solver can't keep

def narrowest_gap (polygons, limit, port_gaps=()):
    """The narrowest gap of a metal layer between two edges that face each other, if it is not wider than `limit`:
    (width, x, y of its middle), in the unit of the polygons, else None. Between two conductors and within one (the
    turns of a coil, a slot). Edges that meet at a corner are no gap, and neither are shapes that touch: the numbers
    of their common edge can differ in the last digit.

    polygons: [{"outer": [[x, y], ...], "holes": [[[x, y], ...], ...]}, ...], as a metal has them in the model file.
    port_gaps: [(line, minus_line), ...] of the ports within this layer. The gap that such a port bridges is meant.
    """
    import numpy as np
    import shapely
    from shapely.geometry import Polygon
    from shapely.geometry.polygon import orient
    from shapely.ops import unary_union

    shape = unary_union([Polygon(polygon["outer"], polygon["holes"]).buffer(0) for polygon in polygons])
    starts, ring, place, size = [], [], [], []
    for part in getattr(shape, "geoms", [shape]):
        if part.geom_type != "Polygon" or part.is_empty:
            continue
        part = orient(part, 1.0)        # the metal is on the left of every ring
        for line in (part.exterior, *part.interiors):
            xy = np.asarray(line.coords)[:-1, :2]
            starts.append(xy)
            ring.append(np.full(len(xy), len(size)))
            place.append(np.arange(len(xy)))
            size.append(len(xy))
    if not size:
        return None
    ends = np.concatenate([np.roll(xy, -1, axis=0) for xy in starts])
    starts, ring, place, size = np.concatenate(starts), np.concatenate(ring), np.concatenate(place), np.asarray(size)
    along = ends - starts
    with np.errstate(invalid="ignore", divide="ignore"):
        outward = np.c_[along[:, 1], -along[:, 0]] / np.hypot(along[:, 0], along[:, 1])[:, None]
    edges = shapely.linestrings(np.stack([starts, ends], axis=1))
    first, second = shapely.STRtree(edges).query(edges, predicate="dwithin", distance=limit)
    apart = np.abs(place[first] - place[second])
    meet = (ring[first] == ring[second]) & ((apart <= 1) | (apart == size[ring[first]] - 1))
    with np.errstate(invalid="ignore"):
        facing = np.einsum("ij,ij->i", outward[first], outward[second]) < -0.5
    pick = (first < second) & ~meet & facing
    first, second = first[pick], second[pick]
    if not first.size:
        return None
    across = shapely.get_coordinates(shapely.shortest_line(edges[first], edges[second])).reshape(-1, 2, 2)
    step = across[:, 1] - across[:, 0]
    width = np.hypot(step[:, 0], step[:, 1])
    # across a gap each edge looks at the other one; across a narrow conductor they look away
    is_gap = (width > 1e-6 * limit) & (np.einsum("ij,ij->i", outward[first], step) > 0) \
        & (np.einsum("ij,ij->i", outward[second], step) < 0)
    middle = across.mean(axis=1)
    for line, minus_line in port_gaps:
        bridged = shapely.MultiPoint([*line, *minus_line]).convex_hull.buffer(1e-6 * limit)
        is_gap &= ~shapely.contains_xy(bridged, middle[:, 0], middle[:, 1])
    if not is_gap.any():
        return None
    found = np.flatnonzero(is_gap)[np.argmin(width[is_gap])]
    return float(width[found]), float(middle[found, 0]), float(middle[found, 1])


def covered (mesh, sheets, x, y):
    """Whether a cell of one of these sheets lies at a place (in the unit of the mesh) or touches it."""
    import numpy as np
    names = [str(name) for name in mesh.layer_names]
    own = np.isin(np.asarray(mesh.tri_layer, int), [names.index(sheet) for sheet in sheets if sheet in names])
    corners = np.asarray(mesh.nodes, float)[np.asarray(mesh.tris, int)[own]] - (x, y)
    parts = [a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]
             for a, b in ((corners[:, k], corners[:, (k + 1) % 3]) for k in range(3))]
    whole = sum(parts)
    with np.errstate(invalid="ignore", divide="ignore"):
        return bool(np.any(np.min([part / whole for part in parts], axis=0) >= -1e-6)) if len(whole) else False


def gap_notes (structure, mesh, data):
    """Lines for the log about the narrowest gap of each metal, if the solver can't keep it as it is drawn:

    - mom25d closes gaps below a limit: the two sides are one conductor then
    - it makes the sheets of a metal wider than the metal (for the field at its side walls). Up to 0.3.0, the sheets
      of the two sides overlap across a narrow gap: still two conductors, but with no gap between them. Seen in the
      mesh, so that the rule of mom25d is not copied
    - with a gap below half the thickness the capacitance across it comes out too small, from 0.3.1 on (the finger
      capacitor of setupSim's examples: 17 fF, with Palace 26 fF; smaller cells change nothing)
    - for a gap that is narrower than the metal is thick, its documentation names a lower accuracy
    """
    module = sys.modules.get(type(structure).__module__)
    try:
        joined = float(getattr(module, JOINED_GAP))
    except (AttributeError, TypeError, ValueError):
        joined = 0.0
    notes = []
    for metal in data["metals"]:
        name, thick = metal["name"], metal["thickness"] * 1e6
        limit = max(thick, joined)
        if not metal["polygons"] or limit <= 0:
            continue
        ports = [[[(x * 1e6, y * 1e6) for x, y in line] for line in (port["line"], port["minus_line"])]
                 for port in data["ports"] if port["minus_line"] is not None and port["plus"] == name]
        found = narrowest_gap([{"outer": [[x * 1e6, y * 1e6] for x, y in polygon["outer"]],
                                "holes": [[[x * 1e6, y * 1e6] for x, y in hole] for hole in polygon["holes"]]}
                               for polygon in metal["polygons"]], limit, ports)
        if found is None:
            continue
        gap, x, y = found
        where = f"{name}: a gap of {gap:.3g} um at ({x:.2f}, {y:.2f}) um"
        if gap < joined * (1 - 1e-6):
            notes.append(f"WARNING: {where} is closed by the solver, which joins metal that is closer than "
                         f"{joined:g} um: the two sides are connected in the model.")
        elif covered(mesh, [str(sheet) for sheet in getattr(structure.metals[name], MESH_SHEETS[0])],
                     x * 1e-6, y * 1e-6):
            notes.append(f"WARNING: {where} is too narrow for the mom25d of this computer. It makes the sheets of a "
                         "metal wider than the metal, so the two sides overlap. They are not connected, but the "
                         "coupling across the gap is not reliable.")
        elif gap < thick / 2:
            notes.append(f"WARNING: {where} is less than half as wide as the metal is thick ({thick:.3g} um). This "
                         "solver gives too little capacitance across such a gap, also with smaller cells. Use another "
                         "simulator for finger capacitors.")
        elif gap < thick - GRID:
            notes.append(f"Note: {where} is narrower than the metal is thick ({thick:.3g} um). The documentation "
                         "of the solver says that the coupling across such a gap is less accurate.")
    return notes


def film_notes (structure, data):
    """A line for the log for two metals that lie on top of each other with a film between them that this mom25d
    takes for a thick one: the capacitance between them comes out too small then, without a word from mom25d.

    Its limit is FILM_LIMIT x the inner cell size. Nothing is told for a mom25d without that limit."""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    try:
        share = float(getattr(sys.modules.get(type(structure).__module__), FILM_LIMIT))
    except (AttributeError, TypeError, ValueError):
        return []
    cell = data["solve"]["cell"] * 1e6
    metals = sorted((metal for metal in data["metals"] if metal["polygons"]), key=lambda metal: metal["z"])
    shapes = {}

    def shape (metal):
        if metal["name"] not in shapes:
            shapes[metal["name"]] = unary_union([Polygon(polygon["outer"], polygon["holes"]).buffer(0)
                                                 for polygon in metal["polygons"]])
        return shapes[metal["name"]]

    notes = []
    for number, lower in enumerate(metals):
        for upper in metals[number + 1:]:
            film = upper["z"] - lower["z"] - lower["thickness"]
            if not share * cell <= film * 1e6 < FILM_TOLD_TO:
                continue
            # as mom25d does: what is narrower than four times the film is no plate
            if shape(lower).intersection(shape(upper)).buffer(-2 * film).is_empty:
                continue
            notes.append(f"WARNING: {lower['name']} and {upper['name']} lie on top of each other, {film * 1e6:.3g} um "
                         "apart. The capacitance between them can come out too small: this solver handles a thin film "
                         f"between two metals only up to {share * cell:.3g} um with a mesh size between metal edges of "
                         f"{cell:.3g} um. More than {film * 1e6 / share:.3g} um there is enough for this film.")
    return notes


# ------------------------------------------------------------------------- conductors with a single cell across

def single_cells (points, triangles, cells):
    """The cells of one sheet that reach from one side of their conductor to the other: (widths, centres, sides), in
    the unit of the points. Such a cell is a quadrilateral with two opposite sides on the outline of the metal;
    sides: (n, 2, 2) the numbers of the points of these two.

    points: (n, 2). triangles: (m, 3) numbers of points, of this sheet only. cells: (m,) the number of the cell of
    each triangle: the two triangles of a quadrilateral have the same.
    """
    import numpy as np
    points, triangles, cells = np.asarray(points, float), np.asarray(triangles, int), np.asarray(cells, int)
    none = (np.zeros(0), np.zeros((0, 2)), np.zeros((0, 2, 2), int))
    if len(triangles) < 2:
        return none
    count = int(points.shape[0]) + 1

    def key (first, second):
        return np.minimum(first, second) * count + np.maximum(first, second)

    sides = key(triangles, np.roll(triangles, -1, axis=1))          # of each triangle: 0-1, 1-2, 2-0
    values, times = np.unique(sides, return_counts=True)
    outline = values[times == 1]        # a side that only one triangle of the sheet has
    order = np.argsort(cells, kind="stable")
    same = np.flatnonzero(cells[order][1:] == cells[order][:-1])
    first, second = triangles[order[same]], triangles[order[same + 1]]
    # the two triangles of a cell share its diagonal: each has one corner that is not on it
    own_first = (first[:, :, None] != second[:, None, :]).all(axis=2)
    own_second = (second[:, :, None] != first[:, None, :]).all(axis=2)
    whole = (own_first.sum(axis=1) == 1) & (own_second.sum(axis=1) == 1)
    first, second, own_first, own_second = first[whole], second[whole], own_first[whole], own_second[whole]
    if not len(first):
        return none
    tip_first, tip_second = first[own_first], second[own_second]
    ends = first[~own_first].reshape(-1, 2)         # of the diagonal
    widths, pairs = np.full(len(first), np.inf), np.zeros((len(first), 2, 2), int)
    for a, b in ((0, 1), (1, 0)):
        # opposite sides: one from each tip, to the two ends of the diagonal
        one, other = (tip_first, ends[:, a]), (tip_second, ends[:, b])
        both = np.isin(key(*one), outline) & np.isin(key(*other), outline)
        start, along = points[one[0]], points[one[1]] - points[one[0]]
        middle = (points[other[0]] + points[other[1]]) / 2 - start
        with np.errstate(invalid="ignore", divide="ignore"):
            across = np.abs(along[:, 0] * middle[:, 1] - along[:, 1] * middle[:, 0]) / np.hypot(along[:, 0], along[:, 1])
        better = both & (across < widths)
        widths = np.where(better, across, widths)
        pairs[better] = np.stack([np.stack(one, 1), np.stack(other, 1)], 1)[better]
    found = np.isfinite(widths)
    centres = (points[tip_first] + points[tip_second] + points[ends[:, 0]] + points[ends[:, 1]]) / 4
    return widths[found], centres[found], pairs[found]


def single_cell_notes (structure, mesh, data):
    """A line for the log that names the metals with conductors that have a single cell across because the mesh
    size at the edges is too large for them: mom25d gives edge cells to a conductor that is at least two of them wide.

    Read from the mesh, not calculated from the layout: mom25d makes the edge cells smaller at narrow gaps by itself.
    Not told: conductors below EDGE_CELLS_FROM, which a smaller mesh size doesn't change, wide planes, and the cells
    that mom25d adds beside the metal for a port at its edge.
    """
    import numpy as np
    import shapely
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    points = np.asarray(mesh.nodes, float)
    triangles, sheet_of, cell_of = (np.asarray(values, int) for values in (mesh.tris, mesh.tri_layer, mesh.cell))
    names = [str(name) for name in mesh.layer_names]
    edge = data["solve"]["edge_cell"] * 1e6
    found, narrowest = [], None
    for metal in data["metals"]:
        name = metal["name"]
        if metal.get("plane") or not metal["polygons"]:
            continue
        sheets = [str(sheet) for sheet in getattr(structure.metals[name], MESH_SHEETS[0])]
        if not sheets or sheets[0] not in names:
            continue
        own = sheet_of == names.index(sheets[0])        # all sheets of a metal have the same cells
        widths, centres, pairs = single_cells(points, triangles[own], cell_of[own])
        drawn = unary_union([Polygon(polygon["outer"], polygon["holes"]).buffer(0) for polygon in metal["polygons"]])
        # a sheet is wider than the metal, by less where another conductor is close: without what is outside the metal
        outside = shapely.distance(drawn, shapely.points(points[pairs]))        # of each corner. At the end of a line
        widths = (widths - outside.min(axis=2).sum(axis=1)) * 1e6               # one of the two is further out
        told = (widths >= EDGE_CELLS_FROM * (1 - 1e-6)) & (widths < 2 * edge * (1 - 1e-6)) \
            & shapely.contains_xy(drawn, centres[:, 0], centres[:, 1])
        if not told.any():
            continue
        widths, centres = widths[told], centres[told] * 1e6
        x, y = centres[np.argmax(widths)]
        low, high = f"{widths.min():.3g}", f"{widths.max():.3g}"
        found.append(f"{name} {low if low == high else low + ' to ' + high} um wide, e.g. at ({x:.2f}, {y:.2f}) um")
        narrowest = min(widths.min(), narrowest or widths.min())
    if not found:
        return []
    return [f"Note: conductors with a single cell across: {'; '.join(found)}. The current is spread evenly over "
            "their width in the model. The solver gives edge cells to a conductor that is at least two of them wide: "
            f"here with a mesh size at the edges of {narrowest / 2:.3g} um or less (it is {edge:g} um)."]


CHECKS = (("narrow gaps", gap_notes),
          ("thin films", lambda structure, mesh, data: film_notes(structure, data)),
          ("conductors with a single cell across", single_cell_notes))


def tell_notes (structure, mesh, data, caught):
    """Print what the checks of the mesh say and keep it with the warnings of mom25d. They never stop a model."""
    for name, check in CHECKS:
        try:
            notes = check(structure, mesh, data)
        except Exception as error:      # noqa: BLE001  a check that fails must not cost the designer the result
            notes = [f"Note: the check for {name} did not work ({type(error).__name__}: {error})."]
        for note in notes:
            caught.append(note)
            say(note)


def _tell (raised, caught, told=0):
    """Print the warnings of mom25d that are new, in the form that gds2sim reads from a log, and return how many
    are told now. `told`: how many were before; `caught` also has the lines of tell_notes()."""
    for warning in raised[told:]:
        text = " ".join(str(warning.message).split())
        caught.append(text)
        say(f"WARNING: mom25d: {text}")
        if "ground=True" in text:
            layer = re.search(r"metal '([^']+)'", text)
            say("Note: in a model of gds2sim, such a layer is named in settings['ground_plane_layers']"
                + (f", here '{layer.group(1)}'" if layer else "")
                + f" (setupSim: \"{PLANE_SETTING}\", an advanced setting of the Mesh tab).")
    return len(raised)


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
    except MemoryError:
        # seen with 70 000 unknowns on a notebook: one line for the designer in place of a traceback of mom25d
        say("ERROR: the solver ran out of memory with this model. Larger cells make it smaller: the mesh size at the "
            "metal edges, or the one between them.")
        return REFUSED


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
