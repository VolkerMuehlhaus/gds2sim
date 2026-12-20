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
"""Calibrated de-embedding of ports at port walls, from the S-parameters of the calibration lines.

Each port wall has two calibration lines of length L and 2 L with the cross-section at the wall and the ports of the
device at both ends (core/port_walls.py). The cascade T_L^-1 T_2L T_L^-1 leaves the port twice, which gives its shunt
and its series element (double delay, Rautio). All matrices are block matrices over the N ports of one wall, so that the
coupling between them is removed too.

The formulas are those of scripts/combine_extend_snp.py, which does the same for Palace models and stays as in
gds2palace: a fix goes into both, and tests/test_port_calibration.py compares the two. What is different here: the
functions take S-parameters, not the files of Palace, and 0 Hz is a frequency like the others, because an openEMS model
often starts there. Only numpy. Knows no simulator.
"""

import math

import numpy as np

C0 = 299792458.0


def _blocks(M):
    N = M.shape[-1] // 2
    return M[..., :N, :N], M[..., :N, N:], M[..., N:, :N], M[..., N:, N:]


def _join(a, b, c, d):
    return np.concatenate((np.concatenate((a, b), axis=-1), np.concatenate((c, d), axis=-1)), axis=-2)


def s2t(S, z0=50.0):
    """2N-port S (one real reference impedance) to the cascade matrix, [V1; I1] = T [V2; -I2], currents into the ports"""
    s11, s12, s21, s22 = _blocks(S)
    N = s11.shape[-1]
    I = np.broadcast_to(np.eye(N, dtype=complex), s11.shape)
    si = np.linalg.inv(s21)
    W = _join(-si @ s22, si, s12 - s11 @ si @ s22, s11 @ si)
    q = np.sqrt(z0)
    Q1 = _join(q * I, q * I, I / q, -I / q)
    Q2i = 0.5 * _join(I / q, -q * I, I / q, q * I)
    return Q1 @ W @ Q2i


def t2s(T, z0=50.0):
    """the inverse of s2t()"""
    N = T.shape[-1] // 2
    I = np.broadcast_to(np.eye(N, dtype=complex), T.shape[:-2] + (N, N))
    q = np.sqrt(z0)
    Q1i = 0.5 * _join(I / q, q * I, I / q, -q * I)
    Q2 = _join(q * I, q * I, -I / q, I / q)
    w11, w12, w21, w22 = _blocks(Q1i @ T @ Q2)
    s21 = np.linalg.inv(w12)
    s22 = -s21 @ w11
    s11 = w22 @ s21
    s12 = w21 - s11 @ w11
    return _join(s11, s12, s21, s22)


def rev_t(T):
    """the same reciprocal network seen from the other side"""
    a, b, c, d = _blocks(T)
    tr = lambda m: m.swapaxes(-1, -2)
    return _join(tr(d), tr(b), tr(c), tr(a))


def shunt_t(Y):
    N = Y.shape[-1]
    I = np.broadcast_to(np.eye(N, dtype=complex), Y.shape)
    return _join(I, np.zeros_like(Y), Y, I)


def series_t(Z):
    N = Z.shape[-1]
    I = np.broadcast_to(np.eye(N, dtype=complex), Z.shape)
    return _join(I, Z, np.zeros_like(Z), I)


def port_from_double(Dbl, iterations=20):
    """two element port (shunt Y outside, series Zs inside) from T_L^-1 T_2L T_L^-1; returns Y, Zs"""
    M = np.linalg.inv(Dbl)
    _, m12, m21, _ = _blocks(M)
    Zs = m12 / 2
    Ys = m21 / 2
    for _ in range(iterations):
        Ys = m21 / 2 - Ys @ Zs @ Ys
    return Ys, Zs


def _eig_fun(T, fun):
    """matrix function through the eigen decomposition, per frequency"""
    w, V = np.linalg.eig(T)
    return V @ (fun(w)[..., None] * np.linalg.inv(V))


