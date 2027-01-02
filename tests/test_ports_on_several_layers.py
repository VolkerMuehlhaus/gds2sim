"""A port number that is defined twice, on another layer, is one port: its shapes on both layers are its elements, in
parallel, each with its own direction. The two halves of a GSG port are the example: from the signal to the ground on
each side."""
import json
import os

import numpy as np
import pytest

from gds2sim import simulators
from gds2sim.core import ports as core_ports
from gds2sim.core.messages import ModelError
from small_model import inputs, openems_inputs


def via_port(number, layer, direction="z", Z0=50, voltage=1, module=core_ports):
    return module.simulation_port(portnumber=number, voltage=voltage, port_Z0=Z0, source_layernum=layer,
                                  from_layername="Metal1", to_layername="TopMetal2", direction=direction)


def openems_module():
    pytest.importorskip("CSXCAD")
    from gds2sim.simulators.openems import util_simulation_setup
    return util_simulation_setup


@pytest.mark.parametrize("module", ["core", "openems"])
def test_the_second_definition_is_an_element_of_the_port(module):
    module = core_ports if module == "core" else openems_module()
    ports = module.all_simulation_ports()
    ports.add_port(via_port(1, 201, module=module))
    ports.add_port(via_port(2, 202, module=module))
    ports.add_port(via_port(1, 211, "-z", module=module))
    assert [p.portnumber for p in ports.ports] == [1, 2] and ports.portcount == 2
    assert [p.source_layernum for p in ports.parts(1)] == [201, 211] and len(ports.parts(2)) == 1
    assert ports.portlayers == [201, 202, 211]
    assert ports.get_port_by_layernumber(211).portnumber == 1
    assert ports.all_active_excitations() == [[1], [2]]
    ports.apply_layernumber_offset(1000)
    assert ports.portlayers == [1201, 1202, 1211] and ports.get_port_by_layernumber(1211) is ports.parts(1)[1]


@pytest.mark.parametrize("module", ["core", "openems"])
def test_the_elements_of_a_port_must_fit_together(module):
    module = core_ports if module == "core" else openems_module()
    ports = module.all_simulation_ports()
    ports.add_port(via_port(1, 201, module=module))
    with pytest.raises(ModelError, match="Port 1 already exists on layer 201"):
        ports.add_port(via_port(1, 201, "-z", module=module))
    with pytest.raises(ModelError, match=r"Port 1 is defined on layers 201 and 211: that is one port with its shapes in "
                                         r"parallel, so both need the same impedance and voltage \(now 50 and 100 ohm"):
        ports.add_port(via_port(1, 211, Z0=100, module=module))
    with pytest.raises(ModelError, match="same impedance and voltage"):
        ports.add_port(via_port(1, 211, voltage=0, module=module))
    assert len(ports.parts(1)) == 1


def line_with_port_1_on_two_layers(tmp_path):
    """The line of small_model, port 1 also on layer 211 in the middle of the line, with the direction -z."""
    settings = inputs(tmp_path)
    settings["allpolygons"].add_rectangle(100, -10, 100, 10, 211)
    settings["simulation_ports"].add_port(via_port(1, 211, "-z"))
    return settings


def test_palace_a_port_on_two_layers_is_one_lumped_port_with_an_element_on_each(tmp_path):
    from gds2sim.mesh.gmsh.build import port_elements
    settings = line_with_port_1_on_two_layers(tmp_path)
    assert port_elements(settings["allpolygons"], settings["simulation_ports"]) == {1: 2, 2: 1}
    palace = simulators.get("palace")
    built = palace.build(palace.read(settings))
    with open(built.files["config"]) as f:
        lumped = json.load(f)["Boundaries"]["LumpedPort"]
    assert [port["Index"] for port in lumped] == [1, 2]
    assert lumped[0]["R"] == 50 and [element["Direction"] for element in lumped[0]["Elements"]] == ["Z", "-Z"]
    assert "Elements" not in lumped[1] and lumped[1]["Direction"] == "Z"
    with open(built.files["port_information"]) as f:
        records = json.load(f)["ports"]
    assert sorted((r["portnumber"], r["element"], r["direction"]) for r in records) == [(1, 1, "Z"), (1, 2, "-Z"),
                                                                                        (2, 1, "Z")]


