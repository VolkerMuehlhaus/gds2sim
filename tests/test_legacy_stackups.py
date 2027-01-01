"""The stackup folder holds the stackups for all simulators and those for MoM 2.5D; the older ones are in XML_stackups/legacy, still found by
name, with a note that names the stackups for new models."""
import os

import pytest

from gds2sim.core import messages, utilities
from gds2sim.scripting import settings_file

LEGACY_FEM = ["IntM4TM2_FEM_300um.xml", "SG13CMOS5L_300um.xml", "SG13G2_FEM_200um.xml",
              "SG13G2_FEM_200um_passi3D.xml", "SG13G2_FEM_300um.xml", "SG13G2_FEM_300um_passi3D.xml"]
LEGACY_FDTD = ["SG13CMOS5L_FDTD_300um.xml", "SG13G2_FDTD_300um.xml", "SG13G2_FDTD_300um_passicut.xml"]


def test_no_legacy_stackup_in_the_main_folder():
    found = [name for name in os.listdir(utilities.get_stackup_dir()) if name.endswith(".xml")]
    for_mom = [name for name in found if not utilities.for_all_simulators(name)]
    assert len(found) > len(for_mom) and sorted(for_mom) == ["IntM4TM2_MoM_300um.xml", "SG13G2_MoM_300um.xml"]
    legacy = sorted(name for name in os.listdir(utilities.get_legacy_stackup_dir()) if name.endswith(".xml"))
    assert legacy == sorted(LEGACY_FEM + LEGACY_FDTD)


@pytest.mark.parametrize("name, replacement", [
    ("SG13G2_FEM_200um.xml", "SG13G2_FEM_FDTD_300um.xml"),
    ("SG13G2_FEM_300um_passi3D.xml", "SG13G2_FEM_FDTD_300um_passi3D.xml"),
    ("SG13G2_FDTD_300um_passicut.xml", "SG13G2_FEM_FDTD_300um_passicut.xml"),
    ("SG13CMOS5L_FDTD_300um.xml", "SG13CMOS5L_FEM_FDTD_300um.xml"),
    ("IntM4TM2_FEM_300um.xml", "IntM4TM2_FEM_FDTD_300um.xml"),
    ("pcb_stackup.xml", None)])
def test_unified_replacement(name, replacement):
    assert utilities.unified_replacement(name) == replacement
    if replacement:
        assert os.path.isfile(os.path.join(utilities.get_stackup_dir(), replacement))


@pytest.mark.parametrize("name", LEGACY_FEM)
def test_a_legacy_stackup_is_found_with_a_note(name):
    with messages.collect() as found:
        path = utilities.get_stackup_path(name)
    assert os.path.dirname(path) == utilities.get_legacy_stackup_dir()
    assert len(found) == 1 and "legacy stackup" in found[0].text
    assert utilities.unified_replacement(name) in found[0].text


@pytest.mark.parametrize("name, mom", [
    ("SG13G2_FEM_200um.xml", "SG13G2_MoM_300um.xml"), ("SG13G2_FEM_300um_passi3D.xml", "SG13G2_MoM_300um.xml"),
    ("IntM4TM2_FEM_300um.xml", "IntM4TM2_MoM_300um.xml"), ("SG13CMOS5L_FDTD_300um.xml", None),
    ("pcb_stackup.xml", None)])
def test_the_note_names_the_stackup_for_mom(name, mom):
    """A model for MoM 2.5D has a stackup of its own: the note must not send it to the other one only."""
    assert utilities.mom_replacement(name) == mom
    for text in (utilities.legacy_stackup_note(name), settings_file.legacy_stackup_message(name, name)):
        assert (mom in text and "for all simulators" not in text) if mom else "MoM" not in text
        assert (utilities.unified_replacement(name) or "legacy stackup") in text
    if mom:
        assert os.path.isfile(os.path.join(utilities.get_stackup_dir(), mom))


def test_a_stackup_for_all_simulators_comes_without_a_note():
    with messages.collect() as found:
        path = utilities.get_stackup_path("SG13G2_FEM_FDTD_300um.xml")
    assert os.path.dirname(path) == utilities.get_stackup_dir() and not found


def test_legacy_stackups_only_for_their_kind_of_simulator():
    with pytest.raises(FileNotFoundError, match="legacy: SG13G2_FEM_300um.xml"):
        utilities.get_stackup_path("SG13G2_FDTD_300um.xml")
    with messages.collect():
        assert utilities.stackup_path("SG13G2_FDTD_300um.xml", fdtd=True).endswith("SG13G2_FDTD_300um.xml")
    with pytest.raises(FileNotFoundError):
        utilities.stackup_path("SG13G2_FEM_300um.xml", fdtd=True)
