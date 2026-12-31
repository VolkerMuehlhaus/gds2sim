# One program for EM and thermal models (one_window.py): the Simulator menu lists the simulators of both kinds, and
# the window of the other kind takes the place of the one that is open, with layout and stackup, when the designer
# chooses such a simulator or opens such a file. What a kind had is there again when the designer comes back.
#
# Run from the folder gui:   python -m pytest tests

import json
import os
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))

import gdstk  # noqa: E402
from PySide6.QtCore import QMimeData, QUrl  # noqa: E402
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox  # noqa: E402

from gds2sim.palace import utilities  # noqa: E402
from setupsim import one_window, setup_common, setupEM, setupThermal  # noqa: E402

STACKUP = utilities.get_stackup_path("SG13G2_FEM_300um.xml")
PORT = {"portnumber": 1, "source_layernum": 201, "target_layername": "TopMetal2", "from_layername": None,
        "to_layername": None, "direction": "x", "port_Z0": 50, "voltage": 1.0}
SOURCE = {"source_layernum": 202, "target_layername": "Activ", "type": "source", "power": 0.05}


def layout(folder, name="chip.gds"):
    lib = gdstk.Library()
    cell = lib.new_cell("chip")
    cell.add(gdstk.rectangle((0, 0), (100, 10), layer=134, datatype=0))
    cell.add(gdstk.rectangle((0, 0), (2, 10), layer=201, datatype=0))
    cell.add(gdstk.rectangle((40, 2), (60, 8), layer=202, datatype=0))
    path = os.path.join(str(folder), name)
    lib.write_gds(path)
    return path


def settings_file(folder, name, gds, **values):
    """A settings file as the program writes it: *.simcfg of an EM model, *.tsimcfg of a thermal model."""
    thermal = name.endswith(".tsimcfg")
    data = {"application": "setupThermal" if thermal else "setupEM", "data_format": "1.0",
            "saved_values": dict({"GdsFile": gds, "SubstrateFile": STACKUP, "purpose": "0"}, **values)}
    data.update({"thermal": [SOURCE]} if thermal else {"ports": [PORT], "elmer_mode": False})
    path = os.path.join(str(folder), name)
    with open(path, "w") as f:
        json.dump(data, f)
    return path


@pytest.fixture
def program(monkeypatch):
    """Starts the program with a command line, and closes whatever window is open at the end."""
    QApplication.instance() or QApplication([])
    boxes = []
    for name in ("information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, name,
                            staticmethod(lambda parent, title, text, *a, **k: boxes.append((title, text))))
    # no stored preferences of the user: setup_common has the start values per simulator
    for module in (setupEM, setupThermal, setup_common):
        monkeypatch.setattr(module, "get_preference", lambda app_name, key, default=None: default)
    for module in (setupEM, setupThermal):
        module.saved_values.clear()
    recent = {}
    monkeypatch.setattr(setup_common.MainWindowBase, "_recent_files", lambda self, key: list(recent.get(key, [])))
    monkeypatch.setattr(setup_common.MainWindowBase, "_add_recent_file",
                        lambda self, key, name: recent.setdefault(key, []).insert(0, name))
    one_window._left.clear()
    started = []

    def start(*arguments, module=setupEM):
        window = module.open_main_window(module.parse_arguments(list(arguments)))
        started.append(window)
        return window

    start.boxes = boxes
    start.recent = recent
    yield start
    for window in started:
        window = one_window.current(window)
        window._script_dirty = False
        window._config_baseline = None
        window.close()
    QApplication.instance().processEvents()
    one_window._left.clear()


def ports(window):
    window.ports_tab.save_values()
    return setupEM.simulation_ports_to_struct(setupEM.simulation_ports)


def heat_sources(window):
    window.thermal_tab.save_values()
    return setupThermal.thermal_objects_to_struct(setupThermal.thermal_objects)


def name(path):
    return os.path.basename(str(path))


def same(a, b):
    """The same file, whatever the slashes"""
    return bool(a) and os.path.normcase(os.path.normpath(str(a))) == os.path.normcase(os.path.normpath(str(b)))


# ---------------------------------------------------------------- the Simulator menu

