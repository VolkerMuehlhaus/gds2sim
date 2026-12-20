"""The project file, format 2.0: one layout, several analyses (core/project.py)."""
import copy
import json
import os

import pytest

from gds2sim.core import project
from gds2sim.core.messages import ModelError


def em_file(folder, elmer=False):
    """The content of a settings file of setupEM, as its window holds it (absolute paths)."""
    folder = str(folder).replace("\\", "/")
    return {"application": "setupEM", "data_format": "1.0",
            "saved_values": {"GdsFile": folder + "/coil.gds", "SubstrateFile": folder + "/stack/SG13G2.xml",
                             "preprocess_gds": True, "purpose": [0], "fstart": 0.0, "fstop": 50.0,
                             "refined_cellsize": 5.0, "boundary": ["ABC"] * 6, "model_basename": "coil",
                             "sim_path": folder, "cellname": "top", "variable_overrides": {"h_sub": 300.0}},
            "ports": [{"portnumber": 1, "source_layernum": 201, "from_layername": "Metal1",
                       "to_layername": "TopMetal2", "direction": "Z", "port_Z0": 50.0, "voltage": 1.0}],
            "elmer_mode": elmer}


def thermal_file(folder):
    folder = str(folder).replace("\\", "/")
    return {"application": "setupThermal", "data_format": "1.0",
            "saved_values": {"GdsFile": folder + "/coil.gds", "SubstrateFile": folder + "/stack/SG13G2.xml",
                             "purpose": [0, 20], "refined_cellsize": 2.0, "meshsize_max": 100.0,
                             "model_basename": "coil_thermal", "sim_path": folder + "/thermal", "cellname": "top",
                             "variable_overrides": {"h_sub": 300.0}},
            "thermal": [{"type": "heatsource", "source_layernum": 201, "power": 0.1}]}


def two_analyses(folder):
    made = project.from_settings_file(em_file(folder))
    made.take_settings_file(thermal_file(folder))
    return made


# ------------------------------------------------------------------------------------------------ from format 1.0

def test_a_settings_file_becomes_a_project_with_one_analysis(tmp_path):
    data = em_file(tmp_path)
    made = project.from_settings_file(data)
    assert made.names() == ["em"] and made.current == "em"
    analysis = made.analysis()
    assert (analysis.simulator, analysis.physics) == ("palace", "em")
    # the layout once, for all analyses; the rest belongs to the analysis
    assert list(made.layout) == ["GdsFile", "SubstrateFile", "cellname", "variable_overrides"]
    assert not set(made.layout) & set(analysis.settings)
    assert analysis.settings["model_basename"] == "coil" and analysis.settings["purpose"] == [0]
    assert analysis.more == {"ports": data["ports"]}
    # and nothing of the file is shared with the project
    data["ports"][0]["port_Z0"] = 75.0
    data["saved_values"]["variable_overrides"]["h_sub"] = 1.0
    assert analysis.more["ports"][0]["port_Z0"] == 50.0 and made.layout["variable_overrides"] == {"h_sub": 300.0}


@pytest.mark.parametrize("content, simulator", [(em_file("x"), "palace"), (em_file("x", elmer=True), "elmer"),
                                                (thermal_file("x"), "elmer_thermal")])
def test_an_analysis_comes_back_as_the_settings_file_it_was(content, simulator):
    made = project.from_settings_file(content)
    assert made.analysis().simulator == simulator
    back = made.settings_file()
    assert back == content
    # the values in an order that a window can load: the layout first
    assert list(back["saved_values"])[:2] == ["GdsFile", "SubstrateFile"]


def test_the_links_to_a_model_script_stay_with_the_settings_file(tmp_path):
    data = dict(em_file(tmp_path), written_with="coil.py", model_script="coil_fine.py", klayout={"region": [0, 0, 9, 9]})
    analysis = project.from_settings_file(data).analysis()
    # they name files next to that settings file; what another tool keeps there goes along
    assert analysis.more == {"ports": data["ports"], "klayout": {"region": [0, 0, 9, 9]}}


