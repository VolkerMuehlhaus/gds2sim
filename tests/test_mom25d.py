"""MoM 2.5D: a model as flat layers (mesh/planar/layers.py), what is refused, the model file, the runner's check of
mom25d's interface, the run command, and the check of mom25d's environment. All of it without mom25d, except the
last tests: they solve small models, and run only where GDS2SIM_TEST_MOM25D_PYTHON names the python of a mom25d
environment. UPDATE_GOLDEN=1 rewrites the test model of the check (testdata/mom25d_smoke)."""
import ast
import json
import os
import shutil
import sys
import types

import numpy as np
import pytest

from gds2sim import simulators
from gds2sim import util_stackup_reader as stackup_reader
from gds2sim.core import messages, utilities
from gds2sim.core import settings as core_settings
from gds2sim.core import ports as core_ports
from gds2sim.core.layout.gds_reader import all_polygons_list
from gds2sim.core.messages import ModelError
from gds2sim.mesh.planar import layers
from gds2sim.results.touchstone import read_touchstone, write_touchstone
from gds2sim.scripting import util_simulation_setup as simulation_setup
from gds2sim.simulators.base import Progress
from gds2sim.simulators.mom25d import environment, run, runner, this_computer

pytest.importorskip("shapely")

STACKUP = "SG13G2_FEM_FDTD_300um.xml"
UM = 1e-6
UPDATE = os.environ.get("UPDATE_GOLDEN") == "1"


def number(settings, name):
    """The layer number of a layer of the stackup"""
    return settings["metals_list"].getbylayername(name).layernum


def line(tmp_path, stackup=STACKUP, plane="Metal1", **more):
    """A TopMetal2 line from x = 0 to 200 over a plane, with a port between the two at each end."""
    materials, dielectrics, metals = stackup_reader.read_substrate(utilities.get_stackup_path(stackup))
    polygons = all_polygons_list()
    polygons.add_rectangle(0, -10, 200, 10, metals.getbylayername("TopMetal2").layernum)
    polygons.add_rectangle(-20, -40, 220, 40, metals.getbylayername(plane).layernum)
    polygons.add_rectangle(0, -10, 0, 10, 201)
    polygons.add_rectangle(200, -10, 200, 10, 202)
    ports = core_ports.all_simulation_ports()
    for n in (1, 2):
        ports.add_port(via(n, 200 + n, plane))
    sim_path = utilities.create_sim_path(str(tmp_path), "line", dirname="mom25d_model")
    given = dict(unit=1e-6, refined_cellsize=2, fstart=0.1e9, fstop=20e9, numfreq=5, no_gui=True)
    return dict({**given, **more}, materials_list=materials, dielectrics_list=dielectrics, metals_list=metals,
                allpolygons=polygons, simulation_ports=ports, sim_path=sim_path, model_basename="line")


def via(n, layer, lower="Metal1", upper="TopMetal2", direction="z"):
    return core_ports.simulation_port(portnumber=n, voltage=1, port_Z0=50, source_layernum=layer,
                                      from_layername=lower, to_layername=upper, direction=direction)


def in_plane(n, layer, direction="x", target="TopMetal2"):
    return core_ports.simulation_port(portnumber=n, voltage=1, port_Z0=50, source_layernum=layer,
                                      target_layername=target, direction=direction)


def with_a_gap(settings, direction="x"):
    """The line with a gap from 150 to 160, and port 2 in it instead of at the end"""
    polygons, ports = settings["allpolygons"], settings["simulation_ports"]
    top = number(settings, "TopMetal2")
    polygons.polygons[:] = [polygon for polygon in polygons.polygons if polygon.layernum not in (top, 202)]
    polygons.add_rectangle(0, -10, 150, 10, top)
    polygons.add_rectangle(160, -10, 200, 10, top)
    polygons.add_rectangle(150, -10, 160, 10, 202)
    ports.ports[:] = [port for port in ports.ports if port.portnumber != 2]
    ports.add_port(in_plane(2, 202, direction))
    return settings


def described(settings):
    simulator = simulators.get("mom25d")
    return layers.describe(simulator.read(settings))


def errors(settings):
    return [message.text for message in described(settings).messages if message.level == messages.ERROR]


def rounded(values, digits=3):
    return [round(value / UM, digits) for value in values]


# ----------------------------------------------------------------------------------------------- the flat layers

def test_the_line_as_flat_layers(tmp_path):
    planar = described(line(tmp_path))
    assert planar.messages == []
    data = planar.data
    assert data["format"] == layers.FORMAT and data["name"] == "line" and data["bottom"] == "open"
    assert [slab["name"] for slab in data["slabs"]] == ["Substrate", "EPI", "SiO2", "Passive"], \
        "from bottom to top, without the air above"
    assert rounded(slab["thickness"] for slab in data["slabs"]) == [280.12, 3.75, 15.73, 0.4]
    assert data["slabs"][1]["sigma"] == 5 and data["slabs"][0]["eps_r"] == pytest.approx(11.9)
    lower, upper = data["metals"]
    assert (lower["name"], upper["name"]) == ("Metal1", "TopMetal2")
    assert rounded([upper["z"], upper["thickness"]]) == [295.1, 3.0]
    assert upper["sigma"] > 1e7 and not upper["plane"]
    assert [rounded(point) for point in upper["polygons"][0]["outer"]] == [[0, -10], [0, 10], [200, 10], [200, -10]]
    assert data["vias"] == []
    json.dumps(data)        # plain data


def test_a_port_between_two_layers_has_the_lower_metal_as_plus(tmp_path):
    """Direction Z: the field of the port points up, whatever the order of the two layer names is."""
    port = described(line(tmp_path)).data["ports"][0]
    assert (port["number"], port["z0"], port["plus"], port["minus"]) == (1, 50.0, "Metal1", "TopMetal2")
    assert [rounded(point) for point in port["line"]] == [[0, -10], [0, 10]] and port["minus_line"] is None

    settings = line(tmp_path)
    ports = settings["simulation_ports"].ports
    ports[0] = via(1, 201, lower="TopMetal2", upper="Metal1")
    ports[1] = via(2, 202, direction="-z")
    first, second = described(settings).data["ports"]
    assert (first["plus"], first["minus"]) == ("Metal1", "TopMetal2")
    assert (second["plus"], second["minus"]) == ("TopMetal2", "Metal1")


def test_the_port_check_looks_at_the_sheet_that_the_model_has(tmp_path):
    """A port shape with an area is a tube in a gmsh model: four side walls. Here it is a sheet at its low edge. So
    a shape that is a little wider than its line gets no warning, where a wall of the tube would touch no metal."""
    settings = line(tmp_path)
    polygons = settings["allpolygons"]
    polygons.polygons = [polygon for polygon in polygons.polygons if polygon.layernum != 202]
    polygons.add_rectangle(196, -10.02, 200, 10, 202)
    simulator = simulators.get("mom25d")
    model = simulator.read(settings)
    as_a_tube = simulators.Simulator.port_elements(simulator, model)
    assert [element.shape for element in as_a_tube if element.portnumber == 2] == ["tube wall"] * 4
    assert [element.shape for element in simulator.port_elements(model)] == ["sheet", "sheet"]
    assert simulator.check_ports(model) == [] and simulator.check(model) == []
    assert [rounded(point) for point in described(settings).data["ports"][1]["line"]] == [[196, -10.02], [196, 10]]
    # the check of all simulators would warn about the tube
    from gds2sim.core import port_check
    told = port_check.check(as_a_tube, model.allpolygons.polygons, model.metals_list)
    assert len(told) == 1 and told[0].text.startswith("Port 2 (drawn with an area: a tube port")


@pytest.mark.parametrize("direction, plus, minus", [("x", 150, 160), ("-x", 160, 150)])
def test_a_port_in_the_plane_is_between_the_two_edges_of_its_shape(tmp_path, direction, plus, minus):
    port = described(with_a_gap(line(tmp_path), direction)).data["ports"][1]
    assert port["plus"] == port["minus"] == "TopMetal2"
    assert [rounded(point) for point in port["line"]] == [[plus, -10], [plus, 10]]
    assert [rounded(point) for point in port["minus_line"]] == [[minus, -10], [minus, 10]]


def test_the_reader_can_leave_out_its_advice_to_merge_via_arrays(tmp_path, capsys):
    """mom25d joins via arrays itself, and the simulator has no merge_polygon_size: the advice would be wrong."""
    import gdstk
    from gds2sim.core.layout import gds_reader
    materials, dielectrics, metals = stackup_reader.read_substrate(utilities.get_stackup_path(STACKUP))
    via_layer = metals.getbylayername("TopVia2").layernum
    cell = gdstk.Cell("vias")
    for n in range(250):
        cell.add(gdstk.rectangle((2 * n, 0), (2 * n + 0.9, 0.9), layer=via_layer))
    library = gdstk.Library()
    library.add(cell)
    path = str(tmp_path / "vias.gds")
    library.write_gds(path)

    gds_reader.read_layout(path, [via_layer], metals_list=metals)
    assert "Consider via array merging" in capsys.readouterr().out
    gds_reader.read_layout(path, [via_layer], metals_list=metals, suggest_merging=False)
    assert "via array merging" not in capsys.readouterr().out


def test_vias_are_between_the_metals_that_they_touch(tmp_path):
    settings = line(tmp_path)
    polygons = settings["allpolygons"]
    polygons.add_rectangle(190, -5, 200, 5, number(settings, "TopVia2"))
    polygons.add_rectangle(190, -5, 200, 5, number(settings, "Via1"))
    planar = described(settings)
    assert sorted(message.text for message in planar.messages) == [
        "The vias on TopVia2 are left out: there is no metal in the layout at their lower end.",
        "The vias on Via1 are left out: there is no metal in the layout at their upper end."]
    assert planar.data["vias"] == []

    polygons.add_rectangle(180, -10, 200, 10, number(settings, "TopMetal1"))
    planar = described(settings)
    assert len(planar.messages) == 1
    (found,) = planar.data["vias"]
    assert (found["name"], found["lower"], found["upper"]) == ("TopVia2", "TopMetal1", "TopMetal2")
    assert found["sigma"] > 1e5 and len(found["polygons"]) == 1


