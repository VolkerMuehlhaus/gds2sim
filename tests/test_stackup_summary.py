"""A stackup file as plain data: what a program tells someone about it (the MCP server's describe_stackup)."""
import pytest

from gds2sim.core import stackup_summary, utilities
from gds2sim.core.messages import ModelError


def shipped(name="SG13G2_FEM_FDTD_300um.xml"):
    return utilities.stackup_path(name)


def test_the_layers_with_their_heights():
    data = stackup_summary.describe(shipped())
    layers = {layer["name"]: layer for layer in data["layers_bottom_to_top"]}
    top = layers["TopMetal2"]
    assert (top["gds_layer"], top["type"], top["material"]) == (134, "conductor", "TopMetal2")
    assert (top["zmin"], top["zmax"], top["thickness"]) == (295.1, 298.1, 3.0)
    assert layers["TopVia2"]["type"] == "via" and layers["TopVia2"]["zmax"] == top["zmin"]
    heights = [layer["zmin"] for layer in data["layers_bottom_to_top"]]
    assert heights == sorted(heights), "from the bottom up"
    assert data["dielectrics"][0]["name"] == "AIR" and data["dielectrics"][0]["zmax"] == 600.0
    assert set(data["simulators"]) == {"FDTD", "FEM_EM", "MOM", "FEM_thermal"}
    assert "SG13G2" in data["description"] and data["warnings"] == []


def test_materials_and_variables():
    data = stackup_summary.describe(shipped())
    materials = {material["name"]: material for material in data["materials"]}
    assert materials["TopMetal2"]["conductivity_s_per_m"] == 30300000.0 and materials["TopMetal2"]["type"] == "conductor"
    assert materials["SiO2"]["permittivity"] == 4.1
    assert data["variables"]["total_thickness"] == 300.0
    assert data["variable_limits"]["total_thickness"]["allowed"] == "min 25"


def test_heights_follow_the_variables():
    thin = stackup_summary.describe(shipped(), {"total_thickness": 200})
    top = [layer for layer in thin["layers_bottom_to_top"] if layer["name"] == "TopMetal2"][0]
    assert (top["zmin"], top["zmax"]) == (195.1, 198.1)
    with pytest.raises(ModelError, match="below its minimum 25"):
        stackup_summary.describe(shipped(), {"total_thickness": 5})


def test_layers_that_are_free_for_ports():
    data = stackup_summary.describe(shipped())
    used = {layer["gds_layer"] for layer in data["layers_bottom_to_top"]}
    assert data["free_port_layers"] and not used & set(data["free_port_layers"])
    assert all(201 <= number <= 249 for number in data["free_port_layers"])


def test_a_file_that_is_no_stackup(tmp_path):
    path = tmp_path / "other.xml"
    path.write_text("<Layout/>")
    with pytest.raises(ModelError, match="is no stackup file"):
        stackup_summary.describe(str(path))
    with pytest.raises(ModelError, match="not found"):
        stackup_summary.describe(str(tmp_path / "none.xml"))


def test_the_stackups_that_ship():
    found = stackup_summary.shipped()
    assert "SG13G2_FEM_FDTD_300um.xml" in [entry["name"] for entry in found]
    assert all(entry["description"] and entry["path"].endswith(entry["name"]) for entry in found)
    assert not any("legacy" in entry["path"] for entry in found)
