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
"""What an Elmer model will need: its unknowns from the Elmer mesh, and the peak memory from the unknowns.

    estimate_em(folder)         the Estimate of an Elmer EM model, see base.py
    estimate_thermal(folder)    the Estimate of an Elmer thermal model

Both read mesh/mesh.header and case.sif of the model folder. Only Python's standard library is used here.

The runs behind the numbers, of 2026-12-30: Elmer 26.2-devel (Rev 56b16bd) on one server, one process each.

Elmer EM, a microstrip line and a 2 nH inductor (S: runs stopped after 10 minutes, with one to five frequencies solved):
    tetrahedra   order  solver     vector size    peak memory
        33,583     2    direct         458,312     4.30 GB (S)
        36,407     2    direct         491,052     5.18 GB (S)
        61,833     2    direct         845,888     8.99 GB (S)
        77,081     2    direct       1,064,692     9.68 GB (S)
        33,581     2    iterative      687,432     4.96 GB (S)
        36,406     2    iterative      736,560     5.53 GB (S)
        33,582     1    direct          88,214     0.52 GB
        36,406     1    direct          93,798     0.66 GB
Elmer counts the real and the imaginary part of an unknown: its vector size is twice the unknowns here.

Elmer thermal, one heat source example at five mesh sizes (unknowns = nodes of the mesh):
         nodes   solver       peak memory    run time
        22,364   iterative      0.18 GB        13 s
        43,699   iterative      0.33 GB        20 s
        86,513   iterative      0.58 GB        31 s
       289,264   iterative      1.85 GB        86 s
       665,430   iterative      4.19 GB       194 s
        22,363   direct         0.25 GB        15 s
        86,513   direct         1.47 GB       111 s
"""

import os
import re

from ..core.messages import ModelError
from .base import Estimate, amount

# Unknowns of Elmer EM for each tetrahedron of the mesh, by order: half the vector size of the runs above
# (order 2: 6.74 to 6.91, order 1: 1.29 and 1.31)
EM_UNKNOWNS_PER_TETRAHEDRON = {1: 1.30, 2: 6.83}
# Peak memory in GB: (offset, per million unknowns), least-squares lines through the runs above.
EM_MEMORY_GB = (0.6, 18.0)          # order 2 with the direct solver: 4 runs, 0.91 to 1.09 of the line
THERMAL_MEMORY_GB = (0.05, 6.23)    # iterative solver: 5 runs, 0.97 to 1.03 of the line
MEMORY_UPPER = 1.1                  # the upper value is the line times this: every measured run is below it
EM_MEASURED_UP_TO = 532_346         # unknowns of the largest measured model
THERMAL_MEASURED_UP_TO = 665_430

EM_BASIS_UNKNOWNS = ("Unknowns: tetrahedra of the mesh x {factor:g} for order {order}, as Elmer counted them in "
                     "{runs} runs. Elmer's log names twice as many: the real and the imaginary part of each.")
EM_BASIS_MEMORY = ("Memory: a straight line through 4 measured runs with order 2 and the direct solver (a line and "
                   "an inductor model up to 530,000 unknowns, Elmer 26.2 with one process on one server). The upper "
                   "value lies above every one of these runs.")
EM_NO_MEMORY = ("There is no memory estimate for Elmer EM with {what}: only two runs of one size were measured, which "
                "is not enough for a rule.")
EM_LARGER = ("This model is larger than the largest one that was measured ({largest} unknowns). The memory of the "
             "direct solver grows faster than the unknowns, so the model can need more than this.")
EM_TIME = ("There is no run time estimate for Elmer EM. Each of the {count} frequencies is solved by itself, so the "
           "run time is {count} times the time for one, which depends on the computer.")
THERMAL_BASIS_UNKNOWNS = "Unknowns: the nodes of the mesh, one temperature each."
THERMAL_BASIS_MEMORY = ("Memory: a straight line through 5 measured runs with the iterative solver (one heat source "
                        "model from 22,000 to 670,000 nodes, Elmer 26.2 with one process on one server). The upper "
                        "value lies above every one of these runs.")
THERMAL_NO_MEMORY = ("There is no memory estimate for the direct solver: only two runs were measured. It needed more "
                     "than the iterative solver in both.")
THERMAL_LARGER = ("This model is larger than the largest one that was measured ({largest} nodes): its memory is "
                  "extrapolated.")
THERMAL_TIME = ("There is no run time estimate for Elmer thermal: it depends on the computer, and on how often the "
                "solve is repeated for materials that change with temperature.")
SEVERAL_PROCESSES = "The runs behind the memory had one process. This model runs with {count}: it can need more."


