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
"""Figures of merit of a transformer, balun, coupler, power divider or transmission line, from S-parameters.
Differential transformers and lines (files with four ports) are evaluated on their differential two-port.
Frequencies in Hz, values in SI units except where the name says otherwise. The module is the one of
gds2palace_mcp (figures.py), without its plots: a fix of the maths goes into both. Needs scikit-rf."""

import numpy as np

from .data import ResultError
from .networks import _mixed_mode, _nearest, _network

C0 = 299792458.0
DEVICES = ("transformer", "balun", "coupler", "power_divider", "line")
# port roles per device and their defaults (None: the user must say which port is which)
ROLES = {
    "transformer": {"primary": 1, "secondary": 2},
    "balun": {"input": 1, "outputs": [2, 3]},
    "coupler": {"input": None, "through": None, "coupled": None, "isolated": None},
    "power_divider": {"input": 1, "outputs": [2, 3]},
    "line": {"input": 1, "output": 2},
}
NPORTS = {"transformer": 2, "balun": 3, "coupler": 4, "power_divider": 3, "line": 2}


def _db(x):
    return 20 * np.log10(np.maximum(np.abs(x), 1e-15))


def _wrap_deg(x):
    """Angle in degrees, wrapped to (-180, 180]."""
    return -((-np.asarray(x) + 180) % 360 - 180)


def _roles(device, ports, nports):
    roles = dict(ROLES[device])
    for key, value in (ports or {}).items():
        if key not in roles:
            raise ResultError(f"{device}: unknown port role '{key}' (roles: {', '.join(roles)}).")
        roles[key] = value
    missing = [k for k, v in roles.items() if v is None]
    if missing:
        raise ResultError(f"{device}: give the ports for {', '.join(missing)}, e.g. ports={{"
                         + ", ".join(f'"{k}": {i + 1}' for i, k in enumerate(roles)) + "}. Ask the user which port "
                         "is which if the layout doesn't show it.")
    flat = [p for v in roles.values() for p in (v if isinstance(v, list) else [v])]
    for p in flat:
        if not isinstance(p, int) or isinstance(p, bool) or not 1 <= p <= nports:
            raise ResultError(f"{device}: port {p!r} does not exist in a {nports}-port file.")
    if len(set(flat)) != len(flat):
        raise ResultError(f"{device}: a port has two roles in {roles}.")
    return roles


def _differential_two_port(network, pairs):
    """The differential 2-port (Sdd, 2 x z0 reference) of a 4-port with two pairs."""
    import skrf as rf
    if not pairs or len(pairs) != 2:
        raise ResultError("pairs needs two pairs here, e.g. [[1, 3], [2, 4]]: primary (or line input) first, "
                         "positive port first in each pair.")
    mm, port_map, _ = _mixed_mode(network, pairs)
    if any(p["mode"] == "single_ended" for p in port_map):
        raise ResultError("With pairs, all ports must be in a pair (4-port file, two pairs).")
    first = min(pairs[0])
    order = sorted((p for p in port_map if p["mode"] == "differential"),
                   key=lambda p: 0 if min(p["input_ports"]) == first else 1)
    index = [p["port"] - 1 for p in order]
    two_port = rf.Network(frequency=mm.frequency, s=mm.s[:, index][:, :, index], z0=np.real(mm.z0[:, index]),
                          name=network.name)
    two_port.path = network.path
    return two_port


def _zero_crossing(f, values, rising):
    """First frequency where values change sign (rising: - to +), linearly interpolated."""
    for i in range(len(f) - 1):
        a, b = values[i], values[i + 1]
        if (a < 0 <= b) if rising else (a > 0 >= b):
            return float(f[i] + (f[i + 1] - f[i]) * (-a) / (b - a))
    return None


