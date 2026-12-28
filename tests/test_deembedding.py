"""The estimated inductance of lumped ports, taken out of S-parameters (results/deembedding.py)."""
import json
import os
import subprocess
import sys

import numpy as np
import pytest

import gds2sim
from gds2sim.results import deembedding
from gds2sim.results.touchstone import read_touchstone

F = np.array([0.0, 10e9, 50e9, 100e9])


def record(number, x=0, y=15, length=10, direction="Z", **more):
    return dict(portnumber=number, Z0=50, direction=direction, length=length, width=max(x, y), xmin=0, xmax=x, ymin=0,
                ymax=y, zmin=0, zmax=length, **more)


def series(inductance, z0):
    """A series inductance between two ports of unequal impedance"""
    z = 2j * np.pi * F * inductance
    a, b = z0
    total = z + a + b
    s21 = 2 * np.sqrt(a * b) / total
    return np.array([[(z + b - a) / total, s21], [s21, (z + a - b) / total]]).transpose(2, 0, 1)


@pytest.mark.parametrize("z0", [(50, 50), (50, 20)])
def test_the_inductance_of_the_ports_is_gone(z0):
    """40 pH, of which the ports have 10 and 25. Without them 5 pH are left, also at 0 Hz, where a line has no Z matrix."""
    s = deembedding.remove_series_inductance(series(40e-12, z0), F, [10e-12, 25e-12], z0)
    assert np.allclose(s, series(5e-12, z0), atol=1e-12)


def strip_by_integration(length, width, n=20000):
    """The same inductance from its definition, uniform current in a strip without thickness: mu0 / (4 pi width^2) times
    the integral of 1/distance over all pairs of points. Along the strip in closed form, across it numerically."""
    edges = width * np.linspace(0, 1, n + 1)**3             # finer where the two filaments are close
    y = (edges[1:] + edges[:-1]) / 2
    pair = 2 * (length * np.arcsinh(length / y) - np.sqrt(length**2 + y**2) + y)
    return 1e-7 * 1e-6 * np.sum(2 * (width - y) * pair * np.diff(edges)) / width**2


@pytest.mark.parametrize("length, width", [(10, 1), (7.71, 12), (1, 1), (0.64, 4.96), (1, 20), (1.57, 81.1), (0.54, 122.8)])
def test_inductance_of_a_flat_strip(length, width):
    """narrow and wide ports. The formula used until December 2026 gave 5 pH for the last one, the strip has 0.003"""
    assert deembedding.flat_strip_inductance(length, width) == pytest.approx(strip_by_integration(length, width), rel=2e-3)


def test_a_wider_port_has_less_inductance():
    values = [deembedding.flat_strip_inductance(1, width) for width in (0.1, 1, 3, 10, 30, 100, 1000)]
    assert all(b < a for a, b in zip(values, values[1:])) and values[-1] > 0
    # long and narrow: the known limit 2e-7 l (ln(2 l / w) + 1/2)
    assert deembedding.flat_strip_inductance(100, 1) == pytest.approx(2e-7 * 100e-6 * (np.log(200) + 0.5), rel=0.01)


def test_wide_port_against_a_port_wall_calibration():
    """the ports of gds2palace's example calibrated_boxwall_ports (zero_length_thru), 1.08 x 15 um: the calibration in
    Palace found 0.09 pH at 50 GHz. The estimate knows no return path, so it is not exact, but it must have the right size
    (it was 0.36 pH until December 2026)"""
    assert 0.045e-12 < deembedding.flat_strip_inductance(1.08, 15.0) < 0.18e-12


def test_elements_are_in_parallel_and_pillars_stay():
    one = deembedding.port_inductances([record(1)])[1]
    assert one == pytest.approx(deembedding.flat_strip_inductance(10, 15)) and 1e-12 < one < 4e-12
    found = deembedding.port_inductances([record(1), record(2, element=1), record(2, element=2), record(3, x=15),
                                          record(4, x=5, y=15, direction="X"), record(5, x=1)])
    assert found == {1: one, 2: pytest.approx(one / 2), 3: None, 4: one, 5: one}


def test_the_same_numbers_as_the_script_of_gds2openems(tmp_path):
    pytest.importorskip("skrf")
    s = series(40e-12, (50, 50))
    rows = [" ".join(f"{v:.9e}" for v in [f, *(part for i, j in ((0, 0), (1, 0), (0, 1), (1, 1))
                                             for part in (m[i, j].real, m[i, j].imag))]) for f, m in zip(F, s)]
    (tmp_path / "line.s2p").write_text("# Hz S RI R 50\n" + "\n".join(rows) + "\n", encoding="utf-8")
    records = [record(1), record(2, y=4)]
    (tmp_path / "port_information.json").write_text(json.dumps({"ports": records, "unit": 1e-6}), encoding="utf-8")
    script = os.path.join(os.path.dirname(gds2sim.__file__), "scripts", "deembed_openEMS.py")
    done = subprocess.run([sys.executable, script, str(tmp_path / "line.s2p")], capture_output=True, text=True)
    expected = read_touchstone(str(tmp_path / "line_deembedded.s2p"))
    found = deembedding.port_inductances(records)
    ours = deembedding.remove_series_inductance(s, F, [found[1], found[2]])
    assert np.allclose(ours, expected.s, atol=1e-6), done.stdout + done.stderr


def test_a_negative_length_of_an_older_model_counts_as_positive():
    """Models built before the fix wrote a negative length for in-plane ports with '-x' or '-y' (openEMS)."""
    forward = dict(record(1, direction="Y", x=9, y=15, length=15), width=9)
    backward = dict(record(1, direction="Y", x=-9, y=-15, length=-15), width=-9)
    assert deembedding.port_inductances([backward])[1] == pytest.approx(deembedding.port_inductances([forward])[1])
    # two halves of a GSG port: in parallel, half of one, not a large negative value
    both = deembedding.port_inductances([dict(forward, element=1), dict(backward, element=2)])[1]
    assert both == pytest.approx(deembedding.port_inductances([forward])[1] / 2)
