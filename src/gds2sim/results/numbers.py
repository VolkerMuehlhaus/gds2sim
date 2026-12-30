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
"""Numbers from S-parameters, for a program that reports results without a plot.

    data = results.read_touchstone("coil.s2p")
    numbers.summary(data, ["S11", "S21"], [24e9])       # range, passivity, dB and phase
    numbers.passive_values(data, "inductor", "differential", [24e9])    # L, R, Q, self-resonance

Frequencies are in Hz. A value at a frequency is the one of the nearest point of the file: nothing is interpolated,
and the result names the frequency that was taken. Only numpy.
"""

import re

from .data import ResultError

# largest singular value of S above which a network is not passive (it gives more power than it gets)
PASSIVE_LIMIT = 1 + 1e-6

DEVICES = ("inductor", "capacitor")
# how the device is connected in the circuit, and the impedance that is taken for it
CONNECTIONS = {"one_port": "Z = Z11 of the file with one port",
               "differential": "Z = Z11 - Z12 - Z21 + Z22: between the two ports, no port grounded",
               "single_ended": "Z = 1/Y11: port 1 against ground, port 2 grounded",
               "series": "Z = -2/(Y12 + Y21): the series branch of the pi model"}


def parameter (name, ports):
    """(i, j) of 'S21'. With ten ports or more the two numbers need a comma or underscore: 'S12,1'.
    Raises ResultError for a name that is no S-parameter of a file with this number of ports."""
    text = str(name).strip().upper()
    match = re.fullmatch(r"S(\d+)[,_](\d+)", text) or re.fullmatch(r"S(\d)(\d)", text)
    if match is None:
        raise ResultError(f"{name!r} is no S-parameter: write S21, or S12,1 for ports above 9.")
    i, j = int(match.group(1)), int(match.group(2))
    if not (1 <= i <= ports and 1 <= j <= ports):
        raise ResultError(f"There is no S{i}{j} in a file with {ports} port{'s' if ports != 1 else ''}.")
    return i, j


def default_parameters (ports):
    """All S_ij with i >= j up to four ports; with more, the reflections and the transmissions from port 1."""
    if ports <= 4:
        return [(i, j) for i in range(1, ports + 1) for j in range(1, i + 1)]
    return [(i, i) for i in range(1, ports + 1)] + [(i, 1) for i in range(2, ports + 1)]


def _name (i, j):
    return f"S{i}{j}" if max(i, j) < 10 else f"S{i},{j}"


def ports_not_solved (data):
    """The ports that were not excited in the run: the S-parameters for a wave into them (S_ij, port j) are not in
    the file. A file has a fixed place for them, and a program fills it: with 0, or with 0 dB at 0 degrees, which
    reads as 1. So a column that is exactly 0 or exactly 1 at every frequency counts as not solved."""
    import numpy as np
    s = np.asarray(data.s)
    return [j + 1 for j in range(data.ports) if np.all(s[:, :, j] == 0) or np.all(s[:, :, j] == 1)]


def _nearest (frequencies, wanted):
    import numpy as np
    return int(np.argmin(np.abs(frequencies - wanted)))


def _not_empty (data):
    if len(data.frequencies) == 0:
        raise ResultError(f"{data.path} has no frequency points.")


# what the files that are made from the S-parameters of a run have at the end of their names
MADE_FROM_RAW = ("_deembedded", "_dc")


def ports_not_solved_in_the_run (data):
    """ports_not_solved() for a file of a model folder. A file that was made from the one of the run
    (de-embedded, with a DC point) doesn't show these ports by itself: the file of the run, next to it, does."""
    import os
    from .touchstone import read_touchstone
    stem, suffix = os.path.splitext(data.path)
    raw = stem
    for end in MADE_FROM_RAW:
        raw = raw.removesuffix(end)
    if raw != stem and os.path.isfile(raw + suffix):
        try:
            return ports_not_solved(read_touchstone(raw + suffix))
        except (ResultError, OSError):
            pass
    return ports_not_solved(data)