def test_menu_lists_the_simulators_of_both_kinds(program):
    for module, checked, solver in ((setupEM, "AWS Palace", "Palace"), (setupThermal, "Elmer thermal", "Elmer")):
        window = program(module=module)
        texts = [action.text() for action in window.simulator_menu.actions()]
        assert texts == ["AWS Palace", "Elmer EM", "openEMS", "MoM 2.5D (experimental)", "", "Elmer thermal", "",
                         f"Check {solver} Installation..."]
        assert [action.text() for action in window.simulator_menu.actions() if action.isChecked()] == [checked]
        assert list(window.simulator_actions) == one_window.simulator_names() == ["palace", "elmer", "openems",
                                                                                 "mom25d", "elmer_thermal"]


def test_a_simulator_of_the_other_kind_opens_its_window_in_place_with_the_layout(program, tmp_path):
    gds = layout(tmp_path)
    em = program("-gdsfile", gds, "-xmlfile", STACKUP)
    em.setGeometry(140, 120, 1500, 950)
    em.choose_simulator("elmer")
    assert one_window.current(em) is em and em.simulator.name == "elmer", "the same kind: only the tabs change"

    em.choose_simulator("elmer_thermal")
    thermal = one_window.current(em)
    assert isinstance(thermal, setupThermal.MainWindow) and thermal.simulator.name == "elmer_thermal"
    assert thermal.isVisible() and not em.isVisible()
    assert thermal.geometry() == em.geometry()
    assert thermal.simulator_actions["elmer_thermal"].isChecked()
    assert same(thermal.file_tab.gds_file_edit.text(), gds) and same(thermal.file_tab.XML_file_edit.text(), STACKUP)
    assert thermal.metals_list is not None, "the stackup is read"
    assert one_window._numbers(thermal.saved_values["purpose"]) == ["0", "20"], \
        "each kind has its own start value of the purposes"
    assert not program.boxes

    thermal.choose_simulator("elmer")
    back = one_window.current(em)
    assert isinstance(back, setupEM.MainWindow) and back is not em and back.simulator.name == "elmer"
    assert same(back.file_tab.gds_file_edit.text(), gds)


def test_a_purpose_that_the_designer_chose_goes_over(program, tmp_path):
    em = program("-gdsfile", layout(tmp_path), "-xmlfile", STACKUP)
    em.file_tab.purpose_edit.setText("0, 5")
    em.choose_simulator("elmer_thermal")
    assert one_window._numbers(one_window.current(em).saved_values["purpose"]) == ["0", "5"]


def test_what_a_kind_had_is_there_again(program, tmp_path):
    em = program("-gdsfile", layout(tmp_path), "-xmlfile", STACKUP)
    em.ports_tab.update_port_from_import([PORT])
    em.frequencies_tab.stop_edit.setText("77")
    em.choose_simulator("elmer")
    assert [port["source_layernum"] for port in ports(em)] == [201]

    em.choose_simulator("elmer_thermal")
    thermal = one_window.current(em)
    assert heat_sources(thermal) == []
    thermal.thermal_tab.update_thermalobjects_from_JSON([SOURCE])

    thermal.choose_simulator("palace")
    em = one_window.current(thermal)
    assert [port["source_layernum"] for port in ports(em)] == [201]
    assert float(em.frequencies_tab.stop_edit.text()) == 77
    assert em.simulator.name == "palace", "the simulator that was chosen, not the one that the kind had"

    em.choose_simulator("elmer_thermal")
    thermal = one_window.current(em)
    assert [(source["source_layernum"], source["power"]) for source in heat_sources(thermal)] == [(202, 0.05)]


def test_another_layout_starts_the_other_kind_as_a_new_model(program, tmp_path):
    first, second = layout(tmp_path, "first.gds"), layout(tmp_path, "second.gds")
    em = program("-gdsfile", first, "-xmlfile", STACKUP)
    em.choose_simulator("elmer_thermal")
    thermal = one_window.current(em)
    thermal.thermal_tab.update_thermalobjects_from_JSON([SOURCE])
    thermal.choose_simulator("palace")
    em = one_window.current(thermal)

    em.file_tab.set_gds_file(second)
    em.choose_simulator("elmer_thermal")
    thermal = one_window.current(em)
    assert name(thermal.file_tab.gds_file_edit.text()) == "second.gds"
    assert heat_sources(thermal) == [], "the heat sources of the other layout are not taken"


# ---------------------------------------------------------------- files of the other kind

