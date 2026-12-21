"""The stackups for all simulators (FEM and FDTD in the name): found by every simulator, heights as in the IHP PDK,
a thermal conductivity for every material that a thermal model uses."""
import os
import xml.etree.ElementTree as ET

import pytest

from gds2sim.core import utilities
from gds2sim.palace import stackup_reader
from gds2sim.simulators.openems import util_utilities as openems_utilities

# Heights in um from the ITF files of IHP: each metal and the top of the oxide, from the bottom of the SiO2 (the top of
# the silicon). In an ITF file a metal sits at the bottom of the oxide listed above it, so a metal starts where the
# oxide below it, of the thickness given there, ends.
#   SG13G2:     IHP-Open-PDK ihp-sg13g2/libs.tech/parasitics/itf/sg13g2_typ.itf
#   SG13CMOS5L: IHP-Open-PDK ihp-sg13cmos5l/libs.tech/parasitics/itf/sg13cmos5l_typ.itf
#   IntM4TM2:   IHP-GmbH/OpenIntM4TM2 libs.tech/parasitics/itf/intm4tm2_typ.itf
SG13G2 = {"metals": {"Metal1": (1.04, 0.42), "Metal2": (2.0, 0.49), "Metal3": (3.03, 0.49), "Metal4": (4.06, 0.49),
                     "Metal5": (5.09, 0.49), "TopMetal1": (6.43, 2.0), "TopMetal2": (11.23, 3.0)},
          "top": "TopMetal2", "oxide_top": 15.73, "mim": True, "resistors": True}
SG13CMOS5L = {"metals": {"Metal1": (1.04, 0.42), "Metal2": (2.0, 0.49), "Metal3": (3.03, 0.49), "Metal4": (4.06, 0.49),
                         "TopMetal1": (5.40, 2.0)},
              "top": "TopMetal1", "oxide_top": 8.9, "mim": False, "resistors": True}
IntM4TM2 = {"metals": {"Metal4": (0.64, 0.49), "Metal5": (1.67, 0.49), "TopMetal1": (3.01, 2.0),
                       "TopMetal2": (7.81, 3.0)},
            "top": "TopMetal2", "oxide_top": 12.31, "mim": True, "resistors": False}

# full: the oxide at its full height over the top metal; passicut and passi3D: 3 um lower, between the traces
UNIFIED = {"SG13G2_FEM_FDTD_300um.xml": (SG13G2, True), "SG13G2_FEM_FDTD_300um_passicut.xml": (SG13G2, False),
           "SG13G2_FEM_FDTD_300um_passi3D.xml": (SG13G2, False), "SG13CMOS5L_FEM_FDTD_300um.xml": (SG13CMOS5L, True),
           "IntM4TM2_FEM_FDTD_300um.xml": (IntM4TM2, True)}
WITH_RESISTORS = [name for name, (tech, _) in UNIFIED.items() if tech["resistors"]]
VIAS = ("Via1", "Via2", "Via3", "Via4", "TopVia1", "TopVia2")


@pytest.mark.parametrize("name, both", [
    ("SG13G2_FEM_FDTD_300um.xml", True), ("D:/x/sg13g2_fem_fdtd_300um_passi3D.xml", True),
    ("SG13CMOS5L_FEM_FDTD_300um.xml", True), ("IntM4TM2_FEM_FDTD_300um.xml", True),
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
    tech, full = UNIFIED[name]
    materials, dielectrics, layers = read(name)
    z = {layer.name: (layer.zmin, layer.zmax) for layer in layers.metals}
    sio2 = next(d for d in dielectrics.dielectrics if d.name == "SiO2")
    for metal, (bottom, thickness) in tech["metals"].items():
        assert z[metal][0] - sio2.zmin == pytest.approx(bottom, abs=1e-9), metal
        assert z[metal][1] - z[metal][0] == pytest.approx(thickness, abs=1e-9), metal
    # the vias fill the oxide between two metals
    metals = sorted(tech["metals"], key=lambda metal: tech["metals"][metal][0])
    vias = [name_ for name_ in VIAS if name_ in z]
    assert len(vias) == len(metals) - 1
    for lower, upper in zip(metals, metals[1:]):
        assert [via for via in vias if z[via] == pytest.approx((z[lower][1], z[upper][0]))], (lower, upper)
    if full:
        assert sio2.zmax - sio2.zmin == pytest.approx(tech["oxide_top"])
        assert max(d.zmax for d in dielectrics.dielectrics if d.name.upper() != "AIR") == pytest.approx(300.0)
    else:
        assert sio2.zmax - z[tech["top"]][0] == pytest.approx(1.5)
    if tech["mim"]:
        # 100 nm equivalent dielectric on Metal5, the plate as a sheet on it, Vmim up to TopMetal1
        assert z["MIM_DK"] == pytest.approx((z["Metal5"][1], z["Metal5"][1] + 0.1))
        assert z["MIM"] == pytest.approx((z["MIM_DK"][1],) * 2)
        assert z["Vmim"] == pytest.approx((z["MIM"][1], z["TopMetal1"][0]))
    else:
        assert "MIM" not in z


@pytest.mark.parametrize("name", WITH_RESISTORS)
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
    tech, _ = UNIFIED[name]
    materials, dielectrics, layers = read(name)
    k = {m.name: m for m in materials.materials}
    assert k["SiO2"].thermalcond == pytest.approx(1.1)
    changed, _, _ = read(name, k_SiO2=1.0)       # a variable
    changed = {m.name: m for m in changed.materials}
    assert changed["SiO2"].thermalcond == pytest.approx(1.0)
    if tech["mim"]:
        assert k["MIM_equiv"].thermalcond == pytest.approx(1.1 * 100 / 24.3)
        assert changed["MIM_equiv"].thermalcond == pytest.approx(100 / 24.3)       # follows the oxide
    used = {d.material for d in dielectrics.dielectrics}
    used |= {layer.material for layer in layers.metals if not layer.is_sheet}
    for name_ in used:
        material = k[name_]
        assert material.thermalcond or material.thermaltablename, f"{name_} has no thermal conductivity"


def test_thin_film_resistor_of_intm4tm2_is_a_sheet():
    """80 nm with 5e5 S/m (IHP internal data) as a sheet at the bottom of that volume; VTFR comes down to it"""
    materials, dielectrics, layers = read("IntM4TM2_FEM_FDTD_300um.xml")
    z = {layer.name: (layer.zmin, layer.zmax) for layer in layers.metals}
    tfr = next(layer for layer in layers.metals if layer.name == "TFR")
    assert tfr.is_sheet
    assert z["TFR"] == pytest.approx((z["Metal4"][1] + 0.1,) * 2)
    assert z["VTFR"] == pytest.approx((z["TFR"][1], z["Metal5"][0]))
    assert z["Via4"] == pytest.approx((z["Metal4"][1], z["Metal5"][0]))
    rs = next(m for m in materials.materials if m.name == "TFR").Rs
    assert rs == pytest.approx(1 / (5e5 * 80e-9))
