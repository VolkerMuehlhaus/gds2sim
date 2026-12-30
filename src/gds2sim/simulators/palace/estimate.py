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
"""What a Palace model will need: its unknowns from the mesh, and the peak memory from the unknowns.

    estimate(folder)                the Estimate of a model folder, see ../base.py
    memory_gb(unknowns, order)      (typical, upper bound) in GB

Only Python's standard library is used here.
"""

import json
import os
import re

from ...core.messages import ModelError
from ..base import Estimate, amount

# Unknowns (degrees of freedom) of Palace for each tetrahedron of the mesh, by FEM order: (median, lowest, highest)
# of the 163 Palace runs without mesh refinement in the repository of gds2palace on 2026-10-22 (DegreesOfFreedom /
# MeshElements in palace.json). Palace's mesh elements are the tetrahedra of the mesh file. Order 3: two runs.
UNKNOWNS_PER_TETRAHEDRON = {1: (1.350, 1.319, 1.387), 2: (6.775, 6.336, 7.222), 3: (19.875, 19.875, 19.875)}

# Peak memory of Palace, summed over all MPI processes, against the unknowns: (offset in GB, GB per million unknowns)
# for each FEM order. Least-squares fits of 207 runs on one server on 2026-12-05, all with 16 MPI processes and the
# complex coarse solve (the default): the mesh convergence studies, the L6n2 models, the conductor model study and
# four models with mesh refinement, up to 4.5 million unknowns at order 2 and 11 million at order 3.
# - typical: Palace 0.20, the version of the container that the set-up installs (114 runs at order 2, within 0.86 to
#   1.19 of the fit);
# - upper bound: Palace 0.19, the version of the pip package palace-solver (the set-up without sudo). For the same
#   model and mesh, 0.19 needs about 1.6 times the memory of 0.20 (0.20/0.19 = 0.63 in 56 pairs at order 2, 0.48 at
#   order 1). Its slope is the largest measured ratio, so no run of 0.19 or 0.20 lies above it.
# Order 1 and 3 come from few runs (6 and 4 per version, one model family each; order 1 only up to 0.35 million
# unknowns). Without the complex coarse solve the same numbers are used: earlier runs never needed more memory with
# it off (order 2: 1.0 to 1.6 times less).
MEMORY_TYPICAL = {1: (1.2, 16.3), 2: (0.7, 8.9), 3: (1.2, 4.7)}
MEMORY_UPPER = {1: (1.8, 43.3), 2: (1.6, 15.0), 3: (2.0, 6.9)}

BASIS_UNKNOWNS = ("Unknowns: tetrahedra of the mesh x {factor:g} for order {order} ({low:g} to {high:g} in 163 Palace "
                  "runs of gds2palace without mesh refinement).")
BASIS_MEMORY = ("Memory: peak of all Palace processes together, fitted to 207 runs with 16 processes on one server. "
                "Typical: Palace 0.20, the version that the set-up installs. Upper bound: Palace 0.19, the pip package "
                "palace-solver, which needs about 1.6 times as much. Fewer processes usually need somewhat less.")
NO_TIME = ("There is no run time estimate for Palace: it depends on how many frequencies the adaptive sweep solves, on "
           "the number of ports, and on the computer.")


def memory_gb (unknowns, order=2):
    """(typical, upper bound) of the peak memory of Palace in GB, for a number of unknowns at FEM order 1, 2 or 3"""
    millions = unknowns / 1e6
    (a, b), (c, d) = MEMORY_TYPICAL.get(order, MEMORY_TYPICAL[2]), MEMORY_UPPER.get(order, MEMORY_UPPER[2])
    return a + b * millions, c + d * millions


def mesh_counts (path):
    """{'nodes', 'elements', 'tetrahedra'} of a gmsh mesh file in the format 2.2, which Palace reads"""
    counts = {}
    with open(path, encoding="ascii", errors="replace") as f:
        for line in f:
            section = line.strip()
            if section == "$Nodes":
                counts["nodes"] = int(f.readline().split()[0])
            elif section == "$Elements":
                count = int(f.readline().split()[0])
                counts["elements"] = count
                counts["tetrahedra"] = sum(f.readline().split(None, 2)[1] == "4" for _ in range(count))
                break
    return counts


def config_of (folder):
    """The name of the Palace input file of the model in a folder: the one that its run plan solves last, or the only
    one that is there"""
    from ...run import read_plan
    plan = read_plan(folder) or []
    solved = [step.arguments[0] for step in plan if step.program == "palace" and step.arguments]
    if solved:
        return solved[-1]
    names = sorted(name for name in os.listdir(folder) if re.fullmatch(r"config.*\.json", name)
                   and name not in ("config_resolved.json", "config_original.json"))
    if "config.json" in names or len(names) == 1:
        return "config.json" if "config.json" in names else names[0]
    raise ModelError(f"{folder} has no Palace model: build it first." if not names else
                     f"{folder} has several Palace input files ({', '.join(names)}) and no run plan.")


def estimate (folder):
    """The Estimate of the Palace model in a folder, from its mesh file and its input file"""
    if not os.path.isdir(folder):
        raise ModelError(f"{folder} does not exist: build the model first.")
    name = config_of(folder)
    try:
        with open(os.path.join(folder, name), encoding="utf-8") as f:
            config = json.load(f)
        mesh = config["Model"]["Mesh"]
        tetrahedra = mesh_counts(os.path.join(folder, mesh))["tetrahedra"]
    except (OSError, ValueError, KeyError, IndexError) as error:
        raise ModelError(f"The Palace model in {folder} can't be read ({type(error).__name__}: {error}). "
                         "Build it again.") from None
    solver = config.get("Solver", {})
    order = int(solver.get("Order", 2))
    factor, low, high = UNKNOWNS_PER_TETRAHEDRON.get(order, UNKNOWNS_PER_TETRAHEDRON[2])
    unknowns = int(round(tetrahedra * factor, -3)) or int(tetrahedra * factor)
    found = Estimate(size=unknowns, counted="unknowns", memory_gb=tuple(round(v, 1) for v in memory_gb(unknowns, order)),
                     numbers={"tetrahedra": tetrahedra, "order": order},
                     basis=[BASIS_UNKNOWNS.format(factor=factor, order=order, low=low, high=high), BASIS_MEMORY],
                     notes=[NO_TIME])
    if order != 2:
        found.basis.append(f"Order {order}: the memory fit has few runs (order 1: 6 per version, up to 0.35 million "
                           "unknowns; order 3: 4 per version).")
    refinement = config.get("Model", {}).get("Refinement", {})
    largest = int(float(refinement.get("MaxSize", 0) or 0))
    if int(refinement.get("MaxIts", 0) or 0) and largest > unknowns:
        at_largest = tuple(round(v, 1) for v in memory_gb(largest, order))
        found.numbers.update(refined_unknowns=largest, refined_memory_gb=at_largest)
        found.notes.append(f"With adaptive mesh refinement the mesh can grow to {amount(largest)} unknowns "
                           f"(amr_max_dof). There the model needs about {at_largest[0]:.0f} GB (up to "
                           f"{at_largest[1]:.0f} GB): it gets there only if the refinement runs to that size.")
    return found