def test_a_second_settings_file_of_the_layout_is_a_second_analysis(tmp_path):
    made = two_analyses(tmp_path)
    assert made.names() == ["em", "thermal"] and made.current == "em"
    assert made.analysis("thermal").simulator == "elmer_thermal"
    assert made.analysis("THERMAL ").more["thermal"][0]["power"] == 0.1      # names ignore case
    assert made.settings_file("em") == em_file(tmp_path) and made.settings_file("thermal") == thermal_file(tmp_path)


def test_taking_a_settings_file_again_updates_the_analysis_and_the_layout(tmp_path):
    made = two_analyses(tmp_path)
    made.analysis("em").more["notes"] = "kept"
    changed = em_file(tmp_path, elmer=True)
    changed["saved_values"].update(fstop=110.0, cellname="core")
    changed["ports"].append(dict(changed["ports"][0], portnumber=2, source_layernum=202))
    made.take_settings_file(changed, "em")
    analysis = made.analysis("em")
    assert analysis.simulator == "elmer" and analysis.settings["fstop"] == 110.0 and len(analysis.more["ports"]) == 2
    assert analysis.more["notes"] == "kept"
    # the layout is the one of all analyses
    assert made.settings_file("thermal")["saved_values"]["cellname"] == "core"
    assert made.names() == ["em", "thermal"]


def test_the_caller_can_name_analysis_and_simulator(tmp_path):
    made = project.from_settings_file(em_file(tmp_path), name="coarse", simulator="openems")
    analysis = made.analysis("coarse")
    assert (analysis.simulator, analysis.physics) == ("openems", "em")
    assert made.settings_file()["elmer_mode"] is False and made.settings_file()["simulator"] == "openems"
    assert project.old_simulator(made.settings_file()) == "openems"
    assert project.old_simulator(dict(em_file(tmp_path), simulator="elmer_thermal")) == "palace", "not of its kind"
    with pytest.raises(ModelError, match="for an EM model, not for the simulator 'elmer_thermal'"):
        made.take_settings_file(em_file(tmp_path), "other", simulator="elmer_thermal")


def test_an_openems_analysis_keeps_its_own_stackup(tmp_path):
    """The stackup files of openEMS are of another kind than the ones of Palace and Elmer."""
    made = two_analyses(tmp_path)
    fdtd = em_file(tmp_path)
    fdtd["saved_values"].update(SubstrateFile=str(tmp_path).replace("\\", "/") + "/stack/SG13G2_FDTD.xml",
                                model_basename="coil_fdtd", cellname="core")
    fdtd["simulator"] = "openems"               # as setupSim writes it: elmer_mode can't name it
    analysis = made.take_settings_file(fdtd, "fdtd")
    assert analysis.simulator == "openems" and analysis.settings["SubstrateFile"].endswith("SG13G2_FDTD.xml")
    assert made.layout["SubstrateFile"].endswith("stack/SG13G2.xml"), "the stackup of the others stays"
    assert made.layout["cellname"] == "core", "the rest of the layout is the one of all"
    back = made.settings_file("fdtd")
    assert back == fdtd and list(back["saved_values"])[:2] == ["GdsFile", "SubstrateFile"]
    assert made.settings_file("em")["saved_values"]["SubstrateFile"].endswith("stack/SG13G2.xml")
    assert "simulator" not in made.settings_file("em"), "files for setupEM stay as they are"

    path = tmp_path / "coil.simproj"
    project.write(made, path)
    content = json.loads(path.read_text(encoding="utf-8"))
    assert content["analyses"][2]["settings"]["SubstrateFile"] == "stack/SG13G2_FDTD.xml"
    assert "SubstrateFile" not in content["analyses"][0]["settings"]
    assert project.read(path) == made

    # the analysis goes to a simulator that shares the stackup: its stackup is the one of the project again
    palace = made.take_settings_file(dict(fdtd, simulator="palace"), "fdtd")
    assert palace.simulator == "palace" and "SubstrateFile" not in palace.settings
    assert made.layout["SubstrateFile"].endswith("SG13G2_FDTD.xml")


