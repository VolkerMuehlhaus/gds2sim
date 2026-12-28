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
"""Removes the estimated inductance of lumped ports from S-parameters, with numpy only.

A lumped port has a length, from one metal to the other, and so an inductance that the circuit doesn't have. It is
estimated from length and width of the port with the formula for a flat strip, and taken out in series at each port.
Palace and Elmer models get the same from scripts/combine_extend_snp.py. Port walls have a calibration of their own.
"""

import math

from ..core.ports import via_port_is_tube


def flat_strip_inductance (length, width, unit=1e-6):
    """Partial self-inductance in H of a flat strip without thickness, for any ratio of length to width (Ruehli, IBM
    Journal of Research and Development, vol. 16, 1972). unit: of length and width, in m. The same formula as in
    scripts/combine_extend_snp.py and scripts/deembed_openEMS.py."""
    u = length / width
    return 2e-7 * length * unit * (math.asinh(u) + u * math.asinh(1 / u) + (u**3 + 1 - (1 + u * u)**1.5) / (3 * u))


def port_inductances (records, unit=1e-6):
    """The estimated inductance of each port, from the list 'ports' of port_information.json.

    The elements of a port are in parallel. A via port drawn with area stands for a conductor, for example a copper
    pillar, as in Palace models: its inductance belongs to the result, and its value is None.

    Returns:
        dict: port number: inductance in H, or None
    """
    found = {}
    for record in records:
        number, length, width = record["portnumber"], record.get("length"), record.get("width")
        # positive: models built before gds2sim 0.1.0 wrote a negative length for in-plane ports with '-x' or '-y'
        length, width = (abs(value) if value else value for value in (length, width))
        pillar = ("Z" in record["direction"].upper()
                  and via_port_is_tube(record["xmax"] - record["xmin"], record["ymax"] - record["ymin"]))
        if pillar or not length or not width or found.get(number, 0) is None:
            found[number] = None
            continue
        inductance = flat_strip_inductance(length, width, unit)
        found[number] = 1 / (1 / found[number] + 1 / inductance) if number in found else inductance
    return found


def remove_series_inductance (s, frequencies, inductances, z0=50.0):
    """S-parameters with an inductance taken out in series at each port.

    Args:
        s: array [frequency, port, port]
        frequencies: in Hz
        inductances: in H, one for each port
        z0: reference impedance, one for all ports or one for each. It stays the same.

    Returns:
        array like s
    """
    import numpy as np
    s = np.asarray(s, dtype=complex)
    n = s.shape[-1]
    z0 = np.broadcast_to(np.asarray(z0, dtype=float), (n,))
    # The voltage V + Z I behind a series impedance Z, in waves with a = (V + z0 I) / (2 sqrt z0): both waves get
    # k (a - b) with k = Z / (2 z0). Needs no Z matrix, which a short through line doesn't have.
    k = -2j * np.pi * np.asarray(frequencies)[:, None] * np.asarray(inductances)[None, :] / (2 * z0)
    one = np.eye(n)
    step = k[:, :, None] * (one - s)
    return np.linalg.solve((one + step).transpose(0, 2, 1), (s + step).transpose(0, 2, 1)).transpose(0, 2, 1)