def test_a_settings_file_of_the_other_kind_opens_in_its_window(program, tmp_path):
    gds = layout(tmp_path)
    thermal_file = settings_file(tmp_path, "chip.tsimcfg", gds)
    em_file = settings_file(tmp_path, "chip.simcfg", gds, fstop="33")

    em = program()
    em.open_file(thermal_file)
    thermal = one_window.current(em)
    assert isinstance(thermal, setupThermal.MainWindow) and not em.isVisible()
    assert thermal.config_file == thermal_file and same(thermal.file_tab.gds_file_edit.text(), gds)
    assert [source["power"] for source in heat_sources(thermal)] == [0.05]
    assert "Config loaded from" in thermal.create_model_tab.log_area.toPlainText()

    thermal.open_file(em_file)
    em = one_window.current(thermal)
    assert isinstance(em, setupEM.MainWindow) and em.config_file == em_file
    assert float(em.frequencies_tab.stop_edit.text()) == 33 and [port["portnumber"] for port in ports(em)] == [1]
    assert not program.boxes, "no 'Wrong application'"
    assert [name(path) for path in program.recent[setup_common.RECENT_SETTINGS_KEY]] == ["chip.simcfg", "chip.tsimcfg"], \
        "one list of recent files for the program"


def test_coming_back_opens_the_settings_file_of_the_kind_again(program, tmp_path):
    gds = layout(tmp_path)
    em_file = settings_file(tmp_path, "chip.simcfg", gds, fstop="33")
    em = program("-simcfg", em_file)
    em.choose_simulator("elmer_thermal")
    thermal = one_window.current(em)
    assert getattr(thermal, "config_file", None) is None and same(thermal.file_tab.gds_file_edit.text(), gds)
    thermal.choose_simulator("palace")
    em = one_window.current(thermal)
    assert em.config_file == em_file and float(em.frequencies_tab.stop_edit.text()) == 33
    assert not em.config_has_unsaved_changes()


def test_a_model_script_of_the_other_kind_opens_in_its_window(program, monkeypatch):
    thermal_script = os.path.join(HERE, "fixtures", "generated_setupThermal.py")
    em_script = os.path.join(HERE, "fixtures", "generated_setupEM_palace.py")
    em = program()
    em.load_configuration_from_file(thermal_script)             # File > Import from *.py model
    thermal = one_window.current(em)
    assert isinstance(thermal, setupThermal.MainWindow) and thermal.script_model is None
    assert name(thermal.saved_values["GdsFile"]) == "simplest_with_source.gds"
    assert not any(title == "Import Model" for title, text in program.boxes)

    thermal.edit_py_model(em_script)                            # File > Edit *.py model in place
    em = one_window.current(thermal)
    assert isinstance(em, setupEM.MainWindow)
    assert em.script_model is not None and em.script_model.path == em_script


def test_open_dialog_and_drop_take_the_files_of_both_kinds(program, monkeypatch, tmp_path):
    thermal_file = settings_file(tmp_path, "chip.tsimcfg", layout(tmp_path))
    em = program()
    filters = []
    monkeypatch.setattr(QFileDialog, "getOpenFileName",
                        staticmethod(lambda parent, title, folder, filter="": (filters.append(filter), ("", ""))[1]))
    em.load_configuration_dialog()
    assert filters == ["*.simcfg *.tsimcfg;;Python model code *.py"]

    class Drop:
        def __init__(self, path):
            self.data = QMimeData()
            self.data.setUrls([QUrl.fromLocalFile(path)])

        def mimeData(self):
            return self.data

    assert same(em._droppable_file_from_drop(Drop(thermal_file)), thermal_file)
    assert em._droppable_file_from_drop(Drop(str(tmp_path / "chip.gds"))) is None


def test_a_file_with_the_content_of_the_other_kind_is_named(program, tmp_path):
    wrong = settings_file(tmp_path, "chip.tsimcfg", layout(tmp_path))
    os.rename(wrong, str(tmp_path / "wrong.simcfg"))
    em = program()
    em.open_file(str(tmp_path / "wrong.simcfg"))
    assert one_window.current(em) is em
    assert [title for title, text in program.boxes] == ["Settings file of the other kind"]
    assert "*.simcfg" in program.boxes[0][1] and "Open the file with" not in program.boxes[0][1]


