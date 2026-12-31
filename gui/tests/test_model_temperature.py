# The field "Model temperature" and the stackup: without temperature coefficients in the stackup, a temperature
# changes nothing in the model, so the field is greyed and the script gets no temperature.
#
# Run from the folder gui:   python -m pytest tests

import os
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))
sys.path.insert(0, HERE)

from gds2sim.core import utilities  # noqa: E402
from test_one_window import layout, program  # noqa: E402,F401
from test_openems_window import script_text, settings_file  # noqa: E402

WITH = utilities.get_stackup_path("SG13G2_FEM_FDTD_300um.xml").replace("\\", "/")
WITHOUT = utilities.get_stackup_path("SG13G2_FEM_300um.xml").replace("\\", "/")


def field(window):
    return window.mesh_tab.form.fields["temperature"]


@pytest.mark.parametrize("simulator", ["palace", "elmer", "openems", "mom25d"])
def test_the_field_is_greyed_for_a_stackup_without_temperature_coefficients(program, tmp_path, simulator):  # noqa: F811
    path = settings_file(tmp_path, layout(tmp_path), simulator=simulator, stackup=WITHOUT, temperature=85.0,
                         fstart=1.0, fstop=30.0)
    window = program(path)
    assert not field(window).widget.isEnabled() and field(window).widget.text() == ""
    assert field(window)._reason.text() == "The stackup has no temperature coefficients"
    assert "settings['temperature']" not in script_text(window)

    # another stackup: the field is back, with what the file had
    window.file_tab.set_XML_file(WITH)
    assert field(window).widget.isEnabled() and field(window).value() == 85.0
    assert "settings['temperature'] = 85" in script_text(window)


def test_the_field_is_as_before_for_a_stackup_with_temperature_coefficients(program, tmp_path):  # noqa: F811
    path = settings_file(tmp_path, layout(tmp_path), simulator="palace", stackup=WITH, temperature=85.0)
    window = program(path)
    assert field(window).widget.isEnabled() and field(window).value() == 85.0
    assert field(window)._reason is None
    window.choose_simulator("elmer")        # a new form: asked again
    assert field(window).widget.isEnabled() and field(window).value() == 85.0