def _band(f, fmin, fmax):
    lo = f[0] if fmin is None else fmin
    hi = f[-1] if fmax is None else fmax
    band = (f >= lo * (1 - 1e-12)) & (f <= hi * (1 + 1e-12))
    if not band.any():
        raise ResultError(f"No frequency point between {lo / 1e9:g} and {hi / 1e9:g} GHz in the file.")
    return band


def _plain(value):
    """A number with six digits (the values are in SI units, so not a number of decimals), None for no value."""
    return float(f"{float(value):.6g}") if np.isfinite(value) else None


def _summarize(f, curves, band, frequencies, worst):
    """Per curve: the value at each frequency, and min/max (with frequency) inside the band. worst says which
    end is the worst case ('min' or 'max'), so that the result can name it."""
    result = {}
    for name, values in curves.items():
        values = np.asarray(values, dtype=float)
        valid = band & np.isfinite(values)
        entry = {}
        if valid.any():
            idx = np.where(valid)[0]
            i_min, i_max = idx[np.argmin(values[idx])], idx[np.argmax(values[idx])]
            entry = {"min": _plain(values[i_min]), "min_at_hz": float(f[i_min]),
                     "max": _plain(values[i_max]), "max_at_hz": float(f[i_max])}
            if name in worst:
                entry["worst"] = entry[worst[name]]
        for wanted in frequencies or []:
            i = _nearest(f, wanted)
            entry.setdefault("at", []).append({"hz": float(f[i]), "value": _plain(values[i])})
        result[name] = entry
    return result


def _conjugate_match(s, z0):
    """Source and load impedance for a simultaneous conjugate match (where the network is unconditionally
    stable), Gonzalez eq. 3.6.11-3.6.12."""
    s11, s12, s21, s22 = s[:, 0, 0], s[:, 0, 1], s[:, 1, 0], s[:, 1, 1]
    delta = s11 * s22 - s12 * s21
    def gamma(b, c):
        root = np.sqrt(np.maximum(b ** 2 - 4 * np.abs(c) ** 2, 0))
        with np.errstate(divide="ignore", invalid="ignore"):
            g = (b - np.sign(b) * root) / (2 * c)
        return np.where(np.abs(c) < 1e-12, 0, g)
    gs = gamma(1 + np.abs(s11) ** 2 - np.abs(s22) ** 2 - np.abs(delta) ** 2, s11 - delta * np.conj(s22))
    gl = gamma(1 + np.abs(s22) ** 2 - np.abs(s11) ** 2 - np.abs(delta) ** 2, s22 - delta * np.conj(s11))
    return z0[:, 0] * (1 + gs) / (1 - gs), z0[:, 1] * (1 + gl) / (1 - gl)


