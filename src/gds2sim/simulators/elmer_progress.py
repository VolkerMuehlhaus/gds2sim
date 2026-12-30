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
"""Progress of an ElmerSolver run, from the lines of its log. For both Elmer simulators.

    ELMER SOLVER (v 26.2) STARTED AT: 2026/12/30 09:56:35
    ParCommInit:  Initialize #PEs:            2
    MAIN: Time: 3/40:   3.000E+00            EM: the frequencies are Elmer's time steps
    ERROR:: ...  /  ... Numerical Error: Too many iterations was needed.
"""

import re

PROCESSES = re.compile(r"Initialize #PEs:\s*(\d+)")
VERSION = re.compile(r"^ELMER SOLVER \(v ([^)\s]+)\) STARTED")
TIME_STEP = re.compile(r"^MAIN: Time: (\d+)/(\d+):")
TROUBLE = re.compile(r"^ERROR::|Numerical Error|Failed convergence tolerances")


def read_line (line, state, steps_are_frequencies):
    """Take one line of Elmer's log into the progress of a run"""
    match = VERSION.search(line)
    if match:
        state.solver_version = match[1]
        return
    match = PROCESSES.search(line)
    if match:
        state.processes = int(match[1])
        return
    match = TIME_STEP.search(line)
    if match:
        if steps_are_frequencies:
            state.frequency = (int(match[1]), int(match[2]))
            state.phase = "frequency sweep"
        return
    if TROUBLE.search(line):
        text = (f"{state.step}: " if state.step else "") + line.strip()
        if text not in state.warnings:
            state.warnings.append(text)
