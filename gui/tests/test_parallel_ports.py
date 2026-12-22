# GUI test (offscreen): a port of two rows in the Ports table, e.g. the two halves of a GSG pad. Both rows have the same
# port number, impedance and voltage, and the library makes one port of both. The table shows one Port, Z0 and Voltage
# cell over both rows. Saving, loading, the model script and the comparison of ports keep both rows.

import json
import os
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))

from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402


def gsg_ports(Z0=50.0, second_Z0=None):
    """two GSG pads, each a port of two in-plane halves: Y on one side of the signal, -Y on the other"""
    ports = []
    for number, (upper, lower) in ((1, (201, 202)), (2, (203, 204))):
        for layer, direction, z0 in ((upper, "Y", Z0), (lower, "-Y", second_Z0 or Z0)):
            ports.append({"portnumber": number, "source_layernum": layer, "target_layername": "TopMetal2",
                          "from_layername": None, "to_layername": None, "direction": direction, "port_Z0": z0,
                          "voltage": 1.0})
    return ports


@pytest.fixture
def app(monkeypatch):
    application = QApplication.instance() or QApplication([])
    warnings = []
    for name in ("information", "critical"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(lambda *a, **k: QMessageBox.Ok))
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: warnings.append(a[2]) or QMessageBox.Ok))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Yes))
    monkeypatch.setattr(QMessageBox, "exec", lambda self: QMessageBox.Ok)
    application.warnings = warnings
    return application


@pytest.fixture
def window(app, monkeypatch):
    import setupsim.setupEM as setupem
    win = setupem.MainWindow()
    monkeypatch.setattr(win, "_add_recent_file", lambda *a: None)
    yield win
    win._script_dirty = False
    win._config_baseline = None
    win.close()
    app.processEvents()


def load(window, tmp_path, ports, name="gsg.simcfg"):
    simcfg = tmp_path / name
    simcfg.write_text(json.dumps({"application": "setupEM", "data_format": "1.0",
                                  "saved_values": {"GdsFile": str(tmp_path / "gsg.gds")}, "ports": ports}))
    window.load_configuration_from_file(str(simcfg))
    return window.ports_tab


def port_cells(table, rows):
    from setupsim.setupEM import PORT_COLUMN
    return [table.item(row, PORT_COLUMN).text() if table.item(row, PORT_COLUMN) else "" for row in range(rows)]


def test_two_rows_of_one_port_load_save_and_load_again(window, tmp_path):
    import setupsim.setupEM as setupem
    tab = load(window, tmp_path, gsg_ports())
    table = tab.portslist
    assert [table.item(row, 2).text() for row in range(4)] == ["201", "202", "203", "204"]
    assert tab.row_port_numbers()[:5] == [1, 1, 2, 2, None] and port_cells(table, 5) == ["1", "1", "2", "2", ""]
    from setupsim.setupEM import PORT_COLUMN
    assert [(table.rowSpan(row, PORT_COLUMN), table.rowSpan(row, 0), table.rowSpan(row, 2)) for row in (0, 2)] == [
        (2, 2, 1)] * 2
    assert tab._port_starts == {2}, "a line above port 2"
    assert tab.save_values()
    ports = setupem.simulation_ports
    assert [p.portnumber for p in ports.ports] == [1, 2] and [p.source_layernum for p in ports.parts(2)] == [203, 204]
    struct = setupem.simulation_ports_to_struct(ports)
    assert [(p["portnumber"], p["source_layernum"], p["direction"]) for p in struct] == [
        (1, 201, "Y"), (1, 202, "-Y"), (2, 203, "Y"), (2, 204, "-Y")]

    again = tmp_path / "again.simcfg"
    window.save_user_inputs_to_file(str(again))
    assert [p["portnumber"] for p in json.loads(again.read_text())["ports"]] == [1, 1, 2, 2]
    window.new_configuration()
    window.load_configuration_from_file(str(again))
    assert tab.row_port_numbers()[:4] == [1, 1, 2, 2]


def test_a_later_port_moves_down_by_the_extra_rows(window, tmp_path):
    ports = gsg_ports()
    ports.append(dict(ports[0], portnumber=4, source_layernum=205, direction="X"))     # port 3 left empty
    tab = load(window, tmp_path, ports)
    assert [tab.portslist.item(row, 2).text() if tab.portslist.item(row, 2) else "" for row in range(6)] == [
        "201", "202", "203", "204", "", "205"]
    assert tab.row_port_numbers()[:6] == [1, 1, 2, 2, None, 4]