def _transformer(network, roles):
    p, s = roles["primary"] - 1, roles["secondary"] - 1
    f = network.frequency.f
    omega = 2 * np.pi * f
    z = network.z
    z11, z22, z21 = z[:, p, p], z[:, s, s], (z[:, s, p] + z[:, p, s]) / 2
    with np.errstate(divide="ignore", invalid="ignore"):
        k = np.imag(z21) / np.sqrt(np.imag(z11) * np.imag(z22))
    two = network.s[:, [p, s]][:, :, [p, s]]
    z0 = np.real(network.z0[:, [p, s]])
    import skrf as rf
    ordered = rf.Network(frequency=network.frequency, s=two, z0=z0)
    gmax = ordered.max_gain
    stability = ordered.stability
    zs, zl = _conjugate_match(two, z0)
    unstable = stability <= 1
    zs, zl = np.where(unstable, np.nan, zs), np.where(unstable, np.nan, zl)
    with np.errstate(divide="ignore", invalid="ignore"):          # lossless windings: Q is infinite (None)
        q1, q2 = np.imag(z11) / np.real(z11), np.imag(z22) / np.real(z22)
    with np.errstate(divide="ignore", invalid="ignore"):          # no L at 0 Hz
        l1, l2 = np.imag(z11) / omega, np.imag(z22) / omega
    curves = {"l1_h": l1, "l2_h": l2, "k": k, "q1": q1, "q2": q2,
              "gmax_db": 10 * np.log10(gmax), "min_insertion_loss_db": -10 * np.log10(gmax),
              "zsource_opt_real_ohm": np.real(zs), "zsource_opt_imag_ohm": np.imag(zs),
              "zload_opt_real_ohm": np.real(zl), "zload_opt_imag_ohm": np.imag(zl)}
    first = int(np.argmax(f > 0))
    extra = {"l1_h": _plain(l1[first]), "l2_h": _plain(l2[first]), "k": _plain(k[first]),
             "taken_at_hz": float(f[first]),
             "self_resonance_primary_hz": _zero_crossing(f, np.imag(z11), rising=False),
             "self_resonance_secondary_hz": _zero_crossing(f, np.imag(z22), rising=False)}
    worst = {"min_insertion_loss_db": "max", "q1": "min", "q2": "min"}
    notes = ["L = Im(Z)/omega and Q = Im(Z)/Re(Z) of each winding with the other open (Z11, Z22); "
             "k = Im(Z21) / sqrt(Im(Z11) Im(Z22)).",
             "gmax is the maximum available gain (both sides conjugately matched), min_insertion_loss_db = -gmax: "
             "the loss of the transformer itself, without mismatch. zsource_opt/zload_opt give that match "
             "(on primary and secondary).",
             "l1, l2 and k lose their meaning near and above the self-resonance."]
    if np.nanmedian(k) < 0:
        notes.append("k is negative: the secondary's positive port is at the other end of its winding than the "
                     "primary's (dot convention). |k| is the coupling; swap the secondary's ports for positive k.")
    return curves, extra, worst, notes


def _balun(network, roles):
    i, (a, b) = roles["input"] - 1, [o - 1 for o in roles["outputs"]]
    s = network.s
    sa, sb = s[:, a, i], s[:, b, i]
    order = [roles["input"]] + roles["outputs"]
    mm, port_map, _ = _mixed_mode(network, [roles["outputs"]])
    j = next(p["port"] - 1 for p in port_map if p["mode"] == "single_ended" and p["input_ports"] == [roles["input"]])
    d, c = (next(p["port"] - 1 for p in port_map if p["mode"] == mode) for mode in ("differential", "common"))
    curves = {"insertion_loss_db": -10 * np.log10(np.abs(sa) ** 2 + np.abs(sb) ** 2),
              "differential_insertion_loss_db": -_db(mm.s[:, d, j]),
              "amplitude_imbalance_db": _db(sa) - _db(sb),
              "phase_imbalance_deg": _wrap_deg(np.angle(sa / sb, deg=True) - 180),
              "cmrr_db": _db(mm.s[:, d, j]) - _db(mm.s[:, c, j]),
              "input_return_loss_db": -_db(s[:, i, i]),
              "output_return_loss_differential_db": -_db(mm.s[:, d, d])}
    worst = {"insertion_loss_db": "max", "differential_insertion_loss_db": "max", "cmrr_db": "min",
             "input_return_loss_db": "min", "output_return_loss_differential_db": "min"}
    notes = [f"Input port {order[0]}, outputs {order[1]} (positive) and {order[2]}.",
             "amplitude_imbalance = |S_out1,in| / |S_out2,in| in dB, phase_imbalance = angle(S_out1,in / "
             "S_out2,in) - 180 deg (ideal: 0 and 0).",
             "insertion_loss = -10 log(|S_out1,in|^2 + |S_out2,in|^2): the power that reaches neither output. "
             "differential_insertion_loss = -|Sds21| in dB (differential output referenced to 2 x z0, 100 ohm for "
             "50 ohm ports): it also counts the common-mode part as lost. CMRR = |Sds21| / |Scs21|; "
             "output_return_loss_differential = -|Sdd22| in dB."]
    return curves, {}, worst, notes


