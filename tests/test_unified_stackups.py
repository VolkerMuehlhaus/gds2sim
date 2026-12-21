"""The stackups for all simulators (FEM and FDTD in the name): found by every simulator, heights as in the IHP PDK,
a thermal conductivity for every material that a thermal model uses."""
import os
import xml.etree.ElementTree as ET

import pytest

from gds2sim.core import utilities
from gds2sim.palace import stackup_reader
from gds2sim.simulators.openems import util_utilities as openems_utilities

UNIFIED = ["SG13G2_FEM_FDTD_300um.xml", "SG13G2_FEM_FDTD_300um_passicut.xml", "SG13G2_FEM_FDTD_300um_passi3D.xml"]

# heights in um, from IHP-Open-PDK ihp-sg13g2/libs.tech/parasitics/itf/sg13g2_typ.itf (a via is the oxide around
# the metal below it, minus that metal)
ITF = {"Metal1": 0.42, "Metal2": 0.49, "Metal3": 0.49, "Metal4": 0.49, "Metal5": 0.49, "TopMetal1": 2.0,
       "TopMetal2": 3.0, "Via1": 0.54, "Via2": 0.54, "Via3": 0.54, "Via4": 0.54, "TopVia1": 0.85, "TopVia2": 2.8}


@pytest.mark.parametrize("name, both", [
    ("SG13G2_FEM_FDTD_300um.xml", True), ("D:/x/sg13g2_fem_fdtd_300um_passi3D.xml", True),
    ("SG13G2_FEM_300um.xml", False), ("SG13G2_FDTD_300um.xml", False), ("FEMTO_FDTD.xml", False), (None, False),
])
def test_a_stackup_for_all_simulators_has_both_words_in_its_name(name, both):
    assert utilities.for_all_simulators(name) == both


@pytest.mark.parametrize("name", UNIFIED)
def test_every_simulator_finds_it(name):
    assert os.path.isfile(utilities.get_stackup_path(name))
    assert openems_utilities.get_stackup_path(name) == utilities.get_stackup_path(name)


def test_openems_does_not_find_a_stackup_only_for_fem():
    with pytest.raises(FileNotFoundError, match="SG13G2_FEM_FDTD_300um.xml"):     # listed as available
        openems_utilities.get_stackup_path("SG13G2_FEM_300um.xml")


def read(name, **overrides):
    return stackup_reader.read_substrate(utilities.get_stackup_path(name), variable_overrides=overrides or None)


@pytest.mark.parametrize("name", UNIFIED)
def test_heights_are_those_of_the_pdk(name):
    materials, dielectrics, layers = read(name)
    z = {layer.name: (layer.zmin, layer.zmax) for layer in layers.metals}
    for layer, thickness in ITF.items():
        assert z[layer][1] - z[layer][0] == pytest.approx(thickness, abs=1e-9), layer
    sio2 = next(d for d in dielectrics.dielectrics if d.name == "SiO2")
    assert z["Metal1"][0] - sio2.zmin == pytest.approx(1.04)
    if name == "SG13G2_FEM_FDTD_300um.xml":
        assert sio2.zmax - z["TopMetal2"][1] == pytest.approx(1.5)
        assert max(d.zmax for d in dielectrics.dielectrics if d.name != "AIR") == pytest.approx(300.0)
    else:
        assert sio2.zmax - z["TopMetal2"][0] == pytest.approx(1.5)    # 3 um lower, between the traces
    # the MIM capacitor: 100 nm equivalent dielectric on Metal5, the plate as a sheet on it, Vmim up to TopMetal1
    assert z["MIM_DK"] == pytest.approx((z["Metal5"][1], z["Metal5"][1] + 0.1))
    assert z["MIM"] == pytest.approx((z["MIM_DK"][1],) * 2)
    assert z["Vmim"] == pytest.approx((z["MIM"][1], z["TopMetal1"][0]))


@pytest.mark.parametrize("name", UNIFIED)
def test_field_oxide_only_under_the_resistors(name):
    """thermal_simulation_IHP testcases/resistors/Rth_vs_PDK_localFOX: the same resistor Rth as field oxide everywhere,
    and models without resistors stay as they are"""
    materials, dielectrics, layers = read(name)
    z = {layer.name: (layer.zmin, layer.zmax) for layer in layers.metals}
    assert z["FOX_below_RES"] == pytest.approx(z["Activ"])          # 0.4 um on the EPI, at the height of Activ
    fox = next(m for m in materials.materials if m.name == "FOX")
    assert fox.eps == pytest.approx(3.95) and fox.thermalcond == pytest.approx(1.4)
    derived = {d.get("Layer"): d for d in ET.parse(utilities.get_stackup_path(name)).iter("DerivedLayer")}
    fox_layer = derived["315"]
    assert fox_layer.get("Operation") == "OR" and float(fox_layer.get("Oversize")) == 2
    assert sorted(o.get("Layer") for o in fox_layer.iter("Operand")) == ["312", "313", "314"]    # RHIGH, RPPD, RSIL


@pytest.mark.parametrize("name", UNIFIED)
def test_thermal_conductivities(name):
    materials, dielectrics, layers = read(name)
    k = {m.name: m for m in materials.materials}
    assert k["SiO2"].thermalcond == pytest.approx(1.1)
    assert k["MIM_equiv"].thermalcond == pytest.approx(1.1 * 100 / 24.3)
    materials, _, _ = read(name, k_SiO2=1.0)       # follows the oxide
    assert next(m for m in materials.materials if m.name == "MIM_equiv").thermalcond == pytest.approx(100 / 24.3)
    used = {d.material for d in dielectrics.dielectrics}
    used |= {layer.material for layer in layers.metals if not layer.is_sheet}
    for name_ in used:
        material = k[name_]
        assert material.thermalcond or material.thermaltablename, f"{name_} has no thermal conductivity"
