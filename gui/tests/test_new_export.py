# A settings file is written by a layout tool and read by setupSim: a new export while the window is in the background,
# and what the window says when the file doesn't fit the simulator (openEMS: the stackup of the other simulators, port
# walls).
#
# Run from the folder gui:   python -m pytest tests

import json
import os

from PySide6.QtCore import QEvent

from test_one_window import PORT, STACKUP, layout, ports, program, settings_file  # noqa: F401  (fixture)

SECOND = dict(PORT, portnumber=2, source_layernum=203)


def content(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def change(path, **values):
    """Another program writes the settings file again: the given keys, everything else as it was."""
    data = content(path)
    for key, value in values.items():
        (data["saved_values"] if key in data["saved_values"] or key in ("fstop", "boundary", "refined_cellsize")
         else data)[key] = value
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f)


def em_export(folder, **values):
    return settings_file(folder, "chip_em.simcfg", layout(folder, "chip_em.gds"), **values)


def bar(window):
    return "" if window.info_bar.isHidden() else window.info_bar_label.text()


def log(window):
    return window.create_model_tab.log_area.toPlainText()


def port_layers(window):
    return [port["source_layernum"] for port in ports(window)]


def test_a_new_export_is_seen_when_the_window_gets_the_focus(program, monkeypatch, tmp_path):  # noqa: F811
    export = em_export(tmp_path)
    em = program("-simcfg", export)
    em.frequencies_tab.stop_edit.setText("77")
    monkeypatch.setattr(em, "isActiveWindow", lambda: True)

    def back_to_the_window():
        em.changeEvent(QEvent(QEvent.ActivationChange))

    back_to_the_window()
    assert not bar(em)
    change(export, ports=[PORT, SECOND])
    back_to_the_window()
    assert "chip_em.simcfg was changed outside this window" in bar(em) and "(1 difference(s))" in bar(em)
    em.hide_info_bar()                                      # closed by the designer
    back_to_the_window()
    assert not bar(em), "said once when the window gets the focus"
    change(export, ports=[SECOND])
    back_to_the_window()
    em.info_bar_button.click()
    assert port_layers(em) == [203] and float(em.frequencies_tab.stop_edit.text()) == 77


def test_the_stackup_of_the_other_simulators_is_said_at_the_top(program, tmp_path):  # noqa: F811
    export = em_export(tmp_path, boundary=["PORTWALL", "ABC", "ABC", "PORTWALL", "ABC", "ABC"])
    change(export, simulator="openems")
    em = program("-simcfg", export)
    assert "SG13G2_FEM_300um.xml is named for another kind of simulator than openEMS" in bar(em)
    # the port walls of the export are in the setting of Palace and Elmer, also in the file of an openEMS model
    assert em.mesh_tab.port_wall_sides() == ["xmin", "ymax"]
    assert em.info_bar_button.isHidden(), "nothing to decide"
    assert "port walls" not in log(em) and not program.boxes


def test_port_walls_for_a_simulator_without_them(program, tmp_path):  # noqa: F811
    export = em_export(tmp_path, boundary=["PORTWALL", "ABC", "ABC", "PORTWALL", "ABC", "ABC"])
    change(export, elmer_mode=True)
    em = program("-simcfg", export)
    assert "The file has port walls (xmin, ymax), which Elmer EM doesn't have" in log(em)
    assert not program.boxes


def test_no_bar_when_the_stackup_fits(program, tmp_path):  # noqa: F811
    em = program("-simcfg", em_export(tmp_path, boundary=["PORTWALL"] + ["ABC"] * 5))
    assert not bar(em) and "port walls" not in log(em)


def test_a_new_export_with_the_stackup_for_palace_in_an_openems_model(program, tmp_path):  # noqa: F811
    """A layout tool that knows only the stackup for Palace and Elmer writes it into the file of an openEMS model."""
    fdtd = os.path.join(str(tmp_path), "SG13G2_FDTD_300um.xml")
    with open(STACKUP, encoding="utf-8") as source, open(fdtd, "w", encoding="utf-8") as target:
        target.write(source.read())
    export = em_export(tmp_path, SubstrateFile=fdtd)
    change(export, simulator="openems")
    em = program("-simcfg", export)
    assert not bar(em)
    change(export, SubstrateFile=STACKUP)
    em.refresh_config_notice()
    em.info_bar_button.click()
    assert "is named for another kind of simulator than openEMS" in bar(em), "said, not changed for the designer"
