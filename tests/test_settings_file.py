"""A settings file of setupSim as the model, without a window: scripting/settings_file.py

Run: python -m pytest tests/test_settings_file.py
"""
import json
import os
import subprocess
import sys

import gdstk
import pytest

from gds2sim.core.messages import ModelError
from gds2sim.scripting import read_script, settings_file

PORTS = [{"portnumber": number, "source_layernum": 200 + number, "target_layername": None, "from_layername": "Metal1",
          "to_layername": "TopMetal2", "direction": "Z", "port_Z0": 50.0, "voltage": 1.0} for number in (1, 2)]
# as setupSim saves them: frequencies in GHz
VALUES = {"unit": 1e-06, "purpose": [0], "GdsFile": "line.gds", "SubstrateFile": "SG13G2_FEM_FDTD_300um.xml",
          "cellname": "", "preprocess_gds": False, "merge_polygon_size": 0.0, "fill_factor_correction": False,
          "variable_overrides": {}, "fstart": 0.0, "fstop": 40.0, "fstep": 10.0, "margin": 50.0, "air_around": 50.0,
          "refined_cellsize": 5.0, "meshsize_max": 70.0, "cells_per_wavelength": 10.0, "order": 2,
          "conductor_model": "surface", "adaptive_mesh_iterations": 0, "boundary": ["ABC"] * 6,
          "complex_coarse_solve": True, "solver_maxits": 400, "solver_tol": 1e-06, "model_basename": "line"}


def model(tmp_path, values=VALUES, name="line.simcfg", **more):
    """A settings file with its layout: a line over a plane, a via port at each end. The stackup comes with gds2sim."""
    cell = gdstk.Cell("line")
    for (x1, y1, x2, y2), layer in (((0, -10, 200, 10), 134), ((-20, -40, 220, 40), 8), ((0, -10, 2, 10), 201),
                                    ((198, -10, 200, 10), 202)):
        cell.add(gdstk.rectangle((x1, y1), (x2, y2), layer=layer))
    library = gdstk.Library()
    library.add(cell)
    library.write_gds(str(tmp_path / "line.gds"))
    path = tmp_path / name
    data = {"application": "setupEM", "data_format": "1.0", "saved_values": dict(values), "ports": PORTS,
            "elmer_mode": False, **more}
    path.write_text(json.dumps(data, indent=4), encoding="utf-8")
    return str(path)


def content(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def test_a_settings_file_is_read(tmp_path):
    found = settings_file.read(model(tmp_path))
    assert found.simulator.name == "palace" and found.physics == "em"
    assert found.script == str(tmp_path / "line.py"), "next to the settings file, if it names no folder"
    assert os.path.isfile(found.values["SubstrateFile"]), "the stackup that comes with gds2sim"
    assert os.path.samefile(found.values["GdsFile"], tmp_path / "line.gds")
    assert content(found.path)["saved_values"]["GdsFile"] == "line.gds", "reading changes nothing"
    assert settings_file.read(model(tmp_path, simulator="openems")).simulator.name == "openems"
    assert settings_file.read(model(tmp_path, elmer_mode=True)).simulator.name == "elmer"


def test_the_script_goes_where_the_file_says(tmp_path):
    found = settings_file.read(model(tmp_path, dict(VALUES, sim_path="models", model_basename="coil")))
    assert found.script == str(tmp_path / "models" / "coil.py")
    elsewhere = str(tmp_path / "elsewhere").replace("\\", "/")
    assert settings_file.read(model(tmp_path, dict(VALUES, sim_path=elsewhere))).script == \
        str(tmp_path / "elsewhere" / "line.py")


def test_the_script_is_the_model_of_the_file(tmp_path):
    written = settings_file.write_script(model(tmp_path))
    assert written.state == "written" and os.path.isfile(written.script)
    found = read_script.read_model(written.script)
    assert found.simulator.name == "palace" and found.error is None
    assert found.settings["fstop"] == 40e9 and found.settings["refined_cellsize"] == 5.0
    assert found.excite_ports == [[1], [2]]


def test_the_settings_file_names_its_script(tmp_path):
    path = model(tmp_path, klayout={"piece": "A"})
    written = settings_file.write_script(path)
    data = content(path)
    with open(written.script, encoding="utf-8") as f:
        assert data["script_state"] == settings_file.text_checksum(f.read())
    assert data["written_with"] == "line.py" and data["klayout"] == {"piece": "A"}, "what else is in the file stays"
    assert data["saved_values"] == VALUES
    before = os.path.getmtime(path), os.path.getmtime(written.script)
    assert settings_file.write_script(path).state == "unchanged"
    assert (os.path.getmtime(path), os.path.getmtime(written.script)) == before


def test_a_change_of_the_settings_file_gives_a_new_script(tmp_path):
    path = model(tmp_path)
    script = settings_file.write_script(path).script
    data = content(path)
    data["saved_values"]["fstop"] = 60.0
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f)
    assert settings_file.write_script(path).state == "written"
    assert read_script.read_model(script).settings["fstop"] == 60e9


