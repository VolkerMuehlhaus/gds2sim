"""The oxide around TopMetal2 in the stackup with conformal passivation is made from the outline of TopMetal2: both must
keep the same outline, also where the GDSII reader cuts a shape with holes into pieces at slanted edges."""
import os

import gdstk
import gmsh
import numpy as np
import pytest

from gds2sim.core import messages, utilities
from gds2sim.core.layout import gds_reader
from gds2sim.mesh.gmsh import build
from gds2sim.palace import simulation_setup, stackup_reader


def plate_with_holes():
    """A turned plate with four holes, on the GDSII grid of 1 nm: one keyhole polygon"""
    plate = [gdstk.rectangle((0, 0), (200, 100))]
    holes = [gdstk.regular_polygon((x, y), 12, 9) for x in (50, 150) for y in (30, 70)]
    shape, = gdstk.boolean(plate, holes, "not")
    return gdstk.Polygon(np.round(shape.rotate(np.radians(17)).points, 3), layer=134)


def layout(tmp_path):
    library = gdstk.Library()
    cell = library.new_cell("plate")
    cell.add(plate_with_holes(), gdstk.rectangle((-60, -30), (220, 180), layer=8),
             gdstk.rectangle((60, 40), (62, 42), layer=201))
    path = os.path.join(str(tmp_path), "plate.gds")
    library.write_gds(path)
    return path


def model_inputs(tmp_path):
    materials, dielectrics, metals = stackup_reader.read_substrate(
        utilities.get_stackup_path("SG13G2_FEM_FDTD_300um_passi3D.xml"))
    ports = simulation_setup.all_simulation_ports()
    ports.add_port(simulation_setup.simulation_port(portnumber=1, voltage=1, port_Z0=50, source_layernum=201,
                                                    from_layername="Metal1", to_layername="TopMetal2", direction="z"))
    polygons = gds_reader.read_gds(layout(tmp_path), metals.getlayernumbers() + [201], purposelist=[0],
                                   metals_list=metals)
    return dict(unit=1e-6, margin=50, air_around=50, refined_cellsize=5, meshsize_max=70, fpoint=[10e9], no_gui=True,
                preview_only=True, materials_list=materials, dielectrics_list=dielectrics, metals_list=metals,
                allpolygons=polygons, simulation_ports=ports, model_basename="plate",
                sim_path=utilities.create_sim_path(str(tmp_path), "plate", dirname="palace_model"))


def test_the_oxide_beside_topmetal2_leaves_no_gaps_and_no_overlaps(tmp_path, monkeypatch, capsys):
    bodies = []
    define_groups = build.define_groups

    def count(*args):
        bodies.extend(gmsh.model.getEntityName(3, tag) for _, tag in gmsh.model.getEntities(3))
        return define_groups(*args)

    monkeypatch.setattr(build, "define_groups", count)
    settings = model_inputs(tmp_path)
    simulation_setup.create_palace(settings["simulation_ports"].all_active_excitations(), settings)     # stopped with "touches another conductor layer"
    assert bodies.count("TopMetal2") == 1
    assert bodies.count("AIR") == 1                   # every gap was a volume of air
    assert bodies.count("SiO2_sides_TM2") == 5        # around the plate and in each hole
    assert '"AIR" is split' not in capsys.readouterr().out


def test_real_corners_stay():
    shapely = pytest.importorskip("shapely")
    # a point 0.5 nm beside a slanted edge comes from a cut, one 5 nm beside it was drawn
    outline = shapely.Polygon([(0, 0), (50, 25.0005), (100, 50), (50, 75.005), (0, 100)])
    cleaned, = build._without_cut_points(outline, 0.0015)
    assert set(cleaned.exterior.coords) == {(0, 0), (100, 50), (50, 75.005), (0, 100)}


def test_the_same_ring_gives_the_same_line_as_outline_and_as_hole():
    shapely = pytest.importorskip("shapely")
    ring = list(plate_with_holes().points)
    metal = shapely.make_valid(shapely.Polygon(ring))
    metal = max(shapely.get_parts(metal), key=lambda part: part.area)
    around = metal.buffer(5, join_style="mitre").difference(metal)
    cleaned, = build._without_cut_points(metal, 0.0015)
    oxide = shapely.unary_union(build._without_cut_points(around, 0.0015))
    assert cleaned.intersection(oxide).area == 0
    assert cleaned.union(oxide).area == pytest.approx(cleaned.area + oxide.area, abs=1e-9)
    assert len(shapely.get_parts(cleaned.union(oxide))) == 1


def test_only_layers_that_meet_a_drawn_dielectric_are_changed():
    def used(name, *numbers):
        metals = stackup_reader.read_substrate(utilities.get_stackup_path(name))[2].metals
        return build._layers_with_shared_outlines([m for m in metals if int(m.layernum) in numbers])

    assert used("SG13G2_FEM_FDTD_300um.xml", 8, 126, 134) == set()
    assert used("SG13G2_FEM_FDTD_300um_passi3D.xml", 8, 126, 134, 900, 901) == {"TopMetal2", "SiO2_above_TM2",
                                                                                "SiO2_sides_TM2"}


def read_shape(points):
    polygons = gds_reader.all_polygons_list()
    shape = gds_reader.gds_polygon(900)
    for x, y in points:
        shape.add_vertex(x, y)
    shape.process_pts()
    polygons.append(shape)
    with messages.collect() as found:
        gds_reader._repair_malformed_polygons(polygons)
    return polygons.polygons, found


@pytest.mark.parametrize("outline, parts", [
    ([(5, 0), (10, 0), (10, 10), (5, 0), (0, 10), (0, 0)], 2),                                       # in a corner
    ([(0, 0), (4, 0), (4, 2), (6, 2), (6, 0), (9, 0), (9, 4), (6, 4), (6, 2), (4, 2), (4, 4), (0, 4)], 2),   # linked by a line
])
def test_an_outline_that_only_touches_itself_is_repaired(outline, parts):
    pieces, found = read_shape(outline)
    assert len(pieces) == parts and not found


def test_an_outline_that_crosses_itself_still_gives_the_warning():
    pieces, found = read_shape([(0, 0), (2, 2), (2, 0), (0, 2)])
    assert len(pieces) == 1 and "could not auto-repair" in str(found[0])
