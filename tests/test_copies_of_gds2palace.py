"""Files of gds2palace that must be the same here.

mesh/gmsh/surface_impedance.py and its table (conductor model 'hybrid') were first copied by hand. Since 2026-12-26 they
come with tools/update_from_gds2palace.py like the rest. Two things can go wrong without being seen:
- a fix goes into one copy only (the tables differed for a day in December 2026);
- a merge of from-gds2palace adds a file a second time under its old name, next to the one that moved.

The comparison needs gds2palace next to this repository, or its folder in GDS2PALACE_REPO, on a branch that has the
file. It is skipped without."""
import json
import os

import pytest

from gds2sim.scripting import old_names

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PACKAGE = os.path.join(REPO, "src", "gds2sim")
GDS2PALACE = os.path.join(os.environ.get("GDS2PALACE_REPO") or os.path.join(REPO, os.pardir, "gds2palace_ihp_sg13g2"),
                          "workflow", "gds2palace")
ORIGINAL = os.path.join(GDS2PALACE, "util_surface_impedance.py")
needs_gds2palace = pytest.mark.skipif(not os.path.isfile(ORIGINAL),
                                      reason="needs gds2palace_ihp_sg13g2 with util_surface_impedance.py")


def text_of(path):
    with open(path, encoding="utf-8", newline="") as f:
        return f.read().replace("\r\n", "\n")


def test_no_module_of_gds2palace_is_also_at_its_old_place():
    """a module that moved must not come back under its old name with a merge of from-gds2palace"""
    moved = {old: new for old, new in old_names.PACKAGES["gds2palace"].modules.items() if new != old}
    assert "util_surface_impedance" in moved
    twice = [old for old in moved if os.path.exists(os.path.join(PACKAGE, old + ".py"))]
    assert not twice, f"also in src/gds2sim under the old name: {twice}. Carry the changes over to the new place " \
                      f"and delete these files"
    assert not os.path.exists(os.path.join(PACKAGE, "surface_data")), \
        "src/gds2sim/surface_data came with a merge: the table is in mesh/gmsh/surface_data"


@needs_gds2palace
def test_the_module_for_hybrid_is_the_one_of_gds2palace():
    original = text_of(ORIGINAL).replace("from .util_stackup_reader import", "from ...util_stackup_reader import")
    assert text_of(os.path.join(PACKAGE, "mesh", "gmsh", "surface_impedance.py")) == original, \
        "surface_impedance.py differs from gds2palace's util_surface_impedance.py: fix it there first, then copy"


@needs_gds2palace
def test_the_impedance_table_is_the_one_of_gds2palace():
    name = os.path.join("surface_data", "surface_impedance.json")
    with open(os.path.join(GDS2PALACE, name)) as f:
        original = json.load(f)
    with open(os.path.join(PACKAGE, "mesh", "gmsh", name)) as f:
        assert json.load(f) == original, "the impedance table differs from the one of gds2palace"