def test_a_plane_with_a_hole_keeps_the_hole(tmp_path):
    """A layout draws it as one polygon that touches itself, or as pieces."""
    settings = line(tmp_path)
    polygons = settings["allpolygons"]
    metal1 = number(settings, "Metal1")
    polygons.polygons[:] = [polygon for polygon in polygons.polygons if polygon.layernum != metal1]
    for box in ((-20, -40, 220, -20), (-20, 20, 220, 40), (-20, -20, 50, 20), (150, -20, 220, 20)):
        polygons.add_rectangle(*box, metal1)
    (plane,) = described(settings).data["metals"][0]["polygons"]
    (hole,) = plane["holes"]
    assert sorted(rounded(point) for point in hole) == [[50, -20], [50, 20], [150, -20], [150, 20]]


def test_an_ideal_sheet_gets_a_thickness_and_one_at_the_bottom_is_the_ground(tmp_path):
    settings = line(tmp_path, plane="SUBGND")
    for port, n in zip(settings["simulation_ports"].ports, (1, 2)):
        assert port.from_layername == "SUBGND"
    planar = described(settings)
    plane = planar.data["metals"][0]
    assert plane["name"] == "SUBGND" and plane["sigma"] is None and plane["plane"]
    assert rounded([plane["z"] + plane["thickness"], plane["thickness"]]) == [283.87, layers.SHEET_THICKNESS]
    assert planar.data["bottom"] == "open"

    settings = line(tmp_path, plane="BACKSIDEGND")
    planar = described(settings)
    assert planar.data["bottom"] == "ground" and [metal["name"] for metal in planar.data["metals"]] == ["TopMetal2"]
    assert [message.level for message in planar.messages] == [messages.NOTE]
    assert "BACKSIDEGND is an ideal ground plane at the bottom" in planar.messages[0].text
    assert planar.data["ports"][0]["plus"] == layers.GROUND


def test_a_metal_above_the_dielectrics_gets_air_around_it(tmp_path):
    """The stackup with the passivation cut away: TopMetal2 stands out of the oxide."""
    data = described(line(tmp_path, stackup="SG13G2_FEM_FDTD_300um_passicut.xml")).data
    top = data["metals"][-1]
    height = sum(slab["thickness"] for slab in data["slabs"])
    assert data["slabs"][-1] == {"name": "air", "thickness": pytest.approx(data["slabs"][-1]["thickness"]),
                                 "eps_r": 1.0, "tand": 0.0, "sigma": 0.0}
    assert height == pytest.approx(top["z"] + top["thickness"] + layers.AIR_ABOVE * UM)


def test_the_metals_have_their_conductivity_at_the_model_temperature(tmp_path):
    sigma = {temperature: described(line(tmp_path, temperature=temperature)).data["metals"][-1]["sigma"]
             for temperature in (None, 27, 125)}
    assert sigma[None] == sigma[27] and sigma[125] == pytest.approx(sigma[27] / (1 + 0.0038 * 98), rel=1e-6)
    with pytest.raises(ModelError, match="must be a number"):
        simulators.get("mom25d").read(line(tmp_path, temperature="hot"))


def test_ground_plane_layers_names_the_planes(tmp_path):
    assert described(line(tmp_path, ground_plane_layers=["Metal1"])).data["metals"][0]["plane"]
    assert errors(line(tmp_path, ground_plane_layers=["Metal9"])) == [
        "settings['ground_plane_layers']: the layer Metal9 is not in the stackup."]


# ------------------------------------------------------------------------------------------------- what is refused

def test_a_drawn_dielectric_and_a_sheet_resistor_are_refused(tmp_path):
    settings = line(tmp_path)
    settings["allpolygons"].add_rectangle(50, -5, 60, 5, number(settings, "MIM"))
    found = errors(settings)
    assert any("shapes on MIM_DK, a dielectric with an outline" in text for text in found)
    assert any("shapes on MIM, a layer with a sheet resistance" in text for text in found)
    assert described(settings).data is None

    settings = line(tmp_path)
    settings["allpolygons"].add_rectangle(50, -5, 60, 5, number(settings, "RHIGH"))
    assert any("shapes on RHIGH, a layer with a sheet resistance" in text for text in errors(settings))


def capacitor(tmp_path, **more):
    """A MIM capacitor of two plates in plain oxide, as in the stackups before MIM_DK: the plate on MIM is 30 x 15,
    the one on Metal5 larger by 0.6 on every side, and the one port is between the two."""
    settings = line(tmp_path, stackup="legacy/SG13G2_FEM_200um.xml", plane="Metal5", **more)
    polygons, ports = settings["allpolygons"], settings["simulation_ports"]
    polygons.polygons[:] = []
    polygons.add_rectangle(-0.6, -0.6, 30.6, 15.6, number(settings, "Metal5"))
    polygons.add_rectangle(0, 0, 30, 15, number(settings, "MIM"))
    polygons.add_rectangle(0, 5, 0, 10, 201)
    ports.ports[:] = [via(1, 201, lower="Metal5", upper="MIM")]
    return settings


def test_a_thin_film_between_two_metals_is_taken(tmp_path):
    """The solver can have thin films, so the layers refuse nothing. A mom25d that can't is refused by the runner,
    which is the one that knows the solver."""
    settings = capacitor(tmp_path)
    assert errors(settings) == []
    ((lower, upper, distance),) = runner.thin_films(described(settings).data)
    assert (lower, upper) == ("Metal5", "MIM") and distance == pytest.approx(0.0243, abs=1e-4)
    assert runner.thin_films(described(line(tmp_path / "line")).data) == []


def test_the_runner_refuses_a_thin_film_for_a_mom25d_before_0_3_1(tmp_path, monkeypatch):
    """As an environment of an earlier gds2sim has it: the capacitance of a film came out too small on every mesh."""
    data = described(capacitor(tmp_path)).data
    with pytest.raises(runner.Refused) as refusal:
        runner.refuse_thin_films(skeleton(), data)
    text = str(refusal.value)
    assert text.startswith("The layers Metal5 and MIM are only 0.0243 um apart in height: a thin film")
    assert "Check MoM 2.5D Installation" in text and "environment --install" in text
    runner.refuse_thin_films(skeleton(), described(line(tmp_path / "line")).data)
    for release in ("0.3.0", "v0.2.0", "unknown"):
        with pytest.raises(runner.Refused):
            runner.refuse_thin_films(skeleton(), data, release)
    # a newer one by its number, whatever it calls its limit; and the 0.3.0 with a fix that gds2sim 0.1.0b13 installed
    for release in ("v0.3.1", "0.3.1", "0.10"):
        runner.refuse_thin_films(skeleton(), data, release)
    monkeypatch.setattr(sys.modules[Structure.__module__], runner.SHARED_CELLS, 0.5, raising=False)
    runner.refuse_thin_films(skeleton(), data, "0.3.0")


def test_a_film_above_the_limit_of_mom25d_is_named(tmp_path, monkeypatch):
    """mom25d 0.3.1 takes two metals for a thin film only below 1/16 of its inner cell size. Plates 0.2 to 0.4 um apart
    with smaller cells had up to 28 % too little capacitance, without a word (testcases/mom25d_thin_film)."""
    data = described(capacitor(tmp_path)).data
    structure = Structure([])
    data["solve"] = {"cell": 3e-6}
    lower, upper = sorted(data["metals"], key=lambda metal: metal["z"])

    def film(um):
        upper["z"] = lower["z"] + lower["thickness"] + um * UM
        return runner.film_notes(structure, data)

    assert film(0.3) == [], "a mom25d that has no such limit, or another name for it"
    monkeypatch.setattr(sys.modules[Structure.__module__], runner.FILM_LIMIT, 1 / 16, raising=False)
    assert film(0.0243) == [] and film(0.18) == [] and film(0.55) == []
    (note,) = film(0.3)
    assert note == ("WARNING: Metal5 and MIM lie on top of each other, 0.3 um apart. The capacitance between them can "
                    "come out too small: this solver handles a thin film between two metals only up to 0.188 um with a "
                    "mesh size between metal edges of 3 um. More than 4.8 um there is enough for this film.")
    data["solve"]["cell"] = 5e-6
    assert film(0.3) == []
    # side by side, or only a narrow overlap: no plates
    data["solve"]["cell"] = 3e-6
    for polygon in upper["polygons"]:
        polygon["outer"] = [[x + 31.1 * UM, y] for x, y in polygon["outer"]]
    assert film(0.3) == []
    for polygon in upper["polygons"]:
        polygon["outer"] = [[x - 1 * UM, y] for x, y in polygon["outer"]]
    assert film(0.3) == []


def test_a_stackup_with_a_passivation_that_follows_the_metal_is_refused(tmp_path):
    settings = line(tmp_path, stackup="SG13G2_FEM_FDTD_300um_passi3D.xml")
    assert number(settings, "SiO2_above_TM2") == 900
    settings["allpolygons"].add_rectangle(-0.6, -10.6, 200.6, 10.6, 900)     # the reader makes it from TopMetal2
    (found,) = errors(settings)
    assert found.startswith("The model has shapes on SiO2_above_TM2, a dielectric with an outline")


def test_metals_that_touch_in_height_are_refused(tmp_path):
    settings = line(tmp_path)
    metals = settings["metals_list"]
    metals.getbylayername("TopMetal2").zmin = metals.getbylayername("Metal1").zmax
    assert errors(settings) == ["The layers Metal1 and TopMetal2 touch or overlap in height, and their shapes lie on "
                                "each other in the layout. This simulator needs a distance between two metals."]


def with_a_device_reference(settings, reference=(300, 0, 320, 10)):
    """The line model with a substrate contact (Activ, Cont, Metal1) and, next to it, the reference sheet for device
    ports, which is at the top face of Activ in the stackup."""
    polygons = settings["allpolygons"]
    polygons.add_rectangle(250, 0, 260, 10, number(settings, "Activ"))
    polygons.add_rectangle(252, 2, 258, 8, number(settings, "Cont"))
    polygons.add_rectangle(*reference, number(settings, "REF_FOR_TRANSISTOR"))
    return settings