def deembed_s(Sm, Se):
    """remove an error network from a measured N-port. Se: 2N-port S of the error network, external ports first. From
    Sm = S11 + S12 G (1 - S22 G)^-1 S21:  X = S12^-1 (Sm - S11) S21^-1,  G = (1 + X S22)^-1 X"""
    s11, s12, s21, s22 = _blocks(Se)
    X = np.linalg.solve(s12, Sm - s11) @ np.linalg.inv(s21)
    I = np.broadcast_to(np.eye(Sm.shape[-1], dtype=complex), Sm.shape)
    return np.linalg.solve(I + X @ s22, X)


def _interp_per_omega(f_std, X_std, f):
    """an element known at the standards' frequencies, at the frequencies f. The imaginary part per omega (inductance,
    capacitance) is interpolated linearly in f. The real part (loss) is interpolated linearly in sqrt(f): exact for
    skin effect loss and for a constant DC resistance, so it also holds between the model's lowest frequency and
    fmax/20, where a thin line goes from one to the other. Both are held constant outside the standards' range (up to
    1.3: the real part was Re/sqrt(f), linear in f, which goes to zero towards DC and removed too little line loss
    below fmax/20 with a reference plane shift)"""
    im = X_std.imag / (2 * np.pi * f_std)[:, None, None]
    out = np.empty((len(f),) + X_std.shape[1:], dtype=complex)
    for a in range(X_std.shape[1]):
        for b in range(X_std.shape[2]):
            out[:, a, b] = (np.interp(np.sqrt(f), np.sqrt(f_std), X_std.real[:, a, b])
                            + 1j * np.interp(f, f_std, im[:, a, b]) * 2 * np.pi * f)
    return out


def _line_report(T_line, length, f, unit):
    """per mode: Z0 (circuit theory, per line), n_eff and loss in dB/mm of the calibrated line section. One line: one mode;
    a symmetric pair: common (index 0) and differential (index 1); more lines: n_eff and loss from the eigenvalues"""
    a, b, c, d = _blocks(T_line)
    N = a.shape[-1]
    w = 2 * np.pi * f
    out = []
    if N <= 2:
        if N == 1:
            modes = [('single', lambda m: m[..., 0, 0])]
        else:
            modes = [('common', lambda m: (m[..., 0, 0] + m[..., 0, 1] + m[..., 1, 0] + m[..., 1, 1]) / 2),
                     ('differential', lambda m: (m[..., 0, 0] - m[..., 0, 1] - m[..., 1, 0] + m[..., 1, 1]) / 2)]
        for name, mode in modes:
            ma, mb, mc, md = mode(a), mode(b), mode(c), mode(d)
            x = np.arccosh((ma + md) / 2)
            x = np.where(x.imag < 0, -x, x)
            gamma = x / (length * unit)
            z = np.sqrt(mb / mc)
            z = np.where(z.real < 0, -z, z)
            out.append({'mode': name, 'Z0': z, 'n_eff': gamma.imag * C0 / w, 'loss_dB_per_mm': 8.686 * gamma.real / 1000})
    else:
        # eigenvalues of T are exp(+-gamma L): keep the N forward waves (positive phase), sorted by n_eff
        g = np.log(np.linalg.eigvals(T_line)) / (length * unit)
        g = np.where(g.imag < 0, -g, g)
        g = np.take_along_axis(g, np.argsort(g.imag, axis=-1), axis=-1)[:, ::2][:, :N]
        for k in range(g.shape[-1]):
            out.append({'mode': f'mode {k + 1}', 'Z0': None, 'n_eff': g[:, k].imag * C0 / w,
                        'loss_dB_per_mm': 8.686 * g[:, k].real / 1000})
    return out


LINE_FROM_FRACTION = 100       # the line's L and C are taken from the standards from fmax / this value up
LOW_POINT_C_TOLERANCE = 0.03   # a point below fmax/20 is used if its capacitances agree this well with fmax/20.
                               # Solved standards agree within 0.1 % from fmax/100 up (single line, pair and the two
                               # rfcmim feeds, 2026-11-21); the rfcmim feeds at 10 MHz, known to be noisy, are 4 and
                               # 27 % off
