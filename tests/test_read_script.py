"""Reading the model of a model script without building it: scripting/read_script.py

Run: python -m pytest tests/test_read_script.py
"""
import json
import os
import subprocess
import sys

import pytest

from gds2sim.core.messages import ModelError
from gds2sim.scripting import read_script
from gds2sim.scripting import util_simulation_setup as simulation_setup

SCRIPT = """
import os
from gds2sim.palace import *

settings = dict(unit=1e-6, margin=50, air_around=50, refined_cellsize=5, meshsize_max=70, fpoint=[10e9], no_gui=True)
settings['SubstrateFile'] = 'SG13G2_FEM_FDTD_300um.xml'
materials_list, dielectrics_list, metals_list = stackup_reader.read_substrate(
    utilities.get_stackup_path(settings['SubstrateFile']))
allpolygons = gds_reader.all_polygons_list()
allpolygons.add_rectangle(0, -10, 200, 10, 134)
allpolygons.add_rectangle(-20, -40, 220, 40, 8)
allpolygons.add_rectangle(0, -10, 0, 10, 201)
allpolygons.add_rectangle(200, -10, 200, 10, 202)
simulation_ports = simulation_setup.all_simulation_ports()
for number in (1, 2):
    simulation_ports.add_port(simulation_setup.simulation_port(portnumber=number, voltage=1, port_Z0=50,
        source_layernum=200 + number, from_layername='Metal1', to_layername='TopMetal2', direction='z'))
settings.update(simulation_ports=simulation_ports, materials_list=materials_list, dielectrics_list=dielectrics_list,
                metals_list=metals_list, allpolygons=allpolygons, model_basename='line',
                sim_path=os.path.join(os.path.dirname(os.path.abspath(__file__)), 'palace_model', 'line_data'))
print('before the model')
BUILD
print('after the model')
open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ran_to_the_end'), 'w').close()
"""
PALACE = "simulation_setup.create_palace(simulation_ports.all_active_excitations(), settings)"


def script(tmp_path, build=PALACE):
    path = tmp_path / "line.py"
    path.write_text(SCRIPT.replace("BUILD", build), encoding="utf-8")
    return str(path)


def test_the_model_of_a_script_is_read_and_nothing_is_built(tmp_path, capsys):
    before = (os.getcwd(), list(sys.argv), list(sys.path), simulation_setup.create_model)
    found = read_script.read_model(script(tmp_path))
    assert found.simulator.name == "palace" and found.error is None
    assert found.model.model_basename == "line" and len(found.model.simulation_ports.ports) == 2
    assert not any(message.level == "error" for message in found.messages)
    # the script ended where it would have built the model
    assert "before the model" in capsys.readouterr().out
    assert not (tmp_path / "ran_to_the_end").exists()
    assert not (tmp_path / "palace_model").exists(), "no folder, no mesh, no input file"
    # and this process is as it was
    assert (os.getcwd(), list(sys.argv), list(sys.path), simulation_setup.create_model) == before


@pytest.mark.parametrize("build, name", [
    ("simulation_setup.create_elmer(simulation_ports.all_active_excitations(), settings)", "elmer"),
    ("simulation_setup.create_model(simulation_ports.all_active_excitations(), settings)", "palace"),
])
def test_the_simulator_is_the_one_that_the_script_builds_for(tmp_path, build, name):
    assert read_script.read_model(script(tmp_path, build)).simulator.name == name


def test_other_values_for_settings(tmp_path):
    found = read_script.read_model(script(tmp_path), {"refined_cellsize": 1.5})
    assert found.model.settings["refined_cellsize"] == 1.5


def test_a_model_that_can_not_be_read_has_its_error_as_a_message(tmp_path):
    found = read_script.read_model(script(tmp_path), {"conductor_model": "gold"})
    assert found.model is None and isinstance(found.error, ModelError)
    assert [(message.level, message.setting) for message in found.messages] == [("error", "conductor_model")]


def test_a_script_without_a_model(tmp_path):
    with pytest.raises(ModelError, match="ended without building a model"):
        read_script.read_model(script(tmp_path, "pass"))
    assert (tmp_path / "ran_to_the_end").exists()
    with pytest.raises(ModelError, match="doesn't exist"):
        read_script.read_model(str(tmp_path / "none.py"))
    with pytest.raises(ZeroDivisionError):      # an error of the script is its own
        read_script.read_model(script(tmp_path, "1 / 0"))
    assert simulation_setup.create_model.__module__ == simulation_setup.__name__, "put back after an error too"


def test_a_script_must_not_catch_the_end(tmp_path):
    """A script with its own try/except around the model still ends there."""
    build = "try:\n    " + PALACE + "\nexcept Exception:\n    print('caught')"
    found = read_script.read_model(script(tmp_path, build))
    assert found.model is not None and not (tmp_path / "ran_to_the_end").exists()


def test_the_report_for_a_program(tmp_path):
    data = read_script.report(script(tmp_path))
    assert data["simulator"] == "palace" and data["errors"] == 0
    assert data["model"] == {"name": "line", "folder": str(tmp_path / "palace_model" / "line_data"), "unit_m": 1e-6,
                             "refined_cellsize": 5, "ports": 2}
    assert data["mesh_size"]["values"] == {"accurate": 2.0, "quick": 5.0}
    assert "before the model" in data["output"]
    json.dumps(data)
    assert "ended without building a model" in read_script.report(script(tmp_path, "pass"))["error"]
    assert "stopped before it built a model" in read_script.report(script(tmp_path, "raise SystemExit(3)"))["error"]


def test_the_command(tmp_path):
    """As a program starts it: a process of its own, JSON on its output"""
    done = subprocess.run([sys.executable, "-m", "gds2sim.scripting.read_script", script(tmp_path), "--json",
                           "--set", "refined_cellsize=2.0"], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    data = json.loads(done.stdout)
    assert data["model"]["refined_cellsize"] == 2.0 and data["simulator_label"]
    text = subprocess.run([sys.executable, "-m", "gds2sim.scripting.read_script", script(tmp_path)],
                          capture_output=True, text=True)
    assert "refined_cellsize: 2 (accurate), 5 (quick)" in text.stdout


def test_an_openems_script(tmp_path):
    pytest.importorskip("CSXCAD")
    build = ("from gds2sim.openems import simulation_setup as openems_setup\n"
             "settings.update(fstart=0, fstop=50e9, Boundaries=['PEC'] * 6, cells_per_wavelength=20, energy_limit=-40)\n"
             "openems_setup.create_openems(None, settings)")
    found = read_script.read_model(script(tmp_path, build))
    assert found.simulator.name == "openems"
    assert found.simulator.suggest_mesh_size(found.model).values == {}
