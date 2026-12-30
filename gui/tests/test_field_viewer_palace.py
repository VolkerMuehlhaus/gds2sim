"""Palace results in the field viewer: the surface current density that Palace writes, and a clip that keeps the
values of two bodies apart."""
import os
import sys

import numpy as np
import pyvista as pv

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))

from setupsim import field_viewer   # noqa: E402

METAL, OXIDE = 1, 3


def test_the_viewer_knows_each_simulator_by_name():
    """--simulator, for a program that knows only the simulator of a model (the MCP server)"""
    from setupsim import simulator_choice
    assert field_viewer._SOURCE_OF_SIMULATOR == simulator_choice.FIELD_VIEWER_SOURCE


def test_names_and_units():
    assert field_viewer._with_unit("J_s_real", "palace") == "Surface current density, real part [A/m]"
    assert field_viewer._with_unit("J_s_magnitude", "palace") == "Surface current density, magnitude [A/m]"
    assert field_viewer._is_field_amplitude_array("J_s_magnitude")


def test_magnitude_of_the_surface_current_density():
    mesh = pv.Sphere().cast_to_unstructured_grid()
    mesh.point_data["J_s_real"] = np.tile([3.0, 0.0, 0.0], (mesh.n_points, 1))
    mesh.point_data["J_s_imag"] = np.tile([0.0, 4.0, 0.0], (mesh.n_points, 1))
    field_viewer._attach_complex_magnitudes(mesh, "palace")
    assert np.allclose(mesh["J_s_magnitude"], 5.0)


def test_no_current_density_is_made_up_for_the_volume():
    """It was calculated from E and the conductivities for a while (2026-12-30) and taken out again."""
    assert "palace" not in field_viewer._FIELD_REAL_KEY["j"]
    assert field_viewer._array_unit("J_magnitude", "palace") == ""


def test_a_clip_keeps_the_values_of_two_bodies_apart():
    """Metal and oxide touch at x = 1, each cell with its own points, as Palace writes them. A clip that joins their
    points would show the value of one body on the other."""
    metal = pv.ImageData(dimensions=(2, 3, 3)).cast_to_unstructured_grid().triangulate()
    oxide = metal.translate((1.0, 0, 0))
    metal.cell_data["attribute"] = np.full(metal.n_cells, METAL)
    oxide.cell_data["attribute"] = np.full(oxide.n_cells, OXIDE)
    mesh = pv.merge([metal, oxide], merge_points=False).separate_cells()
    bodies = np.repeat(np.asarray(mesh.cell_data["attribute"]), np.diff(np.asarray(mesh.cell_offsets)))
    value = np.zeros(mesh.n_points)
    value[np.asarray(mesh.cell_connectivity)] = np.where(bodies == METAL, 7.0, 0.0)
    mesh.point_data["field"] = value
    piece = field_viewer._exact_clip_by_axis(mesh, "Z", 0.5, 1)
    corners = np.repeat(np.asarray(piece.cell_data["attribute"]), np.diff(np.asarray(piece.cell_offsets)))
    shown = piece["field"][np.asarray(piece.cell_connectivity)]
    assert (corners == METAL).any() and (corners == OXIDE).any()
    assert not shown[corners == OXIDE].any() and np.allclose(shown[corners == METAL], 7.0)
    assert set(piece.cell_data) == {"attribute"}
    # a mesh of one body, or one whose cells share points, is clipped as before
    assert field_viewer._bodies_with_own_points(metal) is None
    assert field_viewer._bodies_with_own_points(pv.merge([metal, oxide])) is None
