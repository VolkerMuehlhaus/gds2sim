# An export of the KLayout plug-in says in its GDSII file which ports, port walls, datatypes and stackup the model has
# (layout_model.py, gds_entries.py of gds2sim). Which source counts: a new model takes everything from the layout, the
# ports of a settings file or of a script stay until the designer takes others. Different ones have a mark in the table.
#
# Run from the folder gui:   python -m pytest tests

import json
import os

import gdstk
import pytest
from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QFileDialog, QMessageBox

from setupsim import piece_set, setupThermal
from setupsim.layout_model import port_mark, value_differences
from test_one_window import PORT, ports, program, settings_file  # noqa: F401  (fixture)

STACKUP = "SG13G2_FEM_FDTD_300um.xml"           # one that comes with setupSim
VIA = "port:dir=-Z;from=Metal1;to=TopMetal2;z0=50;v=1"
IN_PLANE = "port:dir=X;target=TopMetal2;z0=75;v=1"


def seal(walls="xmin", purpose="0,20", more=""):
    return f"model:v=1;kind=em;purpose={purpose}" + (f";walls={walls};needs=walls" if walls else "") + more


def export(folder, name="line_em.gds", entry=None, stackup=STACKUP, settings=(VIA, IN_PLANE), numbered=True):
    """A layout as the plug-in exports it. entry: of the region box, "" for an older export without one"""
    library = gdstk.Library()
    cell = library.new_cell("line")
    shapes = [gdstk.rectangle((0, 0), (100, 10), layer=134)]
    entry = seal() if entry is None else entry
    if entry:
        shapes.append(gdstk.rectangle((-5, -5), (105, 15), layer=800))
        shapes[-1].set_gds_property(209, entry)
        shapes[-1].set_gds_property(210, f"stackup:{stackup}")
    for number, text in enumerate(settings, 1):
        shapes.append(gdstk.rectangle((10 * number, 0), (10 * number, 10), layer=200 + number))
        if text:
            shapes[-1].set_gds_property(200, text)
            if numbered:
                shapes[-1].set_gds_property(206, f"number:{number}")
    cell.add(*shapes)
    path = os.path.join(str(folder), name)
    library.write_gds(path)
    return path


def older_export(folder, **options):
    return export(folder, entry="", numbered=False, **options)


def bar(window):
    return "" if window.info_bar.isHidden() else window.info_bar_label.text()


def log(window):
    return window.create_model_tab.log_area.toPlainText()


def table(window):
    return [(port["portnumber"], port["source_layernum"], port["direction"].upper(), port["port_Z0"])
            for port in ports(window)]


def marks(window):
    """{port number: mark} of the ports table"""
    tab = window.ports_tab
    return {number: tab.portslist.item(row, 7).text() for row, number in enumerate(tab.row_port_numbers())
            if number is not None and tab.portslist.item(row, 7) is not None and tab.portslist.item(row, 7).text()}


def answer(monkeypatch, value):
    asked = []
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda parent, title, text, *a, **k: asked.append(text) or value))
    return asked


def show_ports(window):
    window.tabs_widget.setCurrentWidget(window.ports_tab)


def button(window):
    show_ports(window)
    return window.ports_tab.take_ports_button


THE_PORTS = [(1, 201, "-Z", 50), (2, 202, "X", 75)]


# ---------------------------------------------------------------- a new model

def test_a_new_model_takes_everything_from_the_layout(program, tmp_path):  # noqa: F811
    window = program("-gdsfile", export(tmp_path))
    assert table(window) == THE_PORTS
    assert window.mesh_tab.port_wall_sides() == ["xmin"] and window.file_tab.purpose_edit.text() == "0, 20"
    assert os.path.basename(window.file_tab.XML_file_edit.text()) == STACKUP and window.metals_list is not None
    assert bar(window) == (f"Taken from line_em.gds: 2 ports, port wall at xmin, datatypes 0 and 20, stackup {STACKUP}.")
    assert "Taken from line_em.gds: 2 ports" in log(window)
    window.save_all_tabs()
    assert window.saved_values["purpose"] == [0, 20] and window.saved_values["boundary"][0] == "PORTWALL"
    assert not program.boxes
    window.hide_info_bar()
    for tab in (window.ports_tab, window.mesh_tab, window.file_tab):
        window.tabs_widget.setCurrentWidget(tab)
        assert not bar(window), "the model is what the layout says"


