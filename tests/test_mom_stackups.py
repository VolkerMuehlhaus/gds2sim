"""The stackups for MoM 2.5D: which of the unified ones are marked for it, and the two with MoM in the name, which have
the thin films of the unified stackup as plain conductors, nothing that only thermal models need, and the same EM data
otherwise."""
import xml.etree.ElementTree as ET

import pytest

from gds2sim.core import messages, utilities
from gds2sim.palace import stackup_reader
from gds2sim.simulators import get

from test_mom25d import errors, line, number

PAIRS = {"SG13G2_MoM_300um.xml": "SG13G2_FEM_FDTD_300um.xml", "IntM4TM2_MoM_300um.xml": "IntM4TM2_FEM_FDTD_300um.xml"}
CHANGED = {"SG13G2_MoM_300um.xml": {"MIM", "MIM_DK", "Vmim"},
           "IntM4TM2_MoM_300um.xml": {"MIM", "MIM_DK", "Vmim", "TFR", "VTFR"}}
MATERIALS = {"SG13G2_MoM_300um.xml": {"MIM", "MIM_equiv"}, "IntM4TM2_MoM_300um.xml": {"MIM", "MIM_equiv", "TFR"}}
# What only thermal models use, and the field oxide below the resistors (a dielectric with an outline): not in the MoM files
THERMAL = {"ThermalConductivity", "ThermalConductivityTable", "Density"}
LEFT_OUT = {"SG13G2_MoM_300um.xml": {"k_SiO2", "Si_vs_T_IHP", "PolyRes", "HEAT_RESISTOR", "HEAT_TRANSISTOR",
                                     "FOX", "FOX_below_RES"},
            "IntM4TM2_MoM_300um.xml": {"k_SiO2", "SiliconThermalCond", "TFR_thermal", "HEAT_TFR"}}
FLAT = ["SG13G2_FEM_FDTD_300um.xml", "SG13G2_FEM_FDTD_300um_passicut.xml", "SG13CMOS5L_FEM_FDTD_300um.xml",
        "IntM4TM2_FEM_FDTD_300um.xml"]


def read(name, **overrides):
    return stackup_reader.read_substrate(utilities.get_stackup_path(name), variable_overrides=overrides or None)


def elements(name, tag):
    """{name: (attributes, operands)} of all elements with this tag"""
    root = ET.parse(utilities.get_stackup_path(name)).getroot()
    return {element.get("Name"): (dict(element.attrib), [dict(operand.attrib) for operand in element.iter("Operand")])
            for element in root.iter(tag)}


def em_elements(name, tag, left_out):
    """elements() without what only thermal models use"""
    return {key: ({item: value for item, value in attributes.items() if item not in THERMAL}, operands)
            for key, (attributes, operands) in elements(name, tag).items() if key not in left_out}


@pytest.mark.parametrize("name", PAIRS)
def test_only_the_thin_films_differ_from_the_unified_stackup(name):
    """A change of the EM data in the unified stackup that is not made here fails"""
    for tag in ("Variable", "Dielectric", "DerivedLayer", "Table"):
        assert elements(name, tag) == em_elements(PAIRS[name], tag, LEFT_OUT[name]), tag
    for tag, changed in (("Layer", CHANGED[name]), ("Material", MATERIALS[name])):
        mine, unified = elements(name, tag), em_elements(PAIRS[name], tag, LEFT_OUT[name])
        assert {key for key in {**mine, **unified} if mine.get(key) != unified.get(key)} == changed
    assert "MIM_DK" not in elements(name, "Layer") and "MIM_equiv" not in elements(name, "Material")


@pytest.mark.parametrize("name", PAIRS)
def test_nothing_for_thermal_models_is_in_the_file(name):
    for tag in ("Variable", "Dielectric", "DerivedLayer", "Table", "Layer", "Material"):
        for key, (attributes, _) in elements(name, tag).items():
            assert key not in LEFT_OUT[name] and not THERMAL & set(attributes), key
            assert attributes.get("Type") != "thermal", key


@pytest.mark.parametrize("name", PAIRS)
@pytest.mark.parametrize("height", [300, 200])
def test_the_capacitor_is_that_of_the_unified_stackup(name, height):
    materials, _, metals = read(name, total_thickness=height)
    z = {layer.name: layer for layer in metals.metals}
    plate, sigma = z["MIM"], materials.get_by_name("MIM").sigma
    film = plate.zmin - z["Metal5"].zmax
    drawn, _, unified = read(PAIRS[name], total_thickness=height)
    layer = unified.getbylayername("MIM_DK")
    assert drawn.get_by_name("MIM_equiv").eps / (layer.zmax - layer.zmin) == pytest.approx(
        materials.get_by_name("SiO2").eps / film, rel=2e-3), "capacitance per area"
    assert 1 / (sigma * (plate.zmax - plate.zmin) * 1e-6) == pytest.approx(drawn.get_by_name("MIM").Rs, rel=1e-3)
    assert z["Vmim"].zmin == pytest.approx(plate.zmax) and z["Vmim"].zmax == pytest.approx(z["TopMetal1"].zmin)
    for layer in metals.metals:
        if layer.name not in CHANGED[name]:
            same = unified.getbylayername(layer.name)
            assert (layer.zmin, layer.zmax) == pytest.approx((same.zmin, same.zmax)), layer.name


