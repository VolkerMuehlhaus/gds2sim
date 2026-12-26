"""Ports, port walls, datatypes and stackup of an export of the KLayout plug-in, read from its GDSII file alone
(core/layout/gds_entries.py), and ports_from_gds() for model scripts. The two files in tests/data were written by the
plug-in; the others are made here in the same way."""
import os

import gdstk
import pytest

from gds2sim.core import messages
from gds2sim.core.layout.gds_entries import read_entries
from gds2sim.scripting import util_simulation_setup as simulation_setup

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
SEAL = "model:v=1;kind=em;purpose=0,20;walls=xmin,ymax;needs=walls"
VIA = "port:dir=-Z;from=Metal1;to=TopMetal2;z0=50;v=1"
IN_PLANE = "port:dir=X;target=TopMetal2;z0=75;v=0"


def shape(layer, properties=None, box=((0, 0), (0, 10)), datatype=0):
    polygon = gdstk.rectangle(*box, layer=layer, datatype=datatype)
    for number, text in (properties or {}).items():
        polygon.set_gds_property(number, text)
    return polygon


def port(layer, number, settings=VIA, **options):
    return shape(layer, {key: text for key, text in ((200, settings), (206, number and f"number:{number}")) if text},
                 **options)


def region(seal=SEAL, stackup="stackup:SG13G2_FEM_200um.xml", **more):
    return shape(800, {key: text for key, text in ((209, seal), (210, stackup)) if text}, box=((-5, -5), (105, 15)),
                 **more)


def layout(folder, *shapes, name="line_em.gds"):
    library = gdstk.Library()
    cell = library.new_cell("line")
    cell.add(gdstk.rectangle((0, 0), (100, 10), layer=134), *shapes)
    path = os.path.join(str(folder), name)
    library.write_gds(path)
    return path


def numbers(entries):
    return [(p["portnumber"], p["source_layernum"]) for p in entries.ports]


def test_an_export_of_the_plug_in():
    entries = read_entries(os.path.join(DATA, "export_split_line.gds"))
    assert entries.sealed and entries.kind == "em" and entries.cell == "line"
    assert entries.walls == ["xmax"] and entries.purposes == [0] and entries.stackup == "SG13G2_FEM_200um.xml"
    assert entries.boxes == {"p1": (-40, -100, 60, 100), "p2": (60, -100, 480, 100)}, "the pieces of a split region"
    assert numbers(entries) == [(1, 201), (2, 202), (3, 203), (4, 204)]
    assert entries.ports[0] == {"portnumber": 1, "source_layernum": 201, "target_layername": None,
                                "from_layername": "Metal1", "to_layername": "TopMetal2", "direction": "Z",
                                "port_Z0": 50, "voltage": 1}
    assert list(entries.left_out) == [205, 206], "port shapes without complete settings are not in the model"

    entries = read_entries(os.path.join(DATA, "export_12_ports.gds"))
    assert numbers(entries) == [(n, 200 + n) for n in range(1, 10)] + [(10, 211), (11, 212), (12, 213)], \
        "layer 210 is one of the stackup there"
    assert entries.sealed and entries.purposes == [0, 20] and not entries.walls and not entries.left_out


def test_the_entries(tmp_path):
    entries = read_entries(layout(tmp_path, region(), port(201, 1), port(201, 1, box=((0, 20), (0, 30))),
                                  port(203, 2, IN_PLANE), shape(210), shape(201, datatype=20)))
    assert entries.sealed and entries.walls == ["xmin", "ymax"] and entries.purposes == [0, 20]
    assert not entries.changed and not entries.too_new
    assert numbers(entries) == [(1, 201), (2, 203)]
    assert [(p["direction"], p["from_layername"], p["to_layername"], p["target_layername"], p["port_Z0"], p["voltage"])
            for p in entries.ports] == [("-Z", "Metal1", "TopMetal2", None, 50, 1), ("X", None, None, "TopMetal2", 75, 0)]


