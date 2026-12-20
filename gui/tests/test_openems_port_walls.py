# Port walls (calibrated ports at the edge of the layout) of openEMS models in the window of setupSim. They belong to
# the layout: they stay when the simulator is changed, and the ones of an export hold for openEMS too.
#
# Run from the folder gui:   python -m pytest tests

import json
import os

import pytest

from setupsim import one_window, setupEM, simulator_choice
from setupsim.result_viewer import has_calibrated_ports
from test_changed_on_disk import gssg_gds
from test_one_window import program  # noqa: F401  (fixture)
from test_openems_window import FDTD_STACKUP, script_text

LINE = [{"portnumber": n, "port_Z0": 50, "voltage": 1, "source_layernum": 200 + n, "target_layername": "TopMetal2",
         "from_layername": None, "to_layername": None, "direction": "X"} for n in (1, 2)]
WALL = ["PORTWALL", "MUR", "PEC", "PEC", "PEC", "MUR"]


def model(folder, name="line.simcfg", simulator="openems", **values):
    """settings file of two coupled lines that start at the edge xmin"""
    gds = gssg_gds(os.path.join(str(folder), "line.gds"))
    data = {"application": "setupEM", "data_format": "1.0", "simulator": simulator, "ports": LINE,
            "saved_values": dict({"GdsFile": gds, "SubstrateFile": FDTD_STACKUP, "purpose": "0", "fstart": 0,
                                  "fstop": 100}, **values)}
    path = os.path.join(str(folder), name)
    with open(path, "w") as f:
        json.dump(data, f)
    return path


def saved(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)["saved_values"]


def test_the_sides_of_a_model_with_port_walls():
    walls = simulator_choice.port_wall_sides
    assert walls({}) == walls({"boundary": "ABC"}) == walls({"Boundaries": ["PEC"] * 6}) == []
    assert walls({"Boundaries": WALL}) == ["xmin"]
    assert walls({"boundary": ["ABC", "PORTWALL"] + ["ABC"] * 4, "Boundaries": WALL}) == ["xmax"], "of the layout tool"
    assert has_calibrated_ports({"Boundaries": WALL}) and not has_calibrated_ports({"Boundaries": ["PEC"] * 6})


def test_a_side_without_its_port_wall_gets_the_boundary_of_the_others():
    with_walls = simulator_choice.with_port_walls
    assert with_walls(WALL, ["ymax"], "PEC") == ["PEC", "MUR", "PEC", "PORTWALL", "PEC", "MUR"]
    assert with_walls(["PORTWALL"] * 6, [], "PMC") == ["PMC"] * 6


def test_check_port_walls_and_the_script(program, tmp_path):  # noqa: F811
    path = model(tmp_path, Boundaries=WALL, reference_plane_shift={"xmin": 20.0})
    window = program("-simcfg", path)
    mesh, ports = window.mesh_tab, window.ports_tab
    assert mesh.port_wall_sides() == ["xmin"] and mesh.boundary_box.currentText() == "PEC"
    assert not ports.portwall_group.isHidden()
    # frequencies of a look at Palace don't count
    setupEM.saved_values["fpoint"] = [500.0]
    assert ports.check_port_walls(ask=True), program.boxes
    table = ports.portwall_table
    assert table.rowCount() == 1 and [table.item(0, k).text() for k in (0, 1, 3)] == ["xmin", "1, 2", "50"]
    assert "(all)" in table.item(0, 5).text() and table.item(0, 5).text().startswith("100")
    assert ports.portslist.item(0, 8).text() == "port wall xmin, calibrated"
    ports._port_wall_extension["xmin"] = "auto"
    text = script_text(window)
    assert "settings['Boundaries'] = ['PORTWALL', 'MUR', 'PEC', 'PEC', 'PEC', 'MUR']" in text
    assert "settings['reference_plane_shift'] = {'xmin': 20.0}" in text
    assert "settings['port_wall_extension'] = {'xmin': 'auto'}" in text
    assert "settings['boundary']" not in text
    # the script is read back
    script = tmp_path / "other.py"
    script.write_text(text, encoding="utf-8")
    again = program()
    again.load_configuration_from_file(str(script))
    again = one_window.current(again)
    assert again.simulator.name == "openems" and again.mesh_tab.port_wall_sides() == ["xmin"]
    assert again.ports_tab._port_wall_shift == {"xmin": 20.0}
    assert again.ports_tab._port_wall_extension == {"xmin": "auto"}


def test_port_walls_stay_when_the_simulator_is_changed(program):  # noqa: F811
    window = program()
    mesh = window.mesh_tab
    mesh.set_port_wall("xmin")
    mesh._box_side_overrides["zmin"] = {"bc": "PEC"}
    window.set_simulator("openems")
    assert mesh._box_side_overrides == {"xmin": {"bc": "PORTWALL", "margin": 0.0, "air": 0.0}}
    mesh.boundary_box.setCurrentText("Absorbing (MUR)")
    mesh.set_port_wall("xmax")
    mesh._box_side_overrides["zmin"] = {"bc": "PEC"}
    window.save_all_tabs()
    assert setupEM.saved_values["Boundaries"] == ["PORTWALL", "PORTWALL", "MUR", "MUR", "PEC", "MUR"]
    # also on the way over Elmer, which has none, but the box of Palace
    window.set_simulator("elmer")
    window.set_simulator("palace")
    assert mesh.port_wall_sides() == ["xmin", "xmax"] and mesh.boundary_box.currentText() == "Absorbing"
    del mesh._box_side_overrides["xmin"]                # taken off here: it is gone there too, with its size 0
    window.set_simulator("openems")
    assert mesh._box_side_overrides == {"xmax": {"bc": "PORTWALL", "margin": 0.0, "air": 0.0}, "zmin": {"bc": "PEC"}}


def test_a_new_export_for_an_openems_model(program, tmp_path):  # noqa: F811
    """A layout tool knows 'boundary' only: after the layout was exported again with the port at another side, its
    file has the new port wall there, and the old one in 'Boundaries'."""
    path = model(tmp_path, Boundaries=WALL, boundary=["ABC", "PORTWALL"] + ["ABC"] * 4, margin=50)
    window = program("-simcfg", path)
    assert window.mesh_tab.port_wall_sides() == ["xmax"]
    window.save_all_tabs()
    assert setupEM.saved_values["Boundaries"] == ["PEC", "PORTWALL", "PEC", "PEC", "PEC", "MUR"]
    # what is changed here is in both, for the next export and the next time the file is opened
    window.mesh_tab._take_port_walls(["ymin"])
    assert window.save_current_file()
    assert saved(path)["boundary"] == ["ABC", "ABC", "PORTWALL", "ABC", "ABC", "ABC"]
    assert saved(path)["Boundaries"] == ["PEC", "PEC", "PORTWALL", "PEC", "PEC", "MUR"]
    window = program("-simcfg", path)
    assert window.mesh_tab.port_wall_sides() == ["ymin"]


def test_create_the_model_with_its_calibration_lines(program, tmp_path):  # noqa: F811
    pytest.importorskip("CSXCAD")
    path = model(tmp_path, Boundaries=["PORTWALL"] + ["PEC"] * 5, refined_cellsize=2, fstop=50)
    window = program("-simcfg", path)
    tab = window.create_model_tab
    tab.create_mesh()
    assert tab.process.waitForFinished(120000)
    folders = [name for folder, names, files in os.walk(tmp_path) for name in names]
    assert "cal_xmin_L" in folders and "cal_xmin_2L" in folders, tab.log_area.toPlainText()
