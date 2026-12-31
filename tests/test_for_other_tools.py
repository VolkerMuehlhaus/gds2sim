"""What other programs read: the simulators and their settings as JSON, see doc/FOR_OTHER_TOOLS.md."""
import dataclasses
import json
import os
import re
import subprocess
import sys

import pytest

import gds2sim
from gds2sim import simulators
from gds2sim.core import settings as util_settings

DOCUMENT = os.path.join(os.path.dirname(__file__), "..", "doc", "FOR_OTHER_TOOLS.md")
HEAD = {"format": 1, "gds2sim": gds2sim.__version__}


def asked(*command):
    """The output of a command as a program gets it, on a computer without gmsh and openEMS"""
    code = ("import runpy, sys; sys.modules.update(gmsh=None, CSXCAD=None, openEMS=None); sys.argv = sys.argv[1:]\n"
            "runpy.run_module(sys.argv[0], run_name='__main__', alter_sys=True)")
    done = subprocess.run([sys.executable, "-W", "error", "-c", code, *command], capture_output=True, timeout=60)
    assert done.returncode == 0 and not done.stderr, done.stderr

    def refuse(name):
        raise AssertionError(f"{name} is no JSON, other programs can't read it")

    return json.loads(done.stdout.decode("ascii"), parse_constant=refuse)


def test_the_simulators():
    data = asked("gds2sim.simulators", "--json")
    assert {key: data[key] for key in HEAD} == HEAD and data == json.loads(json.dumps(simulators.as_data()))
    assert [entry["name"] for entry in data["simulators"]] == ["palace", "elmer", "elmer_thermal", "openems"], \
        "without the experimental ones"
    by_name = {entry["name"]: entry for entry in data["simulators"]}
    assert by_name["palace"]["capabilities"]["port_walls"] is True
    assert by_name["openems"]["capabilities"]["open_boundaries"] == ["MUR", "PML_8"]
    assert by_name["openems"]["script_function"] == "create_openems"


@pytest.mark.parametrize("name", simulators.names())
def test_the_settings(name):
    data = asked("gds2sim.core.settings", name, "--json")
    assert {key: data[key] for key in HEAD} == HEAD and data["simulator"] == name
    assert [entry["key"] for entry in data["settings"]] == list(util_settings.describe(name))
    # only what the document says
    for entry in data["settings"]:
        assert entry["type"] in ("float", "int", "bool", "text", "list", "dict"), entry["key"]
        assert entry["level"] in ("basic", "advanced", "expert") and entry["per_side"] in (0, 4, 6)
        assert (entry["unit"], entry["gui_unit"]) in (("", ""), ("Hz", "GHz"), ("drawing units", "µm"), ("dB", "dB"),
                                                      ("m", ""), ("°C", "°C")), entry["key"]


def test_the_list_for_people(capsys):
    from gds2sim.simulators import __main__ as command
    command.main([])
    text = capsys.readouterr().out
    assert "palace: AWS Palace\n  ports: yes\n" in text and "open boundaries: MUR, PML_8" in text


def test_the_document_has_every_field():
    with open(DOCUMENT, encoding="utf-8") as f:
        text = f.read()
    text, files = text.split("\n## Settings files and model scripts\n")       # the rest is not about the JSON data
    assert "`simulator`" in files
    named = {name for row in re.findall(r"^\| ((?:`\w+`(?:, )?)+) \|", text, re.M) for name in re.findall(r"`(\w+)`", row)}
    fields = {field.name for kind in (util_settings.Setting, simulators.Capabilities) for field in dataclasses.fields(kind)}
    fields |= set(simulators.as_data()["simulators"][0]) | {"format", "gds2sim"}
    assert named == fields