def test_a_layout_without_entries(tmp_path):
    entries = read_entries(layout(tmp_path, shape(201), shape(800)))
    assert not (entries.sealed or entries.ports or entries.changed or entries.too_new)
    assert list(entries.left_out) == [201]


def test_port_settings_without_the_seal(tmp_path):
    """A design layout, or an older export: ports numbered in the order of the layers, also through cell references"""
    library = gdstk.Library()
    pad, top = library.new_cell("pad"), library.new_cell("top")
    path = gdstk.FlexPath([(0, 0), (5, 0)], 1, layer=205, simple_path=True)
    path.set_gds_property(200, IN_PLANE)
    pad.add(port(202, 7), path)
    top.add(gdstk.Reference(pad, (50, 0)), gdstk.rectangle((0, 0), (100, 10), layer=134),
            port(203, None, "port:dir=Z;from=Metal1;to=;z0=50;v=1"), port(204, None, "port:dir=U;target=Metal1"),
            port(206, None), port(206, None, IN_PLANE))
    entries = read_entries(library)
    assert not entries.sealed and not entries.changed
    assert numbers(entries) == [(1, 202), (2, 205)], "a number without the seal doesn't count"
    assert entries.left_out == {203: "no complete port settings", 204: "no complete port settings",
                                206: "shapes with different port settings"}
    assert numbers(read_entries(library, "pad")) == [(1, 202), (2, 205)] and read_entries(library, "pad").cell == "pad"


@pytest.mark.parametrize("shapes, why", [
    ([port(201, 1), port(202, None)], "the port on layer 202 has no port number"),
    ([port(201, 1), port(201, None)], "the shapes on layer 201 have different port settings"),
    ([port(201, 1), shape(201)], "the shapes on layer 201 have different port settings"),
    ([port(201, 1), port(201, 1, IN_PLANE)], "the shapes on layer 201 have different port settings"),
    ([port(202, 2), port(203, 3)], "the port numbers are not 1, 2, 3, ... in the order of the port layers: 2, 3"),
    ([port(201, 2), port(202, 1)], "the port numbers are not 1, 2, 3, ... in the order of the port layers: 2, 1"),
    ([port(201, 1, None)], "the port on layer 201 has no complete settings"),
    ([port(201, 1), region(seal=None, stackup=None)], "the region boxes on layer 800 have different entries"),
    ([port(201, 1), region(stackup="stackup:other.xml")], "the region boxes on layer 800 have different entries")])
def test_a_file_that_was_changed_after_the_export(tmp_path, shapes, why):
    entries = read_entries(layout(tmp_path, region(), *shapes))
    assert entries.changed == why
    assert not (entries.sealed or entries.walls or entries.purposes or entries.stackup), "the seal doesn't count"


@pytest.mark.parametrize("seal", ["model:kind=em;purpose=0", "model:v=1;purpose=0", "model:v=1;kind=em",
                                  "model:v=1;kind=em;purpose=a", "model:v=1;kind=em;purpose=0;walls=left"])
def test_a_seal_that_is_not_complete(tmp_path, seal):
    entries = read_entries(layout(tmp_path, region(seal), port(201, 1)))
    assert not entries.sealed and "not complete" in entries.changed and numbers(entries) == [(1, 201)]


def test_entries_of_a_newer_version(tmp_path):
    entries = read_entries(layout(tmp_path, region("model:v=2;kind=em;purpose=0"), port(201, 1)))
    assert not entries.sealed and "version 2" in entries.too_new and not entries.ports and not entries.unknown_needs
    entries = read_entries(layout(tmp_path, region("model:v=1;kind=em;purpose=0;needs=walls,slots"), port(201, 1)))
    assert not entries.sealed and entries.unknown_needs == ["slots"] and "slots" in entries.too_new
    entries = read_entries(layout(tmp_path, region("model:v=1;kind=em;purpose=0;color=red"),
                                  shape(201, {200: VIA + ";width=3", 206: "number:1", 299: "something"})))
    assert entries.sealed and numbers(entries) == [(1, 201)], "other keys and numbers that are not known are ignored"


