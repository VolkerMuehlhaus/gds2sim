# Field viewer, layer menu for EM results: the conductors of the model with their heights, read from the model files next
# to the result (em_layers.py), and the menu of the Z slider for them. No solver is run, everything off-screen.
#
# Run from the gui folder:   python -m pytest tests

import json
import os
import shutil
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))

import gds2sim                                                       # noqa: E402
from setupsim import em_layers, field_viewer                         # noqa: E402
from test_field_viewer_openems import write_result                   # noqa: E402

MODELS = os.path.join(os.path.dirname(gds2sim.__file__), "testdata")
SMOKE_LINE = [("TopMetal2", 20.1, 23.1), ("Metal1", 9.91, 10.33)]

MESH = """$MeshFormat
2.2 0 8
$EndMeshFormat
$PhysicalNames
8
2 1 "Metal1_1"
2 2 "Metal1_2"
2 3 "RSIL"
2 4 "P1"
2 5 "PEC_boundary"
3 1 "Via1_x0.44"
3 2 "SiO2"
3 3 "Metal_2"
$EndPhysicalNames
$Nodes
8
1 0 0 0
2 1 0 0
3 0 1 1
4 0 0 1
5 0 0 2
6 0 0 3.5
7 1 1 3.5
11 0 1 0
$EndNodes
$Elements
10
1 15 2 0 1 1
2 2 2 1 1 1 2 3
3 2 2 2 1 1 2 4
4 2 2 3 1 1 2 11
5 2 2 4 1 1 2 6
6 2 2 5 1 1 2 6
7 4 2 1 1 3 4 5 2
8 4 2 2 1 1 2 3 6
9 4 2 1 1 3 4 5 5
10 4 2 3 1 5 6 7 6
$EndElements
"""


def rounded(ranges):
    return [(name, round(zmin, 3), round(zmax, 3)) for name, zmin, zmax in ranges]


def test_palace_and_elmer_em(tmp_path):
    palace = shutil.copytree(os.path.join(MODELS, "palace_smoke"), tmp_path / "line_data")
    with open(palace / "config.json") as f:
        output = json.load(f)["Problem"]["Output"]
    result = palace / output / "paraview" / "driven" / "excitation_1" / "excitation_1.pvd"
    assert [r[0] for r in em_layers.conductor_ranges(em_layers.PALACE, str(result))] == ["TopMetal2", "Metal1"]
    assert em_layers.conductor_ranges(em_layers.PALACE, str(tmp_path / "elsewhere" / "x.pvd")) == []
    elmer = os.path.join(MODELS, "elmer_smoke", "em", "mesh", "fields.pvd")
    assert rounded(em_layers.conductor_ranges(em_layers.ELMER_EM, elmer)) == SMOKE_LINE


def test_only_conductors_of_the_mesh_are_listed(tmp_path):
    (tmp_path / "model.msh").write_text(MESH)
    config = {"Problem": {"Output": "output/model"}, "Model": {"Mesh": "model.msh"},
              "Domains": {"Materials": [{"Attributes": [1], "Conductivity": [2e5, 2e5, 2e6]},
                                        {"Attributes": [2], "Conductivity": 5.0}, {"Attributes": [3], "Conductivity": 3e7}]},
              "Boundaries": {"Conductivity": [{"Attributes": [1]}, {"Attributes": [2]}], "Impedance": [{"Attributes": [3]}],
                             "PEC": {"Attributes": [5]}, "LumpedPort": [{"Attributes": [4]}]}}
    (tmp_path / "config.json").write_text(json.dumps(config))
    ranges = em_layers.conductor_ranges(em_layers.PALACE, str(tmp_path / "output" / "model" / "paraview" / "x.pvd"))
    assert ranges == [("Metal_2", 2, 3.5), ("Via1_x0.44", 0, 2), ("Metal1", 0, 1), ("RSIL", 0, 0)]
    assert [r[0] for r in field_viewer._layer_levels(ranges)] == ["Metal_2", "Via1", "Metal1", "RSIL"]
    # another result next to this model is not from it
    assert em_layers.conductor_ranges(em_layers.PALACE, str(tmp_path / "output" / "other" / "x.pvd")) == []


