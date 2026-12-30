"""Field viewer: "Hide values below range" draws only what reaches the color range, and the text of the legend has an
edge, so that it can be read on any model."""
import os
import sys

import numpy as np
import pyvista as pv

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))

from setupsim import field_viewer                                      # noqa: E402
from test_field_viewer_openems import write_result, OPENEMS             # noqa: E402


def blocks():
    """A row of cells along x with the value x at their points: 0 at the left end, 10 at the right."""
    mesh = pv.ImageData(dimensions=(11, 2, 2)).cast_to_unstructured_grid()
    mesh.point_data["field"] = mesh.points[:, 0]
    return mesh


def test_cells_below_the_limit_are_dropped_whole():
    mesh = blocks()
    kept = field_viewer._cells_above(mesh, mesh["field"], 6.5)
    assert kept.n_cells == 4 and kept.bounds[0] == 6.0          # the cell from 6 to 7 has a point above the limit
    assert np.allclose(sorted(set(kept["field"])), [6, 7, 8, 9, 10])
    assert field_viewer._cells_above(mesh, mesh["field"], -1.0) is mesh
    assert field_viewer._cells_above(mesh, mesh["field"], 11.0).n_cells == 0


def test_a_2d_plane_is_cut_off_too():
    plane = blocks().slice(normal="z", origin=(0, 0, 0.5))
    kept = field_viewer._cells_above(plane, plane["field"], 6.5)
    assert 0 < kept.n_cells < plane.n_cells and kept.bounds[0] >= 6.0 - 1e-9


def test_the_window_hides_what_is_below_the_range(tmp_path):
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    win = field_viewer.FieldViewerWindow(field_viewer._StandaloneMainWindow(), [str(write_result(tmp_path))], OPENEMS,
                                         off_screen=True)
    try:
        app.processEvents()
        assert not win.hide_below_cb.isChecked() and win.hide_below_cb.text() == "Hide values below range"
        win._redraw()
        whole = win._render_surface_cache[0]
        assert whole.n_cells == win._full_mesh.n_cells
        bar = win.plotter.scalar_bar
        assert bar.GetLabelTextProperty().GetShadow() and bar.GetTitleTextProperty().GetShadow()
        name = win.array_combo.currentText()
        win._full_mesh[name] = 1.0 + np.asarray(win._full_mesh.points)[:, 0]       # 1 at x = 0, 101 at x = 100 um
        values = field_viewer._array_magnitudes(win._full_mesh[name])
        win.log_scale_cb.setChecked(False)
        win.clim_min_edit.setText("60")
        win.clim_max_edit.setText(repr(float(values.max())))
        win.hide_below_cb.setChecked(True)
        win._redraw()
        shown = win._render_surface_cache[0]
        assert 0 < shown.n_cells < whole.n_cells
        win.show_legend_cb.setChecked(False)
        win._redraw()                                           # no legend: nothing to outline, no error
        win.show_legend_cb.setChecked(True)
        win.clim_min_edit.setText(repr(float(values.max()) * 0.999999))
        win.clim_max_edit.setText(repr(float(values.max()) * 2))
        win._redraw()
        assert win.plotter.scalar_bar.GetLabelTextProperty().GetShadow()
        win.hide_below_cb.setChecked(False)
        win._redraw()
        assert win._render_surface_cache[0].n_cells == whole.n_cells
    finally:
        win.close()
        win.deleteLater()
        app.processEvents()
