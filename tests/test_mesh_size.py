"""The mesh size that each simulator suggests for a model: what is measured in the layout, the rule with its
basis, and no value where no study gives one.

Run: python -m pytest tests/test_mesh_size.py
"""
import json
import types

import pytest

from gds2sim import simulators
from gds2sim.core.layout import measure
from gds2sim.simulators import mesh_size
from small_model import TM2, M1, inputs, openems_inputs

pytest.importorskip("shapely")


def coupled_lines(polygons, gap=2.0, width=4.0, y=30.0):
    """Two more lines on TopMetal2, side by side over 200 um."""
    polygons.add_rectangle(0, y, 200, y + width, TM2)
    polygons.add_rectangle(0, y + width + gap, 200, y + 2 * width + gap, TM2)


def model_of(tmp_path, name="palace", stackup="SG13G2_FEM_200um.xml", change=None, **settings):
    given = inputs(tmp_path, SubstrateFile=stackup, **settings)
    if change:
        change(given["allpolygons"])
    simulator = simulators.get(name)
    return simulator, simulator.read(given)


# ------------------------------------------------------------------------------------------------- measuring

def test_a_line_is_found_and_a_plane_is_not(tmp_path):
    given = inputs(tmp_path)
    layers = measure.top_conductors(given["allpolygons"], given["metals_list"])
    assert [name for _, name in layers] == ["TopMetal2", "Metal1"]
    found = measure.lines_and_gaps(given["allpolygons"], layers)
    assert [(line.layer, line.width) for line in found.lines] == [("TopMetal2", 20.0)]     # 200 um long, 20 um wide
    assert found.coupled == []
    assert found.smallest == 20.0
    assert found.as_dict()["layers"] == [["TopMetal2", 1], ["Metal1", 1]]


def test_coupled_lines_give_their_gap(tmp_path):
    given = inputs(tmp_path)
    coupled_lines(given["allpolygons"], gap=2.0, width=4.0)
    found = measure.lines_and_gaps(given["allpolygons"], measure.top_conductors(given["allpolygons"], given["metals_list"]))
    assert found.smallest == 2.0
    pair = found.coupled[0]
    assert (pair.layer, pair.gap, pair.widths, pair.length) == ("TopMetal2", 2.0, (4.0, 4.0), 200.0)
    assert found.smallest_on("TopMetal2") == 2.0 and found.smallest_on("Metal1") is None


def test_lines_far_apart_are_not_coupled(tmp_path):
    given = inputs(tmp_path)
    coupled_lines(given["allpolygons"], gap=20.0, width=4.0)
    found = measure.lines_and_gaps(given["allpolygons"], measure.top_conductors(given["allpolygons"], given["metals_list"]))
    assert found.coupled == []
    assert found.smallest == 4.0        # the width of the new lines


def test_a_layout_in_other_units(tmp_path):
    """The shortest edges that are looked at are 0.1 um, in every drawing unit."""
    given = inputs(tmp_path)
    found = measure.lines_and_gaps(given["allpolygons"], [(TM2, "TopMetal2")], unit=1e-3)
    assert found.smallest == 20.0


def test_smallest_side_of_the_shapes_of_a_layer(tmp_path):
    given = inputs(tmp_path, thermal=True)
    assert measure.smallest_sides(given["allpolygons"], {201, 202}) == {201: 10.0, 202: 80.0}
    assert measure.smallest_sides(given["allpolygons"], {299}) == {}


# ------------------------------------------------------------------------------------------ Palace and Elmer EM

def test_palace_without_small_lines_gets_the_values_of_the_studies(tmp_path):
    simulator, model = model_of(tmp_path)
    advice = simulator.suggest_mesh_size(model)
    assert advice.setting == "refined_cellsize"
    assert advice.values == {"accurate": 2.0, "quick": 5.0}
    assert advice.by_layer == {}
    assert "mesh studies of gds2palace" in advice.basis[0] and "more_examples/mesh_convergence" in advice.basis[0]
    assert "20 um" in advice.notes[0]
    assert advice.text() == "refined_cellsize: 2 (accurate), 5 (quick)"


def test_palace_with_a_narrow_gap(tmp_path):
    simulator, model = model_of(tmp_path, change=coupled_lines)
    advice = simulator.suggest_mesh_size(model)
    assert advice.values == {"accurate": 1.0, "quick": 2.0}      # half the 2 um gap, and the gap
    # cheaper: the small mesh size only on the layer of the gap
    assert advice.by_layer == {"accurate": {"refined_cellsize": 2.0, "refined_cellsize_override": [["TopMetal2", 1.0]]},
                               "quick": {"refined_cellsize": 5.0, "refined_cellsize_override": [["TopMetal2", 2.0]]}}
    assert advice.measured["smallest"] == 2.0
    assert json.dumps(advice.as_dict())         # all of it can be sent to another program


def test_another_technology_gets_no_ihp_values(tmp_path):
    simulator, model = model_of(tmp_path, stackup="my_interposer.xml",
                                change=lambda polygons: coupled_lines(polygons, gap=30.0, width=3.0))
    advice = simulator.suggest_mesh_size(model)
    assert advice.values == {"accurate": 2.0, "quick": 2.0}      # 3 um lines, down to a 1-2-5 step
    assert "not an IHP SG13 stackup" in advice.basis[0]
    assert advice.by_layer == {}

    simulator, model = model_of(tmp_path / "plane", stackup="my_interposer.xml",
                                change=lambda polygons: polygons.polygons.pop(0))      # only the plane is left
    advice = simulator.suggest_mesh_size(model)
    assert advice.values == {}
    assert any("ask the designer" in note for note in advice.notes)
    assert advice.text() == "refined_cellsize: no value from a study"


