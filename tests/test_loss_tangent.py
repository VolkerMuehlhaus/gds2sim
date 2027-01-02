"""Loss tangent of dielectrics, of the stack and drawn (Type="dielectric"), in Palace, Elmer EM and openEMS models.
gds2palace (tests/test_elmer_loss_tangent.py) and gds2openEMS (tests/test_loss_tangent.py) have more tests, which also
run with gds2sim."""
import json
import os
import re

import pytest

from gds2sim import simulators
from gds2sim import util_stackup_reader as stackup_reader
from gds2sim.core import utilities
from small_model import inputs, openems_inputs

SIO2 = 'Name="SiO2" Type="Dielectric" Permittivity="4.1" DielectricLossTangent="0.0"'
OXIDE_LAYER = 900           # SiO2_above_TM2 of the passi3D stackup, a layer with Type="dielectric"


def build(tmp_path, monkeypatch, name, loss="0.015", more="", drawn=False):
    """The line with a loss tangent for SiO2, built for a simulator. drawn: with an oxide layer above the line"""
    from gds2sim.simulators import elmer_files
    monkeypatch.setattr(elmer_files, "convert_mesh_to_elmer", lambda *args, **kwargs: None)
    original = "SG13G2_FEM_300um_passi3D.xml" if drawn else "SG13G2_FEM_200um.xml"
    with open(utilities.get_stackup_path(original), encoding="utf-8") as f:
        text = f.read()
    assert text.count(SIO2) == 1
    stackup = tmp_path / "lossy.xml"
    stackup.write_text(text.replace(SIO2, SIO2.replace('"0.0"', f'"{loss}"') + more), encoding="utf-8")
    materials, dielectrics, metals = stackup_reader.read_substrate(str(stackup))
    settings = dict(inputs(tmp_path), materials_list=materials, dielectrics_list=dielectrics, metals_list=metals)
    if drawn:
        settings["allpolygons"].add_rectangle(0, -10, 200, 10, OXIDE_LAYER)
    simulator = simulators.get(name)
    return simulator.build(simulator.read(settings))


def elmer_bodies(folder):
    with open(os.path.join(folder, "physics.sif"), encoding="utf-8") as f:
        text = f.read()

    def blocks(kind):
        return [dict(tuple(part.strip() for part in line.split("=", 1)) for line in block.splitlines())
                for block in re.findall(rf"^{kind} \d+\n(.*?)\nEnd", text, re.S | re.M)]
    materials = blocks("Material")
    return {body["Name"].strip('"'): materials[int(body["material"]) - 1] for body in blocks("Body")}


def palace_oxides(folder):
    with open(os.path.join(folder, "config.json"), encoding="utf-8") as f:
        return [m for m in json.load(f)["Domains"]["Materials"] if m["Permittivity"] == 4.1]


@pytest.mark.parametrize("loss", ["0.015", "0.0"])
def test_elmer(tmp_path, monkeypatch, loss):
    """an imaginary permittivity for the oxide only, and only with a loss tangent. The conductivity gives way to it"""
    built = build(tmp_path, monkeypatch, "elmer", loss, more=' Conductivity="0.5"')
    bodies = elmer_bodies(built.folder)
    with_loss = [m for m in bodies.values() if "relative permittivity im" in m]
    oxides = [m for m in bodies.values() if m["name"] == 'string "SiO2"']
    assert oxides and with_loss == (oxides if loss == "0.015" else [])
    for material in with_loss:
        assert float(material["relative permittivity im"]) == pytest.approx(4.1 * 0.015)
        assert float(material["electric conductivity"]) == 0
    assert float(bodies["Substrate"]["electric conductivity"]) > 0
    assert not [m for m in built.messages if "loss tangent" in str(m)]


def test_a_drawn_dielectric_in_elmer(tmp_path, monkeypatch):
    bodies = elmer_bodies(build(tmp_path, monkeypatch, "elmer", drawn=True).folder)
    assert float(bodies["SiO2_above_TM2"]["relative permittivity im"]) == pytest.approx(4.1 * 0.015)


def test_a_drawn_dielectric_in_palace(tmp_path, monkeypatch):
    oxides = palace_oxides(build(tmp_path, monkeypatch, "palace", drawn=True).folder)
    assert [m.get("LossTan") for m in oxides] == [0.015, 0.015]     # the oxide of the stack and the drawn one


@pytest.mark.parametrize("loss", ["0.015", "0.0"])
def test_openems(tmp_path, capsys, loss):
    """the oxide as a material with at most 4 Debye terms (openEMS is slow with more), and no memory estimate, because no such model was measured"""
    pytest.importorskip("openEMS")
    from gds2sim.simulators.openems import estimate
    with open(os.path.join(utilities.get_stackup_dir(), "legacy", "SG13G2_FDTD_300um.xml"), encoding="utf-8") as f:
        text = f.read()
    assert text.count(SIO2) == 1
    stackup = tmp_path / "lossy.xml"
    stackup.write_text(text.replace(SIO2, SIO2.replace('"0.0"', f'"{loss}"')), encoding="utf-8")
    materials, dielectrics, metals = stackup_reader.read_substrate(str(stackup))
    settings = dict(openems_inputs(tmp_path), fstart=0, materials_list=materials, dielectrics_list=dielectrics, metals_list=metals)
    simulator = simulators.get("openems")
    built = simulator.build(simulator.read(settings))
    with open(built.files["model_1"], encoding="utf-8") as f:
        model = f.read()
    lossy = re.findall(r'<DebyeMaterial [^>]*Name="([^"]*)"', model)
    assert "EpsilonDelta_5" not in model
    assert lossy == (["SiO2"] if loss == "0.015" else [])
    assert ("Loss tangent included: SiO2." in capsys.readouterr().out) == bool(lossy)
    assert not [m for m in built.messages if "loss tangent" in str(m)]
    found = estimate.estimate(built.folder, ask=False)
    assert (found.memory_gb is None) == bool(lossy) == (estimate.LOSS_TANGENT in found.notes)


def test_the_capability_says_which_simulators_use_it():
    assert {name: simulators.get(name).capabilities.loss_tangent for name in ("palace", "elmer", "openems")} == {
        "palace": True, "elmer": True, "openems": True}
