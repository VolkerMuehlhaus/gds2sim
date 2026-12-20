# A project (*.simproj) and the settings files that its analyses came from, e.g. the EM and the thermal export of a
# layout tool. A new export is offered, opening the settings file opens the project, and the layout tool finds in the
# settings file what it keeps from one export to the next. An analysis can have a layout of its own. And openEMS
# models in a settings file: the stackup of the other kind of simulator is said at the top of the window.
#
# Run from the folder gui:   python -m pytest tests

import json
import os

from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QFileDialog, QMessageBox

from setupsim import one_window, project_file, script_writer, setupEM, setupThermal
from test_one_window import PORT, SOURCE, STACKUP, heat_sources, layout, ports, same, settings_file
from test_openems_window import FDTD_STACKUP
from test_port_walls import answer
from test_project_file import analysis_menu, content, program, started  # noqa: F401  (fixtures)

TAKE, KEEP = "Take them from the file", "Keep the ones of this window"
SECOND = dict(PORT, portnumber=2, source_layernum=203)
BOUNDARY = {"source_layernum": 250, "target_layername": "Substrate", "type": "constanttemp", "temp": 300.0}


def change(path, **values):
    """Another program writes the settings file again: the given keys, everything else as it was."""
    data = content(path)
    for key, value in values.items():
        (data if key in ("ports", "thermal", "pieces", "project", "simulator") else data["saved_values"])[key] = value
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f)


def em_export(folder, **values):
    return settings_file(folder, "chip_em.simcfg", layout(folder, "chip_em.gds"), **values)


def thermal_export(folder, **values):
    return settings_file(folder, "chip_thermal.tsimcfg", layout(folder, "chip_thermal.gds"), **values)


def project_of_export(program, folder):  # noqa: F811
    """The EM export opened, its settings changed, saved as a project."""
    export = em_export(folder)
    em = program("-simcfg", export)
    em.frequencies_tab.stop_edit.setText("77")
    path = os.path.join(str(folder), "chip.simproj")
    assert project_file.save_as(em, path)
    return em, export, path


def bar(window):
    return "" if window.info_bar.isHidden() else window.info_bar_label.text()


def log(window):
    return window.create_model_tab.log_area.toPlainText()


def port_layers(window):
    return [port["source_layernum"] for port in ports(window)]


def reopened(program, path):  # noqa: F811
    project_file.close()
    one_window._left.clear()
    return program("-simcfg", path)


# ---------------------------------------------------------------- a new export

def test_the_project_and_its_export_name_each_other(program, tmp_path):  # noqa: F811
    _em, export, path = project_of_export(program, tmp_path)
    assert content(export)["project"] == "chip.simproj"
    entry = content(path)["analyses"][0]
    assert entry["export"]["file"] == "chip_em.simcfg" and "project" not in entry
    assert content(export)["ports"] == [PORT] and "fstop" not in content(export)["saved_values"], "otherwise as it was"


def test_a_model_without_a_settings_file_has_no_link(program, tmp_path):  # noqa: F811
    em = program("-gdsfile", layout(tmp_path), "-xmlfile", STACKUP)
    assert project_file.save_as(em, str(tmp_path / "chip.simproj"))
    assert "export" not in content(tmp_path / "chip.simproj")["analyses"][0] and project_file.export_path() is None


def test_opening_the_export_again_opens_the_project_and_offers_the_new_ports(program, tmp_path):  # noqa: F811
    _em, export, path = project_of_export(program, tmp_path)
    change(export, ports=[PORT, SECOND])
    em = reopened(program, export)                          # what the layout tool starts
    assert project_file.is_open() and same(project_file.path(), path)
    assert "chip_em.simcfg belongs to this project: analysis 'em' came from it" in log(em)
    assert port_layers(em) == [201] and "chip_em.simcfg was changed outside this window" in bar(em)
    em.info_bar_button.click()
    assert port_layers(em) == [201, 203] and float(em.frequencies_tab.stop_edit.text()) == 77
    assert em.config_has_unsaved_changes() and em.save_current_file()
    assert [len(content(path)["analyses"][0]["ports"]), len(content(export)["ports"])] == [2, 2]
    assert not bar(reopened(program, export)), "taken"
    assert not program.boxes