@pytest.mark.parametrize("simulator, boundary", [("openems", "Boundaries"), ("elmer", "boundary")])
def test_the_simulator_of_the_command_line(program, tmp_path, simulator, boundary):  # noqa: F811
    window = program("-gdsfile", export(tmp_path), "--simulator", simulator)
    assert window.simulator.name == simulator and table(window) == THE_PORTS
    assert window.mesh_tab.port_wall_sides() == ["xmin"], "the start values of this simulator don't take it away"
    window.save_all_tabs()
    assert window.saved_values[boundary][0] == "PORTWALL"


def test_the_stackup_is_not_found_or_was_chosen_before(program, monkeypatch, tmp_path):  # noqa: F811
    window = program("-gdsfile", export(tmp_path, stackup="mine.xml", entry=seal(walls="")))
    assert table(window) == THE_PORTS and not window.mesh_tab.port_wall_sides()
    assert "Its stackup mine.xml was not found." in bar(window)
    assert window.info_bar_button.text() == "Choose the stackup ..."
    mine = tmp_path / "elsewhere" / "mine.xml"
    mine.parent.mkdir()
    mine.write_bytes(open(program_stackup(), "rb").read())
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (str(mine), "")))
    window.info_bar_button.click()
    assert window.saved_values["SubstrateFile"] == str(mine).replace("\\", "/")

    # another layout: the stackup that the designer has chosen stays
    window.file_tab.set_gds_file(export(tmp_path, "other_em.gds"))
    assert f"exported with the stackup {STACKUP}, this model uses mine.xml" in bar(window)
    assert window.saved_values["SubstrateFile"].endswith("elsewhere/mine.xml")


def program_stackup():
    from gds2sim.palace import utilities
    return utilities.get_stackup_path(STACKUP)


def test_the_stackup_next_to_the_layout_comes_first(program, tmp_path):  # noqa: F811
    own = tmp_path / STACKUP
    own.write_bytes(open(program_stackup(), "rb").read())
    window = program("-gdsfile", export(tmp_path))
    assert window.saved_values["SubstrateFile"] == str(own).replace("\\", "/") and "Stackup: " in log(window)


def test_another_layout_of_a_new_model(program, monkeypatch, tmp_path):  # noqa: F811
    window = program("-gdsfile", export(tmp_path))
    second = export(tmp_path, "second_em.gds", entry=seal("ymax", "0"), settings=(IN_PLANE,))
    window.file_tab.set_gds_file(second)
    assert table(window) == [(1, 201, "X", 75)] and window.mesh_tab.port_wall_sides() == ["ymax"]
    assert "Taken from second_em.gds: 1 port, port wall at ymax, datatype 0" in bar(window)

    # ports of the designer are not replaced without a click
    window.ports_tab.portslist.selectRow(1)
    window.ports_tab.sourcelayer_edit.setText("207")
    window.ports_tab.apply_port_values_to_table()
    before = table(window)
    assert len(before) == 2
    window.file_tab.set_gds_file(export(tmp_path))
    assert table(window) == before and not bar(window) and marks(window)
    answer(monkeypatch, QMessageBox.Yes)
    button(window).click()
    assert table(window) == THE_PORTS and "a port wall at xmin that this model doesn't have" in bar(window)


def test_a_new_model_whose_layout_is_exported_again(program, monkeypatch, tmp_path):  # noqa: F811
    window = program("-gdsfile", export(tmp_path))
    window.hide_info_bar()
    monkeypatch.setattr(window, "isActiveWindow", lambda: True)
    export(tmp_path, settings=(VIA, IN_PLANE, IN_PLANE))
    window.changeEvent(QEvent(QEvent.ActivationChange))
    assert "line_em.gds was exported again, with other ports: port 3: new" in bar(window) and table(window) == THE_PORTS
    window.hide_info_bar()
    window.changeEvent(QEvent(QEvent.ActivationChange))
    assert not bar(window), "said once"
    export(tmp_path, settings=(VIA.replace("z0=50", "z0=60"), IN_PLANE))
    window.changeEvent(QEvent(QEvent.ActivationChange))
    assert "port 1: was Z0 50 ohm, now Z0 60 ohm" in bar(window)
    window.info_bar_button.click()
    assert table(window) == [(1, 201, "-Z", 60), (2, 202, "X", 75)] and not marks(window)