def test_metals_that_touch_in_height_but_not_in_the_plane_are_two_metals(tmp_path):
    settings = with_a_device_reference(line(tmp_path))
    metals = settings["metals_list"]
    assert metals.getbylayername("REF_FOR_TRANSISTOR").zmax == metals.getbylayername("Activ").zmax
    planar = described(settings)
    assert [message.text for message in planar.messages if message.level == messages.ERROR] == []
    assert [metal["name"] for metal in planar.data["metals"]][:3] == ["Activ", "REF_FOR_TRANSISTOR", "Metal1"]
    # the contact ends on Activ, which lies under it, not on the sheet at the same height
    assert [(via["name"], via["lower"], via["upper"]) for via in planar.data["vias"]] == [("Cont", "Activ", "Metal1")]


def test_each_via_ends_on_the_metal_that_lies_at_it(tmp_path):
    settings = with_a_device_reference(line(tmp_path))
    settings["allpolygons"].add_rectangle(302, 2, 308, 8, number(settings, "Cont"))
    vias = {via["name"]: (via["lower"], via["upper"], len(via["polygons"])) for via in described(settings).data["vias"]}
    assert vias == {"Cont_Activ_Metal1": ("Activ", "Metal1", 1),
                    "Cont_REF_FOR_TRANSISTOR_Metal1": ("REF_FOR_TRANSISTOR", "Metal1", 1)}


def test_a_sheet_that_lies_on_another_metal_is_refused(tmp_path):
    settings = with_a_device_reference(line(tmp_path), reference=(255, 0, 320, 10))
    assert errors(settings) == ["The layers Activ and REF_FOR_TRANSISTOR touch or overlap in height, and their shapes "
                                "lie on each other in the layout. This simulator needs a distance between two metals."]


def test_ports_that_dont_fit_are_refused(tmp_path):
    settings = line(tmp_path)
    settings["allpolygons"].add_rectangle(200, 20, 200, 30, 202)
    assert errors(settings) == ["Port 2: 2 shapes on its port layer 202. This simulator needs one shape for a port."]

    settings = line(tmp_path)
    settings["simulation_ports"].ports[1].portnumber = 3
    assert errors(settings) == ["The ports must be numbered 1 to 2, each number once. Port numbers of this model: 1, 3."]

    settings = line(tmp_path)
    settings["simulation_ports"].ports[1] = via(2, 202, upper="Metal5")
    assert errors(settings) == ["Port 2: the layer Metal5 has no shapes in the layout, or is no metal of this model."]

    settings = line(tmp_path)
    settings["simulation_ports"].ports[:] = []
    assert errors(settings) == ["The model has no ports."]


def test_the_check_and_the_build_refuse_what_the_layers_refuse(tmp_path):
    simulator = simulators.get("mom25d")
    settings = line(tmp_path)
    settings["allpolygons"].add_rectangle(50, -5, 60, 5, number(settings, "RHIGH"))
    model = simulator.read(settings)
    assert [message.level for message in simulator.check(model)] == [messages.ERROR]
    with pytest.raises(ModelError, match="sheet resistance"):
        simulator.build(model)
    assert not os.path.exists(model.file(run.MODEL_FILE))


@pytest.mark.parametrize("more, text", [
    (dict(fstop=0.05e9), "must be above"),
    (dict(inner_cellsize=1), "must not be smaller than"),
    (dict(fstart=0), "fstart"),
    (dict(numfreq=1), "numfreq"),
    (dict(boundary=["PORTWALL", "ABC", "ABC", "ABC", "ABC", "ABC"]), "has no port walls"),
    (dict(sweep_accuracy=0), "sweep_accuracy"),
])
def test_settings_that_dont_fit_are_refused(tmp_path, more, text):
    with pytest.raises(ModelError, match=text):
        simulators.get("mom25d").read(line(tmp_path, **more))


# ----------------------------------------------------------------------------------------------------- the model file

def test_the_model_file_has_the_layers_and_what_the_solver_is_told(tmp_path):
    simulator = simulators.get("mom25d")
    built = simulator.build(simulator.read(line(tmp_path, numThreads=3)))
    assert built.files == {"model": os.path.join(built.folder, run.MODEL_FILE)} and built.excite_ports == [[1], [2]]
    with open(built.files["model"], encoding="utf-8") as f:
        data = json.load(f)
    assert data["format"] == runner.FORMAT == layers.FORMAT
    solve = data["solve"]
    assert solve["edge_cell"] == pytest.approx(2e-6) and solve["cell"] == pytest.approx(6e-6), \
        "the cells inside are three times as wide, unless inner_cellsize says it"
    assert solve["largest"] == pytest.approx(20e-6) and solve["aspect"] == 30, "said, not left to the solver"
    assert solve["sheets"] == {"Metal1": 2, "TopMetal2": 4}, "a thick metal has more sheets than a thin one"
    assert solve["accuracy"] == 1e-3 and solve["threads"] == 3
    assert solve["frequencies"] == pytest.approx(np.linspace(0.1e9, 20e9, 5))

    (step,) = simulator.run_plan(built)
    assert step.program == "python" and step.arguments[-2:] == ("gds2sim.simulators.mom25d.run", ".")
    assert step.makes == ("line.s2p",)
    with open(os.path.join(built.folder, "gds2sim_run", "plan.json"), encoding="utf-8") as f:
        assert len(json.load(f)["steps"]) == 1


def test_a_script_makes_the_model_with_create_mom25d(tmp_path):
    settings = line(tmp_path, inner_cellsize=8, thick_metal_sheets=2)
    made, folder = simulation_setup.create_mom25d([], settings)
    assert made == os.path.join(folder, run.MODEL_FILE) and os.path.isfile(made)
    with open(made, encoding="utf-8") as f:
        solve = json.load(f)["solve"]
    assert solve["cell"] == pytest.approx(8e-6) and solve["sheets"] == {"Metal1": 2, "TopMetal2": 2}


def test_the_simulator_is_one_of_gds2sim(tmp_path):
    simulator = simulators.get("mom25d")
    assert simulator.label == "MoM 2.5D" and simulator.physics == "em"
    assert simulator.capabilities.ports and not simulator.capabilities.port_walls
    assert simulator.mesh_request is None and not simulator.mesh_is_a_step


# --------------------------------------------------------------------------------------------------------- the runner

def test_the_runner_loads_nothing_of_gds2sim():
    """It runs in the Python environment of mom25d, where gds2sim is not installed."""
    with open(runner.__file__, encoding="utf-8") as f:
        tree = ast.parse(f.read())
    loaded = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            loaded.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, "a relative import"
            loaded.add(node.module.split(".")[0])
    assert loaded <= {"inspect", "json", "os", "re", "sys", "time", "warnings", "importlib", "urllib", "numpy",
                      "shapely", "mom25d"}


class Structure:
    """What the runner calls of mom25d, with the arguments of its tested version. It keeps the calls."""

    def __init__(self, slabs, bottom="air"):
        self.calls = [("Structure", len(slabs), bottom)]

    def add_metal(self, name, z, t, sigma, sheets=None, ground=False):
        self.calls.append(("metal", name, sigma, sheets, ground))

    def add_via_layer(self, name, lower, upper, sigma):
        self.calls.append(("via", name, lower, upper))

    def add_polygon(self, layer, polygon):
        self.calls.append(("polygon", layer, len(polygon.interiors)))

    def add_port(self, name, plus, minus, line, minus_line=None, z_ref=50.0):
        self.calls.append(("port", name, plus, minus, minus_line is None, z_ref))

    def mesh(self, edge, cell, largest=20e-6, aspect=30.0, more=None):
        self.calls.append(("mesh", edge, cell, largest, aspect))
        return "the mesh"

    def sweep(self, freqs, accuracy=1e-3, mesh=None, **options):
        pass


def skeleton(**other):
    """A stand-in for mom25d.skeleton"""
    def Slab(t, eps_r=1.0, tand=0.0, sigma=0.0):
        return (t, eps_r)

    def SkeletonSolver(structure, threads=None, verbose=False):
        pass

    return types.SimpleNamespace(**{"Slab": Slab, "Structure": Structure, "SkeletonSolver": SkeletonSolver, **other})


def test_the_runner_notices_another_interface_of_mom25d():
    assert runner.check_interface(skeleton()) == []

    class Renamed(Structure):
        add_via_layer = None

        def add_port(self, name, plus, minus, line, reference=50.0):
            pass

    assert runner.check_interface(skeleton(Structure=Renamed, SkeletonSolver=None)) == [
        "mom25d.skeleton.Structure.add_via_layer is not there",
        "mom25d.skeleton.Structure.add_port has no argument 'minus_line'",
        "mom25d.skeleton.Structure.add_port has no argument 'z_ref'",
        "mom25d.skeleton.SkeletonSolver is not there"]


def test_the_runner_builds_the_structure_from_the_model_file(tmp_path):
    settings = with_a_gap(line(tmp_path, plane="BACKSIDEGND"))
    polygons = settings["allpolygons"]
    polygons.add_rectangle(0, -40, 200, 40, number(settings, "TopMetal1"))
    polygons.add_rectangle(190, -5, 200, 5, number(settings, "TopVia2"))
    polygons.add_rectangle(0, -40, 200, 40, number(settings, "SUBGND"))
    data = described(settings).data
    calls = runner.build(skeleton(), data, {"sheets": {"TopMetal2": 4}}).calls
    assert calls[0] == ("Structure", 4, "gnd")
    assert ("metal", "SUBGND", float("inf"), None, True) in calls, "an ideal metal, as a plane"
    assert [call[3:] for call in calls if call[:2] == ("metal", "TopMetal2")] == [(4, False)], "four sheets"
    assert ("via", "TopVia2", "TopMetal1", "TopMetal2") in calls
    assert [call for call in calls if call[0] == "port"] == [
        ("port", "P1", "gnd", "TopMetal2", True, 50.0), ("port", "P2", "TopMetal2", "TopMetal2", False, 50.0)]
    assert sum(call[0] == "polygon" for call in calls) == 5


@pytest.mark.parametrize("refined, inner, cell", [
    (1, None, 3), (2, None, 6), (3, None, 6), (5, None, 6), (8, None, 8), (5, 15, 15), (2, 2, 2)])
