"""Numbers from S-parameters: results/numbers.py. The data are made from circuits whose values are known.

Run: python -m pytest tests/test_result_numbers.py
"""
import numpy as np
import pytest

from gds2sim import results
from gds2sim.results import numbers

F = np.linspace(1e9, 60e9, 60)
OMEGA = 2 * np.pi * F


def from_y(y, z0=50.0):
    one = np.eye(y.shape[1])
    return np.array([(one - z0 * step) @ np.linalg.inv(one + z0 * step) for step in y])


def coil(inductance=1e-9, resistance=2.0, capacitance=50e-15):
    """An inductor between two ports, with a capacitor from each port to ground."""
    series = 1 / (resistance + 1j * OMEGA * inductance)
    y = np.zeros((len(F), 2, 2), complex)
    y[:, 0, 0] = y[:, 1, 1] = series + 1j * OMEGA * capacitance
    y[:, 0, 1] = y[:, 1, 0] = -series
    return results.SParameters("coil.s2p", F, from_y(y), 50.0, note="de-embedded")


def capacitor(capacitance=100e-15, inductance=200e-12, resistance=1.0):
    """A capacitor to ground at one port, with the inductance and resistance of its connection in series."""
    z = resistance + 1j * OMEGA * inductance + 1 / (1j * OMEGA * capacitance)
    return results.SParameters("cap.s1p", F, ((z - 50) / (z + 50)).reshape(-1, 1, 1), 50.0)


def test_the_values_of_an_inductor():
    found = numbers.passive_values(coil(), "inductor", "series", [10e9, 10.4e9])
    assert found["inductance_h"] == pytest.approx(1e-9) and found["resistance_ohm"] == pytest.approx(2.0)
    assert found["taken_at_hz"] == 1e9 and found["q"] == pytest.approx(2 * np.pi * 1e9 * 1e-9 / 2.0)
    assert found["self_resonance_hz"] is None, "the series branch alone has none"
    assert found["connection"] == "series" and "Y12" in found["definition"] and found["note"] == "de-embedded"
    at = found["at"]
    assert at[0]["hz"] == at[1]["hz"] == 10e9, "the nearest point of the file, and it is named"
    assert at[0]["q"] == pytest.approx(2 * np.pi * 10e9 * 1e-9 / 2.0) and not at[0]["above_self_resonance"]


@pytest.mark.parametrize("connection, to_ground", [("differential", 25e-15), ("single_ended", 50e-15)])
def test_the_self_resonance_of_an_inductor_depends_on_its_connection(connection, to_ground):
    found = numbers.passive_values(coil(), "inductor", connection, [40e9])
    exact = np.sqrt(1 / (1e-9 * to_ground) - (2.0 / 1e-9) ** 2) / (2 * np.pi)
    assert found["self_resonance_hz"] == pytest.approx(exact, rel=2e-3), "on a grid of 1 GHz"
    assert found["q_peak_at_hz"] < found["self_resonance_hz"] and found["q_peak"] > found["q"]
    assert found["at"][0]["above_self_resonance"] and found["at"][0]["inductance_h"] < 0


def test_the_values_of_a_capacitor():
    found = numbers.passive_values(capacitor(), "capacitor", frequencies=[2e9])
    assert found["connection"] == "one_port"
    assert found["capacitance_f"] == pytest.approx(100e-15, rel=2e-3) and found["resistance_ohm"] == pytest.approx(1.0)
    assert found["self_resonance_hz"] == pytest.approx(1 / (2 * np.pi * np.sqrt(200e-12 * 100e-15)), rel=2e-3)
    assert found["at"][0]["q"] == pytest.approx(-(2 * np.pi * 2e9 * 200e-12 - 1 / (2 * np.pi * 2e9 * 100e-15)))


def test_no_value_at_0_hz():
    data = coil()
    data.frequencies = np.concatenate([[0.0], F[1:]])
    assert numbers.passive_values(data, "inductor", "series")["taken_at_hz"] == F[1]