def test_a_new_export_while_the_project_is_open(program, monkeypatch, tmp_path):  # noqa: F811
    em, export, _path = project_of_export(program, tmp_path)
    monkeypatch.setattr(em, "isActiveWindow", lambda: True)

    def back_to_the_window():
        em.changeEvent(QEvent(QEvent.ActivationChange))

    back_to_the_window()
    assert not bar(em)
    change(export, ports=[PORT, SECOND])
    back_to_the_window()
    assert "(1 difference(s))" in bar(em)
    em.hide_info_bar()                                      # closed by the designer
    back_to_the_window()
    assert not bar(em), "said once when the window gets the focus"
    change(export, ports=[SECOND])
    back_to_the_window()
    assert bar(em), "another export"


def test_create_model_asks_in_a_project_too(program, monkeypatch, tmp_path):  # noqa: F811
    em, export, _path = project_of_export(program, tmp_path)
    change(export, ports=[PORT, SECOND])
    asked = answer(monkeypatch, "Cancel")
    assert not em.check_config_on_disk("Create Model") and "port 2: new" in asked[0]
    asked = answer(monkeypatch, KEEP)
    assert em.check_config_on_disk("Create Model") and em.check_config_on_disk("Create Model")
    assert len(asked) == 1 and port_layers(em) == [201] and em.config_has_unsaved_changes()
    change(export, ports=[SECOND])
    asked = answer(monkeypatch, TAKE)
    assert em.check_config_on_disk("Create Model") and port_layers(em) == [203] and len(asked) == 1


def test_only_ports_and_layout_count(program, tmp_path):  # noqa: F811
    em, export, _path = project_of_export(program, tmp_path)
    change(export, fstop=5, refined_cellsize=9)
    assert em.check_config_on_disk("Create Model")
    em.refresh_config_notice()
    assert not bar(em)


def test_an_openems_analysis_keeps_its_stackup(program, tmp_path):  # noqa: F811
    """A layout tool that writes the stackup for Palace and Elmer into the file of an openEMS model."""
    export = em_export(tmp_path, SubstrateFile=FDTD_STACKUP)
    change(export, simulator="openems")
    em = program("-simcfg", export)
    assert em.simulator.name == "openems"
    path = str(tmp_path / "chip.simproj")
    assert project_file.save_as(em, path)
    change(export, SubstrateFile=STACKUP)
    assert em.check_config_on_disk("Create Model"), "nothing to take"
    change(export, ports=[SECOND])
    em.refresh_config_notice()
    em.info_bar_button.click()
    assert port_layers(em) == [203] and same(em.file_tab.XML_file_edit.text(), FDTD_STACKUP)
    # with a stackup for both kinds of simulators it is taken
    both = str(tmp_path / "SG13G2.xml")
    with open(STACKUP, encoding="utf-8") as source, open(both, "w", encoding="utf-8") as target:
        target.write(source.read())
    change(export, SubstrateFile=both)
    em.refresh_config_notice()
    em.info_bar_button.click()
    assert same(em.file_tab.XML_file_edit.text(), both)


# ---------------------------------------------------------------- what the layout tool keeps

def test_saving_gives_the_layout_tool_powers_temperatures_and_purposes(program, tmp_path):  # noqa: F811
    """The plug-in takes them from the earlier settings file: without this the next export would have none."""
    export = thermal_export(tmp_path)
    thermal = program("-simcfg", export)
    assert project_file.save_as(thermal, str(tmp_path / "chip.simproj"))
    thermal.thermal_tab.update_thermalobjects_from_JSON([dict(SOURCE, power=0.2), BOUNDARY])
    thermal.file_tab.purpose_edit.setText("0, 20, 30")
    assert thermal.save_current_file()
    data = content(export)
    assert [float(row["power"]) for row in data["thermal"] if row["source_layernum"] == 202] == [0.2]
    assert [float(row["temp"]) for row in data["thermal"] if row["source_layernum"] == 250] == [300]
    assert one_window._numbers(data["saved_values"]["purpose"]) == ["0", "20", "30"]
    thermal.refresh_config_notice()
    assert not bar(thermal), "written here"
    assert not bar(reopened(program, export)), "and remembered in the project"


def test_a_new_export_is_not_overwritten_by_saving(program, tmp_path):  # noqa: F811
    export = thermal_export(tmp_path)
    thermal = program("-simcfg", export)
    assert project_file.save_as(thermal, str(tmp_path / "chip.simproj"))
    new = [dict(SOURCE, source_layernum=205, power=0.3)]
    change(export, thermal=new)
    assert thermal.save_current_file() and content(export)["thermal"] == new
    thermal.refresh_config_notice()
    assert bar(thermal)
    thermal.info_bar_button.click()
    assert [source["source_layernum"] for source in heat_sources(thermal)] == [205]