def test_the_cells_inside_are_at_most_6_um_wide_unless_the_setting_says_it(tmp_path, refined, inner, cell):
    """Wide metal needs two or more cells between its edge cells. Three times the edge cell gave 15 um for an edge
    cell of 5 um, and then a conductor of 20 um has one. The default is never below the edge cell."""
    simulator = simulators.get("mom25d")
    more = {} if inner is None else {"inner_cellsize": inner}
    built = simulator.build(simulator.read(line(tmp_path, refined_cellsize=refined, **more)))
    with open(built.files["model"], encoding="utf-8") as f:
        solve = json.load(f)["solve"]
    assert solve["edge_cell"] == pytest.approx(refined * UM) and solve["cell"] == pytest.approx(cell * UM)


def test_the_cell_limit_is_in_um_whatever_the_unit_of_the_layout_is(tmp_path):
    settings = line(tmp_path, refined_cellsize=5000, unit=1e-9)     # a layout in nm
    simulator = simulators.get("mom25d")
    solve = simulator._solve_settings(simulator.read(settings), {"metals": []})
    assert solve["edge_cell"] == pytest.approx(5 * UM) and solve["cell"] == pytest.approx(6 * UM)


def test_the_runner_tells_the_solver_all_sizes_of_the_mesh(capsys):
    """Also the two that gds2sim has no setting for: another default of mom25d must not change a model"""
    data = {"slabs": [], "bottom": "open", "metals": [], "vias": [], "ports": [],
            "solve": {"edge_cell": 2e-6, "cell": 6e-6, "largest": 20e-6, "aspect": 30.0}}
    structure, mesh = runner.make_mesh(skeleton(), data)
    assert mesh == "the mesh" and structure.calls[-1] == ("mesh", 2e-6, 6e-6, 20e-6, 30.0)
    # a model file of an earlier version
    del data["solve"]["largest"], data["solve"]["aspect"]
    data["solve"]["cell"] = 5e-6
    structure, _ = runner.make_mesh(skeleton(), data)
    assert structure.calls[-1][:3] == ("mesh", 2e-6, 5e-6)


# ----------------------------------------------------------------------- gaps that the solver can't keep as drawn

def box(x0, y0, x1, y1, *holes):
    return {"outer": [[x0, y0], [x1, y0], [x1, y1], [x0, y1]], "holes": [box(*hole)["outer"] for hole in holes]}


def test_the_narrowest_gap_of_a_layer():
    gap = runner.narrowest_gap
    # two conductors: the width of the gap and its middle
    assert gap([box(0, 0, 10, 2), box(0, 2.2, 10, 4)], 1) == pytest.approx((0.2, 0, 2.1), abs=1e-9)
    assert gap([box(0, 0, 10, 2), box(0, 2.2, 10, 4)], 0.1) is None, "wider than the limit"
    # the narrowest of several, also when the shapes come in pieces that touch
    three = [box(0, 0, 5, 2), box(5, 0, 10, 2), box(0, 2.5, 10, 4), box(0, 4.3, 10, 6)]
    assert gap(three, 1)[0] == pytest.approx(0.3)
    # shapes that touch are no gap, also where the numbers of the common edge differ in the last digit
    assert gap([box(0, 0, 10, 2), box(0, 2 + 1.8e-15, 10, 4)], 1) is None
    # a narrow conductor is no gap, and neither are two edges that meet at a corner
    assert gap([box(0, 0, 10, 0.2)], 1) is None
    assert gap([{"outer": [[0, 0], [10, 0], [10, 0.5], [0.5, 0.5], [0.5, 10], [0, 10]], "holes": []}], 1) is None
    # within one conductor: a slot, and a hole
    slot = {"outer": [[0, 0], [10, 0], [10, 2], [2, 2], [2, 2.4], [10, 2.4], [10, 4], [0, 4]], "holes": []}
    assert gap([slot], 1)[0] == pytest.approx(0.4)
    assert gap([box(0, 0, 10, 10, (2, 2, 8, 2.3))], 1)[0] == pytest.approx(0.3)
    # the gap that a port within the layer bridges is meant: the next one counts
    ports = [([[4, 2], [6, 2]], [[4, 2.2], [6, 2.2]])]
    assert gap([box(4, 0, 6, 2), box(4, 2.2, 6, 4)], 1, ports) is None
    assert gap([box(4, 0, 6, 2), box(4, 2.2, 6, 4), box(6.5, 0, 8, 4)], 1, ports)[0] == pytest.approx(0.5)
    assert gap([], 1) is None


def a_structure(joined=None):
    """What the check reads of mom25d: the names of the sheets of a metal, and the limit below which mom25d closes a
    gap (um), which is a value of its module."""
    module = types.ModuleType("structure_of_this_test")
    if joined is not None:
        module.SMALLEST_GAP = joined
    monkey = type("Structure", (), {"__module__": module.__name__})
    sys.modules[module.__name__] = module
    structure = monkey()
    structure.metals = {"Top": types.SimpleNamespace(levels=["Top.0", "Top.1"])}
    return structure


def test_the_runner_says_which_gaps_the_solver_cant_keep(capsys):
    um = 1e-6

    def model(gap, thickness=0.5, ports=()):
        strips = [box(0, 0, 10 * um, 2 * um), box(0, (2 + gap) * um, 10 * um, (4 + gap) * um)]
        return {"metals": [{"name": "Top", "thickness": thickness * um, "polygons": strips},
                           {"name": "Empty", "thickness": 1 * um, "polygons": []}], "ports": list(ports)}

    def notes(gap, reach=0.108, joined=0.1, **more):
        """Two strips with this gap, in a mesh whose sheets reach so far beyond the metal."""
        parts = [cells_of([-reach, 10 + reach], [y - reach, y + 2 + reach], first=k)
                 for k, y in enumerate((0, 2 + gap))]
        mesh = types.SimpleNamespace(nodes=np.concatenate([points for points, _, _ in parts]) * um,
                                     tris=np.concatenate([parts[0][1], parts[1][1] + len(parts[0][0])]),
                                     tri_layer=np.ones(4, int), layer_names=["Top.0", "Top.1", "Low"])
        return runner.gap_notes(a_structure(joined), mesh, model(gap, **more))

    try:
        # sheets that reach 0.108 um beyond the metal overlap across a gap of 0.21 um, as up to mom25d 0.3.0
        (text,) = notes(0.21)
        assert text.startswith("WARNING: Top: a gap of 0.21 um at (0.00, 2.10) um is too narrow for the mom25d of this "
                               "computer.")
        assert "so the two sides overlap. They are not connected" in text
        # the sheets of 0.3.1 reach less far there
        (text,) = notes(0.21, reach=0.09)
        assert text.startswith("WARNING: Top: a gap of 0.21 um at (0.00, 2.10) um is less than half as wide as the "
                               "metal is thick (0.5 um). This solver gives too little capacitance across such a gap")
        # mom25d closes a gap below its limit: that is a connection
        (text,) = notes(0.05)
        assert text.startswith("WARNING: Top: a gap of 0.05 um at (0.00, 2.02) um is closed by the solver")
        assert "closer than 0.1 um: the two sides are connected in the model." in text
        assert "overlap" in notes(0.05, joined=None)[0], "a mom25d that doesn't say its limit"
        # wider than that, but narrower than the metal is thick: the limit that the documentation of mom25d names
        (text,) = notes(0.3)
        assert text.startswith("Note: Top: a gap of 0.3 um at (0.00, 2.15) um is narrower than the metal is thick "
                               "(0.5 um).")
        assert notes(0.5) == [], "as wide as the metal is thick"
        assert notes(0.498) == [], "oblique edges on the layout grid"
        assert len(notes(0.48)) == 1
        assert notes(2) == []
        # the gap of a port within the layer
        port = {"plus": "Top", "minus": "Top", "line": [[4 * um, 2 * um], [6 * um, 2 * um]],
                "minus_line": [[4 * um, 2.21 * um], [6 * um, 2.21 * um]]}
        assert len(notes(0.21, ports=[port])) == 1, "beside the port"
        whole = {**port, "line": [[0, 2 * um], [10 * um, 2 * um]], "minus_line": [[0, 2.21 * um], [10 * um, 2.21 * um]]}
        assert notes(0.21, ports=[whole]) == []

    finally:
        sys.modules.pop("structure_of_this_test", None)


# ------------------------------------------------------------------------- conductors with a single cell across

