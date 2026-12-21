"""Field output of openEMS models at chosen frequencies: settings['fdump'] and settings['fdump_fields']."""

import glob
import json
import os
import re

import numpy as np
import pytest

from gds2sim import simulators
from gds2sim.core import settings as util_settings
from gds2sim.core.messages import ModelError
from gds2sim.simulators.openems import fields
from small_model import openems_inputs

openems = simulators.get("openems")


# ------------------------------------------------------------------------------------------------ the settings

def test_the_settings():
    described = util_settings.describe("openems")
    assert "fdump" in described and described["fdump_fields"].default == ["E"]
    allowed = described["fdump_fields"]
    assert util_settings.is_allowed(allowed, ["E", "J"]) and util_settings.is_allowed(allowed, "rotH")
    assert not util_settings.is_allowed(allowed, ["E", "B"])
    given = dict(unit=1e-6, margin=50, refined_cellsize=2, cells_per_wavelength=20, fstart=0, fstop=50e9,
                 Boundaries=["PEC"] * 6, energy_limit=-40)
    resolved = util_settings.resolve({**given, "fdump_fields": "H"}, simulator="openems")
    assert resolved["fdump_fields"] == ["H"], "one name is a list of one, not of its letters"
    with pytest.raises(util_settings.SettingsError, match="fdump_fields"):
        util_settings.resolve({**given, "fdump_fields": ["B"]}, simulator="openems")


def test_frequencies_and_fields_are_checked():
    within = {"fstart": 0, "fstop": 50e9}
    assert fields.frequencies({**within, "fdump": 20e9}) == [20e9]
    assert fields.frequencies(within) == [] and fields.field_names({}) == ["E"]
    assert fields.field_names({"fdump_fields": ["J", "E", "J"]}) == ["J", "E"]
    with pytest.raises(ModelError, match="outside the frequency range"):
        fields.frequencies({**within, "fdump": [20e9, 60e9]})
    with pytest.raises(ModelError, match="above 0"):
        fields.frequencies({**within, "fdump": [0]})
    with pytest.raises(ModelError, match="not 'B'"):
        fields.field_names({"fdump_fields": "B"})
    assert fields.size_per_port(1000, {**within, "fdump": [1e9, 2e9], "fdump_fields": ["E", "H"]}) == 96000
    assert fields.size_text(2.5e9) == "2.5 GB" and fields.size_text(25.7e6) == "26 MB"


# ------------------------------------------------------------------------------------------------- the files

def test_the_grid_file_has_x_fastest_and_the_components_together(tmp_path):
    pv = pytest.importorskip("pyvista")
    x, y, z = np.array([0.0, 1, 3]), np.array([0.0, 2]), np.array([0.0, 5, 6, 9])
    X, Y, Z = np.meshgrid(x, y, z, indexing="ij")
    folder = tmp_path / "fields" / "excitation_3"
    folder.mkdir(parents=True)
    fields.write_vtr(str(folder / "fields_20GHz.vtr"), (x, y, z), {"E_real": np.stack([X, Y, Z]),
                                                                   "E_imag": np.stack([-X, -Y, -Z])})
    fields.write_pvd(str(folder / fields.COLLECTION), [(20, "fields_20GHz.vtr")])
    grid = pv.read(str(folder / "fields_20GHz.vtr"))
    assert np.allclose(grid.point_data["E_real"], grid.points) and np.allclose(grid.point_data["E_imag"], -grid.points)
    read = fields.read_fields(str(folder / fields.COLLECTION))
    assert (read.port, read.where, read.frequencies) == (3, "volume", [20e9])
    assert read.steps[0].file == os.path.normpath(str(folder / "fields_20GHz.vtr"))
    (folder / "mine.txt").write_text("")
    fields.remove(str(tmp_path), [3])
    assert os.listdir(folder) == ["mine.txt"], "only the files of convert()"


# ------------------------------------------------------------------------------------------------- the model

@pytest.fixture
def setup():
    pytest.importorskip("CSXCAD")
    pytest.importorskip("openEMS")