def test_what_can_not_be_an_analysis(tmp_path):
    with pytest.raises(ModelError, match="not a settings file of setupEM or setupThermal"):
        project.from_settings_file({"application": "EMStudio", "saved_values": {}})
    with pytest.raises(ModelError, match="split region"):
        project.from_settings_file(dict(em_file(tmp_path), pieces={"pieces": [{"piece": "a"}]}))
    with pytest.raises(ModelError, match="split region"):
        project.from_settings_file(dict(em_file(tmp_path), piece_of="region.simcfg"))


# ------------------------------------------------------------------------------------------------------- the file

def test_a_project_file_is_read_as_it_was_written(tmp_path):
    made = two_analyses(tmp_path)
    made.current = "thermal"
    path = tmp_path / "coil.simproj"
    project.write(made, path)
    again = project.read(path)
    assert again == made and again.current == "thermal"
    assert again.settings_file("em") == em_file(tmp_path)
    content = json.loads(path.read_text(encoding="utf-8"))
    assert list(content) == ["application", "data_format", "layout", "current", "analyses"]
    assert (content["application"], content["data_format"]) == ("setupSim", "2.0")
    assert [list(entry)[:3] for entry in content["analyses"]] == [["name", "simulator", "settings"]] * 2
    assert [entry["simulator"] for entry in content["analyses"]] == ["palace", "elmer_thermal"]
    assert "ports" in content["analyses"][0] and "thermal" in content["analyses"][1]


def test_paths_inside_the_project_folder_are_written_relative(tmp_path):
    made = two_analyses(tmp_path)
    outside = str(tmp_path.parent / "results_elsewhere").replace("\\", "/")
    made.analysis("thermal").settings["sim_path"] = outside
    path = tmp_path / "coil.simproj"
    project.write(made, path)
    content = json.loads(path.read_text(encoding="utf-8"))
    assert content["layout"]["GdsFile"] == "coil.gds" and content["layout"]["SubstrateFile"] == "stack/SG13G2.xml"
    assert content["analyses"][0]["settings"]["sim_path"] == "."
    assert content["analyses"][1]["settings"]["sim_path"] == outside       # not inside: stays as it is

    # the folder moves to another place: the project follows
    moved = tmp_path.parent / (tmp_path.name + "_moved")
    moved.mkdir()
    (moved / "coil.simproj").write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
    again = project.read(moved / "coil.simproj")
    here = str(moved).replace("\\", "/")
    assert again.layout["GdsFile"] == here + "/coil.gds" and again.layout["SubstrateFile"] == here + "/stack/SG13G2.xml"
    assert again.analysis("em").settings["sim_path"] == here
    assert again.analysis("thermal").settings["sim_path"] == outside


def test_a_stackup_named_relative_outside_of_the_folder_stays_relative(tmp_path):
    folder = tmp_path / "coil"
    folder.mkdir()
    made = project.from_settings_file(em_file(folder))
    path = folder / "coil.simproj"
    project.write(made, path)
    content = json.loads(path.read_text(encoding="utf-8"))
    content["layout"]["SubstrateFile"] = "../shared/SG13G2.xml"       # one stackup for several project folders
    path.write_text(json.dumps(content), encoding="utf-8")

    again = project.read(path)
    shared = str(tmp_path / "shared" / "SG13G2.xml").replace("\\", "/")
    assert again.layout["SubstrateFile"] == shared
    project.write(again, path)
    assert json.loads(path.read_text(encoding="utf-8"))["layout"]["SubstrateFile"] == "../shared/SG13G2.xml"
    # another stackup, chosen since, is outside of the folder and not the one that was relative: absolute
    again.layout["SubstrateFile"] = str(tmp_path / "other" / "SG13G2.xml").replace("\\", "/")
    project.write(again, path)
    assert json.loads(path.read_text(encoding="utf-8"))["layout"]["SubstrateFile"] == again.layout["SubstrateFile"]


