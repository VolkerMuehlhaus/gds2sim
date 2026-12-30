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
"""Reads Touchstone files (.sNp, version 1) with numpy only."""

import os
import re

from .data import ResultError, SParameters

_FACTOR = {'HZ': 1.0, 'KHZ': 1e3, 'MHZ': 1e6, 'GHZ': 1e9}
_PORTS_RE = re.compile(r'\.s(\d+)p$', re.IGNORECASE)


def read_touchstone (path):
    """The S-parameters of a Touchstone file, as SParameters. Raises ResultError for what it can't read: other
    parameters than S, noise data, and from version 2 a matrix that is not written in full or mixed-mode data.

    A file of version 2 can have a reference impedance for each port ([Reference]): z0 is then a tuple with one
    value per port, unless they are all the same."""
    import numpy as np
    match = _PORTS_RE.search(path)
    n = int(match.group(1)) if match else None
    unit, parameter, number_format, z0 = 'GHZ', 'S', 'MA', 50.0     # what Touchstone means without an option line
    numbers = []
    version_2, order, reference, reading = False, None, None, None
    with open(path, 'r', encoding='utf-8', errors='replace') as f:
        for line in f:
            line = line.split('!', 1)[0].strip()
            if not line:
                continue
            if line.startswith('['):
                version_2 = True
                keyword, _, rest = line[1:].partition(']')
                keyword, rest, reading = keyword.strip().lower(), rest.strip(), None
                if keyword == 'number of ports':
                    n = int(rest)
                elif keyword == 'two-port data order':
                    order = rest
                elif keyword == 'reference':
                    reference, reading = [float(word) for word in rest.split()], 'reference'
                elif keyword == 'matrix format' and rest.lower() != 'full':
                    raise ResultError(f"{path}: the matrix format '{rest}' is not read here, only Full")
                elif keyword == 'mixed-mode order':
                    raise ResultError(f"{path} holds mixed-mode data in the form of Touchstone 2, which is not "
                                      "read here")
                elif keyword in ('noise data', 'end'):
                    break
                continue
            if reading == 'reference' and not line.startswith('#'):
                reference.extend(float(word) for word in line.split())      # [Reference] can go on in the next lines
                continue
            if line.startswith('#'):
                words = line[1:].upper().split()
                for position, word in enumerate(words):
                    if word in _FACTOR:
                        unit = word
                    elif word in ('MA', 'DB', 'RI'):
                        number_format = word
                    elif word == 'R' and position + 1 < len(words):
                        z0 = float(words[position + 1])
                    elif word in ('S', 'Y', 'Z', 'H', 'G'):
                        parameter = word
                continue
            try:
                numbers.extend(float(word) for word in line.split())
            except ValueError:
                raise ResultError(f"{path}: not a number in '{line}'")
    if n is None:
        raise ResultError(f"{path}: the number of ports is not in the file name (.s2p, .s4p, ...)")
    if parameter != 'S':
        raise ResultError(f"{path} holds {parameter}-parameters, only S-parameters are read here")
    per_frequency = 1 + 2 * n * n
    if not numbers or len(numbers) % per_frequency:
        raise ResultError(f"{path}: {len(numbers)} numbers don't fit {n} ports. Not finished, or with noise data?")
    table = np.array(numbers).reshape(-1, per_frequency)
    first, second = table[:, 1::2], table[:, 2::2]
    if number_format == 'RI':
        values = first + 1j * second
    else:
        magnitude = 10 ** (first / 20) if number_format == 'DB' else first
        values = magnitude * np.exp(1j * np.radians(second))
    s = values.reshape(-1, n, n)
    if n == 2 and (order or '21_12') == '21_12':
        s = s.transpose(0, 2, 1)    # files with 2 ports have the order S11 S21 S12 S22, unless version 2 says 12_21
    if version_2 and reference:
        if len(reference) != n:
            raise ResultError(f"{path}: [Reference] has {len(reference)} values for {n} ports")
        z0 = reference[0] if len(set(reference)) == 1 else tuple(reference)
    return SParameters(os.path.abspath(path), table[:, 0] * _FACTOR[unit], s, z0)