def test_a_script_that_was_changed_is_kept(tmp_path):
    path = model(tmp_path)
    script = settings_file.write_script(path).script
    with open(script, "a", encoding="utf-8") as f:
        f.write("# my change\n")
    written = settings_file.write_script(path)
    assert written.state == "kept" and "was changed" in written.note
    with open(script, encoding="utf-8") as f:
        assert f.read().endswith("# my change\n")
    # ... and one that setupSim edits in place
    path = model(tmp_path, written_with="line.py", script_state=settings_file.EDITED)
    assert "edited in place" in settings_file.write_script(path).note


def test_a_script_of_the_same_name_that_is_not_from_this_file_is_kept(tmp_path):
    (tmp_path / "line.py").write_text("print('mine')\n", encoding="utf-8")
    path = model(tmp_path)
    written = settings_file.write_script(path)
    assert written.state == "kept" and "is there already" in written.note
    assert (tmp_path / "line.py").read_text(encoding="utf-8") == "print('mine')\n"
    assert "written_with" not in content(path)


BARE = {key: VALUES[key] for key in ("unit", "purpose", "GdsFile", "SubstrateFile", "cellname")}


def test_a_file_of_a_layout_tool_gets_the_start_values_of_setupsim(tmp_path):
    # the KLayout export writes the layout, the stackup and the ports
    found = settings_file.read(model(tmp_path, BARE, name="coil_em.simcfg"))
    assert {"fstart", "fstop", "refined_cellsize", "boundary", "margin"} <= set(found.filled)
    assert found.values["fstop"] == 50.0, "in GHz, as a settings file has it"
    assert "engine" not in found.filled and "numThreads" not in found.filled, "how it runs is not part of the model"
    assert found.script == str(tmp_path / "coil_em.py"), "named as the settings file"
    model_read = read_script.read_model(settings_file.write_script(found.path).script)
    assert model_read.error is None and model_read.settings["fstop"] == 50e9
    assert settings_file.read(model(tmp_path)).filled == [], "a file that setupSim saved has them all"


def test_start_values_only_of_settings_that_are_used(tmp_path):
    found = settings_file.read(model(tmp_path, BARE))
    assert "adaptive_mesh_iterations" in found.filled and "amr_tol" not in found.filled
    assert found.values["adaptive_mesh_iterations"] == 0
    found = settings_file.read(model(tmp_path, dict(BARE, adaptive_mesh_iterations=3)))
    assert "amr_tol" in found.filled


def test_a_port_that_setupsim_refuses(tmp_path):
    path = model(tmp_path, ports=[dict(PORTS[0], to_layername="")])
    with pytest.raises(ModelError, match="Port 1 is incomplete"):
        settings_file.write_script(path)
    assert not os.path.exists(tmp_path / "line.py")


# ---------------------------------------------------------------- changing a settings file

def test_values_are_written_into_the_file(tmp_path):
    path = model(tmp_path, klayout={"piece": "A"})
    done = settings_file.change(path, {"fstop": 60e9, "refined_cellsize": 2, "fpoint": [24e9, 60e9], "order": 3.0})
    assert done.changes == {"fstop": (40e9, 60e9), "refined_cellsize": (5.0, 2), "fpoint": (None, [24e9, 60e9]),
                            "order": (2, 3.0)}
    data = content(path)
    saved = data["saved_values"]
    assert saved["fstop"] == 60.0 and saved["fpoint"] == [24.0, 60.0], "in GHz, as setupSim saves them"
    assert saved["order"] == 3 and isinstance(saved["order"], int)
    assert saved["GdsFile"] == "line.gds" and data["klayout"] == {"piece": "A"}, "the rest of the file stays"
    found = read_script.read_model(settings_file.write_script(path).script)
    assert found.settings["fstop"] == 60e9 and found.settings["refined_cellsize"] == 2
    # the same value again: nothing to do, and the file is not written
    before = os.path.getmtime(path)
    assert settings_file.change(path, {"fstop": 60e9}).changes == {}
    assert os.path.getmtime(path) == before