def test_a_path_of_the_other_operating_system_is_left_as_it_is(tmp_path):
    other = "/home/designer/coil.gds" if os.name == "nt" else "D:/designs/coil.gds"
    made = project.from_settings_file(em_file(tmp_path))
    path = tmp_path / "coil.simproj"
    project.write(made, path)
    content = json.loads(path.read_text(encoding="utf-8"))
    content["layout"]["GdsFile"] = other
    path.write_text(json.dumps(content), encoding="utf-8")
    assert project.read(path).layout["GdsFile"] == other        # not joined with the folder of the file


def test_keys_of_other_tools_are_kept(tmp_path):
    path = tmp_path / "coil.simproj"
    project.write(two_analyses(tmp_path), path)
    content = json.loads(path.read_text(encoding="utf-8"))
    content["klayout_em_export"] = {"region": [0, 0, 100, 80]}
    content["layout"]["top_cell_hash"] = "abc"
    content["analyses"][1]["temperature_for"] = "em"
    content["analyses"][0]["settings"]["a_setting_of_next_year"] = 7
    path.write_text(json.dumps(content), encoding="utf-8")

    again = project.read(path)
    again.analysis("em").settings["fstop"] = 110.0
    project.write(again, path)
    written = json.loads(path.read_text(encoding="utf-8"))
    content["analyses"][0]["settings"]["fstop"] = 110.0
    assert written == content
    assert list(written)[-1] == "klayout_em_export"       # after what gds2sim writes


def test_a_later_format_2_is_read_and_another_format_is_refused(tmp_path):
    path = tmp_path / "coil.simproj"
    content = two_analyses(tmp_path).data(str(tmp_path))
    path.write_text(json.dumps(dict(content, data_format="2.3", links=[["thermal", "em"]])), encoding="utf-8")
    later = project.read(path)
    assert later.names() == ["em", "thermal"] and later.more == {"links": [["thermal", "em"]]}
    project.write(later, path)
    assert json.loads(path.read_text(encoding="utf-8"))["data_format"] == "2.3"    # its keys are still in the file

    path.write_text(json.dumps(dict(content, data_format="3.0")), encoding="utf-8")
    with pytest.raises(ModelError, match=r"coil\.simproj: The project file has the format 3\.0.*too old"):
        project.read(path)


def test_what_is_not_a_project_file(tmp_path):
    path = tmp_path / "coil.simproj"
    with pytest.raises(ModelError, match="can't be read"):
        project.read(path)
    path.write_text("not json", encoding="utf-8")
    with pytest.raises(ModelError, match="can't be read as JSON"):
        project.read(path)
    path.write_text(json.dumps(em_file(tmp_path)), encoding="utf-8")
    with pytest.raises(ModelError, match="not a project file of setupSim"):
        project.read(path)
    assert not project.is_project(em_file(tmp_path)) and project.is_project(two_analyses(tmp_path).data())

    content = two_analyses(tmp_path).data(str(tmp_path))
    for damage, said in ((dict(analyses=[]), "has no analysis"),
                         (dict(analyses="em"), "list of analyses can't be read"),
                         (dict(analyses=[{"name": "em"}]), "analysis 1 of its list can't be read"),
                         (dict(analyses=content["analyses"][:1] * 2), "already has an analysis 'em'")):
        path.write_text(json.dumps(dict(content, **damage)), encoding="utf-8")
        with pytest.raises(ModelError, match=said):
            project.read(path)


# -------------------------------------------------------------------------------------------------- the analyses