def _coupler(network, roles):
    s = network.s
    i, t, c, iso = (roles[k] - 1 for k in ("input", "through", "coupled", "isolated"))
    coupling, isolation = -_db(s[:, c, i]), -_db(s[:, iso, i])
    curves = {"coupling_db": coupling, "isolation_db": isolation, "directivity_db": isolation - coupling,
              "through_loss_db": -_db(s[:, t, i]),
              "amplitude_balance_db": _db(s[:, t, i]) - _db(s[:, c, i]),
              "phase_difference_deg": _wrap_deg(np.angle(s[:, c, i] / s[:, t, i], deg=True)),
              "input_return_loss_db": -_db(s[:, i, i])}
    worst = {"isolation_db": "min", "directivity_db": "min", "input_return_loss_db": "min"}
    notes = ["coupling = -|S_coupled,input|, isolation = -|S_isolated,input|, directivity = isolation - coupling, "
             "through_loss = -|S_through,input| (all dB). amplitude_balance = |S_through| / |S_coupled| in dB; "
             "phase_difference = angle(S_coupled / S_through): -90 deg for an ideal branch-line hybrid, 0 or 180 "
             "for a rat-race."]
    return curves, {}, worst, notes


def _power_divider(network, roles):
    s = network.s
    i, (a, b) = roles["input"] - 1, [o - 1 for o in roles["outputs"]]
    curves = {"split_out1_db": -_db(s[:, a, i]), "split_out2_db": -_db(s[:, b, i]),
              "amplitude_balance_db": _db(s[:, a, i]) - _db(s[:, b, i]),
              "phase_balance_deg": _wrap_deg(np.angle(s[:, a, i] / s[:, b, i], deg=True)),
              "isolation_db": -_db(s[:, b, a]),
              "input_return_loss_db": -_db(s[:, i, i]),
              "output1_return_loss_db": -_db(s[:, a, a]), "output2_return_loss_db": -_db(s[:, b, b])}
    worst = {"isolation_db": "min", "input_return_loss_db": "min", "output1_return_loss_db": "min",
             "output2_return_loss_db": "min"}
    notes = ["split = -|S_out,in| in dB (3.01 dB each for an ideal lossless equal split); the excess over 3.01 dB "
             "is the loss. isolation = -|S_out2,out1|; balances: out1 / out2 (ideal 0 dB, 0 deg)."]
    return curves, {}, worst, notes


def _line(network, roles, length_um):
    if not length_um or length_um <= 0:
        raise ResultError("line needs length_um: the length of the line between the ports, in um.")
    i, o = roles["input"] - 1, roles["output"] - 1
    import skrf as rf
    two = rf.Network(frequency=network.frequency, s=network.s[:, [i, o]][:, :, [i, o]],
                     z0=np.real(network.z0[:, [i, o]]))
    abcd = two.a
    A, B, C, D = abcd[:, 0, 0], abcd[:, 0, 1], abcd[:, 1, 0], abcd[:, 1, 1]
    half = (A + D) / 2
    root = np.sqrt(half ** 2 - 1)
    wave = half + root                                  # exp(+gamma l) or exp(-gamma l): pick |.| >= 1
    wave = np.where(np.abs(wave) >= np.abs(half - root), wave, half - root)
    alpha_l = np.log(np.abs(wave))
    beta_l = np.unwrap(np.angle(wave))                  # starts near 0 at low frequency
    if beta_l[0] < -np.pi / 2:
        beta_l += 2 * np.pi
    beta_l = np.abs(beta_l)
    length = length_um * 1e-6
    f = network.frequency.f
    omega = 2 * np.pi * f
    zc = np.sqrt(B / C)                                 # principal root: Re(Z0) >= 0
    with np.errstate(divide="ignore", invalid="ignore"):          # nothing at 0 Hz
        eps_eff = (beta_l / length * C0 / omega) ** 2
    curves = {"z0_real_ohm": np.real(zc), "z0_imag_ohm": np.imag(zc),
              "eps_eff": eps_eff,
              "loss_db_per_mm": 20 / np.log(10) * alpha_l / (length * 1e3),
              "phase_deg": np.degrees(beta_l)}
    notes = [f"From the ABCD matrix of the 2-port with length {length_um:g} um: Z0 = sqrt(B/C), gamma l = "
             "acosh((A+D)/2), eps_eff = (beta c / omega)^2, loss = 8.686 alpha.",
             "The ports and their feed (pads, vias, port de-embedding) are counted as part of the line. For "
             "values per length without them, compare two lines of different length.",
             "The phase is unwrapped from the lowest frequency: the file needs enough points that the phase "
             "changes less than 180 deg between two of them, starting below half a wavelength."]
    step = np.max(np.abs(np.diff(np.degrees(np.unwrap(np.angle(wave)))))) if len(f) > 1 else 0
    if step > 90:
        notes.append(f"Warning: the phase changes by up to {step:.0f} deg between frequency points: eps_eff may "
                     "be off by a whole wavelength. Use a file with more points.")
    return curves, {}, {"loss_db_per_mm": "max"}, notes


