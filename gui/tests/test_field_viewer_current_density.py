"""The current density in a Palace result: J = conductivity x E in metal that is solved inside, made by the field
viewer from the model files; and the surface current density J_s that Palace writes otherwise."""
import json
import os
import sys

import numpy as np
import pyvista as pv

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))

from setupsim import em_layers, field_viewer   # noqa: E402

METAL, VIA, OXIDE, SILICON = 1, 2, 3, 4
MATERIALS = [{"Attributes": [METAL], "Conductivity": 3.0e7},
             {"Attributes": [VIA], "Conductivity": [1.0e5, 1.0e5, 2.0e6]},
             {"Attributes": [OXIDE], "Permittivity": 4.1, "Conductivity": 0.0},
             {"Attributes": [SILICON], "Permittivity": 11.9, "Conductivity": 2.0}]


def model(folder, materials=MATERIALS):
    """The model files that the viewer reads, and the name of a field file of that model."""
    (folder / "model.msh").write_text("")
    config = {"Problem": {"Output": "output/model"}, "Model": {"Mesh": "model.msh"},
              "Domains": {"Materials": materials}, "Boundaries": {}}
    (folder / "config.json").write_text(json.dumps(config))
    return str(folder / "output" / "model" / "paraview" / "driven" / "excitation_1" / "excitation_1.pvd")


def result(bodies=(METAL, VIA, OXIDE, SILICON)):
    """One tetrahedron per body, each with its own four points, as Palace writes them."""
    corners = np.array([[0.0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]])
    points = np.concatenate([corners + [2.0 * number, 0, 0] for number in range(len(bodies))])
    cells = np.concatenate([[4, *range(4 * number, 4 * number + 4)] for number in range(len(bodies))])
    mesh = pv.UnstructuredGrid(cells, np.full(len(bodies), pv.CellType.TETRA), points)
    mesh.cell_data["attribute"] = np.array(bodies)
    mesh.point_data["E_real"] = np.tile([1.0, 2.0, 3.0], (mesh.n_points, 1))
    mesh.point_data["E_imag"] = np.tile([0.0, -2.0, 4.0], (mesh.n_points, 1))
    return mesh


def test_the_conductivities_of_a_model(tmp_path):
    values = em_layers.conductivities(em_layers.PALACE, model(tmp_path))
    assert values == {METAL: 3.0e7, VIA: [1.0e5, 1.0e5, 2.0e6], SILICON: 2.0}
    assert em_layers.conductivities(em_layers.PALACE, str(tmp_path / "elsewhere" / "fields.pvd")) == {}
    assert em_layers.conductivities(em_layers.ELMER_EM, model(tmp_path)) == {}


def test_current_density_in_metal_that_is_solved_inside(tmp_path):
    mesh = result()
    field_viewer._attach_current_density(mesh, "palace", model(tmp_path))
    real, imag = mesh["J_real"].reshape(4, 4, 3), mesh["J_imag"].reshape(4, 4, 3)
    assert np.allclose(real[0], [3.0e7, 6.0e7, 9.0e7]) and np.allclose(imag[0], [0.0, -6.0e7, 1.2e8])
    assert np.allclose(real[1], [1.0e5, 2.0e5, 6.0e6])                  # a via array: its own value for z
    assert not real[2].any() and not imag[2].any()                      # nothing in the oxide
    assert np.allclose(real[3], [2.0, 4.0, 6.0])                        # the silicon has its small current
    assert np.allclose(mesh["J_magnitude"][:4], 3.0e7 * np.sqrt(1 + 8 + 25))


def test_no_current_density_without_metal_that_is_solved_inside(tmp_path):
    """Conductor model 'surface': no metal body. The current in the silicon alone would look like the answer."""
    mesh = result(bodies=(OXIDE, SILICON))
    field_viewer._attach_current_density(mesh, "palace", model(tmp_path, MATERIALS[2:]))
    assert "J_real" not in mesh.point_data


def test_no_current_density_where_it_can_not_be_known(tmp_path):
    file = model(tmp_path)
    without_model = result()
    field_viewer._attach_current_density(without_model, "palace", str(tmp_path / "elsewhere" / "fields.pvd"))
    # cells that share points: a point between metal and oxide would need two values
    shared = pv.UnstructuredGrid([4, 0, 1, 2, 3, 4, 1, 2, 3, 4], [pv.CellType.TETRA] * 2, np.vstack(
        [result().points[:4], [[1.0, 1.0, 1.0]]]))
    shared.cell_data["attribute"] = [METAL, OXIDE]
    shared.point_data["E_real"] = shared.point_data["E_imag"] = np.ones((5, 3))
    field_viewer._attach_current_density(shared, "palace", file)
    surfaces = result().extract_surface().cast_to_unstructured_grid()   # the file of the surfaces: boundary numbers
    surfaces.cell_data["attribute"] = np.full(surfaces.n_cells, METAL)
    field_viewer._attach_current_density(surfaces, "palace", file)
    other = result()
    field_viewer._attach_current_density(other, "elmer_em", file)
    for mesh in (without_model, shared, surfaces, other):
        assert "J_real" not in mesh.point_data


def test_names_and_units():
    assert field_viewer._with_unit("J_magnitude", "palace") == "Current density J, magnitude [A/m²]"
    assert field_viewer._with_unit("J_s_real", "palace") == "Surface current density, real part [A/m]"
    assert field_viewer._with_unit("J_s_magnitude", "palace") == "Surface current density, magnitude [A/m]"
    assert field_viewer._is_field_amplitude_array("J_s_magnitude") and field_viewer._is_field_amplitude_array("J_real")


def test_magnitude_of_the_surface_current_density():
    mesh = pv.Sphere().cast_to_unstructured_grid()
    mesh.point_data["J_s_real"] = np.tile([3.0, 0.0, 0.0], (mesh.n_points, 1))
    mesh.point_data["J_s_imag"] = np.tile([0.0, 4.0, 0.0], (mesh.n_points, 1))
    field_viewer._attach_complex_magnitudes(mesh, "palace")
    assert np.allclose(mesh["J_s_magnitude"], 5.0)


def test_a_clip_keeps_the_current_out_of_the_oxide(tmp_path):
    """Metal and oxide touch at x = 1. A clip that joins their points would show current in the oxide."""
    metal = pv.ImageData(dimensions=(2, 3, 3)).cast_to_unstructured_grid().triangulate()
    oxide = metal.translate((1.0, 0, 0))
    metal.cell_data["attribute"] = np.full(metal.n_cells, METAL)
    oxide.cell_data["attribute"] = np.full(oxide.n_cells, OXIDE)
    mesh = pv.merge([metal, oxide], merge_points=False).separate_cells()
    mesh.point_data["E_real"] = np.ones((mesh.n_points, 3))
    mesh.point_data["E_imag"] = np.zeros((mesh.n_points, 3))
    field_viewer._attach_current_density(mesh, "palace", model(tmp_path))
    piece = field_viewer._exact_clip_by_axis(mesh, "Z", 0.5, 1)
    corners = np.repeat(np.asarray(piece.cell_data["attribute"]), np.diff(np.asarray(piece.cell_offsets)))
    current = piece["J_magnitude"][np.asarray(piece.cell_connectivity)]
    assert (corners == METAL).any() and (corners == OXIDE).any()
    assert not current[corners == OXIDE].any() and current[corners == METAL].all()
    assert set(piece.cell_data) == {"attribute"}
    # a mesh of one body, or one whose cells share points, is clipped as before
    assert field_viewer._bodies_with_own_points(metal) is None
    assert field_viewer._bodies_with_own_points(pv.merge([metal, oxide])) is None