def summary (data, parameters=None, frequencies=None, not_solved=None):
    """What an SParameters holds, as plain data: ports, frequency range, passivity, reciprocity, and for each
    S-parameter the lowest and highest dB value with its frequency, and dB and phase at the given frequencies.

    Args:
        data: SParameters
        parameters: names such as 'S21'. None: default_parameters()
        frequencies: in Hz
        not_solved: the ports that were not excited, where the caller knows them. None: ports_not_solved(data).
            A file that was made from another one, e.g. the de-embedded one, no longer shows them by itself.

    ports_not_solved: see the function of that name. With one, 'passive' and the other values that need the whole
    matrix are None, and an S-parameter of that port says so in place of numbers.
    """
    import numpy as np
    _not_empty(data)
    f, s = np.asarray(data.frequencies, dtype=float), np.asarray(data.s)
    missing = ports_not_solved(data) if not_solved is None else list(not_solved)
    if parameters:
        pairs = [parameter(name, data.ports) for name in parameters]
    else:
        pairs = [(i, j) for i, j in default_parameters(data.ports) if j not in missing]
        pairs += [(j, i) for i, j in default_parameters(data.ports) if j in missing and i not in missing and i != j]
    found = {"file": data.path, "note": data.note, "ports": data.ports, "points": len(f),
             "f_start_hz": float(f[0]), "f_stop_hz": float(f[-1]), "z0_ohm": _z0_plain(data.z0),
             "ports_not_solved": missing}
    if missing:
        # whether the data are passive and reciprocal needs the whole matrix
        found.update(passive=None, largest_singular_value=None, largest_singular_value_at_hz=None,
                     reciprocity_max_difference=None)
    else:
        largest = np.linalg.svd(s, compute_uv=False)[:, 0]
        worst = int(np.argmax(largest))
        found.update(passive=bool(largest[worst] <= PASSIVE_LIMIT),
                     largest_singular_value=round(float(largest[worst]), 6),
                     largest_singular_value_at_hz=float(f[worst]),
                     reciprocity_max_difference=round(float(np.max(np.abs(s - s.transpose(0, 2, 1)))), 6))
    found["parameters"] = {}
    for i, j in pairs:
        if j in missing:
            found["parameters"][_name(i, j)] = {"not_solved": f"port {j} was not excited in this run"}
            continue
        values = data.value(i, j)
        db = 20 * np.log10(np.maximum(np.abs(values), 1e-300))
        low, high = int(np.argmin(db)), int(np.argmax(db))
        entry = {"db_min": round(float(db[low]), 3), "db_min_at_hz": float(f[low]),
                 "db_max": round(float(db[high]), 3), "db_max_at_hz": float(f[high])}
        if frequencies:
            entry["at"] = []
            for wanted in frequencies:
                k = _nearest(f, wanted)
                entry["at"].append({"hz": float(f[k]), "db": round(float(db[k]), 3),
                                    "phase_deg": round(float(np.angle(values[k], deg=True)), 2)})
        found["parameters"][_name(i, j)] = entry
    return found


def _z0_plain (z0):
    """One number, or a list with one per port."""
    return float(z0) if isinstance(z0, (int, float)) else [float(value) for value in z0]


def _z_and_y (data):
    """Z and Y matrices over frequency, from S with real reference impedances (one for all ports, or one each).
    Frequencies where the matrix can't be inverted (an ideal open or short) get nan."""
    import numpy as np
    s = np.asarray(data.s, dtype=complex)
    one = np.eye(data.ports)
    root = np.diag(np.sqrt(np.broadcast_to(np.asarray(data.z0, dtype=float), (data.ports,))))
    back = np.linalg.inv(root)
    z, y = np.full_like(s, np.nan), np.full_like(s, np.nan)
    for k in range(len(s)):
        try:
            z[k] = root @ (one + s[k]) @ np.linalg.inv(one - s[k]) @ root
        except np.linalg.LinAlgError:
            pass
        try:
            y[k] = back @ (one - s[k]) @ np.linalg.inv(one + s[k]) @ back
        except np.linalg.LinAlgError:
            pass
    return z, y


def impedance (data, connection="", not_solved=None):
    """(Z over frequency, the connection that was used) of a device with one or two ports. Raises ResultError for
    more ports, and for two ports without a connection: it decides the result, so it is never guessed."""
    if data.ports not in (1, 2):
        raise ResultError(f"L, C and Q need a file with one or two ports, {data.path} has {data.ports}.")
    missing = ports_not_solved(data) if not_solved is None else list(not_solved)
    if missing:
        raise ResultError(f"{data.path} has no S-parameters for a wave into port {missing[0]}: that port was not "
                          "excited in the run. L, C and Q need all ports solved.")
    if data.ports == 1:
        return _z_and_y(data)[0][:, 0, 0], "one_port"
    choices = [name for name in CONNECTIONS if name != "one_port"]
    if connection not in choices:
        raise ResultError(f"A file with two ports needs the connection of the device: {', '.join(choices)}. "
                          "Quality factor and self-resonance depend on it.")
    z, y = _z_and_y(data)
    with_warnings_off = __import__("numpy").errstate(divide="ignore", invalid="ignore")
    with with_warnings_off:
        if connection == "differential":
            return z[:, 0, 0] - z[:, 0, 1] - z[:, 1, 0] + z[:, 1, 1], connection
        if connection == "single_ended":
            return 1 / y[:, 0, 0], connection
        return -2 / (y[:, 0, 1] + y[:, 1, 0]), connection


