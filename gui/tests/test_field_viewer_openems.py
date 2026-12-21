# Field viewer and the field output of openEMS: the files that gds2sim writes (simulators/openems/fields.py: a .pvd
# with one rectilinear grid per frequency, arrays <field>_real / <field>_imag, coordinates in um) open with the
# source "openems": a magnitude for each field, E first, units, frequencies as labels, --field h / j, --run-path.
# Everything off-screen, no window on the screen.
#
# Run from the gui folder:   python -m pytest tests

import os
import subprocess
import sys

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))

from setupsim import field_viewer                                    # noqa: E402
from gds2sim.simulators.openems import fields                        # noqa: E402

OPENEMS = field_viewer._OPENEMS


def write_result(folder, names=("E", "J"), frequencies=(20.0, 40.0)):
    """A converted result as fields.convert() writes it: fields/excitation_1/fields.pvd. Returns the .pvd."""
    out = folder / "fields" / "excitation_1"
    out.mkdir(parents=True)
    lines = [np.linspace(0, 100, 5), np.linspace(0, 50, 4), np.linspace(0, 20, 3)]   # um
    shape = (3, *(len(line) for line in lines))
    steps = []
    for number, ghz in enumerate(frequencies):
        arrays = {}
        for index, name in enumerate(names):
            value = np.full(shape, 3.0 * (index + 1) * (number + 1), dtype=np.float32)
            arrays[name + "_real"] = value
            arrays[name + "_imag"] = 4.0 / 3.0 * value                # |component| = 5/3 of the real part
        file_name = f"fields_{ghz:g}GHz.vtr"
        fields.write_vtr(str(out / file_name), lines, arrays)
        steps.append((ghz, file_name))
    fields.write_pvd(str(out / fields.COLLECTION), steps)
    return out / fields.COLLECTION


def test_magnitudes_units_and_the_first_array(tmp_path):
    import pyvista as pv
    mesh = pv.read(str(write_result(tmp_path, names=("H", "J")).parent / "fields_20GHz.vtr"))
    field_viewer._attach_complex_e_magnitude(mesh, OPENEMS)
    field_viewer._attach_complex_magnitudes(mesh, OPENEMS)
    assert "E_magnitude" not in mesh.point_data
    assert np.allclose(mesh["H_magnitude"], np.sqrt(3) * 5.0)        # 3 components of |3 + 4j|
    assert np.allclose(mesh["J_magnitude"], np.sqrt(3) * 10.0)
    assert field_viewer._pick_default_array(mesh, OPENEMS) == ("H_magnitude", "turbo", True)
    assert field_viewer._array_unit("J_magnitude", OPENEMS) == "A/m²"
    assert field_viewer._array_unit("rotH_real", OPENEMS) == "A/m²"
    assert field_viewer._array_unit("E_imag", OPENEMS) == "V/m"
    assert field_viewer._array_unit("H_real", field_viewer._PALACE) == ""
    assert field_viewer._resolve_field_shorthand("j", mesh, OPENEMS) == "J_real"
    assert field_viewer._resolve_field_shorthand("e", mesh, OPENEMS) is None          # not in this file
    assert field_viewer._is_field_amplitude_array("J_magnitude")                       # dB as 20 log


def test_the_window_shows_e_first_with_frequencies(tmp_path):
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    path = write_result(tmp_path)
    win = field_viewer.FieldViewerWindow(field_viewer._StandaloneMainWindow(), [str(path)], OPENEMS,
                                         off_screen=True)
    try:
        app.processEvents()
        arrays = [win.array_combo.itemData(i) for i in range(win.array_combo.count())]
        assert {"E_magnitude", "J_magnitude", "E_real", "J_real"} <= set(arrays)
        texts = [win.array_combo.itemText(i) for i in range(win.array_combo.count())]
        assert "Current density J, magnitude [A/m²]" in texts and "E field, imaginary part [V/m]" in texts
        assert win.array_combo.currentText() == "E_magnitude"
        labels = [win.cycle_combo.itemText(i) for i in range(win.cycle_combo.count())]
        assert labels == ["20 GHz (cycle 1)", "40 GHz (cycle 2)"] and win.cycle_group.title() == "Frequency"
        bounds = win._full_mesh.bounds
        assert np.allclose([bounds[1], bounds[3], bounds[5]], [100, 50, 20])           # um, as written
    finally:
        win.close()
        win.deleteLater()
        app.processEvents()


def test_one_frequency_is_shown_too(tmp_path):
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    path = write_result(tmp_path, frequencies=(50.0,))
    win = field_viewer.FieldViewerWindow(field_viewer._StandaloneMainWindow(), [str(path)], OPENEMS,
                                         off_screen=True)
    try:
        app.processEvents()
        assert not win.cycle_group.isHidden() and win.cycle_group.title() == "Frequency"
        assert [win.cycle_combo.itemText(i) for i in range(win.cycle_combo.count())] == ["50 GHz (cycle 1)"]
    finally:
        win.close()
        win.deleteLater()
        app.processEvents()


def test_the_names_are_those_of_the_check_boxes():
    from gds2sim.core import settings
    setting = settings.describe("openems")["fdump_fields"]
    assert {key: field_viewer._FIELD_LABELS[key] for key in setting.choices} == dict(zip(setting.choices,
                                                                                         setting.choice_labels))
    name = field_viewer._display_name
    assert name("rotH_imag", OPENEMS) == "Total current (curl H), imaginary part"
    assert name("B_real", field_viewer._PALACE) == "B field, real part"
    assert name("U_e", field_viewer._PALACE) == "Electric energy density"
    assert name("magnetic flux density im", field_viewer._ELMER_EM) == "B field, imaginary part"
    assert name("E_magnitude", field_viewer._ELMER_EM) == "E field, magnitude"
    assert name("temperature", field_viewer._ELMER_THERMAL) == "temperature"
    assert name("Rank", field_viewer._PALACE) == "Rank"


def test_screenshot_from_the_model_folder(tmp_path):
    # a process of its own: main() makes its own QApplication
    write_result(tmp_path / "model")
    picture = tmp_path / "j.png"
    done = subprocess.run([sys.executable, "-m", "setupsim.field_viewer", "--source", "openems",
                           "--run-path", str(tmp_path / "model"), "--field", "j", "--cycle", "2",
                           "--screenshot", str(picture)],
                          capture_output=True, text=True, timeout=120,
                          env={**os.environ, "QT_QPA_PLATFORM": "offscreen"})
    assert done.returncode == 0, done.stderr
    assert picture.stat().st_size > 1000
