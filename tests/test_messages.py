"""Errors, warnings and notes: the library raises and collects them, a model script sees them printed as before."""
import pytest

from gds2sim import simulators
from gds2sim.core import messages, ports
from gds2sim.core.layout import gds_reader
from gds2sim.core.messages import ModelError
from gds2sim.scripting import util_simulation_setup

from small_model import inputs


# ----------------------------------------------------------------------------------------------------------- errors

def test_a_wrong_port_raises_in_the_library_and_ends_a_script(capsys):
    wrong = dict(portnumber=3, voltage=1, port_Z0=50, source_layernum=201, target_layername="TopMetal2", direction="z")
    with pytest.raises(ModelError, match="Port 3 definition is invalid") as error:
        ports.simulation_port(**wrong)
    assert error.value.message.setting == "simulation_ports" and capsys.readouterr().out == ""
    with pytest.raises(SystemExit) as stopped:
        util_simulation_setup.simulation_port(**wrong)
    # the lines that gds2palace printed
    assert stopped.value.code == 1 and capsys.readouterr().out.splitlines() == [
        "ERROR: Port 3 definition is invalid, port direction does not match from/to/target layer!",
        "        Valid port configurations:",
        "        direction x, -x- y, -y with target_layername",
        "        direction z, -z with from_layername and to_layername"]


def test_a_port_number_used_twice_raises_in_the_library_and_ends_a_script(capsys):
    good = dict(voltage=1, port_Z0=50, target_layername="TopMetal2", direction="x")
    for module, expected in ((ports, ModelError), (util_simulation_setup, SystemExit)):
        every = module.all_simulation_ports()
        every.add_port(module.simulation_port(portnumber=1, source_layernum=201, **good))
        with pytest.raises(expected):
            every.add_port(module.simulation_port(portnumber=1, source_layernum=202, **good))
        assert every.portcount == 1
    assert capsys.readouterr().out == "ERROR: Port 1 already exists, check for duplicate port definitions!\n"
    # a script's ports are ports for the library
    assert isinstance(every, ports.all_simulation_ports) and isinstance(every.ports[0], ports.simulation_port)


def test_a_missing_layout_file_raises_in_the_library_and_ends_a_script(tmp_path, capsys):
    missing = str(tmp_path / "none.gds")
    with pytest.raises(ModelError, match="GDSII input file not found") as error:
        gds_reader.read_layout(missing, [1])
    assert error.value.message.setting == "GdsFile" and capsys.readouterr().out == ""
    with pytest.raises(SystemExit) as stopped:
        gds_reader.read_gds(missing, [1])
    assert stopped.value.code == 0      # as in gds2palace
    assert capsys.readouterr().out == f"ERROR: GDSII input file not found: {missing}\n"


# ------------------------------------------------------------------------------------------------ warnings and notes

def test_printed_warnings_and_notes_are_collected(capsys):
    with messages.collect() as found:
        messages.tell("Reading the layout")
        messages.tell("WARNING: the start frequency", 5, "is low", setting="fstart")
        with messages.collect() as inner:
            messages.tell("Note: nothing merged\n  on layer 5", layer="Via1")
        messages.tell("[WARNING] Path length limitation")
        messages.tell("Warning: via fill factors")
    messages.tell("Note: after the block")
    assert capsys.readouterr().out == ("Reading the layout\nWARNING: the start frequency 5 is low\nNote: nothing merged\n"
                                       "  on layer 5\n[WARNING] Path length limitation\nWarning: via fill factors\n"
                                       "Note: after the block\n")
    assert [(m.level, m.text, m.setting, m.layer) for m in found] == [
        ("warning", "the start frequency 5 is low", "fstart", None), ("note", "nothing merged\n  on layer 5", None, "Via1"),
        ("warning", "Path length limitation", None, None), ("warning", "via fill factors", None, None)]
    assert [m.text for m in inner] == ["nothing merged\n  on layer 5"]
    assert str(found[0]) == "WARNING: the start frequency 5 is low"


def test_collecting_ends_with_an_error():
    with pytest.raises(ModelError):
        with messages.collect():
            raise ModelError("stop")
    with messages.collect() as found:
        messages.tell("Note: one")
    assert len(found) == 1


def test_a_model_has_the_warnings_of_reading_it(tmp_path, capsys):
    palace = simulators.get("palace")
    model = palace.read(inputs(tmp_path, fpoint=[], fstart=0, fstop=10e9, refined_cellsise=3, amr_tol=1e-3))
    printed = capsys.readouterr().out
    found = {(m.level, m.setting): m.text for m in model.messages}
    assert "refined_cellsise" in next(m.text for m in model.messages if "not a known setting" in m.text)
    assert found[("warning", "fstart")].startswith("Start frequency changed from DC to")
    for message in model.messages:      # a script sees the same lines
        assert str(message).splitlines()[0] in printed
    assert palace.read(inputs(tmp_path)).messages == []
    # what Elmer doesn't use is a note
    notes = [m for m in simulators.get("elmer").read(inputs(tmp_path, amr_tol=1e-3)).messages if m.level == "note"]
    assert any("amr_tol" in m.text for m in notes)


def test_a_built_model_has_the_warnings_of_building_it(tmp_path):
    palace = simulators.get("palace")
    # the absorbing boundary touches the plane: no air on that side
    model = palace.read(inputs(tmp_path, margin=[0, 50, 50, 50], air_around=[0, 50, 50, 50, 50, 50]))
    built = palace.build(model)
    texts = {m.setting: m.text for m in built.messages if m.level == "warning"}
    assert "absorbing boundary at xmin touches" in texts["boundary"] and "Metal1" in texts["boundary"]
    assert palace.build(palace.read(inputs(tmp_path))).messages == []


def test_no_warning_is_only_printed():
    """A warning or note of the library is printed with messages.tell(), so that programs get it too. This also
    finds a print() that came over from gds2palace."""
    import os
    import re
    package = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src", "gds2sim")
    printed = re.compile(r"""\bprint *\(\s*f?['"]\s*(WARNING|Warning|Note:|NOTE|\[WARNING\])""")
    found = []
    # the code of gds2openEMS, as it came (step 5): its warnings are collected when openEMS becomes a simulator class
    not_yet = os.path.join("simulators", "openems")
    for part in ("core", "mesh", "simulators", "scripting"):
        for folder, _, names in os.walk(os.path.join(package, part)):
            if os.path.relpath(folder, package).startswith(not_yet):
                continue
            for name in names:
                if name.endswith(".py"):
                    with open(os.path.join(folder, name), encoding="utf-8") as f:
                        found += [f"{os.path.join(folder, name)}:{number}" for number, line in enumerate(f, 1)
                                  if printed.search(line)]
    assert not found, "use messages.tell() in place of print(): " + ", ".join(found)