def test_the_settings_copy_of_create_model_can_be_the_export(program, tmp_path):  # noqa: F811
    em, export, _path = project_of_export(program, tmp_path)
    em.ports_tab.update_port_from_import([PORT, SECOND])
    em.save_all_tabs()
    em.write_model_config(os.path.join(str(tmp_path), "chip_em.py"))
    assert len(content(export)["ports"]) == 2 and content(export)["project"] == "chip.simproj"
    em.ports_tab.update_port_from_import([PORT])
    assert em.check_config_on_disk("Create Model"), "written here, not by another program"


def test_the_export_names_the_model_script_for_the_layout_tool(program, tmp_path):  # noqa: F811
    em, export, _path = project_of_export(program, tmp_path)
    em.save_all_tabs()
    em.write_model_config(os.path.join(str(tmp_path), "fine.py"))
    (tmp_path / "fine.py").write_text("from gds2sim.palace import *\n")
    assert content(export)["model_script"] == "fine.py"
    window = reopened(program, export)
    assert project_file.is_open() and window.script_model is None, "the project comes before its script"


# ---------------------------------------------------------------- without the project

def test_the_project_is_gone(program, tmp_path):  # noqa: F811
    _em, export, path = project_of_export(program, tmp_path)
    os.remove(path)
    em = reopened(program, export)
    assert not project_file.is_open() and same(em.config_file, export) and port_layers(em) == [201]
    assert "The project of this file" in log(em) and "is not there" in log(em)
    assert not program.boxes


def test_the_analysis_is_gone_or_the_project_is_damaged(program, tmp_path):  # noqa: F811
    _em, export, path = project_of_export(program, tmp_path)
    data = content(path)
    del data["analyses"][0]["export"]
    with open(path, "w") as f:
        json.dump(data, f)
    em = reopened(program, export)
    assert not project_file.is_open() and "No analysis of the project" in log(em)
    with open(path, "w") as f:
        f.write("{")
    em = reopened(program, export)
    assert not project_file.is_open() and "can't be opened" in log(em)
    assert not program.boxes


def test_the_export_is_gone(program, tmp_path):  # noqa: F811
    _em, export, path = project_of_export(program, tmp_path)
    os.remove(export)
    em = reopened(program, path)
    assert project_file.is_open() and "which is not there any more" in log(em)
    assert em.save_current_file() and not os.path.exists(export)


def test_the_command_line_can_ask_for_the_settings_file(program, tmp_path):  # noqa: F811
    _em, export, _path = project_of_export(program, tmp_path)
    project_file.close()
    em = program("-simcfg", export, "--start-from-config")
    assert not project_file.is_open() and same(em.config_file, export)


# ---------------------------------------------------------------- a folder with a settings file, a script and a project

def old_folder(program, folder, monkeypatch, key="written_with"):  # noqa: F811
    """chip_em.simcfg, chip_em.py (stop frequency 33) and chip.simproj (77)"""
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Discard))
    em, export, path = project_of_export(program, folder)
    em.frequencies_tab.stop_edit.setText("33")
    em.save_all_tabs()
    (folder / "chip_em.py").write_text(
        script_writer.em_script_text(setupEM.saved_values, setupEM.simulation_ports, em.simulator), encoding="utf-8")
    data = content(export)
    data[key] = "chip_em.py"
    with open(export, "w", encoding="utf-8") as f:
        json.dump(data, f)
    return export, path


def test_the_project_comes_before_the_script_and_says_so(program, monkeypatch, tmp_path):  # noqa: F811
    export, _path = old_folder(program, tmp_path, monkeypatch)
    em = reopened(program, export)
    assert project_file.is_open() and float(em.frequencies_tab.stop_edit.text()) == 77
    assert "not of the model script chip_em.py" in log(em) and em.script_model is None


def test_the_script_without_its_project_says_so(program, monkeypatch, tmp_path):  # noqa: F811
    export, path = old_folder(program, tmp_path, monkeypatch)
    os.remove(path)
    em = reopened(program, export)
    assert em.script_model is not None and float(em.frequencies_tab.stop_edit.text()) == 33
    assert "The project of this file" in log(em) and "is not there" in log(em)


def test_a_project_that_is_not_linked_is_named(program, monkeypatch, tmp_path):  # noqa: F811
    export, path = old_folder(program, tmp_path, monkeypatch)
    for file in (export, path):
        data = content(file)
        data.pop("project", None)
        for analysis in data.get("analyses", []):
            del analysis["export"]
        with open(file, "w", encoding="utf-8") as f:
            json.dump(data, f)
    note = "chip.simproj in this folder uses the same layout file, but it is not linked to chip_em.simcfg"
    em = reopened(program, export)
    assert not project_file.is_open() and em.script_model is not None and note in log(em)
    os.remove(tmp_path / "chip_em.py")
    em = reopened(program, export)
    assert em.script_model is None and note in log(em)
    other = settings_file(tmp_path, "other.simcfg", layout(tmp_path, "other.gds"))
    assert "simproj" not in log(reopened(program, other))