def test_the_conductor_model_hybrid(tmp_path):
    """one group for each trace width of a layer, named <layer>_width_<width>, with a RationalImpedance: one entry"""
    mesh = MESH.replace('"Metal1_1"', '"Metal1_width_7"').replace('"Metal1_2"', '"Metal1_width_3.78"')
    (tmp_path / "model.msh").write_text(mesh)
    config = {"Problem": {"Output": "output/model"}, "Model": {"Mesh": "model.msh"},
              "Boundaries": {"RationalImpedance": [{"Attributes": [1]}, {"Attributes": [2]}]}}
    (tmp_path / "config.json").write_text(json.dumps(config))
    ranges = em_layers.conductor_ranges(em_layers.PALACE, str(tmp_path / "output" / "model" / "paraview" / "x.pvd"))
    assert ranges == [("Metal1", 0, 1)]


OPENEMS_MODEL = """<?xml version="1.0"?><openEMS><ContinuousStructure><Properties>
<Material Name="TopMetal2"><Primitives>
  <LinPoly Elevation="12" NormDir="2" Length="3"/></Primitives><Property Kappa="3e7,0,0"/></Material>
<Material Name="Cu"><Primitives><LinPoly Elevation="5" NormDir="2" Length="1"/>
  <Box><P1 X="0" Y="0" Z="9"/><P2 X="1" Y="1" Z="8"/></Box></Primitives><Property Kappa="5e7,0,0"/></Material>
<ConductingSheet Name="RSIL_RSIL"><Primitives><Polygon Elevation="4" NormDir="2"/></Primitives></ConductingSheet>
<Metal Name="SUBGND_PEC"><Primitives><Polygon Elevation="2" NormDir="2"/></Primitives></Metal>
<Material Name="Substrate"><Primitives><Box><P1 X="0" Y="0" Z="0"/><P2 X="1" Y="1" Z="2"/></Box></Primitives>
  <Property Kappa="2,0,0"/></Material>
<LumpedElement Name="port_resist_1"><Primitives><Box><P1 X="0" Y="0" Z="2"/><P2 X="1" Y="1" Z="5"/></Box></Primitives>
</LumpedElement></Properties></ContinuousStructure></openEMS>"""


@pytest.fixture
def window(tmp_path):
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    path = write_result(tmp_path)           # z from 0 to 20 um
    (tmp_path / "sub-1").mkdir()
    (tmp_path / "sub-1" / "model.xml").write_text(OPENEMS_MODEL)
    win = field_viewer.FieldViewerWindow(field_viewer._StandaloneMainWindow(), [str(path)], field_viewer._OPENEMS,
                                         off_screen=True)
    app.processEvents()
    yield win
    win.close()


def test_the_menu_of_an_openems_result(window):
    assert window._layer_ranges == [("TopMetal2", 12, 15), ("Cu", 8, 9), ("Cu", 5, 6), ("RSIL", 4, 4), ("SUBGND", 2, 2)]
    window.axis_radio_x.setChecked(True)
    assert window._layer_menu() is None and window.clip_slider.toolTip() == ""
    window.axis_radio_z.setChecked(True)
    assert "layer" in window.clip_slider.toolTip()

    def entries():
        return [action.text() for action in window._layer_menu().actions() if action.text()]
    window._move_slider_to_layer(0, "middle")
    assert window._slider_value_to_position() == pytest.approx(13.5) and window.clip_enabled_cb.isChecked()
    assert entries()[:3] == ["Top of TopMetal2", "Bottom of TopMetal2", "TopMetal2\t12.000 – 15.000 µm"]
    window._move_slider_to_layer(3, "middle")
    assert window._layer_at(window._slider_value_to_position())[0] == 3
    assert "RSIL\t4.000 µm" in entries() and not any(text.startswith("Top of") for text in entries())
    assert window.clip_position_label.text().endswith("in RSIL")


def test_a_result_without_its_model_files_has_no_menu(tmp_path):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    win = field_viewer.FieldViewerWindow(field_viewer._StandaloneMainWindow(), [str(write_result(tmp_path))],
                                         field_viewer._OPENEMS, off_screen=True)
    try:
        win._current_axis = "Z"
        assert win._layer_ranges == [] and win._layer_menu() is None
    finally:
        win.close()