def figures_of_merit(file, device, ports=None, pairs=None, length_um=None, frequencies=None, fmin=None, fmax=None):
    """Figures of merit of the device in the file, as plain data: for each value its lowest and highest inside
    the band fmin to fmax, and the values at the given frequencies.

    Args:
        device: one of DEVICES
        ports: which port has which role, e.g. {"input": 1, "outputs": [2, 3]}; see ROLES for the roles and
            their defaults. A coupler has no defaults.
        pairs: for a differential transformer or line in a file with four ports, [[+, -], [+, -]], primary
            (or the input of the line) first
        length_um: of a line
        frequencies, fmin, fmax: in Hz

    Raises ResultError. A file with ports that were not excited gives nonsense: the caller checks that.
    """
    if device not in DEVICES:
        raise ResultError(f"device must be one of {list(DEVICES)}.")
    network = _network(file)
    differential = False
    if pairs:
        if device not in ("transformer", "line"):
            raise ResultError(f"pairs are for differential transformers and lines; a {device} takes ports.")
        network = _differential_two_port(network, pairs)
        differential = True
    nports = network.nports
    if nports < NPORTS[device]:
        raise ResultError(f"A {device} needs a {NPORTS[device]}-port file (or pairs for a differential 4-port); "
                         f"{network.path} has {nports} ports.")
    roles = _roles(device, None if differential else ports, nports)
    if device == "transformer":
        curves, extra, worst, notes = _transformer(network, roles)
    elif device == "balun":
        curves, extra, worst, notes = _balun(network, roles)
    elif device == "coupler":
        curves, extra, worst, notes = _coupler(network, roles)
    elif device == "power_divider":
        curves, extra, worst, notes = _power_divider(network, roles)
    else:
        curves, extra, worst, notes = _line(network, roles, length_um)

    f = network.frequency.f
    band = _band(f, fmin, fmax)
    result = {"file": network.path, "device": device,
              "ports": {"pairs": pairs} if differential else roles,
              "band_hz": [float(f[band][0]), float(f[band][-1])]}
    result.update(extra)
    result["values"] = _summarize(f, curves, band, frequencies, worst)
    if differential:
        notes.append("Differential: evaluated on the differential 2-port (Sdd, reference 2 x z0) of the pairs, "
                     "first pair as primary (input).")
    if nports > NPORTS[device] and not differential:
        notes.append(f"The file has {nports} ports; the ports without a role are left as they are (terminated in "
                     "their reference impedance).")
    result["notes"] = notes + ["min/max are inside band_hz; 'worst' is the worse end where one is worse. Values "
                               "'at' a frequency use the nearest frequency point."]
    return result