def mesh_counts (folder):
    """{'nodes', 'elements', 'boundary_elements'} of the Elmer mesh of a model folder (mesh/mesh.header)"""
    path = os.path.join(folder, "mesh", "mesh.header")
    try:
        with open(path, encoding="ascii", errors="replace") as f:
            nodes, elements, boundary = (int(value) for value in f.readline().split()[:3])
    except (OSError, ValueError):
        raise ModelError(f"{folder} has no Elmer mesh (mesh/mesh.header): build the model first.") from None
    return {"nodes": nodes, "elements": elements, "boundary_elements": boundary}


def case_lines (folder):
    """The lines of case.sif that are not comments, in small letters and without the spaces around them"""
    try:
        with open(os.path.join(folder, "case.sif"), encoding="utf-8", errors="replace") as f:
            lines = [line.split("!")[0].strip().lower() for line in f]
    except OSError:
        raise ModelError(f"{folder} has no Elmer model (case.sif): build the model first.") from None
    return [line for line in lines if line]


def processes_of (folder):
    """The number of Elmer processes that the run plan of the folder asks for, 1 without a plan"""
    from ..run import read_plan
    return max([step.processes for step in read_plan(folder) or [] if step.program == "ElmerSolver"] or [1])


def _upper (typical):
    return typical * MEMORY_UPPER


def estimate_em (folder):
    """The Estimate of the Elmer EM model in a folder"""
    lines = case_lines(folder)
    if not any("vectorhelmholtz" in line for line in lines):
        raise ModelError(f"{folder} has no Elmer EM model: its case.sif is for another kind of model.")
    counts = mesh_counts(folder)
    order = 2 if any(re.fullmatch(r"quadratic approximation\s*=\s*true", line) for line in lines) else 1
    iterative = any("iterative.sif" in line for line in lines if line.startswith("include"))
    factor = EM_UNKNOWNS_PER_TETRAHEDRON[order]
    unknowns = int(round(counts["elements"] * factor, -3)) or int(counts["elements"] * factor)
    try:
        with open(os.path.join(folder, "frequencies.dat"), encoding="ascii", errors="replace") as f:
            frequencies = sum(1 for line in f if line.strip())
    except OSError:
        frequencies = 0
    found = Estimate(size=unknowns, counted="unknowns",
                     numbers={"tetrahedra": counts["elements"], "order": order,
                              "solver": "iterative" if iterative else "direct", "frequencies": frequencies},
                     basis=[EM_BASIS_UNKNOWNS.format(factor=factor, order=order, runs=4 if order == 2 else 2)])
    if order == 2 and not iterative:
        typical = EM_MEMORY_GB[0] + EM_MEMORY_GB[1] * unknowns / 1e6
        found.memory_gb = (round(typical, 1), round(_upper(typical), 1))
        found.basis.append(EM_BASIS_MEMORY)
        if unknowns > EM_MEASURED_UP_TO:
            found.notes.append(EM_LARGER.format(largest=amount(EM_MEASURED_UP_TO)))
        processes = processes_of(folder)
        if processes > 1:
            found.notes.append(SEVERAL_PROCESSES.format(count=processes))
    else:
        found.notes.append(EM_NO_MEMORY.format(what="the iterative solver" if iterative else "order 1"))
    if frequencies:
        found.notes.append(EM_TIME.format(count=frequencies))
    return found


def estimate_thermal (folder):
    """The Estimate of the Elmer thermal model in a folder"""
    lines = case_lines(folder)
    if not any("heatsolve" in line for line in lines):
        raise ModelError(f"{folder} has no Elmer thermal model: its case.sif is for another kind of model.")
    counts = mesh_counts(folder)
    nodes = counts["nodes"]
    iterative = not any(re.fullmatch(r"linear system solver\s*=\s*direct", line) for line in lines)
    found = Estimate(size=nodes, counted="unknowns",
                     numbers={"tetrahedra": counts["elements"], "solver": "iterative" if iterative else "direct"},
                     basis=[THERMAL_BASIS_UNKNOWNS])
    if iterative:
        typical = THERMAL_MEMORY_GB[0] + THERMAL_MEMORY_GB[1] * nodes / 1e6
        found.memory_gb = (round(typical, 2), round(_upper(typical), 2))
        found.basis.append(THERMAL_BASIS_MEMORY)
        if nodes > THERMAL_MEASURED_UP_TO:
            found.notes.append(THERMAL_LARGER.format(largest=amount(THERMAL_MEASURED_UP_TO)))
        processes = processes_of(folder)
        if processes > 1:
            found.notes.append(SEVERAL_PROCESSES.format(count=processes))
    else:
        found.notes.append(THERMAL_NO_MEMORY)
    found.notes.append(THERMAL_TIME)
    return found
