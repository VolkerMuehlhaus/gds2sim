"""A model that starts with a layout: what the layout holds, a new settings file for it, and its ports (the MCP
server's inspect_layout, new_settings_file and set_ports)."""
import json
import os

import gdstk
import pytest

from gds2sim.core import utilities
from gds2sim.core.layout import inspect
from gds2sim.core.messages import ModelError
from gds2sim.scripting import read_script, settings_file

STACKUP = "SG13G2_FEM_FDTD_300um.xml"
PORTS = [{"portnumber": number, "source_layernum": 200 + number, "from_layername": "Metal1",
          "to_layername": "TopMetal2", "direction": "Z"} for number in (1, 2)]


def layout(tmp_path):
    """a line over a plane, a port shape at each end (a rectangle and a line), and a layer that no stackup reads"""
    cell = gdstk.Cell("line")
    for (x1, y1, x2, y2), layer in (((0, -10, 200, 10), 134), ((-20, -40, 220, 40), 8), ((0, -10, 2, 10), 201),
                                    ((200, -10, 200, 10), 202), ((0, 0, 5, 5), 77)):
        cell.add(gdstk.rectangle((x1, y1), (x2, y2), layer=layer))
    library = gdstk.Library()
    library.add(cell)
    path = str(tmp_path / "line.gds")
    library.write_gds(path)
    return path


def test_what_a_layout_holds(tmp_path):
    data = inspect.describe(layout(tmp_path), utilities.stackup_path(STACKUP))
    assert data["cell"] == "line" and data["bbox"] == [-20.0, -40.0, 220.0, 40.0]
    layers = {entry["layer"]: entry for entry in data["layers"]}
    assert layers[134]["stackup_role"] == ["conductor TopMetal2"] and layers[134]["smallest_shape_side"] == 20.0
    assert layers[8]["stackup_role"] == ["conductor Metal1"]
    assert "not a part of a model" in layers[77]["stackup_role"][0]
    assert "port and heat source layers" in layers[201]["stackup_role"][0]
    assert data["port_shapes"] == [
        {"layer": 201, "datatype": 0, "bbox": [0.0, -10.0, 2.0, 10.0], "kind": "area"},
        {"layer": 202, "datatype": 0, "bbox": [200.0, -10.0, 200.0, 10.0], "kind": "line"}]
    assert 126 in data["stackup_layers_without_shapes"] and 134 not in data["stackup_layers_without_shapes"]
    json.dumps(data)        # plain data
    # without a stackup: the layers as they are
    assert "stackup_role" not in inspect.describe(layout(tmp_path))["layers"][0]


def test_a_layout_that_can_not_be_read(tmp_path):
    with pytest.raises(ModelError, match="is not a file"):
        inspect.describe(str(tmp_path / "none.gds"))
    (tmp_path / "text.gds").write_text("no layout")
    with pytest.raises(ModelError):
        inspect.describe(str(tmp_path / "text.gds"))
    assert "not found, used the design cell 'line'" in inspect.describe(layout(tmp_path), cellname="other")["notes"][0]


def test_a_new_settings_file_is_a_model_with_start_values(tmp_path):
    path = str(tmp_path / "line.simcfg")
    found = settings_file.new(path, layout(tmp_path), utilities.stackup_path(STACKUP), "openems")
    assert found.simulator.name == "openems" and found.data["ports"] == [] and found.data["application"] == "setupEM"
    assert os.path.samefile(found.values["GdsFile"], tmp_path / "line.gds")
    assert "fstop" in found.filled, "every other setting has its start value"
    with pytest.raises(ModelError, match="exists already"):
        settings_file.new(path, layout(tmp_path), utilities.stackup_path(STACKUP))
    with pytest.raises(ModelError, match="ends with .simcfg"):
        settings_file.new(str(tmp_path / "line.json"), layout(tmp_path), utilities.stackup_path(STACKUP))
    with pytest.raises(ModelError, match="layout file .* is not a file"):
        settings_file.new(str(tmp_path / "b.simcfg"), str(tmp_path / "none.gds"), utilities.stackup_path(STACKUP))
    with pytest.raises(ModelError, match="its simulator can be palace or elmer or openems"):
        settings_file.new(str(tmp_path / "c.simcfg"), layout(tmp_path), utilities.stackup_path(STACKUP), "elmer_thermal")
    thermal = settings_file.new(str(tmp_path / "line.tsimcfg"), layout(tmp_path), utilities.stackup_path(STACKUP))
    assert thermal.simulator.name == "elmer_thermal" and "ports" not in thermal.data


def test_ports_make_it_a_model_that_can_be_read(tmp_path):
    path = str(tmp_path / "line.simcfg")
    settings_file.new(path, layout(tmp_path), utilities.stackup_path(STACKUP))
    found = settings_file.set_ports(path, PORTS)
    assert found.data["ports"][0] == {"portnumber": 1, "source_layernum": 201, "target_layername": None,
                                      "from_layername": "Metal1", "to_layername": "TopMetal2", "direction": "Z",
                                      "port_Z0": 50.0, "voltage": 1.0}, "as the Ports tab of setupSim saves it"
    report = read_script.report(settings_file.write_script(path).script)
    assert report["errors"] == 0 and report["model"]["ports"] == 2


def test_ports_that_can_not_be_used(tmp_path):
    path = str(tmp_path / "line.simcfg")
    settings_file.new(path, layout(tmp_path), utilities.stackup_path(STACKUP))
    for ports, said in (([{"portnumber": 1, "source_layernum": 201, "direction": "X"}], "needs a target layer"),
                        ([{**PORTS[0], "to_layername": "Gold"}], "the stackup has no layer 'Gold'"),
                        ([{**PORTS[0], "layer": 3}], "A port has no entry layer"),
                        ([{"source_layernum": 201}], "needs its portnumber"),
                        ({"portnumber": 1}, "a list with one entry per port")):
        with pytest.raises(ModelError, match=said):
            settings_file.set_ports(path, ports)
    assert json.load(open(path))["ports"] == [], "nothing was written"
    thermal = str(tmp_path / "line.tsimcfg")
    settings_file.new(thermal, layout(tmp_path), utilities.stackup_path(STACKUP))
    with pytest.raises(ModelError, match="thermal model"):
        settings_file.set_ports(thermal, PORTS)
