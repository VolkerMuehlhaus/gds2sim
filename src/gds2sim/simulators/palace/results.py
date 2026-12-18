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
"""Reads the result files of Palace: size, time and memory of a run (palace.json), mesh refinement (iteration
folders), the S-parameters as Palace writes them (port-S.csv), and what its field files hold."""

import csv
import glob
import json
import os
import re

from ...results import Fields, FieldStep, Pass, Result, ResultError, RunSummary
from ...results import vtk

SUMMARY_FILE = 'palace.json'
_ITERATION_RE = re.compile(r'^iteration(\d+)$')
_S_COLUMN_RE = re.compile(r'^\|S\[(\d+)\]\[(\d+)\]\| \(dB\)$')
_EXCITATION_RE = re.compile(r'^excitation_(\d+)$')
_FACTOR = {'hz': 1.0, 'khz': 1e3, 'mhz': 1e6, 'ghz': 1e9}
# the arrays of the state that Palace adds to a field file after mesh refinement
_ERROR_INDICATOR_ARRAYS = {"Indicator", "Rank"}


def _json(path):
    try:
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def iteration_folders (output):
    """The folders of the passes of adaptive mesh refinement in an output folder, in their order."""
    found = []
    for name in os.listdir(output) if os.path.isdir(output) else ():
        match = _ITERATION_RE.match(name)
        if match and os.path.isdir(os.path.join(output, name)):
            found.append((int(match.group(1)), os.path.join(output, name)))
    return [folder for _, folder in sorted(found)]


def read_port_s (path):
    """(frequencies in Hz, {(i, j): S_ij over frequency}) of a port-S.csv, or None for a file that is missing or not
    finished. Only the ports that were excited have their columns."""
    import numpy as np
    try:
        with open(path, 'r', encoding='utf-8', newline='') as f:
            rows = [[cell.strip() for cell in row] for row in csv.reader(f) if row]
        unit = re.match(r'^f \((\w+)\)$', rows[0][0]).group(1).lower()
        table = np.array([[float(cell) for cell in row] for row in rows[1:] if len(row) == len(rows[0])])
        if not len(table):
            return None
        values = {}
        for column, name in enumerate(rows[0]):
            match = _S_COLUMN_RE.match(name)
            if match:
                values[(int(match.group(1)), int(match.group(2)))] = (
                    10 ** (table[:, column] / 20) * np.exp(1j * np.radians(table[:, column + 1])))
        return table[:, 0] * _FACTOR[unit], values
    except (OSError, ValueError, IndexError, KeyError, AttributeError):
        return None


def max_delta_s (before, now):
    """The largest |S - S before| of two read_port_s() results, over the ports and frequencies that both have, or
    None."""
    if before is None or now is None:
        return None
    count = min(len(before[0]), len(now[0]))
    largest = None
    for key in set(before[1]) & set(now[1]):
        delta = float(abs(now[1][key][:count] - before[1][key][:count]).max())
        largest = delta if largest is None else max(largest, delta)
    return largest


def _pass(label, folder):
    data = _json(os.path.join(folder, SUMMARY_FILE)) or {}
    solver = data.get('LinearSolver', {})
    solves, iterations = solver.get('TotalSolves'), solver.get('TotalIts')
    megabytes = data.get('PeakMemoryMegabytes', {}).get('Total')
    one = Pass(label,
               unknowns=data.get('Problem', {}).get('DegreesOfFreedom'),
               mesh_elements=data.get('Problem', {}).get('MeshElements'),
               seconds=data.get('ElapsedTime', {}).get('Durations', {}).get('Total'),
               peak_ram_gb=None if megabytes is None else megabytes / 1024,
               solves=solves,
               iterations_per_solve=iterations / solves if solves and iterations is not None else None)
    try:
        with open(os.path.join(folder, 'error-indicators.csv'), 'r', encoding='utf-8', newline='') as f:
            rows = [row for row in csv.reader(f, skipinitialspace=True) if row]
        values = dict(zip((name.strip() for name in rows[0]), rows[1]))
        one.error_norm, one.error_max = float(values['Norm']), float(values['Maximum'])
    except (OSError, IndexError, KeyError, ValueError):
        pass
    return one