def _resonance (f, z, rising):
    """The first frequency where Im(Z) changes its sign (rising: from - to +), between two points of the file.

    At a parallel resonance Z has a peak and Im(Z) jumps from one large value to the other, so a straight line
    between the two points is poor there. The admittance is smooth at that place: where |Z| has its peak, the
    zero of Im(1/Z) is taken, else the zero of Im(Z)."""
    import numpy as np
    x = z.imag
    for k in range(len(f) - 1):
        a, b = x[k], x[k + 1]
        if not ((a < 0 <= b) if rising else (a > 0 >= b)):
            continue
        size = np.abs(z)
        around = [size[n] for n in (k - 1, k + 2) if 0 <= n < len(f)]
        if around and max(size[k], size[k + 1]) >= max(around):
            a, b = (1 / z[k]).imag, (1 / z[k + 1]).imag
        return float(f[k] + (f[k + 1] - f[k]) * (-a) / (b - a)) if b != a else float(f[k])
    return None


def passive_values (data, device="inductor", connection="", frequencies=None, not_solved=None):
    """Inductance or capacitance, resistance and quality factor of an inductor or capacitor, as plain data: the
    values at the lowest frequency of the file, the highest Q below the self-resonance, the self-resonance
    frequency, and the values at the given frequencies.

        inductor:  L = Im(Z)/omega,       Q = Im(Z)/Re(Z),   self-resonance where Im(Z) goes from + to -
        capacitor: C = -1/(omega Im(Z)),  Q = -Im(Z)/Re(Z),  self-resonance where Im(Z) goes from - to +

    Args:
        data: SParameters with one or two ports
        device: 'inductor' or 'capacitor'
        connection: for two ports, one of CONNECTIONS
        frequencies: in Hz
        not_solved: as for summary()
    """
    import numpy as np
    if device not in DEVICES:
        raise ResultError(f"The device is {' or '.join(DEVICES)}, not {device!r}.")
    _not_empty(data)
    z, used = impedance(data, connection, not_solved)
    all_f = np.asarray(data.frequencies, dtype=float)
    keep = (all_f > 0) & np.isfinite(z)         # no L or C at 0 Hz
    f, z = all_f[keep], z[keep]
    if len(f) == 0:
        raise ResultError(f"{data.path} has no frequency above 0 Hz with a finite impedance.")
    omega, x, r = 2 * np.pi * f, z.imag, z.real
    inductor = device == "inductor"
    with np.errstate(divide="ignore", invalid="ignore"):
        value = x / omega if inductor else -1 / (omega * x)
        q = (x if inductor else -x) / r
    resonance = _resonance(f, z, rising=not inductor)
    below = f < resonance if resonance else np.ones(len(f), dtype=bool)
    best = int(np.argmax(np.where(below & np.isfinite(q), q, -np.inf)))
    name, unit = ("inductance", "h") if inductor else ("capacitance", "f")

    def number (x):
        return float(x) if np.isfinite(x) else None

    found = {"file": data.path, "note": data.note, "device": device, "connection": used,
             "definition": CONNECTIONS[used],
             f"{name}_{unit}": number(value[0]), "resistance_ohm": number(r[0]), "q": number(q[0]),
             "taken_at_hz": float(f[0]),
             "q_peak": number(q[best]), "q_peak_at_hz": float(f[best]),
             "self_resonance_hz": resonance}
    if frequencies:
        found["at"] = []
        for wanted in frequencies:
            k = _nearest(f, wanted)
            found["at"].append({"hz": float(f[k]), f"{name}_{unit}": number(value[k]),
                                "resistance_ohm": number(r[k]), "q": number(q[k]),
                                "above_self_resonance": bool(resonance and f[k] > resonance)})
    return found