LOW_POINT_L_MAX = 3.0          # and its inductance per length is at most this many times that at fmax/20


def calibrate(group, short, long, unit=1e-6):
    """Port elements and line of one port wall from its two calibration lines.

    Args:
        group (dict): the port wall, an entry of 'port_walls' in port_information.json
        short, long: the lines of length L and 2 L, each a tuple (frequencies in Hz, S [frequency, 2N, 2N] at 50 ohm),
            ports 1..N at one end in the order of group['ports'], N+1..2N at the other end. Frequencies above 0, in
            increasing order, the same for both
        unit: of the lengths, in m

    Returns a dict with the frequencies, the shunt Y and series Zs of the port, the line's A = log(T_line) / L, and the
    diagnostics. Raises ValueError."""
    (f1, S1), (f2, S2) = short, long
    if len(f1) != len(f2) or np.max(np.abs(f1 - f2)) > 1e-3 * np.max(f1):
        raise ValueError(f"port wall {group['side']}: the two standards were solved at different frequencies")
    if np.min(f1) <= 0:
        raise ValueError('the calibration lines have no line at 0 Hz: frequencies above 0 are needed')
    sym = lambda S: (S + S.swapaxes(-1, -2)) / 2            # the reciprocal part
    TL, T2L = s2t(sym(S1)), s2t(sym(S2))
    TLi = np.linalg.inv(TL)
    Ys, Zs = port_from_double(TLi @ T2L @ TLi)
    P = shunt_t(Ys) @ series_t(Zs)
    L = group['L']
    T_line = np.linalg.inv(P) @ TL @ np.linalg.inv(rev_t(P))
    A = _eig_fun(T_line, np.log) / L
    n = Ys.shape[-1]
    # Frequencies below fmax/20 (gds2palace 0.10.6 adds the model's lowest frequency) are there for the line's
    # resistance only, which does not follow sqrt(f) down to DC. Only the series resistance is taken from such a point:
    # R' of the line and the port's series R. At 10 MHz the thru is a small series resistor, well above the solver's
    # noise, but its inductance and capacitance and the port's capacitance are below it (rfcmim example, three runs:
    # R' 3.545 to 3.548 ohm/mm, port C 1.0 to 4.4 fF). Those are taken from the lowest regular frequency: L and C
    # unchanged, shunt loss in proportion to f. The diagnostics and the report use the regular frequencies only.
    #
    # 1.6 (gds2palace 0.11.1 solves the standards at more frequencies, three of them between fmax/100 and fmax/20):
    # the line's L and C are also taken from the points between fmax/100 and fmax/20, where a line over a thin
    # ground still changes (zero-length thru, 1760 um TopMetal2 line over Metal1, 50 GHz: residual below 2.5 GHz
    # -38 dB with L and C held from 2.5 GHz, -61 dB with the points at 0.5, 1 and 1.5 GHz). A low frequency point
    # can be noisy in other models, so each one is used only if it agrees with the point at fmax/20: the port's
    # capacitance and the line's capacitance per length within LOW_POINT_C_TOLERANCE, the line's inductance per
    # length not below and not more than LOW_POINT_L_MAX times it. The first point that fails and all below it are
    # used as before, for the resistance only.
    fmax = group.get('fmax_GHz')
    regular = f1 >= (fmax * 1e9 / 20 if fmax else f1[0]) * (1 - 1e-3)
    if not np.any(regular):
        regular = np.ones(len(f1), dtype=bool)
    k_ref = int(np.argmax(regular))
    rejected = []
    if fmax:
        per_omega = lambda M, k: M[k].imag.diagonal() / (2 * np.pi * f1[k])
        for k in range(k_ref - 1, -1, -1):
            if f1[k] < fmax * 1e9 / LINE_FROM_FRACTION * (1 - 1e-3):
                break
            with np.errstate(divide='ignore', invalid='ignore'):
                c_port = per_omega(Ys, k) / per_omega(Ys, k_ref)
                c_line = per_omega(A[:, n:, :n], k) / per_omega(A[:, n:, :n], k_ref)
                l_line = per_omega(A[:, :n, n:], k) / per_omega(A[:, :n, n:], k_ref)
            if (np.all(np.abs(c_port - 1) <= LOW_POINT_C_TOLERANCE) and np.all(np.abs(c_line - 1) <= LOW_POINT_C_TOLERANCE)
                    and np.all(l_line >= 1 - LOW_POINT_C_TOLERANCE) and np.all(l_line <= LOW_POINT_L_MAX)):
                regular[k] = True
            else:
                rejected = [float(x) for x in f1[:k + 1] if x >= fmax * 1e9 / LINE_FROM_FRACTION * (1 - 1e-3)]
                break
    k0 = int(np.argmax(regular))
    for k in np.flatnonzero(~regular):
        ratio = f1[k] / f1[k0]
        series_R = A[k, :n, n:].real.copy()
        A[k] = A[k0] * ratio
        A[k, :n, n:] = series_R + 1j * A[k0, :n, n:].imag * ratio
        Ys[k] = Ys[k0] * ratio
        Zs[k] = Zs[k].real + 1j * Zs[k0].imag * ratio
    f_all, Ys_all, Zs_all, A_all = f1, Ys, Zs, A
    f1, Ys, Zs, T_line = f1[regular], Ys[regular], Zs[regular], T_line[regular]
    w = 2 * np.pi * f1
    report = _line_report(T_line, L, f1, unit)
    doubtful = []
    C = Ys.imag / w[:, None, None]
    Ls = Zs.imag / w[:, None, None]
    for k in range(n):
        port = group['ports'][k]
        if np.any(C[:, k, k] < 0):
            doubtful.append(f'port {port}: negative port capacitance')
        if np.any(Ys.real[:, k, k] > Ys.imag[:, k, k]):
            doubtful.append(f'port {port}: the port loses more than it stores (the standards radiate, or the ground is far)')
        if np.any(np.abs(w * Ls[:, k, k]) > 0.1 / np.maximum(np.abs(w * C[:, k, k]), 1e-30)):
            doubtful.append(f'port {port}: large series part, the port is not the small shunt element the method assumes')
    n_max = math.sqrt(group.get('eps_max', 1e9)) * 1.05
    for m in report:
        if np.any(m['n_eff'] < 0.95) or np.any(m['n_eff'] > n_max):
            doubtful.append(f"{m['mode']} mode: n_eff {np.min(m['n_eff']):.3g} to {np.max(m['n_eff']):.3g} outside 1 to "
                            f"sqrt(eps_max) = {n_max / 1.05:.3g}")
    n_top = max(float(m['n_eff'][-1]) for m in report)
    valid = min(f1[-1], C0 / (n_top * 5 * L * unit)) if n_top > 0 else f1[-1]
    return {'f': f_all, 'Ys': Ys_all, 'Zs': Zs_all, 'A': A_all, 'regular': regular, 'report': report, 'doubtful': doubtful,
            'valid_to_GHz': valid / 1e9, 'rejected_low_points_GHz': [x / 1e9 for x in rejected]}