def test_the_number_of_an_existing_port_adds_a_part_to_it(window, tmp_path):
    import setupsim.setupEM as setupem
    tab = load(window, tmp_path, gsg_ports()[:1])
    table = tab.portslist
    table.selectRow(1)
    assert tab.portnumber_edit.text() == "2", "a new row: the next free number"
    tab.impedance_edit.setText("75")
    tab.sourcelayer_edit.setText("202")
    tab.direction_box.setCurrentText("-Y")
    # typing 1: the impedance and voltage of port 1, and the hint that it is the one of the whole port
    tab.portnumber_edit.setText("1")
    tab.portnumber_edit.textEdited.emit("1")
    assert tab.impedance_edit.text() == "50.0" and tab.impedance_edit.isEnabled()
    assert tab.impedance_note.text() == " (whole port 1: 2 parts in parallel)"
    tab.apply_port_values_to_table()
    assert tab.row_port_numbers()[:3] == [1, 1, None] and table.rowSpan(0, 0) == 2
    assert table.item(0, 0).toolTip() == ("Port 1 has 2 parts in parallel. 50.0 ohm is for the whole port, not for "
                                          "each part (like 2 × 100 ohm in parallel).")

    # a new impedance in either row goes to the whole port
    table.selectRow(1)
    tab.impedance_edit.setText("100")
    tab.apply_port_values_to_table()
    assert [table.item(row, 0).text() for row in (0, 1)] == ["100", "100"]
    assert tab.save_values() and len(setupem.simulation_ports.parts(1)) == 2

    # another number: a port of its own again
    table.selectRow(1)
    tab.portnumber_edit.setText("2")
    tab.apply_port_values_to_table()
    assert tab.row_port_numbers()[:2] == [1, 2] and table.rowSpan(0, 0) == 1 and tab.impedance_note.text() == ""


def test_the_parts_of_a_port_are_put_together(window, tmp_path):
    ports = gsg_ports()
    tab = load(window, tmp_path, [ports[0], ports[2]])          # port 1 in row 0, port 2 in row 1
    table = tab.portslist
    table.selectRow(2)
    tab.sourcelayer_edit.setText("202")
    tab.direction_box.setCurrentText("-Y")
    tab.portnumber_edit.setText("1")
    tab.apply_port_values_to_table()
    assert [table.item(row, 2).text() for row in range(3)] == ["201", "202", "203"]
    assert tab.row_port_numbers()[:3] == [1, 1, 2] and table.selectedIndexes()[0].row() == 1


def test_a_port_number_must_be_one_or_more(window, tmp_path):
    tab = load(window, tmp_path, gsg_ports()[:1])
    tab.portslist.selectRow(1)
    tab.sourcelayer_edit.setText("202")
    tab.portnumber_edit.setText("")
    tab.apply_port_values_to_table()
    assert not tab._row_has_port(1) and "port number" in window.statusBar().currentMessage()


def test_rows_that_dont_fit_together_are_refused_with_the_reason(window, tmp_path, app):
    tab = load(window, tmp_path, gsg_ports(second_Z0=100.0))
    assert not tab.save_values()
    assert app.warnings[-1].startswith("Port 1 is defined on layers 201 and 202: that is one port with its shapes in "
                                       "parallel, so both need the same impedance and voltage")


def test_the_model_script_has_a_call_for_each_row(tmp_path):
    from setupsim import script_writer
    ports = script_writer.ports_from_struct(gsg_ports())
    text = script_writer.em_script_text({"GdsFile": "gsg.gds", "SubstrateFile": "stackup.xml", "sim_path": str(tmp_path)},
                                        ports, "openems", app_name="setupSim")
    calls = [line for line in text.splitlines() if line.startswith("simulation_ports.add_port(")]
    assert len(calls) == 4
    assert [("portnumber=1" in c, "source_layernum=202" in c, "direction='-Y'" in c) for c in calls][1] == (True, True, True)