def test_the_settings_file_of_the_export_is_offered(program, tmp_path):  # noqa: F811
    gds = export(tmp_path)
    config = settings_file(tmp_path, "line_em.simcfg", gds, fstop=77)
    window = program("-gdsfile", gds)
    assert table(window) == THE_PORTS and "line_em.simcfg is the settings file of this layout." in bar(window)
    assert window.info_bar_button.text() == "Open line_em.simcfg"
    window.info_bar_button.click()
    assert os.path.basename(window.config_file) == os.path.basename(config) and window.saved_values["fstop"] == 77


# ---------------------------------------------------------------- without a seal

def test_an_older_export_changes_nothing_by_itself(program, tmp_path):  # noqa: F811
    window = program("-gdsfile", older_export(tmp_path))
    assert not table(window) and not bar(window) and not window.mesh_tab.port_wall_sides()
    assert not button(window).isHidden()
    button(window).click()
    assert table(window) == THE_PORTS and "2 ports taken from line_em.gds, with impedance and voltage." in bar(window)

    window.file_tab.set_gds_file(older_export(tmp_path, name="plain.gds", settings=(None, None)))
    assert button(window).isHidden(), "no port settings in this layout"
    assert table(window) == THE_PORTS, "as before: choosing a layout doesn't change the ports"


def test_an_older_export_with_its_settings_file(program, monkeypatch, tmp_path):  # noqa: F811
    gds = older_export(tmp_path, settings=(VIA,))
    window = program("-gdsfile", gds)
    assert not bar(window)
    config = settings_file(tmp_path, "line_em.simcfg", gds)
    window.file_tab.set_gds_file(gds)
    assert "line_em.simcfg is the settings file of this layout, with its ports." in bar(window)
    assert window.info_bar_button.text() == "Open line_em.simcfg" and not table(window)

    # the button: which ports? The settings file has the ones of the export
    texts = []

    def choose(wanted):
        def run(box):
            texts.append(box.text())
            monkeypatch.setattr(QMessageBox, "clickedButton", lambda self: next(
                b for b in self.buttons() if wanted in b.text()))
        monkeypatch.setattr(QMessageBox, "exec", run)

    choose("Cancel")
    button(window).click()
    assert not table(window) and "Via ports can have the opposite direction" in texts[0]
    choose("Take the ports of line_em.simcfg")
    button(window).click()
    assert table(window) == [(1, 201, "X", 50)] and "1 port taken from line_em.simcfg" in bar(window)
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Yes))
    choose("Take the ports of line_em.gds")
    button(window).click()
    assert table(window) == [(1, 201, "-Z", 50)]
    assert os.path.isfile(config)


def test_a_layout_that_was_changed_after_the_export(program, tmp_path):  # noqa: F811
    window = program("-gdsfile", export(tmp_path, numbered=False))
    assert not table(window) and not bar(window) and not button(window).isHidden()


def test_ports_of_the_designer_are_replaced_only_after_a_question(program, monkeypatch, tmp_path):  # noqa: F811
    config = settings_file(tmp_path, "mine.simcfg", older_export(tmp_path))
    window = program("-simcfg", config)
    asked = []
    for answer, expected in ((QMessageBox.No, [(1, 201, "X", 50)]), (QMessageBox.Yes, THE_PORTS)):
        monkeypatch.setattr(QMessageBox, "question",
                            staticmethod(lambda parent, title, text, *a, **k: asked.append(text) or answer))
        button(window).click()
        assert table(window) == expected
    assert "port 2: new, in-plane X on TopMetal2, layer 202" in asked[0]
    button(window).click()
    assert len(asked) == 2, "the same ports: nothing to ask"


# ---------------------------------------------------------------- a settings file or a script is open

def model(folder, gds, *entries, **values):
    """A settings file with another name than the layout"""
    path = settings_file(folder, "fine.simcfg", gds, **dict({"purpose": [0, 20], "boundary": ["PORTWALL"] + ["ABC"] * 5},
                                                             **values))
    with open(path) as f:
        data = json.load(f)
    data["ports"] = list(entries)
    with open(path, "w") as f:
        json.dump(data, f)
    return path


FIRST = dict(PORT, target_layername=None, from_layername="Metal1", to_layername="TopMetal2", direction="-Z")
SECOND = dict(PORT, portnumber=2, source_layernum=202)