def test_the_model_writes_the_whole_box(tmp_path, setup, monkeypatch, capsys):
    monkeypatch.setattr(fields, "SIZE_WARNING", 1000)
    built = openems.build(openems.read(openems_inputs(tmp_path, fdump=[20e9, 30e9], fdump_fields=["E", "J"])))
    text = open(os.path.join(built.folder, "sub-1", "line.xml"), encoding="utf-8").read()
    dumps = re.findall(r'<DumpBox [^>]*Name="(fdump_\w+)"[^>]*DumpType="(\d+)" DumpMode="1" FileType="1"', text)
    assert dumps == [("fdump_E", "10"), ("fdump_J", "12")]
    assert text.count("<FD_Samples>20000000000,30000000000</FD_Samples>") == 2
    lines = {axis: [float(v) for v in re.search(rf"<{axis}Lines[^>]*>([^<]*)<", text).group(1).split(",")]
             for axis in "XYZ"}
    box = re.search(r'Name="fdump_E".*?<P1 X="([^"]+)" Y="([^"]+)" Z="([^"]+)" />\s*<P2 X="([^"]+)" Y="([^"]+)" '
                    r'Z="([^"]+)"', text, re.DOTALL)
    first, last = [float(v) for v in box.groups()[:3]], [float(v) for v in box.groups()[3:]]
    assert np.allclose(first, [min(lines[a]) for a in "XYZ"]) and np.allclose(last, [max(lines[a]) for a in "XYZ"])
    assert "Field output: E, J at 2 frequencies over" in capsys.readouterr().out
    assert any("WARNING: the field output needs" in str(message) for message in built.messages)


def test_a_model_without_fdump_has_no_output(tmp_path, setup):
    built = openems.build(openems.read(openems_inputs(tmp_path)))
    assert "<DumpBox" not in open(os.path.join(built.folder, "sub-1", "line.xml"), encoding="utf-8").read()
    with pytest.raises(ModelError, match="outside the frequency range"):
        openems.build(openems.read(openems_inputs(tmp_path, fdump=[60e9])))


# ------------------------------------------------------------------------------------------------- a run

@pytest.fixture(scope="module")
def solved(tmp_path_factory):
    pytest.importorskip("CSXCAD")
    pytest.importorskip("openEMS")
    from test_openems_run import Solved
    # the values on the edges of the Yee cell, as openEMS calculates them: a voltage across a port is their sum
    fields.DUMP_MODE, mode = 0, fields.DUMP_MODE
    try:
        return Solved(tmp_path_factory.mktemp("openems_fields"), fdump=[20e9])
    finally:
        fields.DUMP_MODE = mode


def test_each_port_gets_its_fields(solved):
    assert solved.status["state"] == "finished", solved.log
    assert not glob.glob(solved.file("sub-*", "*.h5")), "the files of openEMS are removed"
    found = [result for result in openems.results(solved.folder) if result.kind == "fields"]
    assert [(result.note, result.read().frequencies) for result in found] == [("port 1", [20e9]), ("port 2", [20e9])]
    assert solved.log.count("Fields written to ") == 2


def test_the_fields_are_for_1_watt_incident(solved):
    """The voltage across each port, from E, is 10 V (1 W at 50 Ohm) times 1 + S_nn. Port 2 has two elements and the
    direction -z."""
    pv = pytest.importorskip("pyvista")
    skrf = pytest.importorskip("skrf")
    with open(solved.file("port_information.json"), encoding="utf-8") as f:
        records = json.load(f)["ports"]
    network = skrf.Network(solved.file("line.s2p"))
    S = network.s[np.argmin(abs(network.f - 20e9))]
    for n in (1, 2):
        grid = pv.read(solved.file("fields", f"excitation_{n}", "fields_20GHz.vtr"))
        x, y, z = grid.x, grid.y, grid.z
        E = (grid.point_data["E_real"] + 1j * grid.point_data["E_imag"]).reshape(len(z), len(y), len(x), 3)
        voltages = []
        for record in (r for r in records if r["portnumber"] == n):
            i = np.argmin(abs(x - (record["xmin"] + record["xmax"]) / 2))
            j = np.argmin(abs(y - (record["ymin"] + record["ymax"]) / 2))
            edges = [k for k in range(len(z) - 1) if record["zmin"] - 1e-9 <= z[k] and z[k + 1] <= record["zmax"] + 1e-9]
            voltages.append(sum(E[k, j, i, 2] * (z[k + 1] - z[k]) * 1e-6 for k in edges))
        assert abs(np.mean(voltages)) == pytest.approx(10 * abs(1 + S[n - 1, n - 1]), rel=0.02)


def test_a_script_gets_the_fields_too(tmp_path, setup):
    """A long-form script that calls setupSimulation() and runSimulation() with its settings, as gds2openEMS scripts
    do. no_gui: no viewer window."""
    from gds2sim.simulators.openems import util_simulation_setup as script
    settings = openems_inputs(tmp_path, ports=script, energy_limit=-20, fdump=[20e9], no_gui=True)
    for n in (1, 2):
        FDTD = script.openEMS(EndCriteria=0.01)
        FDTD.SetGaussExcite(25e9, 25e9)
        FDTD.SetBoundaryCond(["PEC"] * 6)
        settings["excite_portnumbers"] = [n]
        script.runSimulation(FDTD=script.setupSimulation(FDTD=FDTD, settings=settings), settings=settings)
    folder = settings["sim_path"]
    assert [result.note for result in openems.results(folder) if result.kind == "fields"] == ["port 1", "port 2"]
    assert not glob.glob(os.path.join(folder, "sub-*", "*.h5"))
