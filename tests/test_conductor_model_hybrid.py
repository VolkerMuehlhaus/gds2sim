"""settings['conductor_model'] = 'hybrid' (Palace), and the loss tangent that Elmer EM models leave out. The impedance
table, the width and the plane detection are tested in gds2palace (tests/test_hybrid_conductor.py), which also runs with
gds2sim."""
import json
import os

import pytest

from gds2sim import simulators
from gds2sim import util_stackup_reader as stackup_reader
from gds2sim.core import utilities
from gds2sim.core.ports import all_simulation_ports, simulation_port
from small_model import TM2, create, inputs

TM1 = 126


def config_of(folder, name="config.json"):
    with open(os.path.join(folder, name), encoding="utf-8") as f:
        config = json.load(f)
    with open(os.path.join(folder, config["Model"]["Mesh"]), encoding="utf-8") as f:
        text = f.read()
    names = text[text.index("$PhysicalNames"):text.index("$EndPhysicalNames")]
    return config["Boundaries"], names


def test_a_thick_trace_is_hollow_and_a_thin_plane_is_a_volume(tmp_path):
    palace = simulators.get("palace")
    model = palace.read(inputs(tmp_path, conductor_model="hybrid", preview_only=False, refined_cellsize=20, fpoint=[50e9]))
    assert "Metal1" in model.filled_layers and "TopMetal2" not in model.filled_layers and model.plane_layers == {}
    built = palace.build(model)
    boundaries, names = config_of(built.folder)
    assert "Conductivity" not in boundaries
    entry, = boundaries["RationalImpedance"]        # one layer, one width
    assert f'2 {entry["Attributes"][0]} "TopMetal2_width_20' in names and "Metal1" not in names.split("3 ", 1)[0]
    assert len(entry["Numerator"]) >= len(entry["Denominator"]) > 1


def test_metal_just_below_the_plane_limit_gives_a_note_for_its_layer(tmp_path, capsys):
    """The 20 um line is 9.8 um above the Metal1 plane: 2 times its distance, below the limit of 3 for a plane. It stays
    hollow, and the designer is told that its loss is less accurate. Without 'hybrid' there is nothing to tell."""
    from gds2sim.core import messages
    palace = simulators.get("palace")
    with messages.collect() as found:
        model = palace.read(inputs(tmp_path, conductor_model="hybrid", preview_only=False, refined_cellsize=20, fpoint=[50e9]))
    assert model.plane_layers == {}
    note, = [m for m in found if m.setting == "conductor_model"]
    assert note.level == "note" and note.layer == "TopMetal2"
    assert note.text.startswith("conductor model 'hybrid': TopMetal2 has metal that is close to a plane (")
    assert "9.77 from Metal1" in note.text
    assert "Note: conductor model 'hybrid': TopMetal2" in capsys.readouterr().out
    with messages.collect() as found:
        palace.read(inputs(tmp_path / "surface", conductor_model="surface", preview_only=False, refined_cellsize=20))
    assert not [m for m in found if m.setting == "conductor_model"]


def test_a_layer_beyond_the_impedance_table_is_a_volume(tmp_path, monkeypatch):
    """The table ends at 100 skin depths. TopMetal2 is 7.3 skin depths thick at 50 GHz: with the limit at 5 it is meshed
    inside with skin layers, as a layer with a plane is, and the reason is kept with the model."""
    from gds2sim.mesh.gmsh import surface_impedance
    monkeypatch.setattr(surface_impedance, "MAX_SKIN_DEPTHS", 5)
    palace = simulators.get("palace")
    model = palace.read(inputs(tmp_path, conductor_model="hybrid", preview_only=False, refined_cellsize=20, fpoint=[50e9]))
    assert list(model.plane_layers) == ["TopMetal2"] and "7 skin depths thick at 50 GHz" in model.plane_layers["TopMetal2"]
    assert "TopMetal2" in model.filled_layers
    boundaries, names = config_of(palace.build(model).folder)
    assert "RationalImpedance" not in boundaries and "Conductivity" not in boundaries
    assert '"TopMetal2"' in names and "TopMetal2_width_" not in names