@pytest.mark.parametrize("device, connection, words", [
    ("inductor", "", "needs the connection"), ("inductor", "floating", "needs the connection"),
    ("resistor", "series", "inductor or capacitor"),
])
def test_what_is_not_guessed(device, connection, words):
    with pytest.raises(results.ResultError, match=words):
        numbers.passive_values(coil(), device, connection)


def test_more_than_two_ports_have_no_l_and_q():
    data = results.SParameters("x.s3p", F, np.zeros((len(F), 3, 3), complex))
    with pytest.raises(results.ResultError, match="one or two ports"):
        numbers.passive_values(data)


def test_the_summary_of_s_parameters():
    found = numbers.summary(coil(), ["s21", "S11"], [10e9])
    assert (found["ports"], found["points"], found["f_start_hz"], found["f_stop_hz"]) == (2, 60, 1e9, 60e9)
    assert found["passive"] and found["reciprocity_max_difference"] < 1e-9 and found["z0_ohm"] == 50.0
    assert list(found["parameters"]) == ["S21", "S11"]
    s21 = found["parameters"]["S21"]
    assert s21["db_max_at_hz"] == 1e9 and s21["db_min_at_hz"] == 60e9 and s21["db_min"] < s21["db_max"] < 0
    value = coil().value(2, 1)[9]
    assert s21["at"] == [{"hz": 10e9, "db": round(20 * np.log10(abs(value)), 3),
                          "phase_deg": round(float(np.angle(value, deg=True)), 2)}]
    assert list(numbers.summary(coil())["parameters"]) == ["S11", "S21", "S22"], "without names: i >= j"


def test_data_that_are_not_passive_or_not_reciprocal():
    data = coil()
    data.s = data.s.copy()
    data.s[20, 1, 0] *= 1.5
    found = numbers.summary(data)
    assert not found["passive"] and found["largest_singular_value"] > 1
    assert found["largest_singular_value_at_hz"] == F[20] and found["reciprocity_max_difference"] > 0.1


@pytest.mark.parametrize("filled_with", [0, 1])
def test_a_port_that_was_not_excited(filled_with):
    # only port 1 was excited: the file has a fixed place for S12 and S22, filled with 0, or with 0 dB (which is 1)
    data = coil()
    data.s = data.s.copy()
    data.s[:, :, 1] = filled_with
    assert numbers.ports_not_solved(data) == [2] and numbers.ports_not_solved(coil()) == []
    found = numbers.summary(data)
    assert found["ports_not_solved"] == [2] and found["passive"] is None and found["largest_singular_value"] is None
    assert list(found["parameters"]) == ["S11", "S21"], "what was solved"
    asked = numbers.summary(data, ["S21", "S12"], [10e9])["parameters"]
    assert "at" in asked["S21"] and asked["S12"] == {"not_solved": "port 2 was not excited in this run"}
    with pytest.raises(results.ResultError, match="port 2: that port was not excited"):
        numbers.passive_values(data, "inductor", "series")


def test_ports_that_the_caller_knows_were_not_excited():
    # a file that was made from one with a port that was not excited, e.g. de-embedded: it doesn't show it
    found = numbers.summary(coil(), not_solved=[2])
    assert found["ports_not_solved"] == [2] and found["passive"] is None and list(found["parameters"]) == ["S11", "S21"]
    with pytest.raises(results.ResultError, match="not excited"):
        numbers.passive_values(coil(), "inductor", "series", not_solved=[2])


def test_names_of_s_parameters():
    assert numbers.parameter("S21", 2) == (2, 1) and numbers.parameter(" s12,1 ", 12) == (12, 1)
    assert numbers.parameter("S3_10", 12) == (3, 10)
    with pytest.raises(results.ResultError, match="no S31 in a file with 2 ports"):
        numbers.parameter("S31", 2)
    with pytest.raises(results.ResultError, match="is no S-parameter"):
        numbers.parameter("Z11", 2)
    assert len(numbers.default_parameters(4)) == 10 and len(numbers.default_parameters(6)) == 11