# ------------------------------------------------------------------------------------------------- frequencies and waves

REFERENCE_POINTS = (1 / 100, 1 / 50, 1 / 20, 1 / 10, 1 / 5, 1 / 2, 1)     # parts of the highest frequency


def line_frequencies(f, fmax, fmin=0.0):
    """The frequencies for the calibration lines of a model with the frequencies f: the same, without 0 Hz, and a few
    fixed points, so that a model with few or only low frequencies has the points that calibrate() checks with. fmin:
    the fixed points start here, the lowest frequency with energy in the excitation pulse."""
    fixed = [part * fmax for part in REFERENCE_POINTS if part * fmax >= fmin]
    return np.unique(np.concatenate(([x for x in np.asarray(f, dtype=float) if x > 0], fixed)))


def renormalize(S, z0, z_new):
    """S-parameters [frequency, N, N] with other real reference impedances: one for all ports, or one for each"""
    n = S.shape[-1]
    z0, z_new = (np.broadcast_to(np.asarray(z, dtype=float), (n,)) for z in (z0, z_new))
    # the waves a' = p a + q b and b' = q a + p b of a port, from V = sqrt(z) (a + b) and I = (a - b) / sqrt(z)
    p = np.diag((z0 + z_new) / (2 * np.sqrt(z0 * z_new)))
    q = np.diag((z0 - z_new) / (2 * np.sqrt(z0 * z_new)))
    return (q + p @ S) @ np.linalg.inv(p + q @ S)


