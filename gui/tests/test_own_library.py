"""setupSim uses gds2sim, and nothing called gds2palace or gds2openEMS: neither the stand-ins nor the real packages,
which somebody may have installed. A model script that says one of these names runs with gds2sim too.

    python -m pytest tests/test_own_library.py
"""
import ast
import glob
import json
import os
import subprocess
import sys

import pytest

import setupsim

PACKAGE = os.path.dirname(setupsim.__file__)
MODULES = sorted(os.path.basename(path)[:-3] for path in glob.glob(os.path.join(PACKAGE, "*.py")))
OLD_NAMES = ("gds2palace", "gds2openEMS")


@pytest.mark.parametrize("module", MODULES)
def test_no_module_imports_the_old_names(module):
    with open(os.path.join(PACKAGE, module + ".py"), encoding="utf-8") as f:
        tree = ast.parse(f.read())
    imported = [alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names]
    imported += [node.module or "" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)]
    assert not [name for name in imported if name.split(".")[0] in OLD_NAMES]


@pytest.fixture
def environment(tmp_path):
    """An environment whose gds2palace and gds2openEMS are other packages, which must not be loaded."""
    for name in OLD_NAMES:
        (tmp_path / "other" / name).mkdir(parents=True)
        (tmp_path / "other" / name / "__init__.py").write_text(f"raise RuntimeError('another {name} was loaded')\n")
    return dict(os.environ, PYTHONPATH=str(tmp_path / "other"), QT_QPA_PLATFORM="offscreen")


def python(environment, *arguments):
    result = subprocess.run([sys.executable, *arguments], capture_output=True, text=True, timeout=180, env=environment)
    assert result.returncode == 0, result.stderr
    return result.stdout


def test_every_module_loads_with_other_packages_under_the_old_names(environment):
    code = ("import importlib, sys\n"
            f"for name in {MODULES!r}:\n"
            "    if name != '__main__':\n"
            "        importlib.import_module('setupsim.' + name)\n"
            f"print(sorted(set({OLD_NAMES!r}) & set(sys.modules)))")
    assert python(environment, "-c", code).splitlines()[-1] == "[]"


OLD_SCRIPT = """from {package} import *
import {package}
settings = {{}}
settings['fstop'] = 10e9
settings['SubstrateFile'] = utilities.get_stackup_path("{stackup}")
print("built with", simulation_setup.__name__, {package}.__version__)
"""


@pytest.mark.parametrize("package, stackup, module", [
    ("gds2palace", "SG13G2_FEM_300um.xml", "gds2sim.scripting.util_simulation_setup"),
    ("gds2openEMS", "SG13G2_FDTD_300um.xml", "gds2sim.simulators.openems.util_simulation_setup")])
def test_an_old_script_runs_with_gds2sim(environment, tmp_path, package, stackup, module):
    if package == "gds2openEMS":
        pytest.importorskip("CSXCAD")
    script = tmp_path / "old_model.py"
    script.write_text(OLD_SCRIPT.format(package=package, stackup=stackup))
    runner = os.path.join(PACKAGE, "run_with_overrides.py")
    assert f"built with {module} " in python(environment, runner, str(script), "--set", "preview_only=True")


def test_an_old_script_is_imported_with_gds2sim(environment, tmp_path):
    script = tmp_path / "old_model.py"
    script.write_text(OLD_SCRIPT.format(package="gds2palace", stackup="SG13G2_FEM_300um.xml") + """
ports = simulation_setup.all_simulation_ports()
ports.add_port(simulation_setup.simulation_port(portnumber=1, voltage=1, port_Z0=50, source_layernum=201,
                                                target_layername='TopMetal2', direction='x'))
settings['simulation_ports'] = ports
simulation_setup.create_palace([1], settings)
""")
    code = ("import json, sys\nfrom setupsim.script_probe import probe_script\n"
            "result = probe_script(sys.argv[1])\n"
            "print(json.dumps([result.error, result.create_call, len(result.ports)]))")
    error, create_call, ports = json.loads(python(environment, "-c", code, str(script)).splitlines()[-1])
    assert error == "" and create_call == "create_palace" and ports == 1
