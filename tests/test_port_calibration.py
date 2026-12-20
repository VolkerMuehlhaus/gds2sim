"""The calibration of port walls from S-parameters (results/port_calibration.py): ideal circuits, and the same result as
combine_extend_snp.py, which does it for Palace models."""
import json
import os

import numpy as np
import pytest

from gds2sim.results import port_calibration as calibration

C0 = 299792458.0
F = np.r_[0.0, np.linspace(0.5e9, 100e9, 100)]


def feed (f, length_um, modes):
    """cascade matrix of one line, or of a pair (common and differential mode), with loss that has a DC part"""
    w = 2 * np.pi * f
    parts = []
    for Z0, n_eff, R, G in modes:
        L, C = Z0 * n_eff / C0, n_eff / C0 / Z0
        series = R * np.sqrt(1 + f / 5e9) + 1j * w * L
        shunt = G * w * C + 1j * w * C
        A = np.zeros((len(f), 2, 2), dtype=complex)
        A[:, 0, 1], A[:, 1, 0] = series, shunt
        parts.append(calibration.line_section(A, length_um * 1e-6))
    if len(parts) == 1:
        return parts[0]
    even, odd = parts
    out = np.empty((len(f), 4, 4), dtype=complex)
    for a in range(2):
        for b in range(2):
            mean, half = (even[:, a, b] + odd[:, a, b]) / 2, (even[:, a, b] - odd[:, a, b]) / 2
            out[:, 2 * a, 2 * b] = out[:, 2 * a + 1, 2 * b + 1] = mean
            out[:, 2 * a, 2 * b + 1] = out[:, 2 * a + 1, 2 * b] = half
    return out


def port (f, capacitance, inductance, coupling=None):
    w = 2j * np.pi * f
    C = np.atleast_2d(capacitance) if coupling is None else np.array([[capacitance, coupling], [coupling, capacitance]])
    L = np.eye(len(C)) * inductance
    return calibration.shunt_t(w[:, None, None] * C) @ calibration.series_t(w[:, None, None] * L)


MODES = {1: [(50, 2.0, 4000, 0.002)], 2: [(60, 2.2, 4000, 0.005), (42, 2.0, 4500, 0.002)]}


def model (n, device_um=300, shift=0.0):
    """(group, short, long, S of the device with ports, S without)"""
    P = port(F, 4e-15, 1e-12) if n == 1 else port(F, 4e-15, 1e-12, -0.5e-15)
    L = 130.0
    group = {"side": "xmin", "ports": list(range(1, n + 1)), "L": L, "fmax_GHz": 100.0, "eps_max": 11.9, "D": 32.5,
             "shift": shift, "port_details": [{"portnumber": k + 1, "gap": 1.0} for k in range(n)]}
    back = calibration.rev_t(P)
    lines = [calibration.t2s(P @ feed(F, k * L, MODES[n]) @ back)[1:] for k in (1, 2)]
    inner = feed(F, device_um - 2 * shift, MODES[n])
    raw = calibration.t2s(P @ feed(F, device_um, MODES[n]) @ back)
    return group, (F[1:], lines[0]), (F[1:], lines[1]), raw, calibration.t2s(inner)


@pytest.mark.parametrize("shift", [0.0, 40.0])
@pytest.mark.parametrize("n", [1, 2])
def test_ideal_circuits_come_out_again(n, shift):
    """The ports of a line are removed, with the line up to the reference plane, at all frequencies and at 0 Hz."""
    group, short, long, raw, inner = model(n, shift=shift)
    other = {**group, "side": "xmax", "ports": [p + n for p in group["ports"]]}
    cal = calibration.calibrate(group, short, long)
    S, lines = calibration.deembed(F, raw, 50.0, [(group, cal), (other, cal)], {})
    assert np.abs(raw - inner).max() > 0.05
    assert np.abs(S - inner)[F >= 1e9].max() < 1e-6         # from fmax / 100 up everything is measured
    assert np.abs(S - inner).max() < 3e-4                   # at 0 Hz, the values of 0.5 GHz are used
    assert len(lines) == 2 * n and "calibrated at port wall xmax" in lines[-1]
    assert cal["doubtful"] == []


