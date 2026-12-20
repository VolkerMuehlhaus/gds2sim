# A layout tool writes <layout>.gds and <layout>.simcfg at every export. A variant (another settings file of the same
# layout file) still has the ports of the old layout then: the window says so and offers to take them over. What makes
# the variant (frequencies, mesh, stackup, simulator) stays.
#
# Run from the folder gui:   python -m pytest tests

import json
import os

from setupsim import setupThermal
from setupsim.config_update import variant_differences
from test_one_window import PORT, SOURCE, STACKUP, heat_sources, layout, ports, program, settings_file  # noqa: F401

SECOND = dict(PORT, portnumber=2, source_layernum=203)


def change(path, **values):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    for key, value in values.items():
        (data if key in ("ports", "thermal", "simulator") else data["saved_values"])[key] = value
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f)


def bar(window):
    return "" if window.info_bar.isHidden() else window.info_bar_label.text()


def layers(entries):
    return [entry["source_layernum"] for entry in entries]


def test_differences():
    own = {"ports": [PORT], "saved_values": {"purpose": [0], "cellname": "a", "fstop": 5, "SubstrateFile": "x.xml"}}
    assert variant_differences(own, {"ports": [dict(PORT, port_Z0=75)], "saved_values": {"purpose": "0"}}) == []
    assert variant_differences(own, {"ports": [PORT], "saved_values": {"purpose": [0, 36], "cellname": "b"}}) == [
        "cell: a -> b", "purpose 36: not read by this model"]
    assert variant_differences(dict(own, saved_values={"purpose": [0, 36]}), {"ports": [PORT], "saved_values": {
        "purpose": [0]}}) == [], "a purpose more is a choice of the designer"
    thermal = {"thermal": [SOURCE]}
    assert variant_differences(thermal, {"thermal": [dict(SOURCE, power=1)]}) == [], "so is another power"
    assert len(variant_differences(thermal, {"thermal": [SOURCE, dict(SOURCE, source_layernum=203)]})) == 1


def test_a_variant_gets_the_ports_of_a_new_export(program, tmp_path):  # noqa: F811
    gds = layout(tmp_path, "coil_em.gds")
    export = settings_file(tmp_path, "coil_em.simcfg", gds, boundary=["ABC"] * 6)
    stackup = tmp_path / "SG13G2_FDTD_mine.xml"
    stackup.write_bytes(open(STACKUP, "rb").read())
    variant = settings_file(tmp_path, "fdtd.simcfg", gds, SubstrateFile=str(stackup), fstop=77)
    change(variant, simulator="openems")
    window = program("-simcfg", variant)
    assert not bar(window)

    change(export, ports=[PORT, SECOND], boundary=["PORTWALL"] + ["ABC"] * 5, fstop=10)
    window.tabs_widget.setCurrentWidget(window.ports_tab)
    assert "coil_em.simcfg has the same layout" in bar(window) and "port 2: new" in bar(window)
    window.info_bar_button.click()
    assert layers(ports(window)) == [201, 203] and window.simulator.name == "openems"
    values = window.saved_values
    assert values["SubstrateFile"].endswith("SG13G2_FDTD_mine.xml") and values["fstop"] == 77
    assert "the file has a port wall at xmin that this model doesn't have" in bar(window), "also for openEMS"
    assert window.config_has_unsaved_changes() and os.path.basename(window.config_file) == "fdtd.simcfg"


def test_it_is_said_once_and_again_when_the_model_is_created(program, tmp_path, monkeypatch):  # noqa: F811
    gds = layout(tmp_path, "coil_em.gds")
    settings_file(tmp_path, "coil_em.simcfg", gds)
    variant = settings_file(tmp_path, "fine.simcfg", gds)
    change(variant, ports=[dict(PORT, source_layernum=202)], model_basename="fine")
    window = program("-simcfg", variant)
    assert "port 1: was in-plane" in bar(window)
    window.hide_info_bar()                                      # it is meant
    for tab in (window.ports_tab, window.mesh_tab):
        window.tabs_widget.setCurrentWidget(tab)
        assert not bar(window)
    tab = window.create_model_tab
    monkeypatch.setattr(tab.process, "start", lambda *a: None)
    tab.create_mesh()
    assert "coil_em.simcfg has the same layout, but differs from this model:\n  port 1" in tab.log_area.toPlainText()


def test_other_files_are_no_exports_of_this_layout(program, tmp_path):  # noqa: F811
    gds = layout(tmp_path, "coil_em.gds")
    for name, its_gds in (("coil_em.simcfg", layout(tmp_path, "other.gds")), ("third.simcfg", gds)):
        change(settings_file(tmp_path, name, its_gds), ports=[PORT, SECOND])
    window = program("-simcfg", settings_file(tmp_path, "fine.simcfg", gds))
    assert not bar(window)


def test_a_thermal_variant(program, tmp_path):  # noqa: F811
    gds = layout(tmp_path, "amp_thermal.gds")
    export = settings_file(tmp_path, "amp_thermal.tsimcfg", gds)
    variant = settings_file(tmp_path, "hot.tsimcfg", gds)
    change(variant, thermal=[dict(SOURCE, power=0.2)])
    window = program("-simcfg", variant, module=setupThermal)
    assert not bar(window), "another power makes the variant"
    change(export, thermal=[SOURCE, dict(SOURCE, source_layernum=203)])
    window.refresh_config_notice()
    assert "The update takes heat sources with their powers, boundaries" in bar(window)
    window.info_bar_button.click()
    assert layers(heat_sources(window)) == [202, 203]