def cells_of(xs, ys, first=0):
    """A sheet of rectangular cells between the lines xs and ys, as mom25d has them: points, the two triangles of
    each cell, and the number of the cell of each triangle."""
    points = [[x, y] for y in ys for x in xs]
    triangles, cells = [], []
    for row in range(len(ys) - 1):
        for column in range(len(xs) - 1):
            a = row * len(xs) + column
            b, c, d = a + 1, a + len(xs) + 1, a + len(xs)
            triangles += [[a, b, c], [a, c, d]]
            cells += [first + len(cells) // 2] * 2
    return np.array(points, float), np.array(triangles), np.array(cells)


def test_the_cells_that_reach_across_their_conductor():
    # a strip of three cells, one cell across: all three, with the width of the strip
    widths, centres, sides = runner.single_cells(*cells_of([0, 10, 20, 30], [0, 3]))
    points = cells_of([0, 10, 20, 30], [0, 3])[0]
    assert all(sorted(points[side][:, 1].tolist() for side in pair) == [[0, 0], [3, 3]] for pair in sides)
    assert widths == pytest.approx([3, 3, 3]) and sorted(centres[:, 0]) == pytest.approx([5, 15, 25])
    assert centres[:, 1] == pytest.approx([1.5] * 3)
    # edge cells and a cell between them: none. Two cells across: none either
    assert len(runner.single_cells(*cells_of([0, 10, 20], [0, 1, 5, 6]))[0]) == 0
    assert len(runner.single_cells(*cells_of([0, 10, 20], [0, 2, 4]))[0]) == 0
    # a bend of single cells: the cell in the corner has two sides on the outline, but they meet
    points, triangles, cells = cells_of([0, 2, 12], [0, 2, 12])
    bend = cells != 3                               # without the cell from (2, 2) to (12, 12)
    widths, centres, _ = runner.single_cells(points, triangles[bend], cells[bend])
    assert widths == pytest.approx([2, 2]) and sorted(map(tuple, centres)) == [(1, 7), (7, 1)]
    # a cell of one triangle is none, and neither is one cell alone that is not a quadrilateral
    assert len(runner.single_cells([[0, 0], [1, 0], [0, 1]], [[0, 1, 2]], [0])[0]) == 0
    assert len(runner.single_cells([[0, 0], [1, 0], [0, 1], [5, 5], [6, 5], [5, 6]], [[0, 1, 2], [3, 4, 5]], [0, 0])[0]) == 0
    assert len(runner.single_cells(np.zeros((0, 2)), np.zeros((0, 3), int), [])[0]) == 0


def a_meshed_strip(width, reach=0.1, edge=2.0, plane=False, more=()):
    """What the check reads of mom25d and of the model file: a strip from x = 0 to 30 um, one cell across, on the two
    sheets of "Top", which mom25d makes `reach` wider than the metal on each side; with a cell that mom25d adds
    beside the metal for a port at x = 0. more: widths of more strips, each 100 um further up."""
    um = 1e-6
    parts, polygons = [], []
    for k, w in enumerate([width, *more]):
        y = 100 * k
        parts.append(cells_of([-reach, 10, 20, 30 + reach], [y - reach, y + w + reach], first=10 * k))
        polygons.append(box(0, y * um, 30 * um, (y + w) * um))
    parts.append(cells_of([-1.2, -reach], [-reach, width + reach], first=90))      # beside the metal
    points, triangles, cells, start = [], [], [], 0
    for own_points, own_triangles, own_cells in parts:
        points.append(own_points)
        triangles.append(own_triangles + start)
        cells.append(own_cells)
        start += len(own_points)
    points, triangles, cells = np.concatenate(points) * um, np.concatenate(triangles), np.concatenate(cells)
    mesh = types.SimpleNamespace(nodes=np.concatenate([points, points]), cell=np.concatenate([cells, cells + 100]),
                                 tris=np.concatenate([triangles, triangles + len(points)]),
                                 tri_layer=np.array([0] * len(triangles) + [1] * len(triangles)),
                                 layer_names=["Top.0", "Top.1"])
    structure = types.SimpleNamespace(metals={"Top": types.SimpleNamespace(
        levels=["Top.0", "Top.1"])})
    data = {"solve": {"edge_cell": edge * um}, "ports": [],
            "metals": [{"name": "Top", "thickness": 3 * um, "plane": plane, "polygons": polygons},
                       {"name": "Empty", "thickness": 1 * um, "plane": False, "polygons": []}]}
    return structure, mesh, data


def test_the_runner_says_which_conductors_have_a_single_cell_across(capsys):
    # 3 um wide with edge cells of 2 um: the width as drawn, a place, and the mesh size that gives edge cells
    (text,) = runner.single_cell_notes(*a_meshed_strip(3))
    assert text.startswith("Note: conductors with a single cell across: Top 3 um wide, e.g. at (")
    assert "The current is spread evenly over their width in the model." in text
    assert "with a mesh size at the edges of 1.5 um or less (it is 2 um)." in text
    x, y = (float(value) for value in text.split("e.g. at (")[1].split(")")[0].split(", "))
    assert 0 < x < 30 and y == pytest.approx(1.5), "on the metal: not the cell that the solver added for the port"
    # several widths: the range, the place of the widest, and the size for the narrowest
    (text,) = runner.single_cell_notes(*a_meshed_strip(3, more=(2.5, 3.5)))
    assert "Top 2.5 to 3.5 um wide" in text and ", 201.75) um" in text and "of 1.25 um or less" in text
    # not told: what a smaller mesh size doesn't change, a single cell that the mesh size is not the reason of,
    # and a plane
    assert runner.single_cell_notes(*a_meshed_strip(1.2)) == [], "mom25d gives so narrow a conductor no edge cells"
    assert runner.single_cell_notes(*a_meshed_strip(3, edge=1.5)) == []
    assert runner.single_cell_notes(*a_meshed_strip(3, plane=True)) == []
    (text,) = runner.single_cell_notes(*a_meshed_strip(1.2, more=(1.3,)))
    assert "Top 1.3 um wide" in text and "of 0.65 um or less" in text
    # one line for all metals, with the size for the narrowest conductor of all
    structure, mesh, data = a_meshed_strip(3)
    structure.metals["Low"] = structure.metals["Top"]
    data["metals"].append({**data["metals"][0], "name": "Low", "polygons": [box(0, 0, 30e-6, 2.8e-6)]})
    (text,) = runner.single_cell_notes(structure, mesh, data)
    assert ": Top 3 um wide, e.g. at (4.95, 1.50) um; Low 2.8 um wide, e.g. at (4.95, 1.50) um. The" in text
    # the width is the drawn one also where the sheets are wider on one side than on the other, and as wide as the metal
    structure, mesh, data = a_meshed_strip(3)
    mesh.nodes[np.isclose(mesh.nodes[:, 1], 3.1e-6), 1] = 3.02e-6
    assert "Top 3 um wide" in runner.single_cell_notes(structure, mesh, data)[0]
    assert "Top 3 um wide" in runner.single_cell_notes(*a_meshed_strip(3, reach=0))[0]


def test_the_notes_about_a_mesh_are_printed_and_kept(capsys):
    """With the warnings of mom25d, for the record of the run. A check that fails stops nothing, also not the other
    check."""
    structure, mesh, data = a_meshed_strip(3, more=(3,))
    data["metals"][0]["polygons"][1] = box(0, 3.2e-6, 30e-6, 6.2e-6)      # 0.2 um from the first strip
    caught = ["a warning of mom25d"]
    runner.tell_notes(structure, mesh, data, caught)
    assert len(caught) == 3 and caught[1].startswith("WARNING: Top: a gap of 0.2 um at (0.00, 3.10) um is too narrow")
    assert caught[2].startswith("Note: conductors with a single cell across: Top 3 um wide")
    assert capsys.readouterr().out.splitlines() == caught[1:]
    del data["metals"][0]["thickness"]
    data["solve"]["cell"] = "six"
    del mesh.cell
    caught = []
    runner.tell_notes(structure, mesh, data, caught)
    assert caught[0].startswith("Note: the check for narrow gaps did not work (KeyError")
    assert caught[1].startswith("Note: the check for conductors with a single cell across did not work (AttributeError")


def test_the_warnings_of_the_solver_are_told_once_each(capsys):
    """Those of the mesh, then the notes of gds2sim, then those of the sweep: the notes must not count as warnings
    that were told already. The one about a wide plane gets the setting of gds2sim and the layer."""
    def warning(text):
        return types.SimpleNamespace(message=text)

    raised, caught = [warning("metal 'Metal3' has cells up to 790 um long: mesh it with ground=True")], []
    told = runner._tell(raised, caught)
    out = capsys.readouterr().out.splitlines()
    assert told == 1 and out[0].startswith("WARNING: mom25d: metal 'Metal3' has cells up to 790 um long")
    setting = core_settings.describe("mom25d")["ground_plane_layers"]
    assert setting.level == "advanced"
    assert out[1] == ("Note: in a model of gds2sim, such a layer is named in settings['ground_plane_layers'], "
                      f"here 'Metal3' (setupSim: \"{setting.label}\", an advanced setting of the Mesh tab).")
    caught += ["Note: a gap", "Note: a single cell"]
    raised += [warning("the  estimated error\n is 2e-2"), warning("another one")]
    assert runner._tell(raised, caught, told) == 3
    assert capsys.readouterr().out.splitlines() == ["WARNING: mom25d: the estimated error is 2e-2",
                                                    "WARNING: mom25d: another one"]
    assert caught[-2:] == ["the estimated error is 2e-2", "another one"] and len(caught) == 5
    assert runner._tell(raised, caught, 3) == 3 and capsys.readouterr().out == ""


def test_the_runner_refuses_a_file_of_another_format(tmp_path, capsys):
    path = tmp_path / "mom25d_model.json"
    path.write_text(json.dumps({"format": 99, "solve": {}}))
    assert runner.main([str(path)]) == runner.REFUSED
    assert "is not a model file that this version can read" in capsys.readouterr().out


def test_a_model_that_is_too_large_for_the_memory_ends_with_one_line(monkeypatch, capsys):
    """mom25d ends with a MemoryError then (seen with 70 000 unknowns on a notebook)"""
    def solve_model(path):
        raise MemoryError("Allocation failed (probably too large).")

    monkeypatch.setattr(runner, "solve_model", solve_model)
    assert runner.main(["mom25d_model.json"]) == runner.REFUSED
    out = capsys.readouterr().out.strip()
    assert out.startswith("ERROR: the solver ran out of memory with this model.") and "\n" not in out


# ---------------------------------------------------------------------------------------------------- the run command

def test_where_mom25d_is_on_this_computer(tmp_path, monkeypatch):
    monkeypatch.setenv(this_computer.CHOICE_ENV, str(tmp_path / "choice" / "mom25d.json"))
    simulator = simulators.get("mom25d")
    assert this_computer.python() is None
    assert [message.level for message in simulator.installed()] == [messages.NOTE]
    this_computer.store(python=str(tmp_path / "gone" / "python.exe"))
    assert this_computer.python() is None, "a program that is no longer there"
    this_computer.store(python=sys.executable)
    assert this_computer.python() == sys.executable and simulator.installed() == []


def test_how_a_mom25d_compares_with_the_tested_release(monkeypatch):
    monkeypatch.setattr(this_computer, "TESTED", "0.3.1")
    archive = "https://github.com/erdarnel/mom25d/archive/refs/tags/v0.3.1.zip"
    for found, how, name in (
            ({"version": "0.3.1", "release": "v0.3.1", "source": archive}, this_computer.SAME, "mom25d 0.3.1"),
            ({"version": "0.3.1"}, this_computer.SAME, "mom25d 0.3.1"),
            # the release counts, also if its author forgot to change the version
            ({"version": "0.3.1", "release": "v0.4.0", "source": archive}, this_computer.NEWER, "mom25d 0.4.0"),
            ({"version": "0.10"}, this_computer.NEWER, "mom25d 0.10"),
            ({"version": "0.3.0", "commit": "36d820c0c65770ab"}, this_computer.EARLIER,
             "mom25d 0.3.0, commit 36d820c0c6"),
            ({"version": "0.3.1", "commit": "abadec5", "source": "file:///D:/mom25d/Engine"}, this_computer.OWN,
             "mom25d 0.3.1, commit abadec5"),
            ({}, this_computer.UNKNOWN, "mom25d of an unknown version")):
        assert (this_computer.standing(found), this_computer.name_of(found)) == (how, name)
        remark = this_computer.remark(found)
        assert remark.startswith({this_computer.EARLIER: "WARNING: ", this_computer.UNKNOWN: "WARNING: ",
                                  this_computer.SAME: ""}.get(how, "Note: solved with " + name)), remark
        assert bool(remark) == (how != this_computer.SAME)
    assert this_computer.is_newer("v0.3.10", "0.3.9") and not this_computer.is_newer("0.3", "0.3.0")
    assert not this_computer.is_newer("main", "0.3.0")


def test_the_run_command_needs_a_model_and_the_environment(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv(this_computer.CHOICE_ENV, str(tmp_path / "mom25d.json"))
    assert run.solve(str(tmp_path)) == 1
    assert "has no model of this simulator" in capsys.readouterr().out
    simulator = simulators.get("mom25d")
    built = simulator.build(simulator.read(line(tmp_path)))
    assert run.solve(built.folder) == 1
    assert "the Python environment of mom25d is not known on this computer" in capsys.readouterr().out


def test_a_run_that_fails_leaves_no_result_of_an_earlier_one(tmp_path, monkeypatch, capfd):
    """Here the runner is started with a Python that has no mom25d: it ends with the code for that."""
    pytest.importorskip("numpy")
    try:
        import mom25d   # noqa: F401
        pytest.skip("this Python environment has mom25d")
    except ImportError:
        pass
    monkeypatch.setenv(this_computer.CHOICE_ENV, str(tmp_path / "mom25d.json"))
    this_computer.store(python=sys.executable)
    simulator = simulators.get("mom25d")
    built = simulator.build(simulator.read(line(tmp_path)))
    earlier = [os.path.join(built.folder, name) for name in (run.RESULT_DATA, run.RESULT_RECORD, "line.s2p")]
    for path in earlier:
        with open(path, "w") as f:
            f.write("earlier")
    assert sorted(simulator.earlier_results(built.folder)) == sorted(earlier)
    assert run.solve(built.folder) == runner.OTHER_INTERFACE
    assert "mom25d's solver for chips could not be loaded" in capfd.readouterr().out
    assert not any(os.path.exists(path) for path in earlier)


def test_the_progress_of_a_run_is_read_from_its_lines():
    simulator = simulators.get("mom25d")
    state = Progress()
    for text in ("mom25d 0.2.0, commit 5a7102e5bc", "Meshing the conductors"):
        simulator._progress(text, state)
    assert state.solver_version == "0.2.0 (5a7102e5bc)" and state.phase == "meshing"
    for text in ("Mesh: 1800 cells, 5464 unknowns, 10.1 s", "Solving 500 frequencies from 0.1 to 30 GHz",
                 "WARNING: mom25d: the mesh is coarse"):
        simulator._progress(text, state)
    assert (state.cells, state.unknowns, state.phase) == (1800, 5464, "solving")
    assert state.warnings == ["mom25d: the mesh is coarse"]


# ------------------------------------------------------------------------------------------------ the Touchstone file

@pytest.mark.parametrize("count", [1, 2, 3, 5])
def test_a_touchstone_file_is_read_back_as_written(tmp_path, count):
    random = np.random.default_rng(count)
    frequencies = np.linspace(1e8, 3e10, 7)
    s = random.normal(size=(7, count, count)) + 1j * random.normal(size=(7, count, count))
    path = str(tmp_path / f"written.s{count}p")
    write_touchstone(path, frequencies, s, comments=["a line", "another one"])
    read = read_touchstone(path)
    assert read.z0 == 50.0
    np.testing.assert_allclose(read.frequencies, frequencies, rtol=1e-9)
    np.testing.assert_allclose(read.s, s, rtol=1e-8)
    with open(path) as f:
        text = f.read()
    assert text.startswith("! a line\n! another one\n# HZ S RI R 50\n")
    assert max(len(row.split()) for row in text.splitlines()[3:]) <= 9, "at most four values on a line"

    if count > 1:
        z0 = [50.0 + 25 * k for k in range(count)]
        write_touchstone(path, frequencies, s, z0)
        read = read_touchstone(path)
        assert read.z0 == tuple(z0), "a reference impedance for each port: a file of version 2"
        np.testing.assert_allclose(read.s, s, rtol=1e-8)


def test_a_touchstone_file_is_not_written_with_the_wrong_ending(tmp_path):
    from gds2sim.results.data import ResultError
    with pytest.raises(ResultError):
        write_touchstone(str(tmp_path / "wrong.s3p"), [1e9], np.zeros((1, 2, 2)))
    assert os.listdir(tmp_path) == []


# ------------------------------------------------------------------------------------- the environment of mom25d

def model_of_the_check(tmp_path):
    """The model that the check of the environment solves: the line, with three frequencies"""
    settings = line(tmp_path, fstart=1e9, fstop=20e9, numfreq=3, refined_cellsize=2.5, inner_cellsize=10)
    settings["model_basename"] = "mom25d_smoke"
    simulator = simulators.get("mom25d")
    return simulator.build(simulator.read(settings))


def same(one, other, path="model"):
    """Two model files are the same, numbers up to rounding"""
    if isinstance(one, dict):
        assert isinstance(other, dict) and sorted(one) == sorted(other), path
        for key in one:
            same(one[key], other[key], f"{path}[{key!r}]")
    elif isinstance(one, list):
        assert isinstance(other, list) and len(one) == len(other), path
        for index, (a, b) in enumerate(zip(one, other)):
            same(a, b, f"{path}[{index}]")
    elif isinstance(one, float) or isinstance(other, float):
        assert one == pytest.approx(other, rel=1e-9, abs=1e-15), path
    else:
        assert one == other, path


def test_the_test_model_of_the_check_is_what_is_written_today(tmp_path):
    built = model_of_the_check(tmp_path)
    with open(built.files["model"], encoding="utf-8") as f:
        written = json.load(f)
    stored = os.path.join(environment.TEST_MODEL, run.MODEL_FILE)
    if UPDATE:
        with open(stored, "w", encoding="utf-8", newline="\n") as f:
            json.dump(written, f, indent=1)
            f.write("\n")
    with open(stored, encoding="utf-8") as f:
        same(json.load(f), written)
    expected = read_touchstone(os.path.join(environment.TEST_MODEL, environment.EXPECTED))
    assert expected.s.shape == (3, 2, 2) and list(expected.frequencies) == pytest.approx(written["solve"]["frequencies"])


AUTHOR = "https://github.com/erdarnel/mom25d"


def test_what_pip_is_asked_to_install(tmp_path):
    assert environment.requirement("v0.3.1") == (f"mom25d[chip] @ {AUTHOR}/archive/refs/tags/v0.3.1.zip"
                                                 "#subdirectory=Engine")
    assert environment.requirement("v9", "https://github.com/someone/mom25d/").startswith(
        "mom25d[chip] @ https://github.com/someone/mom25d/archive/refs/tags/v9.zip#")
    (tmp_path / "Engine").mkdir()
    assert environment.folder_requirement(str(tmp_path)) == str(tmp_path / "Engine") + "[chip]", "the source in a folder"
    assert environment.command("--install") == (sys.executable, ["-u", "-m", "gds2sim.simulators.mom25d.environment",
                                                                 "--install"])


def test_the_newest_release_is_read_from_the_address_that_github_answers_with(monkeypatch):
    asked = []

    class Answer:
        def __init__(self, address):
            self.address = address

        def __enter__(self):
            return self

        def __exit__(self, *error):
            pass

        def geturl(self):
            return self.address

    def answer_with(address):
        def urlopen(request, timeout):
            asked.append((request.get_method(), request.full_url))
            return Answer(address)
        monkeypatch.setattr(environment.urllib.request, "urlopen", urlopen)

    answer_with(AUTHOR + "/releases/tag/v0.3.1")
    assert environment.newest_release() == "v0.3.1"
    assert asked == [("HEAD", AUTHOR + "/releases/latest")]
    # a repository without releases, and a tag that is no name
    for address in (AUTHOR + "/releases", AUTHOR + "/releases/tag/a%20b"):
        answer_with(address)
        with pytest.raises(OSError, match="names no release"):
            environment.newest_release()


def test_the_check_says_that_mom25d_is_missing(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv(this_computer.CHOICE_ENV, str(tmp_path / "mom25d.json"))
    assert not environment.ready()
    assert environment.main([]) == 2
    assert capsys.readouterr().out.startswith(environment.NOT_READY + ": no Python environment of it is stored")
    this_computer.store(python=str(tmp_path / "gone" / "python.exe"))
    assert environment.main([]) == 2 and "is no longer there" in capsys.readouterr().out
    # a python without mom25d: the one of these tests
    this_computer.store(python=sys.executable)
    assert environment.ready()
    assert environment.main([]) == 2
    assert f"{environment.NOT_READY}: it is not installed in this Python environment." in capsys.readouterr().out


def test_the_check_says_how_to_use_a_mom25d_that_is_there_already(tmp_path, monkeypatch, capsys):
    """A designer who installed mom25d before gds2sim: the file, what is in it, and the command that writes it"""
    choice = tmp_path / "mom25d.json"
    monkeypatch.setenv(this_computer.CHOICE_ENV, str(choice))
    assert environment.main([]) == 2
    said = capsys.readouterr().out
    assert "If mom25d is on this computer already, in a Python environment of its own, say where:" in said
    assert "    python -m gds2sim.simulators.mom25d.environment --use <the python of that environment>" in said
    assert f"or write the file {choice} yourself:" in said and '        "python": "<folder of that environment>' in said
    assert said.rstrip().endswith("installation.md#a-solver-that-is-already-installed")
    if os.name == "nt":
        assert '\\\\Scripts\\\\python.exe"' in said and "every \\ of a path is written twice, or as /." in said

    # a file written by hand, with the \ of Windows as they are: not valid, and the check says so
    choice.write_text('{"python": "D:\\venv\\mom25d\\Scripts\\python.exe"}'.replace("\\\\", "\\"))
    assert this_computer.read_choice() == {} and "escape" in this_computer.choice_problem()
    assert environment.main([]) == 2
    said = capsys.readouterr().out
    assert said.startswith(f"{environment.NOT_READY}: the file {choice}, which says where it is, can't be read: ")
    assert "--use <the python of that environment>" in said
    choice.write_text('["python"]')
    assert "one { ... }" in this_computer.choice_problem()
    choice.unlink()
    assert this_computer.choice_problem() == ""


def test_use_stores_the_python_of_an_environment_that_is_there(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv(this_computer.CHOICE_ENV, str(tmp_path / "mom25d.json"))
    monkeypatch.setattr(environment, "report", lambda: 0)
    python = environment_with(tmp_path / "own", "file:///D:/github/mom25d/Engine")
    # the python program, or the folder of its environment
    for given in (python, str(tmp_path / "own")):
        (tmp_path / "mom25d.json").unlink(missing_ok=True)
        assert environment.main(["--use", given]) == 0
        assert this_computer.python() == python and f": {python}" in capsys.readouterr().out
    assert not environment.earlier(), "it is the designer's: never replaced"
    assert environment.use_command(python) == (sys.executable, ["-u", "-m", "gds2sim.simulators.mom25d.environment",
                                                                "--use", python])
    # nothing there
    (tmp_path / "mom25d.json").unlink()
    assert environment.main(["--use", str(tmp_path / "nothing" / "python.exe")]) == 2
    said = capsys.readouterr().out
    assert said.startswith("ERROR: ") and "is not there" in said and environment.NOT_READY in said
    assert this_computer.python() is None
    with pytest.raises(SystemExit):
        environment.main(["--use", python, "--install"])


def test_the_check_says_which_mom25d_is_there(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv(this_computer.CHOICE_ENV, str(tmp_path / "mom25d.json"))
    this_computer.store(python=sys.executable)
    monkeypatch.setattr(this_computer, "TESTED", "0.3.1")
    found = {"version": "0.3.0", "release": "", "commit": "0123456789abcdef", "source": "", "python": "3.13.1",
             "problem": "", "missing": []}
    monkeypatch.setattr(environment, "installed", lambda python: found)
    monkeypatch.setattr(environment, "solve_test_model", lambda tested: 0 if tested is False else 1)
    assert environment.main([]) == 0
    out = capsys.readouterr().out
    assert out.startswith(environment.FOUND + sys.executable)
    assert "mom25d 0.3.0, commit 0123456789, Python 3.13.1" in out
    assert "WARNING: this mom25d is older than the one that this version of gds2sim was tested with (0.3.1)" in out
    assert environment.OTHER_VERSION in out, "what setupSim offers the installation for"
    # a newer one is what --install takes: no warning
    found.update(version="0.4.0", release="v0.4.0", commit="")
    assert environment.main([]) == 0
    out = capsys.readouterr().out
    assert "mom25d 0.4.0, Python 3.13.1\nThis version of gds2sim was tested with 0.3.1, an older release." in out
    assert environment.OTHER_VERSION not in out and "WARNING" not in out
    found.update(version="0.3.1", release="", commit="0123456789abcdef", source="file:///D:/mom25d/Engine")
    environment.main([])
    out = capsys.readouterr().out
    assert "tested with the release 0.3.1. This one is from file:///D:/mom25d/Engine." in out
    found.update(version="own")
    environment.main([])
    out = capsys.readouterr().out
    assert "it can't be told which mom25d this is" in out and environment.OTHER_VERSION not in out
    found.update(version="0.3.1", release="v0.3.1", missing=["mom25d.skeleton.Slab is not there"])
    assert environment.main([]) == 1
    out = capsys.readouterr().out
    assert "This is the release that this version of gds2sim was tested with." in out
    assert "does not have the interface" in out and "mom25d.skeleton.Slab is not there" in out
    assert "environment --install --release 0.3.1" in out
    found.update(missing=[], problem="ImportError: no numba")
    assert environment.main([]) == 2 and "doesn't load.\nImportError: no numba" in capsys.readouterr().out


EARLIER = "36d820c0c65770ab2534469615027be0313c5501"        # the mom25d of gds2sim 0.1.0b13, in the mirror
MIRRORED = f"{environment.MIRROR}/archive/{EARLIER}.zip"


@pytest.mark.parametrize("url, release, commit", [
    (AUTHOR + "/archive/refs/tags/v0.3.1.zip", "v0.3.1", ""), (MIRRORED, "", EARLIER), ("", "", "")])
def test_the_runner_tells_the_release_or_the_commit_of_an_archive(monkeypatch, url, release, commit):
    class Distribution:
        version = "0.3.0"

        def read_text(self, name):
            return json.dumps({"archive_info": {}, "subdirectory": "Engine", "url": url})

    from importlib import metadata
    monkeypatch.setattr(metadata, "distribution", lambda name: Distribution())
    assert runner.installed() == {"version": "0.3.0", "release": release, "commit": commit, "source": url}


def environment_with(folder, url, packages=None, version="0.3.0"):
    """A folder that looks like a Python environment with a mom25d from this address. Returns its python."""
    python = environment.python_of(str(folder))
    os.makedirs(os.path.dirname(python), exist_ok=True)
    open(python, "w").close()
    packages = packages or (("Lib", "site-packages") if os.name == "nt" else ("lib", "python3.12", "site-packages"))
    if os.path.isdir(os.path.join(str(folder), *packages)):
        shutil.rmtree(os.path.join(str(folder), *packages))
    info = os.path.join(str(folder), *packages, f"mom25d-{version}.dist-info")
    os.makedirs(info)
    with open(os.path.join(info, "direct_url.json"), "w", encoding="utf-8") as f:
        json.dump({"url": url, "archive_info": {}, "subdirectory": "Engine"}, f)
    return python


class Pip:
    """In place of the programs that install() starts: makes the environment, and puts there what pip is asked for."""

    def __init__(self, monkeypatch, tmp_path, newest="v0.3.1", unfit=()):
        self.started, self.newest, self.unfit, self.keeps, self.fails = [], newest, unfit, False, False
        monkeypatch.setenv(this_computer.CHOICE_ENV, str(tmp_path / "mom25d.json"))
        monkeypatch.setattr(this_computer, "TESTED", "0.3.1")
        monkeypatch.setattr(environment, "_run", self.run)
        monkeypatch.setattr(environment, "newest_release", self.newest_release)
        monkeypatch.setattr(environment, "installed", self.installed)
        monkeypatch.setattr(environment, "report", lambda: 0)

    def newest_release(self, source=None):
        if self.newest is None:
            raise OSError("no internet")
        return self.newest

    def run(self, arguments):
        self.started.append(arguments)
        if arguments[1:3] == ["-m", "venv"]:
            python = environment.python_of(arguments[3])
            os.makedirs(os.path.dirname(python))
            open(python, "w").close()
            return 0
        if self.fails:
            return 1
        address = arguments[-1].partition(" @ ")[2].partition("#")[0]
        if address and ("--force-reinstall" in arguments or not self.keeps):
            environment_with(os.path.dirname(os.path.dirname(arguments[0])), address)
        return 0

    def installed(self, python):
        _, address = environment._files(python)
        return {"version": "0.3.0", "problem": "",
                "missing": ["Slab"] if any(release in address for release in self.unfit) else []}

    def releases(self):
        return [arguments[-1].partition("/tags/")[2].partition(".zip")[0] for arguments in self.started
                if "pip" in arguments]


def test_installing_takes_the_newest_release_and_stores_the_python(tmp_path, monkeypatch, capsys):
    pip = Pip(monkeypatch, tmp_path, newest="v0.5.0")
    folder = str(tmp_path / "env")
    assert environment.main(["--install", "--folder", folder]) == 0
    python = environment.python_of(folder)
    line = [python, "-I", "-m", "pip", "install", "--disable-pip-version-check"]
    assert pip.started == [[sys.executable, "-m", "venv", folder], line + [environment.requirement("v0.5.0")]]
    assert this_computer.python() == python and environment.installed_by_gds2sim(python) == "0.5.0"
    assert environment.install_folder() == folder and not environment.earlier()

    # again, into the environment that is there. pip leaves a mom25d of the same version number in place: it is replaced
    pip.started.clear()
    pip.newest, pip.keeps = "v0.6.0", True
    assert environment.main(["--install"]) == 0
    assert pip.started == [line + [environment.requirement("v0.6.0")],
                           line + ["--force-reinstall", "--no-deps", environment.requirement("v0.6.0")]]
    out = capsys.readouterr().out
    assert f"The Python environment {folder} is there already" in out
    assert "Another mom25d of this version number was there: it is replaced." in out

    # one that the designer names, which can be older
    pip.started.clear()
    pip.keeps = False
    assert environment.main(["--install", "--release", "0.3.1"]) == 0 and pip.releases() == ["v0.3.1"]
    # a folder with the source
    pip.started.clear()
    assert environment.main(["--install", "--folder", folder, "--source", str(tmp_path)]) == 0
    assert pip.started == [line + [str(tmp_path) + "[chip]"]]
    for wrong in (["--release", "0.3.1"], ["--install", "--release", "0.3.1", "--source", str(tmp_path)]):
        with pytest.raises(SystemExit):
            environment.main(wrong)
    capsys.readouterr()
    pip.fails = True
    assert environment.main(["--install"]) == 2
    assert f"could not be installed. {environment.NOT_READY}." in capsys.readouterr().out


def test_without_an_answer_from_github_the_tested_release_is_taken(tmp_path, monkeypatch, capsys):
    pip = Pip(monkeypatch, tmp_path, newest=None)
    assert environment.main(["--install", "--folder", str(tmp_path / "env")]) == 0
    assert pip.releases() == ["v0.3.1"]
    assert "The newest release of mom25d could not be looked up (no internet). Taking v0.3.1" in capsys.readouterr().out


def test_a_release_that_gds2sim_cant_use_is_not_kept(tmp_path, monkeypatch, capsys):
    """mom25d changes fast: a release with another interface would leave the designer without a solver"""
    pip = Pip(monkeypatch, tmp_path, newest="v0.5.0", unfit=("v0.5.0",))
    assert environment.main(["--install", "--folder", str(tmp_path / "env")]) == 0
    assert pip.releases() == ["v0.5.0", "v0.3.1"]
    assert "This version of gds2sim can't use the release v0.5.0 of mom25d. Taking v0.3.1" in capsys.readouterr().out
    assert environment.on_this_computer() == {"version": "0.3.1", "earlier": False}
    # a program doesn't offer that release again, but the one after it
    assert environment.update_there("v0.5.0") == "unfit" and environment.update_there("v0.5.1") == "newer"
    assert environment.update_there("v0.3.1") == "" and environment.update_there("v0.3.0") == ""
    # and another gds2sim tries it
    monkeypatch.setattr(this_computer, "TESTED", "0.3.2")
    assert environment.update_there("v0.5.0") == "newer"


def test_the_mom25d_of_an_earlier_gds2sim_is_told_from_its_files(tmp_path, monkeypatch):
    """Without starting the python of that environment: it takes seconds, and a button asks"""
    monkeypatch.setenv(this_computer.CHOICE_ENV, str(tmp_path / "mom25d.json"))
    monkeypatch.setattr(this_computer, "TESTED", "0.3.1")
    monkeypatch.setattr(environment, "installed", lambda python: pytest.fail("the environment was started"))
    assert not environment.earlier() and not environment.update_to_offer(), "no mom25d at all"
    assert environment.install_folder() == environment.default_folder() and environment.update_there("v9") == ""

    # both places of the packages in an environment, Windows and Linux. From the mirror: gds2sim up to 0.1.0b13
    for n, packages in enumerate((("Lib", "site-packages"), ("lib", "python3.13", "site-packages"))):
        python = environment_with(tmp_path / f"earlier{n}", MIRRORED, packages)
        assert environment.installed_by_gds2sim(python) == "0.3.0"
    this_computer.store(python=python)
    assert environment.earlier() and environment.install_folder() == str(tmp_path / "earlier1")
    assert environment.on_this_computer() == {"version": "0.3.0", "earlier": True}
    # offered once for each tested release
    assert environment.update_to_offer()
    environment.update_offered()
    assert not environment.update_to_offer() and environment.earlier()
    monkeypatch.setattr(this_computer, "TESTED", "0.4.0")
    assert environment.update_to_offer()

    # a release that install() put there: as old as the tested one, or newer, is not earlier
    python = environment_with(tmp_path / "release", AUTHOR + "/archive/refs/tags/v0.4.0.zip")
    this_computer.store(python=python, installed=python)
    assert environment.on_this_computer() == {"version": "0.4.0", "earlier": False}
    monkeypatch.setattr(this_computer, "TESTED", "0.3.1")
    assert not environment.earlier() and not environment.update_to_offer()
    assert environment.install_folder() == str(tmp_path / "release")

    # a mom25d that gds2sim did not put there is never an earlier one: the folder of a designer, a release that
    # the designer installed in an environment of their own, an environment without mom25d
    own = (environment_with(tmp_path / "folder", "file:///D:/github/mom25d/Engine"),
           environment_with(tmp_path / "original", AUTHOR + "/archive/refs/tags/v0.2.0.zip"))
    empty = environment.python_of(str(tmp_path / "empty"))
    os.makedirs(os.path.dirname(empty))
    open(empty, "w").close()
    for python in own + (empty,):
        this_computer.store(python=python)
        assert environment.installed_by_gds2sim(python) == "" and not environment.earlier()
        assert environment.on_this_computer() is None and environment.update_there("v9") == ""
        assert not environment.update_to_offer() and environment.install_folder() == environment.default_folder()


def test_installing_again_replaces_the_mom25d_where_an_earlier_gds2sim_put_it(tmp_path, monkeypatch, capsys):
    pip = Pip(monkeypatch, tmp_path)
    python = environment_with(tmp_path / "somewhere", MIRRORED)
    this_computer.store(python=python)
    assert environment.earlier()
    assert environment.main(["--install"]) == 0
    assert pip.started == [[python, "-I", "-m", "pip", "install", "--disable-pip-version-check",
                            environment.requirement("v0.3.1")]]
    assert f"The Python environment {tmp_path / 'somewhere'} is there already" in capsys.readouterr().out
    assert this_computer.python() == python and not environment.earlier()


def test_a_replacement_that_fails_is_an_error(tmp_path, monkeypatch, capsys):
    pip = Pip(monkeypatch, tmp_path)
    pip.keeps = True
    environment_with(tmp_path / "env", MIRRORED)
    monkeypatch.setattr(environment, "_run", lambda arguments: 1 if "--force-reinstall" in arguments else 0)
    assert environment.main(["--install", "--folder", str(tmp_path / "env")]) == 2
    assert f"could not be installed. {environment.NOT_READY}." in capsys.readouterr().out
    assert this_computer.python() is None


# ----------------------------------------------------------------------------------------------------- with mom25d

def test_the_check_solves_its_test_model(tmp_path, monkeypatch, capfd):
    python = os.environ.get("GDS2SIM_TEST_MOM25D_PYTHON")
    if not python:
        pytest.skip("GDS2SIM_TEST_MOM25D_PYTHON doesn't name the python of a mom25d environment")
    monkeypatch.setenv(this_computer.CHOICE_ENV, str(tmp_path / "mom25d.json"))
    this_computer.store(python=python)
    if UPDATE:
        built = model_of_the_check(tmp_path)
        assert run.solve(built.folder) == 0, capfd.readouterr().out
        (result,) = simulators.get("mom25d").results(built.folder)
        with open(result.path, encoding="utf-8") as f:
            text = f.read()
        with open(os.path.join(environment.TEST_MODEL, environment.EXPECTED), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    assert environment.main([]) == 0, capfd.readouterr().out
    out = capfd.readouterr().out
    assert "The S-parameters are the stored ones" in out and out.rstrip().endswith("mom25d is ready.")



def test_a_model_is_solved_and_the_ports_have_the_sign_of_their_direction(tmp_path, monkeypatch, capfd):
    """The line over a plane on TopMetal1, port 1 between the two at the left end (Z), port 2 in a gap of the line
    (X), and behind the gap a via to the plane. At a low frequency this is a direct connection of the two ports with
    the wires crossed: plus of port 1 is the plane, which the via connects to the minus edge of port 2. So S21 is -1
    there, and +1 with port 2 turned around."""
    python = os.environ.get("GDS2SIM_TEST_MOM25D_PYTHON")
    if not python:
        pytest.skip("GDS2SIM_TEST_MOM25D_PYTHON doesn't name the python of a mom25d environment")
    monkeypatch.setenv(this_computer.CHOICE_ENV, str(tmp_path / "mom25d.json"))
    this_computer.store(python=python)
    simulator = simulators.get("mom25d")
    s21 = {}
    for direction in ("x", "-x"):
        settings = with_a_gap(line(tmp_path / direction, plane="TopMetal1", fstart=0.05e9, fstop=5e9, numfreq=11,
                                   refined_cellsize=2.5, inner_cellsize=10), direction)
        settings["simulation_ports"].ports[0] = via(1, 201, lower="TopMetal1")
        settings["allpolygons"].add_rectangle(180, -8, 198, 8, number(settings, "TopVia2"))
        built = simulator.build(simulator.read(settings))
        assert run.solve(built.folder) == 0, capfd.readouterr().out
        log = capfd.readouterr().out
        assert "WARNING" not in log, log
        (result,) = simulator.results(built.folder)
        read = read_touchstone(result.path)
        assert read.s.shape == (11, 2, 2) and read.z0 == 50.0
        np.testing.assert_allclose(read.s[:, 0, 1], read.s[:, 1, 0], atol=1e-6)
        assert np.all(np.linalg.svd(read.s, compute_uv=False) < 1 + 1e-6), "passive"
        s21[direction] = read.s[0, 1, 0]
    assert s21["x"].real == pytest.approx(-1, abs=0.02) and abs(s21["x"].imag) < 0.05
    assert s21["-x"] == pytest.approx(-s21["x"], abs=1e-4)


def test_a_capacitor_with_a_thin_film_has_its_capacitance_on_every_mesh(tmp_path, monkeypatch, capfd):
    """Two plates 24 nm apart in plain oxide. With mom25d up to 0.3.0, the capacitance was 11 to 35 % too small and
    changed with the mesh. From 0.3.1 on it is that of the plates, whatever the mesh size is."""
    python = os.environ.get("GDS2SIM_TEST_MOM25D_PYTHON")
    if not python:
        pytest.skip("GDS2SIM_TEST_MOM25D_PYTHON doesn't name the python of a mom25d environment")
    monkeypatch.setenv(this_computer.CHOICE_ENV, str(tmp_path / "mom25d.json"))
    this_computer.store(python=python)
    simulator = simulators.get("mom25d")
    found = {}
    for size in (2, 1):
        settings = capacitor(tmp_path / str(size), refined_cellsize=size, fstart=1e9, fstop=2e9, numfreq=2)
        model = simulator.read(settings)
        data = layers.describe(model).data
        built = simulator.build(model)
        assert run.solve(built.folder) == 0, capfd.readouterr().out
        log = capfd.readouterr().out
        assert "can come out too small" not in log, log
        (result,) = simulator.results(built.folder)
        s = read_touchstone(result.path).s[0, 0, 0]
        found[size] = ((1 - s) / (1 + s)).imag / 50 / (2 * np.pi * 1e9)
    lower, upper = data["metals"]
    film = upper["z"] - lower["z"] - lower["thickness"]
    height = 0.0
    for slab in data["slabs"]:
        height += slab["thickness"]
        if height > upper["z"] - film / 2:
            break
    plates = slab["eps_r"] * 8.8541878128e-12 * 30 * UM * 15 * UM / film
    assert found[1] == pytest.approx(found[2], rel=0.01, abs=0), "the same on both meshes"
    assert found[2] == pytest.approx(plates, rel=0.04, abs=0)