def test_elmer_refuses_a_port_on_two_layers(tmp_path):
    elmer = simulators.get("elmer")
    found = elmer.check(elmer.read(line_with_port_1_on_two_layers(tmp_path)))
    assert any(message.text.startswith("port 1 has several shapes") for message in found)


def openems_line(tmp_path, split):
    """The openEMS line of small_model with port 2 as two shapes: on one layer (two_elements), or split over the
    layers 202 and 212"""
    settings = openems_inputs(tmp_path, two_elements=True, energy_limit=-20)
    if split:
        polygons = settings["allpolygons"]
        upper = [poly for poly in polygons.polygons if poly.layernum == 202 and poly.ymin > 0][0]
        polygons.polygons.remove(upper)
        polygons.add_rectangle(200, 2, 200, 10, 212)
        settings["simulation_ports"].add_port(core_ports.simulation_port(
            portnumber=2, voltage=1, port_Z0=50, source_layernum=212, from_layername="Metal1", to_layername="TopMetal2",
            direction="-z"))
    return settings


def test_openems_a_port_on_two_layers_is_excited_and_read_as_one(tmp_path):
    openems_module()
    openems = simulators.get("openems")
    built = openems.build(openems.read(openems_line(tmp_path, split=True)))
    with open(os.path.join(built.folder, "port_information.json")) as f:
        records = json.load(f)["ports"]
    assert [(r["portnumber"], r.get("element")) for r in records] == [(1, None), (2, 1), (2, 2)]
    assert sorted(os.listdir(built.folder)).count("sub-2") == 1 and not os.path.exists(os.path.join(built.folder, "sub-3"))
    with open(os.path.join(built.folder, "sub-2", "line.xml")) as f:
        xml = f.read()
    # the elements of 2 N x 50 ohm each, both excited for port 2
    assert xml.count('Name="e1_port_resist_2"') == 1 and xml.count('Name="e2_port_resist_2"') == 1
    assert xml.count('R="1.000000e+02"') == 2
    assert 'Name="e1_port_excite_2"' in xml and 'Name="e2_port_excite_2"' in xml


@pytest.mark.slow
def test_openems_two_layers_give_the_same_s_parameters_as_one(tmp_path):
    """Port 2 as two shapes on one layer and the same shapes on two layers: the same model, the same result."""
    openems_module()
    from gds2sim import run
    openems = simulators.get("openems")
    results = []
    for split in (False, True):
        built = openems.build(openems.read(openems_line(tmp_path / str(split), split)))
        status = run.start(openems.run_plan(built), detached=False, memory_interval=1).wait(600)
        assert status["state"] == "finished", status
        results.append(openems.results(built.folder)[0].read())
    assert np.allclose(results[0].s, results[1].s, rtol=0, atol=1e-6)


def test_openems_an_in_plane_port_with_a_minus_has_a_positive_length(tmp_path):
    """The box of a port in '-y' is reversed for the polarity, the length in port_information.json is not."""
    openems_module()
    settings = openems_inputs(tmp_path, energy_limit=-20)
    polygons, ports = settings["allpolygons"], core_ports.all_simulation_ports()
    polygons.polygons = [poly for poly in polygons.polygons if poly.layernum not in (201, 202)]
    polygons.add_rectangle(0, 10, 9, 25, 201)
    polygons.add_rectangle(0, -25, 9, -10, 202)
    for number, direction in ((1, "y"), (2, "-y")):
        ports.add_port(core_ports.simulation_port(portnumber=number, voltage=1, port_Z0=50, source_layernum=200 + number,
                                                  target_layername="TopMetal2", direction=direction))
    settings["simulation_ports"] = ports
    openems = simulators.get("openems")
    built = openems.build(openems.read(settings))
    with open(os.path.join(built.folder, "port_information.json")) as f:
        records = json.load(f)["ports"]
    assert [(r["portnumber"], r["length"], r["width"]) for r in sorted(records, key=lambda r: r["portnumber"])] == [
        (1, 15, 9), (2, 15, 9)]
    assert records[1]["ymin"] > records[1]["ymax"] or records[0]["ymin"] > records[0]["ymax"], "the box of -y stays reversed"