def test_a_narrow_trace_in_a_large_shape_keeps_its_width():
    """the width search started at 2 % of the size of the shape: a 2 um spiral, 300 um across, got 6 um"""
    from shapely.geometry import LineString
    from gds2sim.mesh.gmsh import surface_impedance
    path, a, b = [(0, 0)], 0, 300
    for _ in range(6):
        path += [(b, a), (b, b), (a, b), (a, a + 4)]
        a, b = a + 4, b - 4
        path.append((a, a))
    (width, region), = surface_impedance.width_regions(LineString(path).buffer(1, cap_style="flat", join_style="mitre"))
    assert width == pytest.approx(2, rel=0.03)


def test_the_surface_model_is_as_before(tmp_path):
    boundaries, names = config_of(create(tmp_path, preview_only=False, refined_cellsize=20))
    assert "RationalImpedance" not in boundaries and len(boundaries["Conductivity"]) >= 2 and "_width_" not in names


def test_calibration_lines_have_the_same_volumes_as_the_model(tmp_path):
    """A line over a thick plane, with port walls: line and plane are volumes with skin layers. The calibration lines are
    built from a cut of the layout, and take over what was decided for the model."""
    settings = inputs(tmp_path, conductor_model="hybrid", preview_only=False, refined_cellsize=10, fpoint=[50e9],
                      boundary=["PORTWALL", "PORTWALL"] + ["ABC"] * 4)
    polygons = type(settings["allpolygons"])()
    polygons.add_rectangle(0, -5, 100, 5, TM2)
    polygons.add_rectangle(0, -40, 100, 40, TM1)
    ports = all_simulation_ports()
    for n, x in ((1, 0), (2, 99)):
        polygons.add_rectangle(x, -5, x + 1, 5, 200 + n)
        ports.add_port(simulation_port(portnumber=n, voltage=1, port_Z0=50, source_layernum=200 + n,
                                       target_layername="TopMetal2", direction="x" if n == 1 else "-x"))
    settings.update(allpolygons=polygons, simulation_ports=ports)
    palace = simulators.get("palace")
    model = palace.read(settings)
    assert set(model.plane_layers) == {"TopMetal1", "TopMetal2"}
    built = palace.build(model)
    assert len(built.standards) == 2
    for name in ["config.json"] + [standard.record["config"] for standard in built.standards]:
        boundaries, _ = config_of(built.folder, name)
        assert "RationalImpedance" not in boundaries and "Conductivity" not in boundaries, name


# ---------------------------------------------------------------------------------- Elmer EM: loss tangent is left out

@pytest.mark.parametrize("name, loss, warned", [("elmer", "0.015", True), ("elmer", "0.0", False), ("palace", "0.015", False)])
def test_warning_for_a_loss_tangent_that_elmer_leaves_out(tmp_path, monkeypatch, name, loss, warned):
    from gds2sim.simulators import elmer_files
    monkeypatch.setattr(elmer_files, "convert_mesh_to_elmer", lambda *args, **kwargs: None)
    with open(utilities.get_stackup_path("SG13G2_FEM_200um.xml"), encoding="utf-8") as f:
        text = f.read()
    lossless = 'Name="SiO2" Type="Dielectric" Permittivity="4.1" DielectricLossTangent="0.0"'
    assert text.count(lossless) == 1
    stackup = tmp_path / "lossy.xml"
    stackup.write_text(text.replace(lossless, lossless.replace('"0.0"', f'"{loss}"')), encoding="utf-8")
    materials, dielectrics, metals = stackup_reader.read_substrate(str(stackup))
    settings = dict(inputs(tmp_path), materials_list=materials, dielectrics_list=dielectrics, metals_list=metals)
    simulator = simulators.get(name)
    built = simulator.build(simulator.read(settings))
    found = [str(message) for message in built.messages if "loss tangent" in str(message)]
    assert len(found) == warned and all("SiO2" in text for text in found)
