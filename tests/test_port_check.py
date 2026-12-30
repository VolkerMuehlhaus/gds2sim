"""The ports as boxes (core/port_shapes.py), compared with what the simulators build, and the check of the ports
against the conductors (core/port_check.py)."""
import json
import os

import pytest

from gds2sim import simulators
from gds2sim.core import messages, port_check, port_shapes
from gds2sim.core import ports as core_ports
from small_model import inputs, openems_inputs


def via(number, layer, lower="Metal1", upper="TopMetal2", direction="z"):
    return core_ports.simulation_port(portnumber=number, voltage=1, port_Z0=50, source_layernum=layer,
                                      from_layername=lower, to_layername=upper, direction=direction)


def in_plane(number, layer, direction="x", target="TopMetal2"):
    return core_ports.simulation_port(portnumber=number, voltage=1, port_Z0=50, source_layernum=layer,
                                      target_layername=target, direction=direction)


def box_of(element):
    return tuple(round(value, 4) for value in (element.x0, element.x1, element.y0, element.y1, element.z0, element.z1))


def more_ports(settings):
    """Port 3: a narrow box (a sheet at its low edge). Port 4: a shape with an area (a tube). Port 5: in the plane,
    two shapes. On the line of small_model."""
    polygons, ports = settings["allpolygons"], settings["simulation_ports"]
    polygons.add_rectangle(50, -10, 50.5, 10, 203)
    polygons.add_rectangle(100, -5, 110, 5, 204)
    polygons.add_rectangle(150, -10, 160, -2, 205)
    polygons.add_rectangle(150, 2, 160, 10, 205)
    ports.add_port(via(3, 203))
    ports.add_port(via(4, 204, direction="-z"))
    ports.add_port(in_plane(5, 205))
    return settings


def test_the_boxes_are_the_surfaces_of_the_gmsh_model(tmp_path):
    import gmsh
    from gds2sim.mesh.gmsh import build
    settings = more_ports(inputs(tmp_path))
    palace = simulators.get("palace")
    model = palace.read(settings)
    gmsh.initialize()
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        tags, information = build.add_ports(model.allpolygons, model.metals_list, model.simulation_ports)
        built = sorted(tuple(round(value, 4) for value in (box[0], box[3], box[1], box[4], box[2], box[5]))
                       for box in (gmsh.model.getBoundingBox(2, tag) for (tag,) in tags.values()))
    finally:
        gmsh.finalize()
    elements = palace.port_elements(model)
    assert sorted(box_of(element) for element in elements) == built
    assert [(e.portnumber, e.shape) for e in elements] == [(1, "sheet"), (2, "sheet"), (3, "sheet")] + \
        [(4, "tube wall")] * 4 + [(5, "rectangle")] * 2
    assert len(elements) == len(information["ports"]) == sum(build.port_elements(model.allpolygons,
                                                                                 model.simulation_ports).values())
    sheet = elements[2]
    assert (sheet.x0, sheet.x1, sheet.y0, sheet.y1) == (50, 50, -10, 10), "at the low edge, along the long side"
    assert all(len(element.corners) == 4 for element in elements)


def test_the_boxes_are_the_ports_of_the_openems_model(tmp_path):
    """Shapes that touch are one element, a shape with an area is a box, a port in the plane is as high as its
    layer, and GND is the bottom of the simulation box."""
    pytest.importorskip("CSXCAD")
    settings = openems_inputs(tmp_path, two_elements=True)
    polygons, ports = settings["allpolygons"], settings["simulation_ports"]
    polygons.add_rectangle(50, -10, 54, 0, 203)
    polygons.add_rectangle(50, 0, 54, 10, 203)          # touches the first: one element
    polygons.add_rectangle(150, -10, 160, 10, 204)
    polygons.add_rectangle(100, -10, 100, 10, 205)
    ports.add_port(via(3, 203))
    ports.add_port(in_plane(4, 204, "-x"))
    ports.add_port(via(5, 205, lower="GND"))
    openems = simulators.get("openems")
    model = openems.read(settings)
    built = openems.build(model)
    with open(os.path.join(built.folder, "port_information.json")) as f:
        records = json.load(f)["ports"]
    made = sorted((r["portnumber"],) + tuple(round(value, 4) for value in (
        min(r["xmin"], r["xmax"]), max(r["xmin"], r["xmax"]), min(r["ymin"], r["ymax"]), max(r["ymin"], r["ymax"]),
        min(r["zmin"], r["zmax"]), max(r["zmin"], r["zmax"]))) for r in records)
    elements = openems.port_elements(model)
    assert sorted((element.portnumber,) + box_of(element) for element in elements) == made
    assert [element.portnumber for element in elements] == [1, 2, 2, 3, 4, 5]
    by_number = {element.portnumber: element for element in elements}
    assert box_of(by_number[3])[:4] == (50, 54, -10, 10) and by_number[5].z0 == 0
    assert by_number[4].z1 > by_number[4].z0 and by_number[4].layer_z == (by_number[4].z0, by_number[4].z1)