def _config_of(output):
    """The Palace input that wrote into this output folder: what Palace noted there, or the config file next to the
    model that names the folder."""
    config = _json(os.path.join(output, 'config_resolved.json'))
    if config is not None:
        return config
    folder = output
    for _ in range(3):
        folder = os.path.dirname(folder)
        for path in sorted(glob.glob(os.path.join(glob.escape(folder), 'config*.json'))):
            config = _json(path) or {}
            written = config.get('Problem', {}).get('Output')
            if written and os.path.normcase(os.path.normpath(os.path.join(folder, written))) == os.path.normcase(output):
                return config
    return None


def read_summary (path):
    """RunSummary of the palace.json of a result. With adaptive mesh refinement: one pass per iteration folder, then
    the result itself."""
    output = os.path.dirname(os.path.abspath(path))
    if _json(path) is None:
        raise ResultError(f"{path} is missing or not finished. Has the simulation ended?")
    folders = [(os.path.basename(folder), folder) for folder in iteration_folders(output)] + [('Final', output)]
    passes, before = [], None
    for label, folder in folders:
        one, now = _pass(label, folder), read_port_s(os.path.join(folder, 'port-S.csv'))
        one.max_delta_s = max_delta_s(before, now)
        passes.append(one)
        before = now
    summary = RunSummary(os.path.abspath(path), passes)
    config = _config_of(output)
    if config is not None:
        linear = config.get('Solver', {}).get('Linear', {})
        summary.max_iterations = linear.get('MaxIts', 100)      # Palace's values where the input sets none
        summary.complex_coarse_solve = bool(linear.get('ComplexCoarseSolve', False))
    return summary


def summaries (folder, find):
    """The run summaries below a folder, as results: one per output folder, not per pass of mesh refinement."""
    found = []
    for path in find(folder, SUMMARY_FILE):
        if not _ITERATION_RE.match(os.path.basename(os.path.dirname(path))):
            found.append(Result('run summary', path, reader=read_summary))
    return found


def read_fields (path):
    """Fields of a field file of Palace. A .pvd file has one step per saved frequency. After mesh refinement Palace adds a state with
    its error indicator, which is told by its arrays and never by its number."""
    fields = Fields(os.path.abspath(path))
    if not path.lower().endswith('.pvd'):
        fields.steps.append(FieldStep(1, 'fields', file=fields.path))
        return fields
    parts = os.path.normpath(fields.path).split(os.sep)
    if len(parts) > 2:
        match = _EXCITATION_RE.match(parts[-2])
        fields.port = int(match.group(1)) if match else None
        fields.where = {'driven': 'volume', 'driven_boundary': 'boundaries'}.get(parts[-3], '')
    for number, (timestep, file) in enumerate(vtk.read_collection(path), 1):
        arrays = vtk.point_arrays(file)
        if arrays is not None and not arrays:
            fields.steps.append(FieldStep(number, 'geometry', file=file))
        elif arrays and arrays <= _ERROR_INDICATOR_ARRAYS:
            fields.steps.append(FieldStep(number, 'error indicator', file=file))
        else:
            fields.steps.append(FieldStep(number, 'fields', timestep * 1e9, file))     # Palace counts in GHz here
    return fields


def field_note (path):
    """Which port and where, for the list of results."""
    parts = os.path.normpath(path).split(os.sep)
    match = _EXCITATION_RE.match(parts[-2]) if len(parts) > 2 else None
    words = [f"port {match.group(1)}"] if match else []
    if len(parts) > 2 and parts[-3] == 'driven_boundary':
        words.append("on the boundaries")
    return ", ".join(words)
