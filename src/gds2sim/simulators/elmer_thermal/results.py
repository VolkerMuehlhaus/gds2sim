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
"""Reads the result files of an Elmer thermal run: lowest and highest temperature, the heat flow through the fixed
temperatures, the temperature per heat source and per device."""

import glob
import os
import re

from ...core.thermal import devices
from ...results import DeviceTemperatures, Fields, FieldStep, HeatFlow, HeatFlowRow, ResultError, Temperatures
from ...results import vtk
from .. import elmer_results

RESULTS_DAT = 'thermal_results.dat'
HEATFLOW_DAT = 'thermal_heatflow.dat'
_HEATFLOW_COLUMN_RE = re.compile(r'over bc heatflow_(\S+)')
# The model is solved in meters ("Coordinate Scaling" in the solver input), the layout is in µm
_METERS_TO_UM = 1e6
# other arrays of a thermal result whose names start with "temperature": heat flux, gradient, nodal heat loads
_NOT_TEMPERATURE = ("flux", "grad", "load")


def temperature_array (names):
    """The name of the temperature among the arrays of a thermal result, or None."""
    names = list(names)
    exact = next((name for name in names if name.strip().lower() == "temperature"), None)
    if exact is not None:
        return exact
    return next((name for name in names if "temp" in name.lower()
                 and not any(word in name.lower() for word in _NOT_TEMPERATURE)), None)


def field_file (folder):
    """The file with the temperatures of all mesh nodes in a model folder, or None. The index file of a run with
    several processes stands for its parts. Elmer adds a step number to the name; the newest file counts."""
    for pattern in ('thermal_results*.pvtu', 'thermal_results*.vtu'):
        found = glob.glob(os.path.join(glob.escape(folder), pattern))
        if found:
            return max(found, key=os.path.getmtime)
    return None


def hottest_point (path):
    """(x, y, z) in µm of the mesh node with the highest temperature in a field file, or None if the file can't be
    read, e.g. while a run still writes it."""
    try:
        points, values = vtk.read_points(path)
        name = temperature_array(values)
        if name is None:
            return None
        x, y, z = points[values[name].argmax()]
    except (ResultError, OSError, ValueError):
        return None
    return float(x) * _METERS_TO_UM, float(y) * _METERS_TO_UM, float(z) * _METERS_TO_UM


def read_temperatures (path):
    """Temperatures of a thermal_results.dat: lowest and highest of the model, and where the highest is, from the
    field file next to it."""
    values = elmer_results.last_row(path)
    if not values or len(values) < 2:
        raise ResultError(f"{path} is missing or not finished. Has the simulation ended?")
    # the order of the columns is set by the solver input that this package writes: lowest, highest
    result = Temperatures(os.path.abspath(path), values[0], values[1])
    fields = field_file(os.path.dirname(result.path))
    if fields is not None:
        result.highest_at_um = hottest_point(fields)
    return result


def read_field (path):
    """Fields of the file with the temperatures of all mesh nodes: one state."""
    path = os.path.abspath(path)
    return Fields(path, [FieldStep(1, 'temperatures', file=path)], where='volume')


def read_case (folder):
    """({name of a fixed temperature: K}, input power in W) from the solver input of a model folder, or None if it
    is no Elmer thermal model."""
    try:
        with open(os.path.join(folder, 'case.sif'), 'r', encoding='utf-8') as f:
            text = f.read()
    except OSError:
        return None
    if 'Heat Equation' not in text:
        return None
    fixed = {}
    for block in re.findall(r'^Boundary Condition \d+\n(.*?)^End', text, flags=re.M | re.S):
        name = re.search(r'Name\s*=\s*"([^"]+)"', block)
        temperature = re.search(r'Temperature\s*=\s*Real\s+(\S+)', block)
        if name and temperature:
            fixed[name.group(1)] = float(temperature.group(1))
    power = sum(float(value) for value in re.findall(r'Volumetric Heat Source\s*=\s*-distribute\s+(\S+)', text))
    return fixed, power


def read_heat_flow (path):
    """HeatFlow of a thermal_heatflow.dat: the heat that leaves the model through each fixed temperature."""
    values = elmer_results.last_row(path)
    if values is None:
        raise ResultError(f"{path} is missing or not finished. Has the simulation ended?")
    try:
        names = [match.group(1) for match in map(_HEATFLOW_COLUMN_RE.search, elmer_results.column_names(path))
                 if match]
    except OSError as e:
        raise ResultError(f"The names of the columns of {path} are not readable: {e}")
    if len(names) != len(values):
        raise ResultError(f"{path} has {len(values)} values for {len(names)} fixed temperatures")
    fixed, power = read_case(os.path.dirname(os.path.abspath(path))) or ({}, None)
    # Elmer counts heat that leaves the model as negative
    return HeatFlow(os.path.abspath(path), [HeatFlowRow(name, fixed.get(name), -value)
                                            for name, value in zip(names, values)], power)


def read_device_temperatures (path):
    """DeviceTemperatures of the thermal_sources.dat of a model folder."""
    try:
        rows, messages, reference = devices.device_temperatures(os.path.dirname(os.path.abspath(path)))
    except ValueError as e:
        raise ResultError(str(e))
    return DeviceTemperatures(os.path.abspath(path), rows, list(devices.COLUMNS), messages, reference)
