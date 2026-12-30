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
"""Progress of a Palace run, from the lines of its log. From setupEM's status line.

Lines of Palace 0.15 to 0.20 that are read:

    Running with 16 MPI processes
     H1 (p = 2): 17906, ND (p = 2): 79746, RT (p = 2): 108423      the unknowns are those of ND
    Excitation 2/3 with index 5 has contributions from:             once per excitation, before any solve
    Excitation with index 1 has contributions from:                 one excitation
    Sweeping excitation index 1 (1/2):                              frequency sweep
    Adding excitation index 1 (1/2):                                adaptive sweep, building the reduced model
    Sweeping excitation index 5:                                    0.19, sweep from the reduced model
    It 7/7: ω/2π = 1.700e+02 GHz (total elapsed time = 1 s, solve 7/14)     a solve
    It 5/119: ω/2π = 3.050e+00 GHz (total elapsed time = 7 s)               from the reduced model, no solve
    It 5/119, excitation 2: ω/2π = ...                                      the same in 0.19
    Greedy iteration 1 (n = 4): ω* = 2.716e+01 GHz (4.986e-01), error = 7.573e-03, memory = 1/2
    Adaptive mesh refinement (AMR) iteration 1:                     pass 1 is solved, the mesh is refined now
    Proceeding with solve/estimate iteration 2...                   pass 2 starts, on the refined mesh
    Completed 2 iterations of adaptive mesh refinement (AMR):       at the end: 2 refinements
    GMRES solver did NOT converge in 400 iterations (avg. reduction factor: ...)

Memory is not read from the log: Palace's own estimate can be far off. The run measures it (run/worker.py).
"""

import re

MPI = re.compile(r"Running with (\d+) MPI processes")
VERSION = re.compile(r"(?:Git changeset ID|Palace version):\s*v?(\S+)")
UNKNOWNS = re.compile(r"\bND \(p = \d+\): (\d+)")
EXCITATION_MAP = re.compile(r"^Excitation(?: (\d+)/(\d+))? with index (\d+) has contributions from:")
EXCITATION = re.compile(r"(Sweeping|Adding) excitation index (\d+)(?: \((\d+)/(\d+)\))?:")
FREQUENCY_STEP = re.compile(r"It (\d+)/(\d+)(?:, excitation (\d+))?:")
SOLVE = re.compile(r"solve (\d+)/(\d+)\)")
GREEDY = re.compile(r"Greedy iteration (\d+) \(n = (\d+)\):")
AMR_DONE = re.compile(r"Completed (\d+) iterations? of adaptive mesh refinement \(AMR\)")
AMR_REFINING = re.compile(r"Adaptive mesh refinement \(AMR\) iteration (\d+):")
AMR_NEXT = re.compile(r"Proceeding with solve/estimate iteration (\d+)")
FREQUENCY = re.compile(r"(?:ω/2π|ω\*) = ([0-9.eE+-]+) GHz")
NOT_CONVERGED = re.compile(r"solver did NOT converge in (\d+) iterations?")

SWEEP = "frequency sweep"
BUILDING = "building the reduced model for the adaptive sweep"
FROM_MODEL = "frequency sweep from the reduced model"
REFINING = "refining the mesh"


def _port (state, index):
    """the place of an excitation in the list, from a line that only has its index"""
    excitations = state.private.setdefault("excitations", {})
    state.port = excitations.get(index, (index, None))


def read_line (line, state):
    """Take one line of Palace's log into the progress of a run"""
    match = NOT_CONVERGED.search(line)
    if match:
        where = f"at {state.frequency_hz / 1e9:g} GHz" if state.frequency_hz is not None else \
                "at a frequency that the log does not name"
        details = []
        if state.port:
            details.append(f"excitation {state.port[0]}" + (f"/{state.port[1]}" if state.port[1] else ""))
        if state.refinement:
            details.append(f"mesh refinement {state.refinement}")
        state.warnings.append((f"{state.step}: " if state.step else "")
                              + f"the linear solver did not converge {where}"
                              + (f" ({', '.join(details)})" if details else "")
                              + f" after {match[1]} iterations. The result at this frequency is not reliable.")
        return
    match = FREQUENCY.search(line)      # the same line is also one of those below
    if match:
        state.frequency_hz = float(match[1]) * 1e9

    match = MPI.search(line)
    if match:
        state.processes = int(match[1])
        return
    match = VERSION.search(line)
    if match:
        state.solver_version = match[1]
        return
    match = UNKNOWNS.search(line)
    if match:
        state.unknowns = int(match[1])
        return
    match = EXCITATION_MAP.search(line)
    if match:
        place = (int(match[1]), int(match[2])) if match[1] else (1, 1)
        state.private.setdefault("excitations", {})[int(match[3])] = place
        return
    match = EXCITATION.search(line)
    if match:
        if match[3]:
            state.port = (int(match[3]), int(match[4]))
        else:
            _port(state, int(match[2]))
        # a new excitation: the place in the sweep of the one before is over
        state.frequency = state.frequency_hz = None
        if match[1] == "Adding":
            state.private["reduced"] = True
            state.phase = BUILDING
        else:
            state.phase = FROM_MODEL if state.private.get("reduced") else SWEEP
        return
    match = FREQUENCY_STEP.search(line)
    if match:
        if match[3]:
            _port(state, int(match[3]))
        elif state.port is None and len(state.private.get("excitations", {})) == 1:
            state.port = (1, 1)         # one excitation: Palace prints no line for it
        state.frequency = (int(match[1]), int(match[2]))
        # with "solve k/N" it is a solve of the full model, without it a cheap value from the reduced model
        state.phase = SWEEP if SOLVE.search(line) else FROM_MODEL
        return
    match = GREEDY.search(line)
    if match:
        state.phase = BUILDING
        state.frequency = None
        state.private["reduced"] = True
        return
    match = AMR_DONE.search(line)
    if match:
        state.refinement = int(match[1])
        return
    match = AMR_REFINING.search(line)
    if match:
        state.refinement = int(match[1]) - 1        # Palace counts solves, the first is on the mesh as built
        state.phase = REFINING
        return
    match = AMR_NEXT.search(line)
    if match:
        state.refinement = int(match[1]) - 1
        state.port = state.frequency = state.frequency_hz = None
        state.phase = ""
        state.private["reduced"] = False        # each pass builds its own reduced model
