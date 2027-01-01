"""compat/gds2openEMS: existing openEMS scripts import gds2openEMS and get gds2sim.

Needs the Python modules of openEMS (CSXCAD, openEMS), which are not on PyPI: skipped without them. Each test runs in
a fresh Python.
"""
import os
import subprocess
import sys

import pytest

from gds2sim.scripting import old_names

pytest.importorskip("CSXCAD")
pytest.importorskip("openEMS")
pytest.importorskip("gds2openEMS")
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHORT = {"stackup_reader", "gds_reader", "utilities", "simulation_setup"}
HOME = os.path.join(REPO, "src", "gds2sim", "simulators", "openems")

SAME_MODULES = """
import os
from gds2openEMS import *
import gds2sim, gds2openEMS, gds2openEMS.util_gds_reader
from gds2openEMS import util_simulation_setup as setup
from gds2openEMS.util_stackup_reader import PEC_MATERIAL_NAME
from gds2sim.simulators import openems
assert simulation_setup is setup is gds2openEMS.util_simulation_setup is openems.util_simulation_setup
# the stackup reader is the one for all simulators: the same module as under the old name gds2palace
assert gds2openEMS.util_stackup_reader is gds2sim.util_stackup_reader is stackup_reader is openems.stackup_reader
# the GDSII reader has its own module, with everything of the reader for all simulators
assert gds2openEMS.util_gds_reader is openems.util_gds_reader is gds_reader
assert gds_reader.all_polygons_list is gds2sim.core.layout.gds_reader.all_polygons_list
assert gds_reader._polygons_by_spec is gds2sim.core.layout.gds_reader._polygons_by_spec
assert util_meshlines is openems.util_meshlines is gds2sim.mesh.grid.meshlines is gds2openEMS.util_meshlines
assert utilities is openems.util_utilities
assert setup.__name__ == setup.__spec__.name == "gds2sim.simulators.openems.util_simulation_setup"
assert gds2openEMS.__version__ == openems.__version__ + "+gds2sim"
# the old openEMS stackups are legacy stackups now: still found, with a note that names the unified one
path = utilities.get_stackup_path("SG13G2_FDTD_300um.xml")
legacy = os.path.join(os.path.dirname(gds2sim.__file__), "XML_stackups", "legacy")
assert os.path.isfile(path) and os.path.dirname(path) == legacy
# only the stackups for all simulators (FEM and FDTD in the name) and for MoM 2.5D in the main folder, and openEMS
# finds them there
from gds2sim.core.utilities import for_all_simulators, for_mom_only
main = os.path.dirname(legacy)
assert all(for_all_simulators(name) or for_mom_only(name) for name in os.listdir(main) if name.endswith(".xml"))
assert os.path.dirname(utilities.get_stackup_path("SG13G2_FEM_FDTD_300um.xml")) == main
# a legacy stackup only for its own kind of simulator: openEMS doesn't take the old FEM files
try:
    utilities.get_stackup_path("SG13G2_FEM_300um.xml")
    raise AssertionError("openEMS took a FEM stackup")
except FileNotFoundError:
    pass
print("ok")
"""


def gds2openems_names():
    """the modules of gds2openEMS that are not in simulators/openems any more, from the table of old names"""
    package = old_names.PACKAGES["gds2openEMS"]
    return {old: new for old, new in package.modules.items() if old not in SHORT and new != package.home + "." + old}


def python(*args):
    result = subprocess.run([sys.executable, "-W", "error::ImportWarning", *args], capture_output=True, text=True,
                            timeout=120, cwd=REPO)
    assert result.returncode == 0, result.stderr
    return result.stdout


def test_both_names_give_the_same_modules():
    assert python("-c", SAME_MODULES).splitlines()[-1] == "ok"


def test_moved_modules_have_their_old_name():
    names = gds2openems_names()
    assert set(names) == {"util_stackup_reader", "util_meshlines"}
    for old, new in names.items():
        code = (f"import importlib; old = importlib.import_module('gds2openEMS.{old}')\n"
                f"assert old is importlib.import_module('gds2sim.{new}'); print('ok')")
        assert python("-c", code).splitlines()[-1] == "ok"


def test_via_mark_of_gds2openems_scripts():
    """add_rectangle and add_polygon of gds2openEMS take is_via; the reader for all simulators keeps the mark"""
    from gds2sim.core.layout.gds_reader import all_polygons_list
    polygons = all_polygons_list()
    polygons.add_rectangle(0, 0, 1, 1, 19, is_via=True)
    polygons.add_polygon([[0, 0], [1, 0], [1, 1]], 19, is_via=True)
    polygons.add_rectangle(0, 0, 1, 1, 8)
    assert [p.is_via for p in polygons.polygons] == [True, True, False]


# two holes on one outline, drawn with bridges ("keyholes") along y = 15: the outline touches itself
KEYHOLE = [(0, 0), (40, 0), (40, 30), (0, 30), (0, 15), (10, 15), (10, 20), (15, 20), (15, 15), (25, 15), (25, 20),
           (30, 20), (30, 10), (25, 10), (25, 15), (15, 15), (15, 10), (10, 10), (10, 15), (0, 15)]


@pytest.mark.parametrize("reader, pieces", [("gds2sim.core.layout.gds_reader", "several"),
                                            ("gds2sim.simulators.openems.util_gds_reader", "one")])
def test_openems_reads_polygons_as_drawn(tmp_path, reader, pieces):
    """Holes drawn as keyholes: the reader cuts the polygon into valid pieces for gmsh. An openEMS model takes it
    as drawn: the cuts add edges and mesh lines, and gds2openEMS never made them."""
    import importlib
    import gdstk
    library = gdstk.Library()
    library.new_cell("top").add(gdstk.Polygon(KEYHOLE, layer=8))
    name = str(tmp_path / "keyhole.gds")
    library.write_gds(name)
    read_gds = importlib.import_module(reader).read_gds
    polygons = [p for p in read_gds(name, [8], purposelist=[0]).polygons if p.layernum == 8]
    if pieces == "one":
        assert len(polygons) == 1 and len(polygons[0].pts_x) == len(KEYHOLE)
    else:
        assert len(polygons) > 1


@pytest.mark.parametrize("name", sorted(name[:-3] for name in os.listdir(HOME)
                                        if name.endswith(".py") and name != "__init__.py"))
def test_every_module_has_its_old_name(name):
    assert name not in gds2openems_names(), f"{name} is in the table of old names as moved, and still in simulators/openems"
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