def test_a_setting_is_taken_out_of_the_file(tmp_path):
    path = model(tmp_path)
    assert settings_file.change(path, {"meshsize_max": None}).changes == {"meshsize_max": (70.0, None)}
    assert "meshsize_max" not in content(path)["saved_values"]
    assert "meshsize_max" in settings_file.read(path).filled, "the start value of setupSim holds"


@pytest.mark.parametrize("values, text", [
    ({"order": 7}, "must be"), ({"refined_cellsize": -1}, "must be"), ({"conductor_model": "gold"}, "must be"),
    ({"refined_cellsize": "fine"}, "must be"), ({"preprocess_gds": "yes"}, "true or false"),
    ({"fstopp": 1e9}, "Did you mean 'fstop'"), ({"energy_limit": -50}, "another simulator"),
    ({"no_gui": True}, "no setting of a model"), ({"wall_extension": 5}, "not offered"),
    ({"fstop": "high"}, "must be"), ({"fpoint": ["24 GHz"]}, "can't be"),
])
def test_what_can_not_be_used_changes_nothing(tmp_path, values, text):
    path = model(tmp_path)
    before = content(path)
    with pytest.raises(ModelError, match=text):
        settings_file.change(path, {"fstart": 1e9, **values})
    assert content(path) == before, "not the good value either"


def test_another_simulator(tmp_path):
    path = model(tmp_path)
    done = settings_file.change(path, {"energy_limit": -50}, simulator="openems")
    assert done.simulator.name == "openems" and content(path)["simulator"] == "openems"
    assert settings_file.read(path).simulator.name == "openems"
    assert content(path)["saved_values"]["conductor_model"] == "surface", "for the way back"
    assert "create_openems" in settings_file.script_text(settings_file.read(path))
    settings_file.change(path, simulator="elmer")
    assert content(path)["elmer_mode"] is True and "simulator" not in content(path)
    with pytest.raises(ModelError, match="is an EM model"):
        settings_file.change(path, simulator="elmer_thermal")


def test_a_file_whose_script_was_changed_is_not_changed(tmp_path):
    path = model(tmp_path)
    script = settings_file.write_script(path).script
    settings_file.change(path, {"fstop": 60e9})        # the script is as it was written: the file is the model
    assert settings_file.write_script(path).state == "written"
    with open(script, "a", encoding="utf-8") as f:
        f.write("# my change\n")
    before = content(path)
    with pytest.raises(ModelError, match="would not reach the model"):
        settings_file.change(path, {"fstop": 70e9})
    assert content(path) == before


def test_what_is_no_settings_file(tmp_path):
    with pytest.raises(ModelError, match="neither .simcfg nor .tsimcfg"):
        settings_file.read(str(tmp_path / "line.py"))
    (tmp_path / "empty.simcfg").write_text("{}", encoding="utf-8")
    with pytest.raises(ModelError, match="no saved_values"):
        settings_file.read(str(tmp_path / "empty.simcfg"))
    (tmp_path / "text.simcfg").write_text("hello", encoding="utf-8")
    with pytest.raises(ModelError, match="is no settings file"):
        settings_file.read(str(tmp_path / "text.simcfg"))
    assert settings_file.is_settings_file("a.SIMCFG") and settings_file.is_settings_file("a.tsimcfg")
    assert not settings_file.is_settings_file("a.py")


def test_as_a_command(tmp_path):
    path = model(tmp_path)
    done = subprocess.run([sys.executable, "-m", "gds2sim.scripting.settings_file", path, "--json"],
                          capture_output=True, text=True)
    result = json.loads(done.stdout[done.stdout.index("{"):])
    assert result["state"] == "written" and result["simulator"] == "palace" and result["start_values"] == []
    assert os.path.isfile(result["script"])