def mirror_symmetric(a, b):
    """The waves of a calibration line with only the ports at one end excited, completed by its symmetry: the line is
    the same seen from the other end. a, b: [2N ports, N simulations, frequency]. Returns both as [2N, 2N, frequency]."""
    n = a.shape[0] // 2
    other = np.r_[n:2 * n, 0:n]
    return np.concatenate((a, a[other]), axis=1), np.concatenate((b, b[other]), axis=1)


def _matrix_exp(M):
    """exp(M) for a stack of matrices. Through the series and not the eigenvalues: at 0 Hz, the matrix of a line has
    only its resistance, and no complete set of eigenvectors."""
    norm = np.max(np.sum(np.abs(M), axis=-1), initial=0.0)
    halvings = max(0, int(math.ceil(math.log2(norm))) + 1) if norm > 0.5 else 0
    X = M / 2 ** halvings
    result = term = np.broadcast_to(np.eye(M.shape[-1], dtype=complex), M.shape)
    for k in range(1, 19):
        term = term @ X / k
        result = result + term
    for _ in range(halvings):
        result = result @ result
    return result


def line_section(A, length, z_scale=50.0):
    """cascade matrix of a line section from A = log(T) / length"""
    n = A.shape[-1] // 2
    scale = np.r_[np.full(n, 1.0), np.full(n, z_scale)]      # voltages and currents of the same size
    return _matrix_exp(A * length * scale[:, None] / scale) / scale[:, None] * scale


# ------------------------------------------------------------------------------------------------------- the device

def error_network(f, count, calibrated, inductances, unit=1e-6):
    """What lies between the ports of the simulation and the reference planes, as S-parameters at 50 ohm.

    Args:
        f: frequencies in Hz, can start at 0
        count: number of ports
        calibrated: [(group, result of calibrate())] of the port walls
        inductances: {port number: estimated inductance in H, or None} of the other ports
        unit: of the lengths, in m

    Returns S [frequency, 2 count, 2 count], external ports first, and one line of text for each port."""
    Se = np.zeros((len(f), 2 * count, 2 * count), dtype=complex)
    index = np.arange(count)
    Se[:, index, count + index] = 1
    Se[:, count + index, index] = 1
    method = {}

    def place(e, ports):
        n = len(ports)
        outside = [p - 1 for p in ports]
        rows = np.array(outside + [count + p for p in outside])
        Se[:, rows[:, None], rows[None, :]] = e
        assert e.shape[-1] == 2 * n

    unit_name = 'um' if abs(unit - 1e-6) < 1e-12 else f'x {unit:g} m'
    for group, cal in calibrated:
        E = shunt_t(_interp_per_omega(cal['f'], cal['Ys'], f)) @ series_t(_interp_per_omega(cal['f'], cal['Zs'], f))
        # the reference plane from the port wall: the user's shift from the layout edge, plus the extension that moved
        # the port wall outward
        extension, user_shift = float(group.get('extension', 0.0)), float(group.get('shift', 0.0))
        shift = user_shift + extension
        if shift:
            E = E @ line_section(_interp_per_omega(cal['f'], cal['A'], f), shift)
        place(t2s(E), group['ports'])
        if extension:
            where = (('at the layout edge' if not user_shift else f'{user_shift:g} {unit_name} into the layout')
                     + f' (port wall moved {extension:g} {unit_name} outward, feed extended)')
        else:
            where = ('at the wall' if not shift else f'{shift:g} {unit_name} into the layout' if shift > 0
                     else f'{-shift:g} {unit_name} outside the wall')
        for p in group['ports']:
            method[p] = f"calibrated at port wall {group['side']}, reference plane {where}"
    for p, inductance in inductances.items():
        if p not in method and inductance:
            place(t2s(series_t((2j * np.pi * f * inductance)[:, None, None])), [p])
            method[p] = f'estimated port inductance {inductance * 1e12:.3g} pH'
    return Se, [f'port {p}: {method.get(p, "not de-embedded")}' for p in range(1, count + 1)]