def test_a_port_whose_layer_is_not_in_the_stackup_has_no_elements(tmp_path):
    settings = inputs(tmp_path)
    port = via(1, 201, lower="NoSuchLayer")
    assert port_shapes.of_port(port, [(0, 0, -10, 10)], settings["metals_list"]) == []
    assert port_shapes.of_port(via(1, 201, lower="GND"), [(0, 0, -10, 10)], settings["metals_list"]) == [], \
        "GND is a name of grid models only"


# ------------------------------------------------------------------------------------------------------ the check

def texts(settings, simulator="palace"):
    simulator = simulators.get(simulator)
    found = simulator.check_ports(simulator.read(settings))
    assert all(message.level == messages.WARNING and message.setting == "simulation_ports" for message in found), \
        "the check never stops a model"
    return [message.text for message in found]


def test_ports_that_are_connected_give_no_message(tmp_path):
    assert texts(inputs(tmp_path)) == []
    assert texts(inputs(tmp_path), "elmer") == []


def test_a_via_port_beside_the_line_or_with_the_wrong_layers(tmp_path):
    settings = inputs(tmp_path)
    settings["allpolygons"].add_rectangle(100, 20, 100, 30, 203)         # over the plane, beside the line
    settings["simulation_ports"].add_port(via(3, 203))
    found, = texts(settings)
    assert found.startswith("Port 3: no conductor at its upper end (z = ") and "right two layers" in found

    settings = inputs(tmp_path)
    settings["allpolygons"].add_rectangle(100, 5, 100, 15, 203)          # half of it on the line
    settings["simulation_ports"].add_port(via(3, 203))
    found, = texts(settings)
    assert "Port 3: only 50% of its upper end" in found and found.endswith("lies on a conductor (TopMetal2).")

    settings = inputs(tmp_path)
    settings["allpolygons"].add_rectangle(100, -10, 100, 10, 203)
    settings["simulation_ports"].add_port(via(3, 203, lower="Metal2", upper="TopMetal2"))    # no Metal2 drawn
    found, = texts(settings)
    assert found.startswith("Port 3: no conductor at its lower end")


def test_a_conductor_between_the_two_ends_of_a_via_port(tmp_path):
    settings = inputs(tmp_path)
    settings["allpolygons"].add_rectangle(90, -10, 110, 10, 126)         # TopMetal1 under the line
    settings["allpolygons"].add_rectangle(100, -10, 100, 10, 203)
    settings["simulation_ports"].add_port(via(3, 203))
    found = texts(settings)
    assert found == ["Port 3: TopMetal1 lies between its two ends, on 100% of the port. A conductor that connects "
                     "the two ends shorts the port."]
    message, = simulators.get("palace").check_ports(simulators.get("palace").read(settings))
    assert message.layer == "TopMetal1"