def test_a_stackup_name_that_is_not_there_or_not_ascii(tmp_path):
    assert read_entries(layout(tmp_path, region(stackup=None), port(201, 1))).stackup == ""
    box = region(stackup=None)
    box.set_gds_property(210, "stackup:Prüfaufbau.xml".encode("utf-8"))
    entries = read_entries(layout(tmp_path, box, port(201, 1)))
    assert entries.sealed and entries.stackup == "Prüfaufbau.xml"


# ---------------------------------------------------------------- model scripts

def setups():
    yield simulation_setup
    try:
        from gds2sim.openems import simulation_setup as of_openems
    except ImportError:         # without the Python modules of openEMS
        return
    yield of_openems


@pytest.mark.parametrize("setup", list(setups()), ids=lambda setup: setup.__name__.split(".")[1])
def test_ports_of_a_script(tmp_path, capsys, setup):
    path = layout(tmp_path, region(), port(201, 1), port(203, 2, IN_PLANE))
    ports = setup.ports_from_gds(path)
    assert isinstance(ports, setup.all_simulation_ports) and isinstance(ports.ports[0], setup.simulation_port)
    assert ports.portcount == 2 and ports.portlayers == [201, 203] and ports.all_active_excitations() == [[1]]
    assert (ports.ports[1].target_layername, ports.ports[1].port_Z0) == ("TopMetal2", 75)
    shown = capsys.readouterr().out
    assert "port 1: layer 201, direction -Z, Metal1 to TopMetal2, 50 ohm\n" in shown and "75 ohm, not excited" in shown
    assert "datatypes 0, 20 and the stackup SG13G2_FEM_200um.xml" in shown


def told(path, **settings):
    with messages.collect() as found:
        simulation_setup.ports_from_gds(path, settings)
    return [(message.level, message.setting) for message in found]


def test_what_a_script_has_is_compared_with_the_export(tmp_path):
    path = layout(tmp_path, region(), port(201, 1))
    walls = ["PORTWALL", "ABC", "ABC", "PORTWALL", "ABC", "ABC"]
    assert told(path) == [("note", "boundary")], "port walls, but no boundaries in the settings yet"
    assert told(path, boundary=walls, purpose=[0, 20], SubstrateFile="x/SG13G2_FEM_200um.xml") == []
    assert told(path, Boundaries=walls) == [], "the name of this setting for openEMS"
    assert told(path, boundary=["PORTWALL"] + ["ABC"] * 5) == [("warning", "boundary")]
    assert told(path, boundary="ABC") == [("warning", "boundary")]
    assert told(path, boundary=walls, purpose=0) == [("warning", "purpose")]
    assert told(path, boundary=walls, SubstrateFile="C:\\mine\\other.xml") == [("note", "SubstrateFile")]


@pytest.mark.parametrize("shapes, why", [
    ([], "no export of the KLayout plug-in"),
    ([port(201, None)], "or one of an older version"),
    ([region()], "The export has no ports"),
    ([region(), port(201, 3)], "changed after the export"),
    ([region("model:v=2;kind=em;purpose=0"), port(201, 1)], "Update gds2sim"),
    ([region("model:v=1;kind=thermal;purpose=0"), port(201, 1)], "another kind of model (thermal)")])
def test_a_script_ends_if_the_layout_does_not_say_what_its_ports_are(tmp_path, capsys, shapes, why):
    with pytest.raises(SystemExit):
        simulation_setup.ports_from_gds(layout(tmp_path, *shapes))
    shown = capsys.readouterr().out
    assert shown.startswith("ERROR: The ports can't be taken from the layout") and why in shown


def test_a_script_ends_if_there_is_no_layout(tmp_path, capsys):
    with pytest.raises(SystemExit):
        simulation_setup.ports_from_gds(os.path.join(str(tmp_path), "missing.gds"))
    assert "can't be read" in capsys.readouterr().out
