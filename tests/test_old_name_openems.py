"""compat/gds2openEMS: existing openEMS scripts import gds2openEMS and get gds2sim.

Needs the Python modules of openEMS (CSXCAD, openEMS), which are not on PyPI: skipped without them. Each test runs in
a fresh Python.
"""
import os
import subprocess
import sys

import pytest

pytest.importorskip("CSXCAD")
pytest.importorskip("openEMS")
pytest.importorskip("gds2openEMS")
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = os.path.join(REPO, "src", "gds2sim", "simulators", "openems")

SAME_MODULES = """
import os
from gds2openEMS import *
import gds2sim, gds2openEMS, gds2openEMS.util_gds_reader
from gds2openEMS import util_simulation_setup as setup
from gds2openEMS.util_stackup_reader import PEC_MATERIAL_NAME
from gds2sim.simulators import openems
assert simulation_setup is setup is gds2openEMS.util_simulation_setup is openems.util_simulation_setup
assert gds2openEMS.util_gds_reader is openems.util_gds_reader is gds_reader
assert util_meshlines is openems.util_meshlines and stackup_reader is openems.util_stackup_reader
assert utilities is openems.util_utilities
assert setup.__name__ == setup.__spec__.name == "gds2sim.simulators.openems.util_simulation_setup"
assert gds2openEMS.__version__ == openems.__version__ + "+gds2sim"
path = utilities.get_stackup_path("SG13G2_FDTD_300um.xml")
assert os.path.isfile(path) and os.path.dirname(path) == os.path.join(os.path.dirname(openems.__file__), "stackups")
# each kind of stackup in its own folder: a program that lists one must not offer the other
assert not [name for name in os.listdir(os.path.dirname(path)) if "FEM" in name]
assert not [name for name in os.listdir(os.path.join(os.path.dirname(gds2sim.__file__), "stackups")) if "FDTD" in name]
print("ok")
"""


def python(*args):
    result = subprocess.run([sys.executable, "-W", "error::ImportWarning", *args], capture_output=True, text=True,
                            timeout=120, cwd=REPO)
    assert result.returncode == 0, result.stderr
    return result.stdout


def test_both_names_give_the_same_modules():
    assert python("-c", SAME_MODULES).splitlines()[-1] == "ok"


@pytest.mark.parametrize("name", sorted(name[:-3] for name in os.listdir(HOME)
                                        if name.endswith(".py") and name != "__init__.py"))
def test_every_module_has_its_old_name(name):
    if name == "convert2settings_gui":
        pytest.importorskip("PySide6")
    code = (f"import importlib; old = importlib.import_module('gds2openEMS.{name}')\n"
            f"assert old is importlib.import_module('gds2sim.simulators.openems.{name}'); print('ok')")
    assert python("-c", code).splitlines()[-1] == "ok"


def test_a_name_that_does_not_exist_gives_the_usual_error():
    out = python("-c", "try:\n    from gds2openEMS import no_such_module\nexcept ImportError as e:\n    print(e)")
    assert "no_such_module" in out


def test_the_converter_runs_as_a_program():
    assert "usage" in python("-m", "gds2openEMS.convert2settings", "--help").lower()


def test_the_version_of_the_stand_in_is_the_one_of_the_code():
    import re
    with open(os.path.join(REPO, "compat", "gds2openEMS", "pyproject.toml"), encoding="utf-8") as f:
        packaged = re.search(r'^version = "(.+)"', f.read(), re.M).group(1)
    with open(os.path.join(HOME, "__init__.py"), encoding="utf-8") as f:
        code = re.search(r"""^__version__ = ['"](.+)['"]""", f.read(), re.M).group(1)
    assert packaged == code + "+gds2sim"


def test_the_other_simulators_load_without_openems():
    code = "import sys, gds2sim.simulators; print(sorted({'CSXCAD', 'openEMS'} & sys.modules.keys()))"
    assert python("-c", code).strip() == "[]"