def test_same_result_as_for_palace(tmp_path):
    """combine_extend_snp.py with the same S-parameters, written as files of Palace."""
    rf = pytest.importorskip("skrf")
    from gds2sim.scripts import combine_extend_snp as palace
    group, short, long, raw, _ = model(2, shift=25.0)
    group["standards"] = [{"output": "L"}, {"output": "2L"}]
    other = {**group, "side": "xmax", "ports": [3, 4]}
    for name, (f, S) in (("L", short), ("2L", long)):
        os.makedirs(tmp_path / name)
        head = ["f (GHz)"] + [t for j in range(1, 5) for i in range(1, 5)
                              for t in (f"|S[{i}][{j}]| (dB)", f"arg(S[{i}][{j}]) (deg.)")]
        rows = [", ".join([repr(float(x / 1e9))] + [repr(float(v)) for j in range(4) for i in range(4) for v in
                                             (20 * np.log10(abs(s[i, j])), np.degrees(np.angle(s[i, j])))])
                for x, s in zip(f, S)]
        (tmp_path / name / "port-S.csv").write_text(", ".join(head) + "\n" + "\n".join(rows) + "\n")
    device = rf.Network(f=F[1:], f_unit="Hz", s=raw[1:], z0=50)
    device.write_touchstone(str(tmp_path / "device.s4p"), form="db")
    info = {"unit": 1e-6, "port_walls": [group, other], "ports": []}
    palace.calibrated_deembedding(str(tmp_path / "device.s4p"), info, str(tmp_path))
    expected = rf.Network(str(tmp_path / "device_deembedded.s4p")).s

    cals = [(g, calibration.calibrate(g, short, long)) for g in (group, other)]
    S, lines = calibration.deembed(F[1:], raw[1:], 50.0, cals, {})
    assert np.abs(S - expected).max() < 1e-7
    sidecar = json.loads((tmp_path / "device_deembedding.json").read_text())
    assert lines == sidecar["ports"]
    for ours, theirs in zip([calibration.record(*pair) for pair in cals], sidecar["port_walls"]):
        assert ours.keys() == theirs.keys()
        for key in ("port_C_fF", "port_series_L_pH", "frequencies_GHz"):
            np.testing.assert_allclose(ours[key], theirs[key], atol=2e-4)
        assert [m["mode"] for m in ours["line"]] == ["common", "differential"]


def test_other_impedances_of_the_ports():
    rf = pytest.importorskip("skrf")
    _, _, _, raw, _ = model(1)
    old, new = [50, 50], [30, 120.0]
    network = rf.Network(f=F, f_unit="Hz", s=raw, z0=50)
    network.renormalize(new)
    np.testing.assert_allclose(calibration.renormalize(raw, old, new), network.s, atol=1e-12)
    np.testing.assert_allclose(calibration.renormalize(calibration.renormalize(raw, old, new), new, old), raw, atol=1e-12)


def test_ports_inside_the_layout_lose_their_estimated_inductance():
    """The same as results/deembedding.py does in a model without port walls."""
    from gds2sim.results import deembedding
    _, _, _, raw, _ = model(1)
    S, lines = calibration.deembed(F, raw, [50, 70], [], {1: 5e-12, 2: None})
    np.testing.assert_allclose(S, deembedding.remove_series_inductance(raw, F, [5e-12, 0], [50, 70]), atol=1e-10)
    assert lines == ["port 1: estimated port inductance 5 pH", "port 2: not de-embedded"]


def test_half_of_the_simulations_of_a_symmetric_line():
    group, (f, S), *_ = model(2)
    a = np.moveaxis(np.broadcast_to(np.eye(4) + 0.01j * np.roll(np.eye(4), 2, axis=0), S.shape), 0, 2)
    b = np.einsum("fij,jkf->ikf", S, a)
    full_a, full_b = calibration.mirror_symmetric(a[:, :2], b[:, :2])
    np.testing.assert_allclose(full_a, a, atol=1e-12)
    np.testing.assert_allclose(full_b, b, atol=1e-9)


def test_frequencies_for_the_lines():
    f = calibration.line_frequencies(np.linspace(0, 100e9, 3), 100e9)
    assert f[0] == 1e9 and 5e9 in f and 50e9 in f and f[-1] == 100e9
    assert calibration.line_frequencies([60e9, 70e9], 70e9, fmin=50e9).tolist() == [60e9, 70e9]
    with pytest.raises(ValueError, match="above 0"):
        group, _, _, raw, _ = model(1)
        calibration.calibrate(group, (F, raw), (F, raw))