def test_the_comparison_of_ports_sees_each_row():
    from setupsim.config_update import port_differences
    old = gsg_ports()
    assert port_differences(old, gsg_ports()) == []
    new = [dict(p) for p in old]
    new[1]["direction"] = "Y"
    assert port_differences(old, new) == [
        "port 1: was in-plane Y on TopMetal2, layer 201 and in-plane -Y on TopMetal2, layer 202, now in-plane Y on "
        "TopMetal2, layer 201 and in-plane Y on TopMetal2, layer 202"]
    assert port_differences(old, old[:1] + old[2:]) == [
        "port 1: was in-plane Y on TopMetal2, layer 201 and in-plane -Y on TopMetal2, layer 202, now in-plane Y on "
        "TopMetal2, layer 201"]


def test_edit_in_place_changes_only_the_call_of_the_changed_row(tmp_path):
    from setupsim import script_model, script_writer
    ports = gsg_ports()
    text = script_writer.em_script_text({"GdsFile": "gsg.gds", "SubstrateFile": "stackup.xml",
                                         "sim_path": str(tmp_path)},
                                        script_writer.ports_from_struct(ports), "openems", app_name="setupSim")
    script = tmp_path / "gsg.py"
    script.write_text(text)
    model = script_model.ScriptModel.from_file(str(script))
    changed = [dict(p) for p in ports]
    changed[3]["direction"] = "Y"
    written, refused = [], []
    script_model._patch_ports(model, ports, changed, written, refused)
    assert refused == [] and written == ["port 2"]
    calls = [line for line in model.result().splitlines() if line.startswith("simulation_ports.add_port(")]
    assert len(calls) == 4 and "source_layernum=204, target_layername='TopMetal2', direction='Y'" in calls[3]
    assert "direction='-Y'" in calls[1]


def type_text(edit, text):
    """key by key, as a user does"""
    from PySide6.QtTest import QTest
    edit.selectAll()
    QTest.keyClicks(edit, text)


def test_typing_past_the_number_of_another_port_keeps_the_impedance(window, tmp_path):
    tab = load(window, tmp_path, gsg_ports()[:1])
    tab.portslist.selectRow(1)
    type_text(tab.impedance_edit, "75")
    type_text(tab.voltage_edit, "0")
    type_text(tab.portnumber_edit, "1")
    assert (tab.impedance_edit.text(), tab.voltage_edit.text()) == ("50.0", "1.0"), "a part of port 1"
    type_text(tab.portnumber_edit, "12")
    assert (tab.impedance_edit.text(), tab.voltage_edit.text()) == ("75", "0"), "a port of its own"

    # changed after the number: that is what the designer wants, also with another number
    type_text(tab.portnumber_edit, "1")
    type_text(tab.impedance_edit, "100")
    type_text(tab.portnumber_edit, "12")
    assert (tab.impedance_edit.text(), tab.voltage_edit.text()) == ("100", "1.0")

    # another row: nothing of the row before comes back
    type_text(tab.portnumber_edit, "1")
    tab.portslist.selectRow(0)
    tab.portslist.selectRow(2)
    before = tab.impedance_edit.text()
    type_text(tab.portnumber_edit, "3")
    assert tab.impedance_edit.text() == before


def test_import_of_a_script_keeps_both_parts_of_a_port(window, tmp_path):
    """the normal import runs the script and takes the ports that the model has"""
    import setupsim.setupEM as setupem
    script = tmp_path / "gsg.py"
    calls = "".join(
        f"simulation_ports.add_port(simulation_setup.simulation_port(portnumber={p['portnumber']}, voltage=1, "
        f"port_Z0=50, source_layernum={p['source_layernum']}, target_layername='TopMetal2', "
        f"direction='{p['direction']}'))\n" for p in gsg_ports())
    script.write_text(f"""from gds2sim.palace import *
settings = {{'unit': 1e-6, 'margin': 50, 'fstart': 0, 'fstop': 10e9, 'fstep': 1e9, 'refined_cellsize': 5}}
simulation_ports = simulation_setup.all_simulation_ports()
{calls}settings['simulation_ports'] = simulation_ports
simulation_setup.create_palace(simulation_ports.all_active_excitations(), settings)
""")
    window.load_configuration_from_file(str(script))
    tab = window.ports_tab
    assert window._import_probe is not None, "the script was run"
    assert tab.row_port_numbers()[:5] == [1, 1, 2, 2, None]
    assert tab.save_values()
    assert [(p["portnumber"], p["source_layernum"]) for p in
            setupem.simulation_ports_to_struct(setupem.simulation_ports)] == [(1, 201), (1, 202), (2, 203), (2, 204)]