def test_analyses_are_added_renamed_and_removed(tmp_path):
    made = two_analyses(tmp_path)
    assert made.free_name("fine") == "fine" and made.free_name("EM") == "EM_2"
    fine = made.add(made.analysis("em").copy(made.free_name("em")))
    assert made.names() == ["em", "thermal", "em_2"]
    fine.settings["refined_cellsize"] = 2.0
    fine.more["ports"][0]["port_Z0"] = 75.0
    assert made.analysis("em").settings["refined_cellsize"] == 5.0       # a copy, not the same lists
    assert made.analysis("em").more["ports"][0]["port_Z0"] == 50.0

    made.rename("em_2", "fine")
    made.rename("fine", "Fine")                 # only the spelling
    with pytest.raises(ModelError, match="already has an analysis 'thermal'"):
        made.rename("Fine", "thermal")
    with pytest.raises(ModelError, match="needs a name"):
        made.rename("Fine", "  ")
    with pytest.raises(ModelError, match="already has an analysis 'EM'"):
        made.add(project.Analysis("EM", "palace"))
    with pytest.raises(ModelError, match="has no analysis 'coarse'. It has: em, thermal, Fine"):
        made.analysis("coarse")

    made.rename("em", "coarse")
    assert made.current == "coarse"             # the open one keeps being the open one
    made.remove("coarse")
    assert made.names() == ["thermal", "Fine"] and made.current == "thermal"
    made.remove("thermal")
    with pytest.raises(ModelError, match="last one can't be removed"):
        made.remove("Fine")


def test_two_analyses_with_one_model_name_are_found(tmp_path):
    made = two_analyses(tmp_path)
    assert made.same_models() == []
    made.add(made.analysis("em").copy("fine"))
    assert made.same_models() == [("em", "fine", "coil")]
    made.analysis("fine").settings["model_basename"] = "coil_fine"
    assert made.same_models() == []
    # the same name in another folder is another model
    made.analysis("fine").settings.update(model_basename="coil", sim_path=str(tmp_path / "fine"))
    assert made.same_models() == []


def test_a_simulator_of_a_later_version_is_kept_but_not_shown(tmp_path):
    path = tmp_path / "coil.simproj"
    content = two_analyses(tmp_path).data(str(tmp_path))
    content["analyses"].append(dict(copy.deepcopy(content["analyses"][0]), name="mom", simulator="some_mom_solver"))
    path.write_text(json.dumps(content), encoding="utf-8")
    made = project.read(path)
    assert made.analysis("mom").physics is None
    with pytest.raises(ModelError, match="simulator 'some_mom_solver', which this version of gds2sim doesn't know"):
        made.settings_file("mom")
    project.write(made, path)
    assert json.loads(path.read_text(encoding="utf-8")) == content


def test_a_project_that_can_not_be_written_leaves_the_file_as_it_was(tmp_path, monkeypatch):
    path = str(tmp_path / "coil.simproj")
    made = two_analyses(tmp_path)
    project.write(made, path)
    before = open(path, "rb").read()
    made.analyses[0].settings["fstop"] = object()       # nothing for JSON
    with pytest.raises(ModelError, match="can't be written"):
        project.write(made, path)
    assert open(path, "rb").read() == before

    made.analyses[0].settings["fstop"] = 60.0

    def full(*names):
        raise OSError(28, "No space left on device")

    with monkeypatch.context() as patch:
        patch.setattr(project.os, "replace", full)
        with pytest.raises(ModelError, match="No space left on device"):
            project.write(made, path)
    assert open(path, "rb").read() == before
    assert [entry.name for entry in tmp_path.iterdir()] == ["coil.simproj"]
    project.write(made, path)
    assert project.read(path).analyses[0].settings["fstop"] == 60.0


# ------------------------------------------------------------ the settings file that an analysis came from

def exports(folder):
    """What klayout_em_export writes: an EM and a thermal export are two GDSII files."""
    em, thermal = em_file(folder), thermal_file(folder)
    em["saved_values"].update(GdsFile=str(folder).replace("\\", "/") + "/coil_em.gds")
    thermal["saved_values"].update(GdsFile=str(folder).replace("\\", "/") + "/coil_thermal.gds", cellname="top_thermal")
    return em, thermal