def test_the_ports_of_a_settings_file_stay(program, monkeypatch, tmp_path):  # noqa: F811
    window = program("-simcfg", model(tmp_path, export(tmp_path), dict(FIRST, direction="Z", port_Z0=60), fstop=77))
    show_ports(window)
    assert table(window) == [(1, 201, "Z", 60)] and not bar(window), "they can be meant"
    assert marks(window) == {1: "(layout: direction -Z, Z0 50 ohm)"}
    assert "not in the table: port 2." in window.ports_tab.take_ports_button.toolTip()
    asked = answer(monkeypatch, QMessageBox.Yes)
    button(window).click()
    assert "port 1: was" in asked[0] and "port 2: new" in asked[0]
    assert table(window) == THE_PORTS and not marks(window) and window.saved_values["fstop"] == 77
    assert "not in the table" not in window.ports_tab.take_ports_button.toolTip()
    assert window.config_has_unsaved_changes()


def test_a_port_that_is_changed_in_the_program(program, monkeypatch, tmp_path):  # noqa: F811
    """The model that led to this: a port is turned on purpose, and nothing may ask to turn it back"""
    window = program("-simcfg", model(tmp_path, export(tmp_path), FIRST, dict(SECOND, port_Z0=75)))
    show_ports(window)
    assert not marks(window) and not bar(window)
    window.ports_tab.portslist.selectRow(0)
    window.ports_tab.direction_box.setCurrentText("Z")
    window.ports_tab.apply_port_values_to_table()
    assert marks(window) == {1: "(layout: direction -Z)"}
    window.ports_tab.portslist.selectRow(1)
    window.ports_tab.remove_port_values_from_table()
    assert "not in the table: port 2." in window.ports_tab.take_ports_button.toolTip()
    monkeypatch.setattr(window, "isActiveWindow", lambda: True)
    window.tabs_widget.setCurrentWidget(window.mesh_tab)
    window.changeEvent(QEvent(QEvent.ActivationChange))
    show_ports(window)
    assert not bar(window) and table(window) == [(1, 201, "Z", 50)]
    window.save_all_tabs()
    assert "layout" not in str(ports(window)), "the mark is not in the settings file"
    window.ports_tab.direction_box.setCurrentText("Z")


def test_only_the_impedance_is_different(program, monkeypatch, tmp_path):  # noqa: F811
    """The button must not replace it without a question"""
    window = program("-simcfg", model(tmp_path, export(tmp_path), dict(FIRST, port_Z0=60), dict(SECOND, port_Z0=75)))
    asked = answer(monkeypatch, QMessageBox.No)
    button(window).click()
    assert "port 1: was Z0 60 ohm, now Z0 50 ohm" in asked[0] and table(window)[0] == (1, 201, "-Z", 60)


def test_the_marks_follow_a_new_export(program, monkeypatch, tmp_path):  # noqa: F811
    window = program("-simcfg", model(tmp_path, export(tmp_path), FIRST, dict(SECOND, port_Z0=75)))
    show_ports(window)
    assert not marks(window)
    monkeypatch.setattr(window, "isActiveWindow", lambda: True)
    export(tmp_path, settings=(IN_PLANE, IN_PLANE))
    window.changeEvent(QEvent(QEvent.ActivationChange))
    assert marks(window) == {1: "(layout: direction X, on TopMetal2, Z0 75 ohm)"}


def test_what_has_no_mark(program, tmp_path):  # noqa: F811
    third = dict(PORT, portnumber=3, source_layernum=203)
    window = program("-simcfg", model(tmp_path, export(tmp_path, settings=(VIA, IN_PLANE, None)), FIRST,
                                      dict(SECOND, port_Z0=75), third, boundary=["ABC"] * 6))
    show_ports(window)
    assert not marks(window) and not bar(window), "port 3 has its settings only in the program"
    # an older export: its via ports can have the opposite direction
    folder = tmp_path / "older"
    folder.mkdir()
    window = program("-simcfg", model(folder, older_export(folder), dict(FIRST, direction="Z"), SECOND))
    show_ports(window)
    assert not marks(window) and not bar(window)


def test_the_text_of_a_mark():
    via = dict(FIRST, direction="-z", port_Z0="50.0", voltage="1")
    assert port_mark(via, [FIRST]) == "" and port_mark(via, []) == ""
    assert port_mark(dict(via, portnumber=4, from_layername="Metal2", voltage=0), [FIRST]) == \
        "port 1, Metal1 to TopMetal2, voltage 1"
    assert port_mark(dict(via, port_Z0="fifty"), [FIRST]) == "" and port_mark(dict(via, source_layernum=""), [FIRST]) == ""
    assert value_differences([dict(via, port_Z0=75)], [FIRST]) == ["port 1: was Z0 75 ohm, now Z0 50 ohm"]
    assert value_differences([dict(via, port_Z0=75, direction="Z")], [FIRST]) == [], "port_differences() tells this one"


