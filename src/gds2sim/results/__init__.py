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
"""The results of a run: what was found, and its content in the same form for all simulators.

    for result in simulators.get("palace").results(folder):
        print(result.kind, result.note, result.path)
        data = result.read()        # SParameters, Fields, RunSummary, ...

data.py: the classes. touchstone.py, vtk.py: readers for file formats that no simulator owns. numbers.py: numbers
from S-parameters (range, passivity, L, C, Q), for programs that report without a plot. The files of one
simulator are read in its folder under simulators. Viewers are not here, they belong to setupSim.
"""

from .data import (DeviceTemperatures, Fields, FieldStep, HeatFlow, HeatFlowRow, Pass, Result, ResultError,
                   RunSummary, SParameters, Temperatures)
from .touchstone import read_touchstone