def test_the_stackup_can_be_named(tmp_path):
    """A script that reads its stackup itself has no settings['SubstrateFile']."""
    given = inputs(tmp_path)
    simulator = simulators.get("palace")
    model = simulator.read(given)
    # no stackup name: not known to be an IHP chip, so the width of the line and not the values of the studies
    assert simulator.suggest_mesh_size(model).values == {"accurate": 20.0, "quick": 20.0}
    assert simulator.suggest_mesh_size(model, stackup_file="SG13G2_FEM_FDTD_300um.xml").values == {"accurate": 2.0, "quick": 5.0}


def test_elmer_takes_the_values_of_palace_and_says_so(tmp_path):
    simulator, model = model_of(tmp_path, "elmer", change=coupled_lines)
    advice = simulator.suggest_mesh_size(model)
    assert advice.values == {"accurate": 1.0, "quick": 2.0}
    assert any("No mesh study was made with Elmer" in line and "not confirmed" in line for line in advice.basis)
    palace, model = model_of(tmp_path / "palace", change=coupled_lines)
    assert not any("not confirmed" in line for line in palace.suggest_mesh_size(model).basis)


# --------------------------------------------------------------------------------------------------- openEMS

def test_openems_gets_no_value_but_a_place_to_start(tmp_path):
    given = openems_inputs(tmp_path, SubstrateFile="SG13G2_FEM_FDTD_300um.xml")
    coupled_lines(given["allpolygons"])
    simulator = simulators.get("openems")
    advice = simulator.suggest_mesh_size(simulator.read(given))
    assert advice.values == {} and advice.by_layer == {}
    assert advice.starting_point == (0.2, 0.4)      # 1/10 to 1/5 of the 2 um gap, from the guide of gds2openEMS
    assert "no mesh study with openEMS" in advice.basis[0]
    assert any("names no study" in line for line in advice.basis)
    assert "time step" in advice.means
    assert advice.text() == "refined_cellsize: no value from a study. A place to start: 0.2 to 0.4"


def test_openems_without_lines(tmp_path):
    given = openems_inputs(tmp_path)
    given["allpolygons"].polygons.pop(0)        # only the plane
    simulator = simulators.get("openems")
    advice = simulator.suggest_mesh_size(simulator.read(given))
    assert advice.values == {} and advice.starting_point is None


# --------------------------------------------------------------------------------------------- Elmer thermal

def test_thermal_without_a_map_has_no_value(tmp_path):
    simulator = simulators.get("elmer_thermal")
    advice = simulator.suggest_mesh_size(simulator.read(inputs(tmp_path, thermal=True)))
    assert advice.values == {} and advice.by_layer == {}
    source = advice.measured["heat_sources"][0]
    assert (source["name"], source["smallest_side"], source["mesh_size"]) == ("source_201", 10.0, None)
    assert "no thermal map" in advice.basis[0]
    assert any("10 um" in note for note in advice.notes)


def test_thermal_resistor_gets_its_mesh_size_from_the_device_data(tmp_path):
    thermal_map = tmp_path / "line_thermalmap.json"
    thermal_map.write_text(json.dumps({"format": 1, "technology": "ihp_sg13", "sources": [
        {"layer": 201, "device": "R1", "instance": "R1", "pcell": "rhigh"}]}), encoding="utf-8")
    simulator = simulators.get("elmer_thermal")
    advice = simulator.suggest_mesh_size(simulator.read(inputs(tmp_path, thermal=True, thermal_map=str(thermal_map))))
    assert advice.values == {}                                  # nothing for the model as a whole
    assert advice.by_layer == {"accurate": {"refined_cellsize_override": [["source_201", 1.25]]}}   # 10 um / 8
    assert "thermal_simulation_IHP" in advice.basis[0] and "0.125" in advice.basis[0]     # the study, from the data file
    assert advice.measured["heat_sources"][0]["rule"] == "from its width"


def test_thermal_coarse_device_has_a_largest_mesh_size():
    """The footprint of a coarse transistor model: the device data hold up to 2 um."""
    from gds2sim.simulators.elmer_thermal import mesh_size as thermal_rule
    polygons = types.SimpleNamespace(polygons=[types.SimpleNamespace(layernum=201, xmin=0, xmax=1, ymin=0, ymax=5)])
    objects = types.SimpleNamespace(objects=[types.SimpleNamespace(type="source", source_layernum=201),
                                             types.SimpleNamespace(type="constanttemp", source_layernum=202)])
    plan = {"map": {"technology": "ihp_sg13"},
            "sources": [{"layer": 201, "method": "coarse", "pcell": "npn13G2", "device": "Q1"}]}
    model = types.SimpleNamespace(unit=1e-6, thermal_plan=plan, thermal_objects=objects, allpolygons=polygons)
    advice = thermal_rule.suggest(model)
    assert advice.by_layer == {"accurate": {"refined_cellsize_override": [["source_201", 2.0]]}}
    assert advice.measured["heat_sources"][0]["rule"] == "at most"
    assert "up to a mesh size of 2 um" in advice.basis[0]


def test_a_simulator_without_a_rule_says_so():
    advice = simulators.base.Simulator().suggest_mesh_size(None)
    assert advice.values == {} and "no rule" in advice.basis[0]