# ---------------------------------------------------------------- when the window stays

def test_cancel_at_unsaved_changes_keeps_the_window(program, monkeypatch, tmp_path):
    em = program("-simcfg", settings_file(tmp_path, "chip.simcfg", layout(tmp_path), fstop="33"))
    em.frequencies_tab.stop_edit.setText("44")
    asked = []
    monkeypatch.setattr(QMessageBox, "question",
                        staticmethod(lambda parent, title, text, *a, **k: (asked.append(text), QMessageBox.Cancel)[1]))
    em.simulator_actions["elmer_thermal"].trigger()
    assert asked == ["Save the changes to chip.simcfg?"]
    assert one_window.current(em) is em and em.isVisible()
    assert em.simulator_actions["palace"].isChecked() and not em.simulator_actions["elmer_thermal"].isChecked()

    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Discard))
    em.simulator_actions["elmer_thermal"].trigger()
    assert isinstance(one_window.current(em), setupThermal.MainWindow)


def test_no_change_while_a_model_is_being_built(program, monkeypatch, tmp_path):
    from PySide6.QtCore import QProcess
    em = program("-gdsfile", layout(tmp_path), "-xmlfile", STACKUP)
    monkeypatch.setattr(em.create_model_tab.process, "state", lambda: QProcess.Running)
    em.choose_simulator("elmer_thermal")
    assert one_window.current(em) is em and em.simulator_actions["palace"].isChecked()
    assert [title for title, text in program.boxes] == ["Model is being built"]


def test_a_script_edited_in_place_keeps_its_simulator_but_the_other_kind_can_be_chosen(program):
    em = program()
    em.edit_py_model(os.path.join(HERE, "fixtures", "generated_setupEM_palace.py"))
    assert em.script_model is not None
    assert not em.simulator_actions["elmer"].isEnabled(), "the other EM simulator would change the script"
    assert em.simulator_actions["elmer_thermal"].isEnabled(), "the thermal window opens another model, as Open does"


def test_the_other_windows_of_a_replaced_window_are_closed(program, tmp_path):
    from PySide6.QtWidgets import QWidget
    em = program("-gdsfile", layout(tmp_path), "-xmlfile", STACKUP)
    em.result_viewer_window = viewer = QWidget()
    viewer.show()
    em.choose_simulator("elmer_thermal")
    assert not viewer.isVisible() and one_window.current(em).isVisible()


# ---------------------------------------------------------------- the command line

def test_the_command_takes_files_and_simulators_of_both_kinds(program, tmp_path):
    gds = layout(tmp_path)
    thermal_file = settings_file(tmp_path, "chip.tsimcfg", gds)
    em_file = settings_file(tmp_path, "chip.simcfg", gds)

    window = program(thermal_file)                                              # setupSim chip.tsimcfg
    assert isinstance(window, setupThermal.MainWindow) and window.config_file == thermal_file
    window = program("-simcfg", thermal_file)
    assert isinstance(window, setupThermal.MainWindow) and window.config_file == thermal_file
    window = program("--simulator", "elmer_thermal", "-gdsfile", gds, "-xmlfile", STACKUP)
    assert isinstance(window, setupThermal.MainWindow) and same(window.file_tab.gds_file_edit.text(), gds)
    window = program("-simcfg", em_file, module=setupThermal)
    assert isinstance(window, setupEM.MainWindow) and window.config_file == em_file
    assert not program.boxes


def test_kinds_and_file_name_endings():
    assert one_window.kind_of_simulator("elmer") == setup_common.MODEL_KIND_EM
    assert one_window.kind_of_simulator("elmer_thermal") == setup_common.MODEL_KIND_THERMAL
    assert one_window.kind_of_file("a.SIMCFG") == setup_common.MODEL_KIND_EM
    assert one_window.kind_of_file("a.tsimcfg") == setup_common.MODEL_KIND_THERMAL
    assert one_window.kind_of_file("a.gds") is None
    assert one_window.kind_of_file(os.path.join(HERE, "fixtures", "generated_setupThermal.py")) == \
        setup_common.MODEL_KIND_THERMAL
    assert one_window.config_suffixes("tsimcfg") == ["tsimcfg", "simcfg"]
    assert one_window.module_of(setup_common.MODEL_KIND_THERMAL) is setupThermal
