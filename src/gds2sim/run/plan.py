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
"""One step of a run plan. The simulators write the plan, the code in this folder runs it."""

import dataclasses


@dataclasses.dataclass(frozen=True)
class Step:
    """One step of a run plan: a program that is started in the folder of the model."""
    label: str              # for the designer
    program: str            # 'palace', 'ElmerSolver', or 'python' for a module of this package
    arguments: tuple
    folder: str
    makes: tuple = ()       # files that exist after the step, relative to the folder
    processes: int = 0      # MPI processes. 0: as many as the computer is set up for. Elmer needs the number that
    #                         its mesh was divided for
    key: str = None         # a file that names what the step solves. If the folder in result_of holds a copy of it
    #                         with the same content (cal.key), the result there is still good and the step is left out
    result_of: str = None
    needs: tuple = ()       # the files and folders that the program reads, relative to the folder. A run on a server
    #                         copies them there
    results: tuple = ()     # what a server sends back: files and folders, a name may have a * in it
    large: tuple = ()       # names in the results that a server only sends back on request: field output
    also_after_failure: bool = False    # run it also when an earlier step failed or was stopped, on what is there
