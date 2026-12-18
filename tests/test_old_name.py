"""compat/gds2palace: existing scripts and programs import gds2palace and get gds2sim.

Each test runs in a fresh Python, the first one also in the parent folder of this repository: a folder called gds2sim
there must not be taken for the package.
"""
import os
import subprocess
import sys

import pytest

pytest.importorskip("gds2palace")
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SAME_MODULES = """
import os
from gds2palace import *
import gds2sim, gds2palace, gds2palace.util_gds_reader
from gds2palace import util_thermal_map
from gds2palace.util_stackup_reader import PEC_MATERIAL_NAME
import gds2sim.scripting.util_simulation_setup, gds2sim.core.layout.gds_reader
assert simulation_setup is util_simulation_setup is gds2sim.scripting.util_simulation_setup
assert gds2palace.util_gds_reader is gds2sim.core.layout.gds_reader is gds_reader
assert util_thermal_map.__name__ == util_thermal_map.__spec__.name == "gds2sim.core.thermal.map"
assert gds2palace.__version__.endswith("+gds2sim")
assert os.path.isfile(utilities.get_stackup_path("SG13G2_FEM_300um.xml"))
assert utilities.get_scripts_dir() and utilities.get_agents_guide_path()
import importlib.util
assert list(importlib.util.find_spec("gds2palace").submodule_search_locations) == list(gds2sim.__path__)
print("ok")
"""


def python(*args, cwd=REPO):
    result = subprocess.run([sys.executable, "-W", "error::ImportWarning", *args], capture_output=True, text=True,
                            timeout=120, cwd=cwd)
    assert result.returncode == 0, result.stderr
    return result.stdout


@pytest.mark.parametrize("cwd", [REPO, os.path.dirname(REPO)], ids=["repository", "parent folder"])
def test_both_names_give_the_same_modules(cwd):
    assert python("-c", SAME_MODULES, cwd=cwd).splitlines()[-1] == "ok"


def test_a_name_that_does_not_exist_gives_the_usual_error():
    out = python("-c", "try:\n    from gds2palace import no_such_module\nexcept ImportError as e:\n    print(e)")
    assert "no_such_module" in out


@pytest.mark.parametrize("module", ["gds2palace.scripts.combine_extend_snp", "gds2sim.scripts.combine_extend_snp",
                                    "gds2palace.scripts.check_palace", "gds2palace.util_thermal_devices",
                                    "gds2sim.core.thermal.devices"])
def test_command_line_tools(module):
    assert "usage" in python("-m", module, "--help").lower()


def test_smoke_tests_find_their_models():
    code = ("from gds2sim.scripts import check_elmer, check_palace\n"
            "print(check_elmer.testdata_dir()); print(check_palace.testdata_dir())")
    assert "None" not in python("-c", code)


def test_the_settings_list_of_the_stand_in_is_up_to_date():
    """programs find the settings that gds2palace reads in the files of its folder: python tools/update_stand_in.py"""
    import importlib.util
    spec = importlib.util.spec_from_file_location("update_stand_in", os.path.join(REPO, "tools", "update_stand_in.py"))
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    with open(tool.LIST, encoding="utf-8") as f:
        assert f.read() == tool.text()
    import gds2palace
    assert os.path.normcase(os.path.dirname(gds2palace.__file__)) == os.path.normcase(os.path.dirname(tool.LIST))
    assert {"margin", "refined_cellsize", "conductor_model", "fstop", "no_gui"} <= set(tool.names())


def test_a_port_of_a_script_shows_its_parameter_names():
    """setupEM reads the arguments of the ports when it imports a model script, by the names of the parameters"""
    import inspect
    from gds2palace import simulation_setup
    names = list(inspect.signature(simulation_setup.simulation_port.__init__).parameters)
    assert names[:5] == ["self", "portnumber", "voltage", "port_Z0", "source_layernum"]