def test_a_script_counts(program, tmp_path):  # noqa: F811
    window = program("-simcfg", model(tmp_path, export(tmp_path), FIRST, dict(SECOND, port_Z0=75)))
    window.save_all_tabs()
    window.modeleditor_tab.create_model_text()
    script = tmp_path / "script.py"
    script.write_text(window.modeleditor_tab.model_edit.toPlainText(), encoding="utf-8")
    export(tmp_path, settings=(VIA,))
    window._config_baseline = None
    window.load_configuration_from_file(str(script), in_place=True, ask_unsaved=False)
    assert window.script_model is not None
    show_ports(window)
    assert table(window) == THE_PORTS and "line_em.gds" not in bar(window)


def test_a_script_that_takes_its_ports_from_the_layout(program, tmp_path):  # noqa: F811
    """ports_from_gds(): the ports are in the tables after an import, and an edit in place leaves the line as it is"""
    window = program("-simcfg", model(tmp_path, export(tmp_path), FIRST, SECOND))
    window.save_all_tabs()
    window.modeleditor_tab.create_model_text()
    lines = window.modeleditor_tab.model_edit.toPlainText().split("\n")
    line = "simulation_ports = simulation_setup.ports_from_gds(settings['GdsFile'], settings)"
    lines = [line if text.startswith("simulation_ports = ") else text for text in lines
             if not text.startswith("simulation_ports.add_port")]
    script = tmp_path / "script.py"
    script.write_text("\n".join(lines), encoding="utf-8")
    window._config_baseline = None
    window.load_configuration_from_file(str(script), ask_unsaved=False)
    assert table(window) == THE_PORTS
    window.load_configuration_from_file(str(script), in_place=True, ask_unsaved=False)
    window.mesh_tab.refinement_edit.setText("3.5")
    assert window.save_all_tabs() and window.script_has_unsaved_changes()
    window.save_current_file()
    text = script.read_text(encoding="utf-8")
    assert line in text and "3.5" in text and "add_port" not in text


# ---------------------------------------------------------------- newer than this version

def test_an_export_of_a_newer_version(program, tmp_path):  # noqa: F811
    window = program("-gdsfile", export(tmp_path, entry="model:v=2;kind=em;purpose=0"))
    assert not table(window) and "exported by a newer version of the KLayout plug-in" in bar(window)
    assert "Please update setupSim" in bar(window)
    assert window.layout_model.can_be_built("Create Model"), "the ports can still be entered"


def test_a_layout_that_needs_what_is_not_known(program, monkeypatch, tmp_path):  # noqa: F811
    gds = export(tmp_path, entry=seal(more="").replace("needs=walls", "needs=walls,slots"))
    window = program("-simcfg", model(tmp_path, gds, FIRST, SECOND, model_basename="fine", sim_path=str(tmp_path)))
    assert "slots" in bar(window)
    started = []
    monkeypatch.setattr(window.create_model_tab.process, "start", lambda *a: started.append(a))
    window.create_model_tab.create_mesh()
    assert not started and not (tmp_path / "fine.py").exists()
    assert "can't be simulated with this version of setupSim" in program.boxes[-1][1]


# ---------------------------------------------------------------- other windows

def test_a_thermal_window_takes_no_ports(program, tmp_path):  # noqa: F811
    window = program("-gdsfile", export(tmp_path), module=setupThermal)
    assert not bar(window)
    window.refresh_config_notice()
    assert not bar(window)


def test_the_region_box_is_no_part_of_the_metal(tmp_path):
    """A piece of a split region: which ports are on the edge of its layout? A region box can be larger."""
    library = gdstk.Library()
    cell = library.new_cell("p1")
    cell.add(gdstk.rectangle((0, 0), (100, 10), layer=134), gdstk.rectangle((0, 0), (0, 10), layer=201))
    without, with_box = str(tmp_path / "a.gds"), str(tmp_path / "b.gds")
    library.write_gds(without)
    cell.add(gdstk.rectangle((-20, -20), (120, 30), layer=800))
    library.write_gds(with_box)
    assert piece_set.ports_on_edge(without, "", {201}) == piece_set.ports_on_edge(with_box, "", {201}) \
        == {"xmin", "ymin", "ymax"}