def gap_in_the_line(tmp_path, x0=95, x1=105, direction="x", **more):
    """The line of small_model with a gap from 95 to 105, and port 3 in the plane from x0 to x1"""
    settings = inputs(tmp_path, **more)
    polygons = settings["allpolygons"]
    line = [polygon for polygon in polygons.polygons if polygon.layernum == 134][0]
    polygons.polygons.remove(line)
    polygons.add_rectangle(0, -10, 95, 10, 134)
    polygons.add_rectangle(105, -10, 200, 10, 134)
    polygons.add_rectangle(x0, -10, x1, 10, 203)
    settings["simulation_ports"].add_port(in_plane(3, 203, direction))
    return settings


def test_a_port_in_the_plane_fills_a_gap(tmp_path):
    assert texts(gap_in_the_line(tmp_path)) == []
    found = texts(gap_in_the_line(tmp_path, direction="y"))
    assert len(found) == 2 and "its edge at ymin touches no conductor" in found[0] and "between the edges at ymin and ymax" in found[0]
    found, = texts(gap_in_the_line(tmp_path, x1=103))
    assert "its edge at xmax touches no conductor" in found
    found, = texts(gap_in_the_line(tmp_path, x0=75))
    assert found.startswith("Port 3: 67% of the port lies on metal of its layer.")


def test_two_ports_at_the_same_place(tmp_path):
    settings = inputs(tmp_path)
    settings["allpolygons"].add_rectangle(0, -10, 0, 10, 203)
    settings["simulation_ports"].add_port(via(3, 203))
    assert texts(settings) == ["Port 3 and port 1 are at the same place."]


def test_a_tube_port_says_that_it_is_one(tmp_path):
    settings = inputs(tmp_path)
    settings["allpolygons"].add_rectangle(100, 0, 120, 20, 203)          # half of it beside the line
    settings["simulation_ports"].add_port(via(3, 203))
    found = texts(settings)
    assert found and all(text.startswith("Port 3 (drawn with an area: a tube port, the four side walls of its shape)")
                         for text in found)


def test_ports_at_a_port_wall_are_left_to_the_port_walls(tmp_path):
    """the wall ports of this model are lines at the layout edge: nothing for this check"""
    elements = [port_shapes.Element(1, 201, "in-plane", "rectangle", 0, 0, -10, 10, 5, 5, "X", (5, 8))]
    settings = inputs(tmp_path)
    polygons, metals = settings["allpolygons"].polygons, settings["metals_list"]
    assert port_check.check(elements, polygons, metals) == []
    wide = [port_shapes.Element(1, 201, "in-plane", "rectangle", 300, 310, -10, 10, 5, 5, "X", (5, 8))]
    assert len(port_check.check(wide, polygons, metals)) == 2
    assert port_check.check(wide, polygons, metals, skip_ports={1}) == []


def test_the_check_of_a_model_has_the_port_warnings(tmp_path):
    settings = inputs(tmp_path)
    settings["allpolygons"].add_rectangle(100, 20, 100, 30, 203)
    settings["simulation_ports"].add_port(via(3, 203))
    for name in ("palace", "elmer"):
        simulator = simulators.get(name)
        found = [message for message in simulator.check(simulator.read(settings)) if "Port 3" in message.text]
        assert len(found) == 1 and found[0].level == messages.WARNING, name
    thermal = simulators.get("elmer_thermal")
    assert thermal.check_ports(thermal.read(inputs(tmp_path, thermal=True))) == []


def test_the_check_of_an_openems_model(tmp_path):
    pytest.importorskip("CSXCAD")
    assert texts(openems_inputs(tmp_path), "openems") == []
    settings = openems_inputs(tmp_path)
    settings["allpolygons"].add_rectangle(100, 20, 104, 30, 203)
    settings["allpolygons"].add_rectangle(100, -10, 100, 10, 204)
    settings["simulation_ports"].add_port(via(3, 203))
    settings["simulation_ports"].add_port(via(4, 204, lower="GND"))
    openems = simulators.get("openems")
    found = [message.text for message in openems.check(openems.read(settings)) if "Port" in message.text]
    # port 4 starts at the bottom of the box, which is metal: no message about its lower end. But the plane is in
    # its way
    assert len(found) == 2 and found[0].startswith("Port 3: no conductor at its upper end")
    assert found[1].startswith("Port 4: Metal1 lies between its two ends, on 100% of the port.")