def deembed(f, S, z0, calibrated, inductances, unit=1e-6):
    """S-parameters of a device between the reference planes of its ports.

    Args:
        f, S, z0: frequencies in Hz, S [frequency, N, N], reference impedance of all ports or of each port. It stays
        calibrated, inductances, unit: see error_network()

    Returns S and one line of text for each port."""
    S = np.asarray(S, dtype=complex)
    Se, lines = error_network(np.asarray(f, dtype=float), S.shape[-1], calibrated, inductances, unit)
    return renormalize(deembed_s(renormalize(S, z0, 50.0), Se), 50.0, z0), lines


def record(group, cal):
    """The calibration of one port wall for <name>_deembedding.json, as in Palace models"""
    reg = cal['regular']
    f_reg, Ys_reg, Zs_reg = cal['f'][reg], cal['Ys'][reg], cal['Zs'][reg]
    w = 2 * np.pi * f_reg
    return {'side': group['side'], 'ports': group['ports'], 'D': group.get('D'), 'L': group['L'],
            'shift': group.get('shift', 0.0), 'extension': group.get('extension', 0.0),
            'gaps': {str(p['portnumber']): p['gap'] for p in group.get('port_details', [])},
            'frequencies_GHz': (f_reg / 1e9).tolist(),
            'line_resistance_also_solved_at_GHz': (cal['f'][~reg] / 1e9).tolist(),
            'low_points_not_used_for_L_and_C_GHz': cal['rejected_low_points_GHz'],
            'port_C_fF': (Ys_reg.imag / w[:, None, None] * 1e15).round(4).tolist(),
            'port_G_mS': (Ys_reg.real * 1e3).round(5).tolist(),
            'port_series_L_pH': (Zs_reg.imag / w[:, None, None] * 1e12).round(4).tolist(),
            'line': [{'mode': m['mode'], 'Z0_ohm': None if m['Z0'] is None else [round(float(abs(z)), 3) for z in m['Z0']],
                      'n_eff': [round(float(x), 4) for x in m['n_eff']],
                      'loss_dB_per_mm': [round(float(x), 4) for x in m['loss_dB_per_mm']]} for m in cal['report']],
            'valid_to_GHz': round(cal['valid_to_GHz'], 3),
            'warnings_from_generation': group.get('warnings', []), 'calibration_doubtful': cal['doubtful']}


def describe(group, cal):
    """The calibration of one port wall, as lines for the log"""
    f = cal['f'][cal['regular']]
    mid = len(f) // 2
    modes = ', '.join(f"{m['mode']}" + (f" Z0 {abs(m['Z0'][mid]):.4g} ohm" if m['Z0'] is not None else '')
                      + f", n_eff {m['n_eff'][mid]:.4g}, loss {m['loss_dB_per_mm'][mid]:.3g} dB/mm" for m in cal['report'])
    lines = [f"feed line at port wall {group['side']}, {f[mid] / 1e9:.4g} GHz: {modes}",
             f"calibration valid up to about {cal['valid_to_GHz']:.4g} GHz"]
    return lines + [f'WARNING, calibration doubtful: {warning}' for warning in cal['doubtful']]
