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
"""Reads result files of Elmer that the EM and the thermal simulator share: tables of SaveScalars, and the field
files of the EM solver."""

import os

from ..results import Fields, FieldStep
from ..results import vtk


def last_row (path):
    """The numbers of the last line of a SaveScalars file, or None for a file that is missing, empty or not
    finished. Elmer adds a line per solve; a stationary thermal model has one."""
    try:
        with open(path, 'r', encoding='utf-8', errors='replace') as f:
            lines = [line.strip() for line in f if line.strip()]
        return [float(value) for value in lines[-1].split()] if lines else None
    except (OSError, ValueError):
        return None


def column_names (path):
    """What the columns of a SaveScalars file hold, from the .names file next to it. path: the data file."""
    names = []
    with open(path + '.names', 'r', encoding='utf-8', errors='replace') as f:
        for line in f:
            number, colon, text = line.strip().partition(':')
            if colon and number.strip().isdigit():
                names.append(text.strip())
    return names


def read_frequencies (field_file):
    """{step: frequency in Hz} of an EM run, from the frequencies.dat of the model. Elmer writes its field files
    into the mesh folder below the model."""
    folder = os.path.dirname(os.path.abspath(field_file))
    for where in (folder, os.path.dirname(folder)):
        try:
            with open(os.path.join(where, 'frequencies.dat'), 'r', encoding='utf-8') as f:
                rows = [line.split() for line in f]
            return {int(row[0]): float(row[1]) for row in rows if len(row) >= 2}
        except OSError:
            continue
        except ValueError:
            return {}
    return {}


def read_fields (path):
    """Fields of a field file of the EM solver. In a .pvd file each step is one solved frequency: Elmer counts the
    steps, the frequency comes from frequencies.dat."""
    fields = Fields(os.path.abspath(path))
    if not path.lower().endswith('.pvd'):
        fields.steps.append(FieldStep(1, 'fields', file=fields.path))
        return fields
    frequencies = read_frequencies(path)
    for number, (timestep, file) in enumerate(vtk.read_collection(path), 1):
        frequency = frequencies.get(int(timestep)) if float(timestep).is_integer() else None
        fields.steps.append(FieldStep(number, 'fields', frequency, file))
    return fields