def test_an_analysis_with_its_own_layout_leaves_the_others_alone(tmp_path):
    em, thermal = exports(tmp_path)
    made = project.from_settings_file(em)
    added = made.take_settings_file(thermal, own_layout=True)
    assert made.settings_file("em") == em and made.settings_file("thermal") == thermal
    assert added.own_layout.endswith("coil_thermal.gds") and made.analysis("em").own_layout is None
    assert added.settings["cellname"] == "top_thermal"
    assert "SubstrateFile" not in added.settings and "variable_overrides" not in added.settings, "shared: the same"

    # the tabs go back into the project: its own stays its own
    thermal["saved_values"].update(cellname="top", refined_cellsize=1.0)
    made.take_settings_file(thermal, "thermal")
    assert made.settings_file("em") == em and made.settings_file("thermal") == thermal
    # a stackup that is shared is still the one of all
    thermal["saved_values"]["SubstrateFile"] = em["saved_values"]["SubstrateFile"].replace("SG13G2", "other")
    made.take_settings_file(thermal, "thermal")
    assert made.settings_file("em")["saved_values"]["SubstrateFile"].endswith("other.xml")

    path = tmp_path / "coil.simproj"
    project.write(made, path)
    content = json.loads(path.read_text(encoding="utf-8"))
    assert content["layout"]["GdsFile"] == "coil_em.gds"
    assert content["analyses"][1]["settings"]["GdsFile"] == "coil_thermal.gds"
    assert project.read(path) == made

    # the file of the project chosen for it: one layout again
    thermal["saved_values"]["GdsFile"] = em["saved_values"]["GdsFile"]
    assert made.take_settings_file(thermal, "thermal").own_layout is None


def test_a_cell_of_its_own_in_the_shared_file_stays_its_own(tmp_path):
    made = project.from_settings_file(em_file(tmp_path))
    other = em_file(tmp_path)
    other["saved_values"].update(cellname="core", variable_overrides={})
    for _ in range(2):
        made.take_settings_file(other, "core", own_layout=True)
        assert made.settings_file("em") == em_file(tmp_path) and made.settings_file("core") == other


def test_the_first_settings_file_gives_the_layout_of_the_project(tmp_path):
    made = project.Project()
    made.take_settings_file(em_file(tmp_path), own_layout=True)
    assert made == project.from_settings_file(em_file(tmp_path))


def test_an_analysis_remembers_its_settings_file(tmp_path):
    em = dict(em_file(tmp_path), project="old.simproj")
    made = project.from_settings_file(em)
    analysis = made.analysis()
    assert "project" not in analysis.more and analysis.export is None
    analysis.export, analysis.export_state = str(tmp_path / "coil.simcfg").replace("\\", "/"), project.export_state(em)
    assert analysis.copy("fine").export == analysis.export

    path = tmp_path / "coil.simproj"
    project.write(made, path)
    entry = json.loads(path.read_text(encoding="utf-8"))["analyses"][0]
    assert entry["export"] == {"file": "coil.simcfg", "state": project.export_state(em)}
    assert project.read(path) == made
    assert "export" not in made.settings_file()


def test_the_state_of_an_export_is_its_ports_and_layout(tmp_path):
    em, thermal = em_file(tmp_path), thermal_file(tmp_path)
    state = project.export_state(em)
    other = copy.deepcopy(em)
    other["saved_values"].update(fstop=1.0, refined_cellsize=1.0)
    other.update(project="x.simproj", model_script="x.py", elmer_mode=True)
    assert project.export_state(json.loads(json.dumps(other))) == state, "the other settings and the links"
    other["ports"] = []
    assert project.export_state(other) != state
    other = copy.deepcopy(thermal)
    other["thermal"][0]["power"] = 0.2
    assert project.export_state(other) != project.export_state(thermal)