# ---------------------------------------------------------------- an analysis with its own layout

def test_em_and_thermal_export_in_one_project(program, monkeypatch, tmp_path):  # noqa: F811
    em, export, path = project_of_export(program, tmp_path)
    thermal_file = thermal_export(tmp_path)
    asked = []
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(
        lambda parent, title, folder, filter="": (asked.append(filter), (thermal_file, ""))[1]))
    next(a for a in em.analysis_menu.actions() if a.text() == "Add from Settings File ...").trigger()
    thermal = one_window.current(em)
    assert asked == ["Settings files (*.simcfg *.tsimcfg)"]
    assert isinstance(thermal, setupThermal.MainWindow) and project_file.current() == "thermal"
    assert same(thermal.file_tab.gds_file_edit.text(), tmp_path / "chip_thermal.gds")
    assert [source["source_layernum"] for source in heat_sources(thermal)] == [202]
    assert analysis_menu(thermal)[:2] == [("em   (Palace)", False, True),
                                          ("thermal   (Elmer thermal, chip_thermal.gds)", True, True)]
    assert "It has a layout of its own: chip_thermal.gds. The other analyses keep chip_em.gds" in log(thermal)
    assert thermal.save_current_file()
    data = content(path)
    assert data["layout"]["GdsFile"] == "chip_em.gds"
    assert data["analyses"][1]["settings"]["GdsFile"] == "chip_thermal.gds"
    assert "SubstrateFile" not in data["analyses"][1]["settings"], "one stackup"
    assert content(thermal_file)["project"] == "chip.simproj"

    em = project_file.switch(thermal, "em")
    assert same(em.file_tab.gds_file_edit.text(), tmp_path / "chip_em.gds") and port_layers(em) == [201]
    assert not em.config_has_unsaved_changes()

    # each of the two files opens its analysis; a new export of the other one is in the log
    change(export, ports=[PORT, SECOND])
    thermal = reopened(program, thermal_file)
    assert isinstance(thermal, setupThermal.MainWindow) and project_file.current() == "thermal" and not bar(thermal)
    assert "chip_em.simcfg has other ports, heat sources or layout settings than analysis 'em'" in log(thermal)
    em = project_file.switch(thermal, "em")
    assert isinstance(em, setupEM.MainWindow) and bar(em)
    assert not program.boxes


def test_a_file_is_added_once_and_other_files_are_refused(program, tmp_path):  # noqa: F811
    em, export, path = project_of_export(program, tmp_path)
    assert project_file.add_from_settings_file(em, export) is em and len(content(path)["analyses"]) == 1
    assert "is in the project already: analysis 'em'" in log(em) and not em.config_has_unsaved_changes()
    assert project_file.add_from_settings_file(em, path) is None
    other = settings_file(tmp_path, "split.simcfg", layout(tmp_path))
    change(other, pieces={"pieces": [{"name": "a"}]})
    assert project_file.add_from_settings_file(em, other) is None
    assert [title for title, _text in program.boxes] == ["Add Analysis from Settings File"] * 2
    assert project_file.current() == "em"


# ---------------------------------------------------------------- openEMS in a settings file

def test_the_stackup_of_the_other_simulators_is_said_at_the_top(program, tmp_path):  # noqa: F811
    export = em_export(tmp_path, boundary=["PORTWALL", "ABC", "ABC", "PORTWALL", "ABC", "ABC"])
    change(export, simulator="openems")
    em = program("-simcfg", export)
    assert "SG13G2_FEM_300um.xml is named for another kind of simulator than openEMS" in bar(em)
    assert em.info_bar_button.isHidden(), "nothing to decide"
    assert "The file has port walls (xmin, ymax), which openEMS doesn't have" in log(em)
    assert project_file.save_as(em, str(tmp_path / "chip.simproj"))
    assert "named for another kind of simulator" in bar(reopened(program, str(tmp_path / "chip.simproj")))
    assert not program.boxes


def test_no_bar_when_the_stackup_fits(program, tmp_path):  # noqa: F811
    em = program("-simcfg", em_export(tmp_path, boundary=["PORTWALL"] + ["ABC"] * 5))
    assert not bar(em) and "port walls" not in log(em)
