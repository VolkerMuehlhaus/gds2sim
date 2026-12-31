# The model temperature and a stackup without temperature coefficients: the temperature changes nothing there, and
# the model says so.
#
# Run from the root of the repository:   python -m pytest

import os

import pytest

from gds2sim import simulators
from gds2sim import util_stackup_reader as stackup_reader
from gds2sim.core import temperature, utilities
from test_mom25d import line

WITH = "SG13G2_FEM_FDTD_300um.xml"
WITHOUT = os.path.join("legacy", "SG13G2_FEM_300um.xml")


def materials(name):
    return stackup_reader.read_substrate(os.path.join(utilities.get_stackup_dir(), name))[0]


def test_which_stackup_has_temperature_coefficients():
    assert temperature.has_coefficients(materials(WITH))
    assert not temperature.has_coefficients(materials(WITHOUT))
    assert not temperature.has_coefficients(None)


def test_the_lines_about_a_model_temperature():
    told = temperature.lines(materials(WITH), 85)
    assert told[0].startswith("Temperature 85 degC: conductivity and Rs from the temperature coefficients of ")
    told = temperature.lines(materials(WITHOUT), 85)
    assert len(told) == 1 and told[0].startswith("WARNING: settings['temperature'] = 85 degC has no effect")


@pytest.mark.parametrize("stackup, warned", [(WITH, False), (WITHOUT, True)])
def test_a_model_says_that_its_temperature_has_no_effect(tmp_path, capsys, stackup, warned):
    path = os.path.join(utilities.get_stackup_dir(), stackup)
    simulators.get("mom25d").read(line(tmp_path, stackup=path, temperature=85))
    assert ("has no effect" in capsys.readouterr().out) == warned
    simulators.get("mom25d").read(line(tmp_path, stackup=path))
    assert "has no effect" not in capsys.readouterr().out, "no temperature, nothing to say"