def test_the_thin_film_resistor():
    materials, _, metals = read("IntM4TM2_MoM_300um.xml")
    film = metals.getbylayername("TFR")
    assert 1 / (materials.get_by_name("TFR").sigma * (film.zmax - film.zmin) * 1e-6) == pytest.approx(25)
    assert film.zmin - metals.getbylayername("Metal4").zmax == pytest.approx(0.1)
    vias = metals.getbylayername("VTFR")
    assert (vias.zmin, vias.zmax) == pytest.approx((film.zmax, metals.getbylayername("Metal5").zmin))


def test_which_stackups_are_marked_for_mom():
    def made_for(name):
        return set(read(name)[2].simulators)
    assert all(made_for(name) == {"FDTD", "FEM_EM", "MOM", "FEM_thermal"} for name in FLAT)
    assert all(made_for(name) == {"MOM"} for name in PAIRS)
    assert "MOM" not in made_for("SG13G2_FEM_FDTD_300um_passi3D.xml"), "its passivation follows the metal"


def notes(settings):
    return [message.text for message in get("mom25d").read(settings).messages if "stackup is made for" in message.text]


def test_a_stackup_that_is_not_made_for_mom_gets_a_warning(tmp_path):
    for name in FLAT[:2] + ["SG13G2_MoM_300um.xml", "legacy/SG13G2_FEM_200um.xml"]:
        assert notes(line(tmp_path, stackup=name)) == [], name
    (note,) = notes(line(tmp_path, stackup="SG13G2_FEM_FDTD_300um_passi3D.xml"))
    assert note.startswith("the stackup is made for FDTD, FEM (EM), FEM (thermal), not for MoM models")


def with_shapes(tmp_path, stackup, plane, *names):
    settings = line(tmp_path, stackup=stackup, plane=plane)
    for name in names:
        settings["allpolygons"].add_rectangle(50, -5, 60, 5, number(settings, name))
    return settings


@pytest.mark.parametrize("unified, plane, films, name", [
    ("SG13G2_FEM_FDTD_300um.xml", "Metal1", ["Metal5", "MIM"], "SG13G2_MoM_300um.xml"),
    ("SG13G2_FEM_FDTD_300um_passicut.xml", "Metal1", ["Metal5", "MIM"], "SG13G2_MoM_300um.xml"),
    ("IntM4TM2_FEM_FDTD_300um.xml", "Metal4", ["Metal5", "MIM"], "IntM4TM2_MoM_300um.xml"),
    ("IntM4TM2_FEM_FDTD_300um.xml", "Metal4", ["TFR"], "IntM4TM2_MoM_300um.xml")])
def test_the_refusal_names_the_stackup_that_works(tmp_path, unified, plane, films, name):
    found = errors(with_shapes(tmp_path, unified, plane, *films))
    assert [text.count(f"The stackup {name} has the MIM capacitor as two plates") for text in found].count(1) == 1, found
    assert sum(name in text for text in found) == 1, "said once"
    assert errors(with_shapes(tmp_path, name, plane, *films)) == []


def test_no_stackup_is_named_where_none_helps(tmp_path):
    for stackup, layer in (("SG13G2_FEM_FDTD_300um.xml", "RHIGH"), ("SG13G2_MoM_300um.xml", "RHIGH"),
                           ("SG13CMOS5L_FEM_FDTD_300um.xml", "RPPD")):
        found = errors(line_of(tmp_path, stackup, layer))
        assert found and not any("MoM_300um" in text for text in found)


@pytest.mark.parametrize("layer", ["RHIGH", "RPPD", "RSIL", "LBE"])
def test_what_the_solver_cannot_have_is_refused_not_left_out(tmp_path, layer):
    """Without these layers in the file, the shapes would be missing in the model without a message"""
    found = errors(with_shapes(tmp_path, "SG13G2_MoM_300um.xml", "Metal1", layer))
    assert len(found) == 1 and layer in found[0], found


def line_of(tmp_path, stackup, layer):
    if "CMOS5L" not in stackup:
        return with_shapes(tmp_path, stackup, "Metal1", layer)
    settings = line(tmp_path)           # the layout of the line is for SG13G2: only the stackup is another one
    materials, dielectrics, metals = read(stackup)
    settings.update(materials_list=materials, dielectrics_list=dielectrics, metals_list=metals)
    settings["allpolygons"].add_rectangle(50, -5, 60, 5, number(settings, layer))
    return settings


@pytest.mark.parametrize("names, found", [
    (["MIM"], None), ([], None),
    (["MIM", "MIM_DK", "Vmim", "Metal5", "TopMetal1", "TopMetal2"], None),
    (["MIM", "MIM_DK", "Vmim", "Metal1", "Metal5", "TopMetal1", "TopMetal2"], "SG13G2_MoM_300um.xml")])
def test_the_stackup_is_found_by_the_layers(names, found):
    assert utilities.mom_stackup(names) == found


def test_the_file_name():
    assert all(utilities.for_mom_only(name) and not utilities.for_all_simulators(name) for name in PAIRS)
    assert not any(utilities.for_mom_only(name) for name in FLAT + ["momentum.xml", "", None])


def test_the_other_simulators_say_that_it_is_for_mom(tmp_path):
    for simulator in ("FDTD", "FEM_EM", "FEM_thermal"):
        note = stackup_reader.simulator_note(read("SG13G2_MoM_300um.xml")[2], simulator)
        assert "made for MoM, not for" in note
    with messages.collect() as found:
        utilities.get_stackup_path("SG13G2_MoM_300um.xml")
    assert not found, "no legacy stackup"
