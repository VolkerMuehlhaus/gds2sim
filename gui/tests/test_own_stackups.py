# The stackups that come with setupSim: new models get the stackups for all simulators (or the ones for MoM 2.5D with
# MIM capacitors), the older ones are in
# data/legacy, and a saved project or script that names one in setupEM's or setupSim's data folder finds it there.

import json
import os

import pytest

from setupsim.config_update import LEGACY_STACKUP_DIR, STACKUP_DIR, own_stackup_path
from setupsim.setup_common import resolve_missing_file_paths
from gds2sim.palace import stackup_reader

FOR_ALL = ["SG13G2_FEM_FDTD_300um.xml", "SG13G2_FEM_FDTD_300um_passi3D.xml", "SG13G2_FEM_FDTD_300um_passicut.xml",
           "SG13CMOS5L_FEM_FDTD_300um.xml", "IntM4TM2_FEM_FDTD_300um.xml"]
FOR_MOM = ["SG13G2_MoM_300um.xml", "IntM4TM2_MoM_300um.xml"]
# those of setupSim before the stackups for all simulators, and those of earlier setupEM versions (data/previous there)
FEM_300UM = ["IntM4TM2_FEM_300um.xml", "SG13CMOS5L_300um.xml", "SG13G2_FEM_300um.xml", "SG13G2_FEM_300um_passi3D.xml"]
PREVIOUS = ["IntM4TM2_FEM_250um.xml", "SG13CMOS5L_200um.xml", "SG13G2_100um.xml", "SG13G2_200um.xml",
            "SG13G2_FEM_200um.xml", "SG13G2_FEM_200um_passi3D.xml", "SG13G2_nosub.xml"]
LEGACY = FEM_300UM + PREVIOUS


def test_no_legacy_stackup_is_offered():
    assert sorted(f for f in os.listdir(STACKUP_DIR) if f.endswith(".xml")) == sorted(FOR_ALL + FOR_MOM)
    assert sorted(os.listdir(LEGACY_STACKUP_DIR)) == sorted(LEGACY)


@pytest.mark.parametrize("name", FOR_ALL + FOR_MOM)
def test_the_stackups_are_those_of_the_library(name):
    from gds2sim.core import utilities
    with open(os.path.join(STACKUP_DIR, name), "rb") as mine, open(utilities.get_stackup_path(name), "rb") as library:
        assert mine.read() == library.read()


@pytest.mark.parametrize("name", LEGACY)
def test_project_with_a_legacy_stackup(tmp_path, name):
    """The path setupEM or setupSim stored before the update, in this installation, on Windows and on Linux"""
    (tmp_path / name).write_text("<a changed copy next to the project>")
    for folder in (STACKUP_DIR, r"C:\venv\Lib\site-packages\setupEM\data",
                   r"C:\venv\Lib\site-packages\setupEM\data\previous",
                   "/home/me/venv/lib/python3.12/site-packages/setupEM/data",
                   "/home/me/venv/lib/python3.12/site-packages/setupsim/data"):
        values = {"SubstrateFile": folder + "/" + name}
        messages = resolve_missing_file_paths(values, str(tmp_path))
        assert os.path.samefile(values["SubstrateFile"], os.path.join(LEGACY_STACKUP_DIR, name))
        assert len(messages) == 1 and name in messages[0] and "legacy stackup" in messages[0]
        assert "_FEM_FDTD_300um" in messages[0]       # names the stackup for new models
    assert stackup_reader.read_substrate(values["SubstrateFile"])[0]
    assert resolve_missing_file_paths(values, str(tmp_path)) == []      # saved again: found at once


def test_other_files_of_that_name_are_not_replaced(tmp_path):
    """SG13G2_200um.xml from any other folder can be the user's changed copy"""
    for path in ("D:/my_stackups/SG13G2_200um.xml", "SG13G2_200um.xml", "", None,
                 "C:/venv/Lib/site-packages/setupEM/data/mine.xml"):
        assert own_stackup_path(path) is None
    values = {"SubstrateFile": "D:/my_stackups/SG13G2_200um.xml"}
    assert resolve_missing_file_paths(values, str(tmp_path)) == []
    assert values["SubstrateFile"] == "D:/my_stackups/SG13G2_200um.xml"


def test_current_stackup_of_another_installation():
    path = own_stackup_path("C:/venv/Lib/site-packages/setupsim/data/SG13G2_FEM_FDTD_300um.xml")
    assert os.path.samefile(path, os.path.join(STACKUP_DIR, "SG13G2_FEM_FDTD_300um.xml"))


def test_legacy_stackup_of_the_library(tmp_path):
    """a model that names an old stackup of the gds2sim package, also one for openEMS"""
    for name in ("SG13G2_FEM_300um.xml", "SG13G2_FDTD_300um.xml"):
        values = {"SubstrateFile": "C:/venv/Lib/site-packages/gds2sim/XML_stackups/" + name}
        messages = resolve_missing_file_paths(values, str(tmp_path))
        assert os.path.basename(values["SubstrateFile"]) == name and os.path.isfile(values["SubstrateFile"])
        assert len(messages) == 1 and "legacy stackup" in messages[0]


def test_200um_by_override_is_the_previous_stackup():
    """total_thickness and air_thickness 200 in the 300 um file: the heights of the 200 um file"""
    def heights(path, **overrides):
        _, dielectrics, metals = stackup_reader.read_substrate(path, variable_overrides=overrides)
        return [(x.name, round(x.zmin, 4), round(x.zmax, 4)) for x in dielectrics.dielectrics + metals.metals]
    for end in ("", "_passi3D"):
        assert heights(os.path.join(LEGACY_STACKUP_DIR, f"SG13G2_FEM_300um{end}.xml"), total_thickness=200,
                       air_thickness=200) == heights(os.path.join(LEGACY_STACKUP_DIR, f"SG13G2_FEM_200um{end}.xml"))


def test_set_of_pieces_finds_it(tmp_path):
    from test_piece_set import make_stacked_set
    from setupsim.piece_set import PieceSet
    path = make_stacked_set(tmp_path)
    file = tmp_path / "assembly_split_pieces" / "U1.simcfg"
    data = json.loads(file.read_text())
    data["saved_values"]["SubstrateFile"] = "/old/setupEM/data/IntM4TM2_FEM_250um.xml"
    file.write_text(json.dumps(data))
    s = PieceSet(path)
    assert os.path.samefile(s.effective_values(s.rows()[1])["SubstrateFile"],
                            os.path.join(LEGACY_STACKUP_DIR, "IntM4TM2_FEM_250um.xml"))
