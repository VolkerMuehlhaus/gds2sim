"""The parts of create_model(): the same code builds the geometry and mesh for every simulator, and the files for the
solver are written from the list of groups."""
import ast
import inspect
import re

import pytest

from gds2sim.mesh.gmsh import build as setup, model
from gds2sim.simulators import elmer_files as util_elmer
from gds2sim.simulators.elmer_em import files as elmer_em_files
from gds2sim.simulators.elmer_thermal import files as elmer_thermal_files
from gds2sim.simulators.palace import config as palace_config
from small_model import create


def names_in(function):
    return {node.id if isinstance(node, ast.Name) else node.attr
            for node in ast.walk(ast.parse(inspect.getsource(function))) if isinstance(node, (ast.Name, ast.Attribute))}


@pytest.mark.parametrize("function", ["build_geometry", "define_groups", "find_outer_boundary", "set_mesh_sizes",
                                      "generate_mesh", "stop_on_zero_volume_elements", "show_only_conductors",
                                      "build_gmsh_model", "gmsh_window", "calibration_standards"])
def test_geometry_and_mesh_dont_ask_for_the_simulator(function):
    assert not {"simulator", "elmer", "elmer_thermal", "util_elmer"} & names_in(getattr(setup, function))


@pytest.mark.parametrize("function", [palace_config.palace_config, elmer_em_files.write_elmer_em_model,
                                      elmer_thermal_files.write_elmer_thermal_model, elmer_em_files._elmer_em_config,
                                      elmer_thermal_files._elmer_thermal_config, setup.write_port_information])
def test_the_files_for_the_solver_are_written_without_gmsh(function):
    assert "gmsh" not in names_in(function)


@pytest.mark.parametrize("module", [palace_config, elmer_em_files, elmer_thermal_files])
def test_the_modules_that_write_the_files_dont_have_gmsh(module):
    assert not hasattr(module, "gmsh")


@pytest.mark.parametrize("creator, numbers", [("create_palace", None), ("create_elmer", [1, 2, 3])])
def test_groups(tmp_path, monkeypatch, creator, numbers):
    found = []
    define_groups = setup.define_groups
    monkeypatch.setattr(setup, "define_groups", lambda *args: found.append(define_groups(*args)) or found[-1])
    monkeypatch.setattr(util_elmer, "convert_mesh_to_elmer", lambda *args: None)
    create(tmp_path, creator)
    groups = found[0]
    assert {g.role for g in groups.volumes} == {"dielectric"}           # the conductors are hollow
    assert {(g.name, g.layername, g.role) for g in groups.surfaces} == {("TopMetal2_1", "TopMetal2", "conductor"),
                                                                        ("Metal1_1", "Metal1", "conductor")}
    assert [g.name for g in groups.ports] == ["P1", "P2"]
    assert len(groups.outer_boundary["absorbing"].entities) == 6 and groups.outer_boundary["PEC"].entities == []
    assert {"TopMetal2", "Metal1", "P1", "P2"} <= set(groups.edges)
    if numbers:     # ElmerGrid: volumes and surfaces are numbered separately
        assert [g.tag for g in groups.volumes][:3] == numbers == [g.tag for g in groups.surfaces + groups.ports][:3]
    else:
        assert len({g.tag for g in groups.all}) == len(groups.all)


def test_too_many_groups_for_elmergrid(tmp_path, monkeypatch, capsys):
    monkeypatch.setitem(model.ELMERGRID_HIGHEST_GROUP, 2, 3)
    with pytest.raises(SystemExit):
        create(tmp_path, "create_elmer", preview_only=False, refined_cellsize=20)
    assert "ElmerGrid keeps the names of at most 999 volume and 3 surface groups" in capsys.readouterr().out
    assert not list(tmp_path.rglob("*.msh"))


def test_elements_without_volume_stop_the_model(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(setup.util_mesh_repair, "zero_volume_elements",
                        lambda with_nodes=False: [] if with_nodes else [("SiO2", (1.0, 2.0, 3.0))])
    with pytest.raises(SystemExit):
        create(tmp_path, preview_only=False, refined_cellsize=20, refined_cellsize_override=[["Metal1", 30]])
    text = capsys.readouterr().out
    assert "1 mesh element(s) with zero volume (also with Mesh.RandomSeed 2 and 3)" in text
    assert "SiO2: (1.000, 2.000, 3.000)" in text and "Metal1 30" in text
    assert not list(tmp_path.rglob("*.msh"))


def test_the_reason_of_gmsh_is_in_the_message_about_the_airbox(tmp_path, monkeypatch):
    import gmsh
    from gds2sim import simulators
    from gds2sim.core.messages import ModelError
    from small_model import inputs

    def cut(*args, **more):
        raise Exception("Could not cut shapes")
    monkeypatch.setattr(gmsh.model.occ, "cut", cut)
    palace = simulators.get("palace")
    with pytest.raises(ModelError, match="surrounding airbox[^$]*Message of gmsh: Could not cut shapes"):
        palace.build(palace.read(inputs(tmp_path)))


@pytest.mark.parametrize("module", ["gds2sim.core.utilities", "gds2sim.simulators.openems.util_utilities"])
def test_no_folder_for_the_model_next_to_the_script(tmp_path, monkeypatch, capsys, module):
    """the reason is said, and the folder in the temporary folder is there"""
    import importlib
    import os
    import tempfile
    utilities = importlib.import_module(module)
    temp = tmp_path / "temp"
    temp.mkdir()
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(temp))
    (tmp_path / "models").write_text("a file, no folder")
    path = utilities.create_sim_path(str(tmp_path), "line", dirname="models")
    assert os.path.isdir(path) and path.startswith(str(temp))
    said = capsys.readouterr().out
    assert "Could not create simulation data directory" in said and re.search(r"(Errno|WinError) \d+", said)
    with pytest.raises(TypeError):      # a mistake in the script is no missing folder
        utilities.create_sim_path(str(tmp_path), None, dirname="other")
