########################################################################
#
# Copyright 2025-2026 Volker Muehlhaus and IHP PDK Authors
#
# Licensed under the GNU General Public License, Version 3.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#    https://www.gnu.org/licenses/gpl-3.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
########################################################################

"""The tools of the server, as plain functions that return data.

Each one only calls the library gds2sim, as setupSim does: there is no knowledge of models here. The docstring of
a function is what the assistant reads about the tool. TOOLS at the end is the table that the server offers.

No tool has a simulator in its name: where a tool needs one, it is an argument, or the model says it.
"""

import dataclasses
import json
import os
import subprocess
import sys
import tempfile
import time

from gds2sim import __file__ as library_file
from gds2sim import __version__ as library_version
from gds2sim import run, simulators
from gds2sim.core import messages as library_messages
from gds2sim.core import settings as settings_description
from gds2sim.core import stackup_summary
from gds2sim.core.layout import inspect as layout_inspect
from gds2sim.core.messages import ModelError
from gds2sim import results as library_results
from gds2sim.results import circuit as result_circuit
from gds2sim.results import numbers as result_numbers
from gds2sim.results import figures as result_figures
from gds2sim.results import networks as result_networks
from gds2sim.run import RunError
from gds2sim.scripting import build_script
from gds2sim.scripting import settings_file as library_settings_file

from . import __version__

LIBRARY_FOLDER = os.path.dirname(os.path.dirname(os.path.abspath(library_file)))    # where the package gds2sim is
LOG_LINES = 30          # of the end of a log, in simulation_status
READ_TIMEOUT = 600      # seconds for a model script to read its layout
SETUPSIM_START = 3      # seconds after which setupSim counts as started
VIEWER_START = 120      # seconds that the field viewer has to show its window: it reads the result first
LONGEST_WAIT = 300      # seconds that build_status and simulation_status wait at most
LOOK_AGAIN = 2          # seconds between two looks while they wait
GOING = ("waiting", "running")
PICTURE_TIMEOUT = 600   # seconds for a picture of fields
VIEWS = ("X+", "X-", "Y+", "Y-", "Z+", "Z-", "ISO")
GUIDE = "gds2sim://agents-guide"       # the resource with the guide for assistants


class ToolProblem (Exception):
    """What a tool can't do, as a message for the assistant: a missing file, a model that can't be read, a busy
    target. The server passes on its text."""


def _message(message):
    return dataclasses.asdict(message)


def _folder(model_folder):
    folder = os.path.abspath(os.path.expanduser(model_folder))
    if not os.path.isdir(folder):
        raise ToolProblem(f"{folder} is not a folder.")
    return folder


def _plan(folder):
    """The run plan that building a model left in its folder."""
    try:
        plan = run.read_plan(folder)
    except (OSError, ValueError, RunError) as error:
        raise ToolProblem(f"{folder} has no model that can be solved: {error}") from None
    if not plan:
        raise ToolProblem(f"{folder} has no run plan: build the model first.")
    return plan


def _simulator_of(folder):
    plan = _plan(folder)
    if not plan.simulator:
        raise ToolProblem(f"The run plan in {folder} doesn't name its simulator.")
    return simulators.get(plan.simulator), plan


def _target(name):
    try:
        return run.get_target(name)
    except RunError as error:
        raise ToolProblem(str(error)) from None


# ------------------------------------------------------------------------------------------------ what there is

def list_simulators() -> dict:
    """The simulators of gds2sim (Palace, Elmer EM, Elmer thermal, openEMS): what each one supports, and what is
    missing on this computer to build or to solve its models. Also the versions of this server and of gds2sim.

    Use it to propose a simulator: by what a simulator supports and where it can run, never by a ranking of
    accuracy. The designer decides."""
    data = simulators.as_data()
    for entry in data["simulators"]:
        simulator = simulators.get(entry["name"])
        entry["mesh_kind"] = simulator.mesh_kind
        entry["programs"] = list(simulator.programs)
        entry["missing_here"] = [_message(message) for message in simulator.installed()]
    data["versions"] = {"gds2sim_mcp": __version__, "gds2sim": library_version,
                        "python": ".".join(str(part) for part in sys.version_info[:3])}
    return data


def describe_settings(simulator: str) -> dict:
    """All settings of a model for one simulator: name, type, default, unit, allowed values, limits, and what the
    setting does. simulator: palace, elmer, elmer_thermal or openems."""
    if simulator not in settings_description.SIMULATORS:
        raise ToolProblem(f"There is no simulator {simulator!r}: use one of {', '.join(settings_description.SIMULATORS)}.")
    return settings_description.for_programs(simulator)


# ---------------------------------------------------------------------------------------------- a model script

def _script_of(path):
    """The model script of a settings file, written as Create Model of setupSim writes it: what
    gds2sim.scripting.settings_file did. A settings file is data, so this needs no process of its own."""
    try:
        return library_settings_file.report(path)
    except ModelError as error:
        raise ToolProblem(error.message.text) from None


def _read_script(model_script, settings):
    """The report of gds2sim.scripting.read_script, from a process of its own: a script is code. With
    "settings_file" if model_script is a settings file."""
    script = os.path.abspath(os.path.expanduser(model_script))
    if not os.path.isfile(script):
        raise ToolProblem(f"{script} is not a file.")
    from_file = None
    if library_settings_file.is_settings_file(script):
        from_file = _script_of(script)
        script = from_file["script"]
    command = [sys.executable, "-m", "gds2sim.scripting.read_script", script, "--json"]
    for key, value in (settings or {}).items():
        command += ["--set", f"{key}={value!r}"]
    # no window, and the library that this server works with, wherever the script is
    environment = dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONIOENCODING="utf-8")
    environment["PYTHONPATH"] = os.pathsep.join(
        [LIBRARY_FOLDER] + [part for part in os.environ.get("PYTHONPATH", "").split(os.pathsep) if part])
    try:
        done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=READ_TIMEOUT, env=environment, cwd=os.path.dirname(script),
                              stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        raise ToolProblem(f"Reading {script} took more than {READ_TIMEOUT} s.") from None
    start = done.stdout.find("{")
    try:
        data = json.loads(done.stdout[start:]) if start >= 0 else None
    except ValueError:
        data = None
    if not isinstance(data, dict):
        raise ToolProblem(f"{os.path.basename(script)} could not be read:\n{(done.stderr or done.stdout)[-2000:]}")
    if "error" in data:
        raise ToolProblem(data["error"] + ("\n" + data["output"][-1500:] if data.get("output") else ""))
    data["settings_file"] = from_file
    return data


def check_model(model_script: str, settings: dict | None = None) -> dict:
    """Read a model and say what is wrong with it, without building it: errors, warnings and notes, each with the
    setting or layer it belongs to. With an error, the model can't be built.

    model_script: a model script, or a settings file of setupSim (.simcfg, .tsimcfg). The same holds for
    suggest_mesh_size and build_model.
    A script runs up to the place where it would build its first model (create_palace(), create_elmer(),
    create_elmer_thermal(), create_openems()). Nothing is meshed or solved.
    For a settings file, its model script is written first, where Create Model of setupSim writes it, and
    settings_file in the result says what was done. state 'kept': the script was changed after it was written from
    the settings file, so the script is the model and was not replaced; tell the designer. start_values: settings
    that the file doesn't have and that got the start values of setupSim; name them to the designer, and ask for
    the frequency range if fstart or fstop is among them.
    settings: other values for some settings, to try them without changing the script."""
    data = _read_script(model_script, settings)
    return {key: data.get(key) for key in ("script", "simulator", "simulator_label", "model", "messages", "errors",
                                           "settings_file")}


def suggest_mesh_size(model_script: str, settings: dict | None = None) -> dict:
    """A value for refined_cellsize of the model of a model script or settings file, with its reasons: what was measured in the
    layout, and the study that the values come from. The rule is the one of the simulator of the script: the same
    mesh size doesn't give the same accuracy in every simulator.

    values: 'accurate' for final numbers, 'quick' for design work. Propose these, never a larger one, unless the
    designer asks for it. by_layer: a cheaper way to the same. An empty values means that no study gives a value
    for this simulator or model: say so, pass on basis and notes, and don't make up a number."""
    data = _read_script(model_script, settings)
    return {"script": data["script"], "simulator": data["simulator"], "simulator_label": data["simulator_label"],
            "refined_cellsize_now": (data.get("model") or {}).get("refined_cellsize"), **(data["mesh_size"] or {}),
            "settings_file": data["settings_file"]}


def change_settings(settings_file: str, settings: dict | None = None, simulator: str = "") -> dict:
    """Write other values for some settings into a settings file of setupSim (.simcfg, .tsimcfg), or choose another
    simulator for its model. Only what the designer agreed to: the file is their model, and setupSim opens it.

    settings: {name: value}, with the names, units and limits of describe_settings (frequencies in Hz). null takes
    a setting out of the file. Every value is checked first: with one that can't be used, nothing is written.
    simulator: palace, elmer or openems for an EM model. The settings of the simulator before stay in the file.

    The model script is not written here: check_model, suggest_mesh_size and build_model write it from the changed
    file. Run check_model afterwards. A model whose script was changed by hand is refused: change the script then.

    Returns changed: {name: {"before": ..., "now": ...}}, null for a setting that is not in the file."""
    path = os.path.abspath(os.path.expanduser(settings_file))
    if not os.path.isfile(path):
        raise ToolProblem(f"{path} is not a file.")
    try:
        done = library_settings_file.change(path, settings, simulator or None)
    except ModelError as error:
        raise ToolProblem(error.message.text) from None
    return {"settings_file": done.path, "simulator": done.simulator.name, "simulator_label": done.simulator.label,
            "changed": {key: {"before": before, "now": now} for key, (before, now) in done.changes.items()}}


def build_model(model_script: str, settings: dict | None = None) -> dict:
    """Build the model of a model script or settings file: the mesh, the input files of the solver and the run plan. Nothing is
    solved, and no window opens. The script is checked first, as check_model does: with an error, nothing is built.

    Building can take minutes. It starts as a process of its own that goes on when this server ends, and this tool
    returns at once: build_status follows it. Built is the first model of the script; what the script does after
    it doesn't happen.
    settings: other values for some settings, e.g. {"refined_cellsize": 2.0}. They are not written into the script.

    Returns model_folder: the folder to pass to build_status, and to estimate_model, check_target and
    submit_simulation when the build has finished."""
    data = _read_script(model_script, settings)
    if data["errors"]:
        wrong = [message["text"] for message in data["messages"] if message["level"] == library_messages.ERROR]
        raise ToolProblem("The model has errors and was not built:\n" + "\n".join(wrong))
    folder = data["model"]["folder"]
    try:
        job = build_script.start(data["script"], folder, settings)
    except RunError as error:
        raise ToolProblem(str(error)) from None
    return {"model_folder": folder, "script": data["script"], "simulator": data["simulator"],
            "state": job.status()["state"], "settings_file": data["settings_file"],
            "messages": [message for message in data["messages"] if message["level"] != library_messages.NOTE]}


# ---------------------------------------------------------------------------------------------- stackups

def list_stackups() -> dict:
    """The stackup files that ship with gds2sim, each for all simulators, with path and description. A designer
    can have their own file too."""
    return {"stackups": stackup_summary.shipped()}


def describe_stackup(stackup_file: str, variables: dict | None = None) -> dict:
    """What a stackup file holds: the layers with GDS layer, material and heights, the dielectrics, the
    materials, the variables with their allowed values, and GDS layers that are free for ports. Use this for
    every question about a stackup; never work out heights from the XML file yourself.

    stackup_file: the XML file, e.g. `stackup` of check_model, or a path of list_stackups.
    variables: {name: value} for variables of the file, as the setting variable_overrides of a model; the
    heights are those for these values.
    Heights (zmin, zmax) and thicknesses are in the unit of the stackup, um for the files that ship with
    gds2sim, from the bottom of the stack."""
    path = os.path.abspath(os.path.expanduser(stackup_file))
    if not os.path.isfile(path):
        raise ToolProblem(f"{path} is not a file.")
    try:
        return stackup_summary.describe(path, variables)
    except ModelError as error:
        raise ToolProblem(error.message.text) from None


def show_stackup(stackup_file: str) -> dict:
    """Open a stackup file in the Stackup Editor of setupSim, a window on the screen of the computer where this
    server runs, with a drawing of the cross-section. When the designer wants to see or change the stackup. You
    don't see the window; for the numbers use describe_stackup."""
    path = os.path.abspath(os.path.expanduser(stackup_file))
    if not os.path.isfile(path):
        raise ToolProblem(f"{path} is not a file.")
    command = _viewer_command("stackupEditor")
    _needs_a_screen()
    _open_window(command + [path], os.path.dirname(path), "The Stackup Editor")
    return {"opened": path, "in": "the Stackup Editor of setupSim, on the screen of this computer"}


# ------------------------------------------------------------------------------------- a model from a layout

def inspect_layout(layout_file: str, stackup_file: str = "", cellname: str = "") -> dict:
    """What a GDSII layout holds: the cell, the extent, and per layer the number of shapes, the extent, the
    smallest side and gap. With stackup_file, each layer says what the stackup reads it as (stackup_role), and
    which layers of the stackup have no shapes.

    port_shapes: the shapes on layers 201 to 299 that the stackup doesn't use, one by one with their extent
    (bbox: xmin, ymin, xmax, ymax). Ports and heat sources are made from such shapes: a line or a rectangle
    where the port is. A layout without them has no ports yet: the designer draws them in their layout
    tool, or exports the model from KLayout with the plug-in klayout_em_export.
    Coordinates are in the unit of the file (unit_m; 1e-06: um)."""
    try:
        return layout_inspect.describe(os.path.abspath(os.path.expanduser(layout_file)),
                                       os.path.abspath(os.path.expanduser(stackup_file)) if stackup_file else "",
                                       cellname)
    except ModelError as error:
        raise ToolProblem(error.message.text) from None


def add_ports(layout_file: str, shapes: list[dict], output_file: str = "", stackup_file: str = "",
              cellname: str = "") -> dict:
    """Draw the shapes of ports into a copy of a layout that has none (inspect_layout: no port_shapes). The
    layout itself is never changed. Only where the designer has no layout tool for it: with KLayout, they draw
    the ports there.

    Ask the designer where each port is and between which two layers, or on which layer; never choose a place
    yourself. Use the extents of the layers from inspect_layout to turn their answer into coordinates, and
    say the coordinates before you write them.

    shapes: [{"layer": 201, "box": [xmin, ymin, xmax, ymax]}, ...], in the unit of the layout. One free layer
    from 201 to 299 for each port.
    - A port between two layers (a line end over a ground plane): a line across the line where the port is,
      so a box without width, e.g. [100, -5, 100, 5]. It becomes a vertical port between the two layers.
    - A port in the plane of one layer: the rectangle of the gap between the two metal ends.
    stackup_file: refuses a layer that the stackup uses.
    output_file: without it <name>_ports.gds next to the layout.

    Then: new_settings_file with the output file as the layout, set_ports with the layers and directions, and
    check_model, which warns about a port that touches no conductor."""
    try:
        return layout_inspect.add_port_shapes(
            os.path.abspath(os.path.expanduser(layout_file)), shapes,
            os.path.abspath(os.path.expanduser(output_file)) if output_file else "", cellname,
            os.path.abspath(os.path.expanduser(stackup_file)) if stackup_file else "")
    except ModelError as error:
        raise ToolProblem(error.message.text) from None


def _settings_file_result(found):
    return {"settings_file": found.path, "simulator": found.simulator.name, "simulator_label": found.simulator.label,
            "layout": found.values.get("GdsFile"), "stackup": found.values.get("SubstrateFile"),
            "ports": found.data.get("ports", []), "notes": found.notes}


def new_settings_file(settings_file: str, layout_file: str, stackup_file: str, simulator: str = "",
                      cellname: str = "") -> dict:
    """Start a model from a layout: write a new settings file of setupSim with the layout and the stackup, as
    New in setupSim does. Only when the designer has no settings file for the model yet, and after they said
    which stackup and simulator.

    settings_file: the file to write, next to the layout; .simcfg for an EM model, .tsimcfg for a thermal one. A
    file that exists is refused.
    simulator: palace, elmer or openems for an EM model (list_simulators). Empty: palace, elmer_thermal.
    The model has no ports and the start values of all settings then. Go on with set_ports (inspect_layout shows
    the port shapes), change_settings for the frequency range and the mesh size (suggest_mesh_size), check_model."""
    try:
        found = library_settings_file.new(os.path.abspath(os.path.expanduser(settings_file)),
                                          os.path.abspath(os.path.expanduser(layout_file)),
                                          os.path.abspath(os.path.expanduser(stackup_file)), simulator or None, cellname)
    except ModelError as error:
        raise ToolProblem(error.message.text) from None
    return {**_settings_file_result(found), "start_values": found.filled}


def set_ports(settings_file: str, ports: list[dict]) -> dict:
    """Write the ports of an EM model into its settings file, in place of those it has. Only ports that the
    designer agreed to: ask where the ports are and what they refer to, don't assume.

    ports: one entry per port, with
      portnumber: 1, 2, ...
      source_layernum: the GDS layer with the shape of this port (inspect_layout: port_shapes), one layer per port
      direction and layers: "Z" with from_layername and to_layername for a port between two layers of the stackup
      at the place of the shape, e.g. from a ground layer up to the signal layer; or "X" / "Y" (the direction of
      the current, "-X" / "-Y" for the other polarity) with target_layername for a port in the plane of a metal
      layer, where the shape fills a gap in that metal
      port_Z0: ohm, default 50. voltage: default 1; 0 for a port that is not excited
    Layer names are those of the stackup (describe_stackup). Run check_model afterwards: it reads the model with
    these ports and says what doesn't fit. A model whose script was changed by hand is refused."""
    path = os.path.abspath(os.path.expanduser(settings_file))
    if not os.path.isfile(path):
        raise ToolProblem(f"{path} is not a file.")
    try:
        return _settings_file_result(library_settings_file.set_ports(path, ports))
    except ModelError as error:
        raise ToolProblem(error.message.text) from None


# ---------------------------------------------------------------------------------------------- setupSim

def _setupsim_command(path):
    """The command that opens a model in setupSim, with the Python of this server. None: setupSim is not installed
    there."""
    import importlib.util
    if importlib.util.find_spec("setupsim") is None:
        return None
    # a model script is opened as a settings file is, but only with the name of the argument
    return [sys.executable, "-m", "setupsim"] + ([path] if library_settings_file.is_settings_file(path)
                                                 else ["-simcfg", path])


def _has_a_screen():
    return sys.platform in ("win32", "darwin") or bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def open_in_setupsim(model: str) -> dict:
    """Open a model in setupSim, the program with a window, on the screen of the computer where this server runs.
    Only when the designer asked for it. setupSim is not needed to build or run a model.

    model: the settings file of the model (.simcfg, .tsimcfg), or a model script, which setupSim edits in place.
    setupSim shows the same model: the settings that change_settings wrote, the model that was built, a run that
    is going on, and its results. It starts as a program of its own and stays open when this server ends."""
    path = os.path.abspath(os.path.expanduser(model))
    if not os.path.isfile(path):
        raise ToolProblem(f"{path} is not a file.")
    if not (library_settings_file.is_settings_file(path) or path.lower().endswith(".py")):
        raise ToolProblem(f"{os.path.basename(path)} is neither a settings file (.simcfg, .tsimcfg) nor a model "
                          "script (.py).")
    command = _setupsim_command(path)
    if command is None:
        raise ToolProblem("setupSim is not installed in the Python environment of this server "
                          f"({os.path.dirname(sys.executable)}). The designer can open {path} in their setupSim.")
    if not _has_a_screen():
        raise ToolProblem("This computer has no screen for a window (no DISPLAY). The designer can open "
                          f"{path} in setupSim on a computer that has one.")
    _open_window(command, os.path.dirname(path), "setupSim", f"setupSim \"{path}\"")
    return {"opened": path, "in": "setupSim"}


def _open_window(command, folder, name, by_hand="", ready_file=""):
    """Start a program with a window as a process of its own, which stays open when this server ends. A program
    that ends at once is a problem, with what it wrote about it. ready_file: a file that the program writes when
    its window is there; the wait is for that then, since a program that reads a large result first can end with
    an error later than "at once"."""
    try:
        with tempfile.TemporaryFile() as said:
            process = subprocess.Popen(command, cwd=folder, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                       stderr=said, **_own_process())
            until = time.monotonic() + (VIEWER_START if ready_file else SETUPSIM_START)
            while True:
                try:
                    code = process.wait(min(0.2, max(until - time.monotonic(), 0)))
                    break
                except subprocess.TimeoutExpired:
                    if time.monotonic() >= until or (ready_file and os.path.exists(ready_file)):
                        return          # it runs
            said.seek(0)
            lines = said.read().decode("utf-8", "replace").strip().splitlines()[-5:]
    except OSError as error:
        raise ToolProblem(f"{name} could not be started: {error}") from None
    if code:
        raise ToolProblem(f"{name} ended at once (exit code {code})"
                          + (": " + " ".join(lines) if lines else
                             f". Start it by hand to see why: {by_hand}" if by_hand else "."))


def _viewer_command(module):
    """The command of one of setupSim's viewers, with the Python of this server."""
    import importlib.util
    if importlib.util.find_spec("setupsim") is None:
        raise ToolProblem("setupSim, which has the viewers, is not installed in the Python environment of this "
                          f"server ({os.path.dirname(sys.executable)}).")
    return [sys.executable, "-m", "setupsim." + module]


def _needs_a_screen():
    if not _has_a_screen():
        raise ToolProblem("This computer has no screen for a window (no DISPLAY).")


def show_fields(model_folder: str, file: str = "", field: str = "", frequency_number: int | None = None,
                range_db: float | None = None, cut_axis: str = "", cut_position_um: float | None = None,
                view: str = "", hide_below_range: bool = False, show_mesh: bool = False,
                picture_file: str = "", zoom: float | None = None, center_um: list[float] | None = None,
                cut_layer: str = "") -> dict:
    """Show the fields of a result in setupSim's 3D field viewer: fields, currents, temperatures. Use this
    whenever the designer wants to see them; never write a plot script of your own.

    Without picture_file, the viewer opens as a window on the screen of the computer where this server runs. The
    designer chooses field, frequency, cut and range there, so the other arguments are only a start. You don't
    see the window: ask the designer.
    With picture_file (a .png path), no window opens: the viewer writes the picture there, and you can read
    it. A picture that you read leaves this computer: for a design that is confidential, ask first.

    model_folder: the folder of a model that was solved with field output (list_results: kind 'fields').
    file: one of its field files; default: all of them. The viewer shows the first one that has the field; in
    the window the designer can change to the others.
    field: the name of the field as a file has it, e.g. E_real, B_real, U_e, S, J_s_real. A wrong name is
    answered with the names that each file has. Default: what the viewer shows first for this simulator.
    frequency_number: for a file with several frequencies, which one, counted from 1 (summarize_results lists
    the frequencies).
    range_db: logarithmic colors, from the largest value down to this many dB below it, e.g. 40.
    cut_layer: cut the model open just above this layer, by its name in the stackup, e.g. TopMetal2. Seen from
    above (view Z+), the simulation box hides the metal: use this to see fields or currents on a metal layer. A
    wrong name is answered with the layers that the model has.
    cut_axis, cut_position_um: in place of cut_layer, cut at this position along X, Y or Z. Without a position:
    where the field has its largest value.
    view: the direction to look from: X+, X-, Y+, Y-, Z+ (from above), Z-, ISO.
    hide_below_range: draw only where the field is above the lower end of the color range, e.g. to see the
    conductors that carry current.
    show_mesh: draw the edges of the mesh cells.
    zoom, center_um: for a picture only. The picture shows the whole model with its box; zoom 3 shows it three
    times as large, around the point center_um [x, y, z] (default: the middle of the model)."""
    folder = _folder(model_folder)
    simulator, _ = _simulator_of(folder)
    files = [result.path for result in simulator.results(folder) if result.kind == "fields"]
    if not files:
        raise ToolProblem(f"{folder} has no fields: the field output must be set before the model is solved "
                          "(describe_settings: the settings of the field output).")
    if file:
        wanted = os.path.normcase(os.path.abspath(os.path.expanduser(file)))
        chosen = [path for path in files if os.path.normcase(os.path.abspath(path)) == wanted]
        if not chosen:
            raise ToolProblem(f"{file} is not a field file of this model. It has: {', '.join(files)}")
        files = chosen
    cut_axis, view = cut_axis.upper(), view.upper()
    if cut_axis not in ("", "X", "Y", "Z"):
        raise ToolProblem("cut_axis is X, Y or Z.")
    if cut_position_um is not None and not cut_axis:
        raise ToolProblem("cut_position_um needs cut_axis.")
    if cut_layer and cut_axis:
        raise ToolProblem("cut_layer stands in place of cut_axis and cut_position_um.")
    if view not in ("",) + VIEWS:
        raise ToolProblem(f"view is one of {', '.join(VIEWS)}.")
    if frequency_number is not None and frequency_number < 1:
        raise ToolProblem("frequency_number counts from 1.")
    if range_db is not None and range_db <= 0:
        raise ToolProblem("range_db is a positive number of dB.")
    options = ["--simulator", simulator.name]
    for name, value in (("--array", field), ("--cycle", frequency_number), ("--log-range-db", range_db),
                        ("--clip-axis", cut_axis), ("--clip-position", cut_position_um),
                        ("--clip-layer", cut_layer), ("--view-axis", view)):
        if value not in ("", None):
            options += [name, str(value)]
    if cut_axis and cut_position_um is None:
        options.append("--clip-max")
    options += ["--hide-below-range"] * bool(hide_below_range) + ["--overlay-mesh"] * bool(show_mesh)
    if (zoom is not None or center_um) and not picture_file:
        raise ToolProblem("zoom and center_um are for a picture. In the window, the designer zooms with the mouse.")
    if zoom is not None:
        if zoom <= 0:
            raise ToolProblem("zoom is a positive factor.")
        options += ["--zoom", str(zoom)]
    if center_um:
        if len(center_um) != 3:
            raise ToolProblem("center_um is [x, y, z] in um.")
        options += ["--focus"] + [str(float(value)) for value in center_um]
    command = _viewer_command("field_viewer")
    if not picture_file:
        _needs_a_screen()
        with tempfile.TemporaryDirectory() as said_here:
            ready = os.path.join(said_here, "shown")
            _open_window(command + files + options + ["--ready-file", ready], folder, "The field viewer",
                         ready_file=ready)
        return {"opened": files, "in": "the field viewer of setupSim, on the screen of this computer"}
    picture = os.path.abspath(os.path.expanduser(picture_file))
    if not picture.lower().endswith(".png"):
        raise ToolProblem("picture_file is a .png file.")
    if not os.path.isdir(os.path.dirname(picture)):
        raise ToolProblem(f"{os.path.dirname(picture)} is not a folder.")
    before = os.stat(picture).st_mtime_ns if os.path.isfile(picture) else None
    try:
        done = subprocess.run(command + files + options + ["--screenshot", picture], cwd=folder,
                              stdin=subprocess.DEVNULL, capture_output=True, timeout=PICTURE_TIMEOUT)
    except subprocess.TimeoutExpired:
        raise ToolProblem(f"The picture was not ready after {PICTURE_TIMEOUT} s.") from None
    except OSError as error:
        raise ToolProblem(f"The field viewer could not be started: {error}") from None
    said = done.stderr.decode("utf-8", "replace").strip().splitlines()
    if done.returncode or not os.path.isfile(picture) or os.stat(picture).st_mtime_ns == before:
        raise ToolProblem("The field viewer wrote no picture"
                          + (": " + " ".join(said[-5:]) if said else f" (exit code {done.returncode})."))
    shown = [line.split(": ", 1)[1].strip() for line in done.stdout.decode("utf-8", "replace").splitlines()
             if line.startswith("Result file: ")]
    return {"picture": picture, "of": shown[-1] if shown else files[0]}


def show_sparameters(model_folder: str) -> dict:
    """Show the S-parameter files of a model as plots in setupSim's result viewer, a window on the screen of the
    computer where this server runs: magnitude, phase, Smith chart, and values such as L, C and Q. Use it when
    the designer wants to see curves. You don't see the window; for numbers, use sparameter_summary and
    passive_values.

    model_folder: the folder of a model, or any folder with Touchstone files below it."""
    folder = _folder(model_folder)
    command = _viewer_command("result_viewer")
    _needs_a_screen()
    _open_window(command + [folder], folder, "The result viewer")
    return {"opened": folder, "in": "the result viewer of setupSim, on the screen of this computer"}


def show_model(model_folder: str) -> dict:
    """Show a model that was built in the viewer of its simulator, a window on the screen of the computer where
    this server runs: the mesh in gmsh (Palace, Elmer), the model with its grid in AppCSXCAD (openEMS). Use it when
    the designer wants to see the model or its mesh. You don't see the window: ask the designer.

    model_folder: the folder of a model that build_model, setupSim or its script built."""
    folder = _folder(model_folder)
    simulator, _ = _simulator_of(folder)
    try:
        command = simulator.viewer_command(folder)
    except ModelError as error:
        raise ToolProblem(str(error)) from None
    _needs_a_screen()
    _open_window(command, folder, simulator.viewer)
    return {"opened": command[-1], "in": f"{simulator.viewer}, on the screen of this computer"}


def agents_guide() -> str:
    """AGENTS.md of gds2sim: how model scripts are written, the settings, ports, and common mistakes. The server
    offers it as the resource GUIDE."""
    from gds2sim.core import utilities
    path = utilities.get_agents_guide_path()
    if path is None:
        raise ToolProblem("The guide for assistants (AGENTS.md) is not part of this installation of gds2sim.")
    with open(path, encoding="utf-8") as f:
        return f.read()


def _build_of(folder):
    job = build_script.find(folder)
    if job is None:
        raise ToolProblem(f"No build was started for {folder} by this server. A model that setupSim or a script "
                          "built needs none: estimate_model says whether it is there.")
    return job


def _wait(job, seconds):
    """The status of a build or run, at once or when it has ended, after `seconds` at the latest."""
    until = time.monotonic() + min(max(seconds or 0, 0), LONGEST_WAIT)
    while True:
        status = job.status()
        if status["state"] not in GOING or time.monotonic() >= until:
            return status
        time.sleep(LOOK_AGAIN)


def build_status(model_folder: str, wait_seconds: float = 0) -> dict:
    """Where the build of a model is, after build_model: its state (waiting, running, finished, failed, stopped,
    interrupted), the last lines of its log, and when it has finished: what solving the model will need.

    wait_seconds: answer when the build has ended, or after this time (at most 300 s). Use it in place of waiting
    in a shell; meshing a large model takes minutes, so ask again while the state is running, and tell the
    designer. With failed, the log says why: fix the script or the settings, and build again."""
    folder = _folder(model_folder)
    job = _build_of(folder)
    status = _wait(job, wait_seconds)
    text = job.log()[0]
    step = status["steps"][0]
    data = {"model_folder": folder, "state": status["state"], "message": status.get("message", ""),
            "started": step.get("started"), "ended": step.get("ended"),
            "log_file": job.log_path, "log_end": text.splitlines()[-LOG_LINES:]}
    if status["state"] == "finished":
        simulator, _ = _simulator_of(folder)
        try:
            estimate = simulator.estimate(folder)
            data["estimate"] = {"text": estimate.text(), **estimate.as_dict()}
        except ModelError as error:
            data["estimate"] = {"text": "", "notes": [str(error)]}
        data["simulator"] = simulator.name
    return data


def stop_build(model_folder: str) -> dict:
    """End the build of a model, when the designer says so or it takes too long. The model is not there then:
    build it again, for example with a larger mesh size or a simpler layout."""
    folder = _folder(model_folder)
    status = _build_of(folder).stop(wait=60)
    return {"model_folder": folder, "state": status["state"], "message": status.get("message", "")}


# -------------------------------------------------------------------------------------------- a model that is built

def estimate_model(model_folder: str) -> dict:
    """What solving a model will need, before the run: its size (unknowns or cells), the peak memory, and what can
    be said about the run time, each with what it is based on. model_folder: the folder of a model that was built.

    A value that is None is not known: don't fill it in. For openEMS, the time is that of the excitation pulses,
    which is the least a run takes."""
    folder = _folder(model_folder)
    simulator, _ = _simulator_of(folder)
    try:
        estimate = simulator.estimate(folder)
    except ModelError as error:
        raise ToolProblem(str(error)) from None
    return {"model_folder": folder, "simulator": simulator.name, "text": estimate.text(), **estimate.as_dict()}


def list_results(model_folder: str) -> dict:
    """The results in the folder of a model: S-parameter files, fields, temperatures, the run summary, each with
    its path."""
    folder = _folder(model_folder)
    simulator, _ = _simulator_of(folder)
    return {"model_folder": folder, "simulator": simulator.name,
            "results": [{"kind": result.kind, "path": result.path, "note": result.note}
                        for result in simulator.results(folder)]}


def _plain(value):
    """a result of the library as what JSON has: no numpy numbers, no tuples, no nan"""
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {key: _plain(item) for key, item in dataclasses.asdict(value).items()}
    if isinstance(value, dict):
        return {str(key): _plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    if hasattr(value, "tolist"):        # numpy
        return _plain(value.tolist())
    if isinstance(value, float) and value != value:
        return None
    return value


def _in_numbers(data):
    """What summarize_results says about one result that was read."""
    if isinstance(data, library_results.SParameters):
        found = result_numbers.summary(data, parameters=["S11"], not_solved=_not_solved(data))
        return {key: found[key] for key in ("ports", "points", "f_start_hz", "f_stop_hz", "z0_ohm", "passive",
                                            "ports_not_solved")}
    if isinstance(data, library_results.RunSummary):
        return {"mesh_refined": data.refined, "passes": _plain(data.passes), "warnings": data.warnings(),
                "max_iterations": data.max_iterations}
    if isinstance(data, library_results.HeatFlow):
        return {"input_power_w": data.input_power_w, "heat_out_w": data.total_w,
                "rows": [dict(_plain(row), share=row.share(data.input_power_w)) for row in data.rows]}
    if isinstance(data, library_results.Fields):
        found = {"states": len(data.steps), "frequencies_hz": _plain(data.frequencies), "port": data.port,
                 "where": data.where}
        return {key: value for key, value in found.items() if value not in (None, [], "")}
    # the columns of a table are the keys of its rows
    return {key: value for key, value in _plain(data).items() if key not in ("path", "note", "columns")}


def summarize_results(model_folder: str) -> dict:
    """The results of a model in numbers, also while its run goes on: size, time and memory of the run with the
    passes of mesh refinement, the S-parameter files with ports and frequency range, the lowest and highest
    temperature, the temperature of each heat source and device, and where the heat leaves the model.

    Each entry has kind, path and note (e.g. 'de-embedded'), and what was read from the file. problem: why a
    file could not be read, e.g. because the run has not written it yet. A value that is null is not in the file.
    Temperatures are in kelvin. For the S-parameters themselves: sparameter_summary, and passive_values for an
    inductor or capacitor."""
    folder = _folder(model_folder)
    simulator, _ = _simulator_of(folder)
    entries = []
    for result in simulator.results(folder):
        entry = {"kind": result.kind, "path": result.path, "note": result.note}
        try:
            entry.update(_in_numbers(result.read()))
        except library_results.ResultError as error:
            entry["problem"] = str(error)
        entries.append(entry)
    return {"model_folder": folder, "simulator": simulator.name, "results": entries}


# what the files that are made from the S-parameters of a run have at the end of their names
MADE_FROM_RAW = ("_deembedded", "_dc")


def _not_solved(data):
    """The ports that were not excited in the run of an S-parameter file. A file that was made from the one of
    the run (de-embedded, with a DC point) doesn't show them by itself: the file of the run, next to it, does."""
    stem, suffix = os.path.splitext(data.path)
    raw = stem
    for end in MADE_FROM_RAW:
        raw = raw.removesuffix(end)
    if raw != stem and os.path.isfile(raw + suffix):
        try:
            return result_numbers.ports_not_solved(library_results.read_touchstone(raw + suffix))
        except library_results.ResultError:
            pass
    return result_numbers.ports_not_solved(data)


def _touchstone(path):
    path = os.path.abspath(os.path.expanduser(path))
    if not os.path.isfile(path):
        raise ToolProblem(f"{path} is not a file.")
    try:
        return library_results.read_touchstone(path)
    except library_results.ResultError as error:
        raise ToolProblem(str(error)) from None


def sparameter_summary(files: list[str], parameters: list[str] | None = None,
                       frequencies_hz: list[float] | None = None) -> dict:
    """Numbers from S-parameter files (Touchstone: .s1p, .s2p, ...), of a model or from elsewhere, e.g. a
    measurement: ports, frequency range, reference impedance, whether the data are passive and reciprocal, and
    for each S-parameter the lowest and highest dB value with its frequency, and dB and phase at frequencies_hz.

    files: paths, e.g. from list_results. Several files to compare, e.g. raw and de-embedded.
    parameters: e.g. ["S11", "S21"]. Without it: all Sij with i >= j, up to four ports.
    A value at a frequency is the one of the nearest point of the file, and hz says which one that was.
    passive false: at some frequency the data give more power than they get. Tell the designer, with the
    frequency: the result is wrong there.
    ports_not_solved: ports that were not excited in the run. The S-parameters for a wave into them are not in
    the file, and passive is null then: it needs all ports."""
    try:
        frequencies = [float(value) for value in frequencies_hz or []]
        found = []
        for path in files:
            data = _touchstone(path)
            found.append(result_numbers.summary(data, parameters, frequencies, _not_solved(data)))
        return {"files": found}
    except library_results.ResultError as error:
        raise ToolProblem(str(error)) from None


def passive_values(file: str, device: str = "inductor", connection: str = "",
                   frequencies_hz: list[float] | None = None) -> dict:
    """Inductance or capacitance, resistance and quality factor of an inductor or capacitor, from an S-parameter
    file with one or two ports: the values at the lowest frequency of the file, the highest Q below the
    self-resonance, the self-resonance frequency, and the values at frequencies_hz.

    device: "inductor" or "capacitor".
    connection, for a file with two ports: "differential" (between the two ports, none grounded), "single_ended"
    (port 2 grounded) or "series" (the series branch of the pi model). Q and the self-resonance differ a lot
    between them. Ask the designer how the device is connected in the circuit; don't choose one yourself.
    self_resonance_hz null: there is none in the frequency range of the file.
    Units are in the names: inductance_h in henry, capacitance_f in farad."""
    try:
        data = _touchstone(file)
        return result_numbers.passive_values(data, device, connection,
                                             [float(value) for value in frequencies_hz or []], _not_solved(data))
    except library_results.ResultError as error:
        raise ToolProblem(str(error)) from None


def _all_ports_solved(file, what):
    """The path of an S-parameter file whose ports were all excited; a ToolProblem otherwise."""
    data = _touchstone(file)
    missing = _not_solved(data)
    if missing:
        raise ToolProblem(f"Port {', '.join(str(port) for port in missing)} of {os.path.basename(file)} was not "
                          f"solved (the run excited only some ports), so {what}.")
    return data.path


def transform_sparameters(file: str, operation: str, output_file: str = "", pairs: list[list[int]] | None = None,
                          z0_ohm: float | list[float] | None = None,
                          terminations: dict[str, float | str] | None = None, second_file: str = "",
                          frequencies_hz: list[float] | None = None) -> dict:
    """Write the S-parameters of a file in another form, as a new Touchstone file; the input is never changed.
    Use this, never a script of your own, for mixed-mode (differential and common mode) results.

    file: a Touchstone file with all ports solved.
    operation:
    - "mixed_mode": pairs = [[positive port, negative port], ...], e.g. [[1, 3], [2, 4]]. Ports in no pair stay
      single-ended. Ask the designer which ports form a pair and which one is positive, if the layout doesn't
      say it. The output has the differential and single-ended ports first, then the common-mode ports (see
      ports), with 2 x z0 for differential and z0 / 2 for common mode. names says what each S-parameter of the
      output is (S21 -> Sdd21), parameters has their values (also at frequencies_hz), cmrr the common-mode
      rejection.
    - "renormalize": z0_ohm, one value for all ports or one per port.
    - "terminate": terminations = {"3": 50, "2": "short"}: port number -> ohm, "open" or "short". The other
      ports are numbered again in their order.
    - "cascade": second_file, a file with two ports, whose port 1 is connected to port 2 of file.
    output_file: where the result goes; without it <name>_<operation>.sNp next to the input.

    The output is an S-parameter file like any other: sparameter_summary, passive_values (e.g. of a differential
    inductor), fit_equivalent_circuit and show_sparameters take it. A file with different reference impedances
    at its ports is written as Touchstone 2.0: say so when it goes to another program."""
    try:
        path = _all_ports_solved(file, "it can't be transformed")
        if operation == "cascade" and second_file:
            second_file = _all_ports_solved(second_file, "it can't be cascaded")
        return result_networks.transform(path, operation, output_file, pairs, z0_ohm, terminations, second_file,
                                         [float(value) for value in frequencies_hz or []])
    except library_results.ResultError as error:
        raise ToolProblem(str(error)) from None
    except OSError as error:
        raise ToolProblem(f"The file could not be written: {error}") from None


def figures_of_merit(file: str, device: str, ports: dict[str, int | list[int]] | None = None,
                     pairs: list[list[int]] | None = None, length_um: float | None = None,
                     frequencies_hz: list[float] | None = None, fmin_hz: float | None = None,
                     fmax_hz: float | None = None) -> dict:
    """The figures of merit of a transformer, balun, coupler, power divider or transmission line, from an
    S-parameter file with all ports solved. Use this, never formulas of your own.

    device and its ports (role -> port number; the defaults in brackets):
    - "transformer": primary (1), secondary (2). L and Q of both windings, coupling k, the lowest possible
      insertion loss and the terminations for it, self-resonances.
    - "balun": input (1), outputs ([2, 3], positive first). Insertion loss, amplitude and phase imbalance, CMRR,
      return loss.
    - "coupler": input, through, coupled, isolated: no defaults, ask the designer. Coupling, isolation,
      directivity, balance, phase difference.
    - "power_divider": input (1), outputs ([2, 3]). Split, balance, isolation, return loss.
    - "line": input (1), output (2), and length_um, the length between the ports: characteristic impedance,
      effective permittivity, loss per mm. The ports and their feed count as part of the line.
    pairs: for a differential transformer or line in a file with four ports, [[+, -], [+, -]], primary (or the
    input of the line) first; the values are those of the differential two-port.
    frequencies_hz: values at these frequencies. fmin_hz, fmax_hz: the band in which lowest and highest value
    are looked for; the whole file without them. Ask the designer for the band of the device.

    values has for each figure min and max with their frequencies, worst where one end is the bad one, and the
    values at frequencies_hz. Units are in the names (l1_h in henry, _db, _deg, _ohm); notes has the
    definitions: pass on the ones that matter."""
    try:
        path = _all_ports_solved(file, "its figures of merit can't be calculated")
        return result_figures.figures_of_merit(path, device, ports, pairs, length_um,
                                               [float(value) for value in frequencies_hz or []], fmin_hz, fmax_hz)
    except library_results.ResultError as error:
        raise ToolProblem(str(error)) from None


def _own_process():
    # no console: with DETACHED_PROCESS, the start program of a Python environment opens one for the real Python
    return ({"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP}
            if sys.platform == "win32" else {"start_new_session": True})


def fit_equivalent_circuit(file: str, structure: str = "", extraction_frequency_hz: float | None = None,
                           fit_from_hz: float | None = None, fit_to_hz: float | None = None,
                           order: int | None = None, netlist_format: str = "ngspice", output_file: str = "",
                           show_plot: bool = False) -> dict:
    """Fit an equivalent circuit to an S-parameter file and write it as a SPICE netlist, with snp2le
    (https://github.com/iic-jku/snp2le). Use this for every circuit model of a result; never write a fit yourself.

    file: a Touchstone file with all ports solved. Take the result of the run itself (list_results: the
    S-parameters without a note), or the de-embedded one for a model with port walls.
    structure: the circuit. Call the tool with structure "?" to get the list: inductor-pi (values at one frequency),
    inductor-wideband (fitted over the band, with skin effect and substrate), mim-cap, tline-rlgc and others. ""
    is the universal model: a passive fit of any S-parameters without physical elements, order = its largest order.
    Ask the designer which circuit they want when the device does not say it. snp2le does not check that the
    structure fits the device: a capacitor model of an inductor is written without a warning.
    extraction_frequency_hz: for structures with values at one frequency (snp2le takes 10 GHz otherwise).
    fit_from_hz, fit_to_hz: the range that is fitted; the whole file if left out.
    netlist_format: "ngspice", "xyce" or "vacask". output_file: where the netlist goes; next to the S-parameter
    file if left out.
    show_plot: also opens snp2le's window with data and model on the screen of this computer, when the designer
    wants to see the fit.

    Returns the netlist, the element values, and in notes what snp2le says about the fit (range, self-resonance,
    peak Q of model and of data): pass these on, they tell how good the model is."""
    try:
        if structure.strip() == "?":
            return {"structures": result_circuit.structures(),
                    "universal": "structure \"\": a passive fit of any S-parameters, without physical elements"}
        data = _touchstone(file)
        missing = _not_solved(data)
        if missing:
            raise ToolProblem(f"Port {', '.join(str(port) for port in missing)} of {os.path.basename(file)} was "
                              "not solved (the run excited only some ports), so no circuit can be fitted to it.")
        values = dict(structure=structure.strip(), extraction_hz=extraction_frequency_hz, from_hz=fit_from_hz,
                      to_hz=fit_to_hz, order=order, netlist_format=netlist_format, output_file=output_file)
        result = result_circuit.fit(file, **values)
        if show_plot:
            if not _has_a_screen():
                result["plot"] = "not shown: this computer has no screen for a window (no DISPLAY)"
            else:
                subprocess.Popen(result_circuit.plot_command(file, **values), stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **_own_process())
                result["plot"] = "snp2le shows data and model in its window on the screen of this computer"
        return result
    except library_results.ResultError as error:
        raise ToolProblem(str(error)) from None
    except OSError as error:
        raise ToolProblem(f"snp2le could not be started: {error}") from None


# ------------------------------------------------------------------------------------------------------- running

def list_targets() -> dict:
    """Where models can be solved: this computer, its Linux (WSL), and the servers of the targets file
    (~/.gds2sim/targets.toml), which setupSim uses too. check_target says what a target has free."""
    try:
        targets = run.load_targets()
    except RunError as error:
        raise ToolProblem(str(error)) from None
    return {"targets_file": run.targets.targets_path(),
            "targets": [{"name": target.name, "type": target.type, "description": target.description,
                         "host": target.host} for target in targets.values()]}


def _memory_of(simulator, folder):
    """(typical, upper) of the estimate, or None"""
    try:
        return simulator.estimate(folder).memory_gb
    except ModelError:
        return None


def check_target(target: str = "", model_folder: str = "") -> dict:
    """A look at a target before a run: does it answer, how much memory is free, how many real cores does it have,
    and does a solver run there already. With model_folder also: are the programs of the model there, and does the
    estimated memory of the model fit.

    messages: an error means that the run can't start there (not reachable, a program is missing, busy). Show
    the designer the target, the free memory and the estimate, and start only after they agreed."""
    steps, memory, folder = (), None, None
    if model_folder:
        folder = _folder(model_folder)
        simulator, steps = _simulator_of(folder)
        memory = _memory_of(simulator, folder)
    chosen = _target(target) if target or not steps else None
    try:
        if chosen is None:
            chosen = run.target_here(steps)
        state = run.look_at(chosen, steps)
        found = run.check(steps, chosen, memory_gb=memory, state=state)
    except RunError as error:
        raise ToolProblem(str(error)) from None
    return {**state.as_dict(), "model_folder": folder, "estimated_memory_gb": memory,
            "messages": [_message(message) for message in found],
            "can_start": not library_messages.has_errors(found)}


def submit_simulation(model_folder: str, target: str = "", memory_limit_gb: float | None = None,
                      fields: bool = False, earlier_results: str = "") -> dict:
    """Solve a model that was built, on a target. Only after the designer agreed to the target and to the
    estimate (check_target, estimate_model).

    The run is refused while a solver runs on the target or another run of this user is going on there: one run
    at a time. It goes on when this server ends, and setupSim shows it too. simulation_status follows it.
    target: a name of list_targets. Empty: this computer, or its Linux for a solver that needs it.
    memory_limit_gb: the run is stopped when it uses more. fields: a server also sends back the large field files.
    earlier_results: the folder of a model holds the results of one run. When it has results of an earlier run,
    the new run is refused with their list: ask the designer, as setupSim does. "delete" removes them before
    the run starts; "keep" starts with them in place, and the run overwrites the files that it writes again. To
    keep results for a comparison, copy them out of the folder first."""
    folder = _folder(model_folder)
    simulator, steps = _simulator_of(folder)
    if earlier_results not in ("", "delete", "keep"):
        raise ToolProblem("earlier_results is \"delete\", \"keep\" or empty.")
    job = run.find(folder)
    if job is not None and job.status()["state"] in GOING:      # its results so far are not those of an earlier run
        raise ToolProblem(f"A run of this model is going on in {folder}: simulation_status follows it.")
    earlier = simulator.earlier_results(folder)
    if earlier and not earlier_results:
        raise ToolProblem(f"{folder} has results of an earlier run, which a new run replaces: {', '.join(earlier)}. "
                          "Ask the designer: delete them before the run (earlier_results \"delete\"), keep them "
                          "in place (\"keep\": the run overwrites the files that it writes again), or copy them "
                          "somewhere else first.")
    if earlier and earlier_results == "delete":
        try:
            simulators.remove_results(earlier)
        except OSError as error:
            raise ToolProblem(f"The earlier results could not be deleted: {error}") from None
    try:
        chosen = _target(target) if target else run.target_here(steps)
        job = run.start(steps, chosen, fields=fields, memory_limit_gb=memory_limit_gb, if_busy="refuse")
    except RunError as error:
        raise ToolProblem(str(error)) from None
    status = job.status()
    return {"model_folder": folder, "simulator": simulator.name, "target": chosen.name, "run": status.get("id"),
            "state": status["state"],
            "earlier_results": {"delete": "deleted", "keep": "kept"}[earlier_results] if earlier else "none"}


def _progress(simulator, text):
    state = None
    for line in text.splitlines():
        state = simulator.progress(line, state)
    return state


def simulation_status(model_folder: str, wait_seconds: float = 0) -> dict:
    """Where the run of a model is: its state (waiting, running, finished, failed, stopped, interrupted), the
    steps, the progress as the solver reports it, the peak memory, the version of the solver if its log names it,
    and the last lines of the log.

    wait_seconds: answer when the run has ended, or after this time (at most 300 s). Use it in place of waiting in
    a shell, and ask again while the state is running."""
    folder = _folder(model_folder)
    job = run.find(folder)
    if job is None:
        raise ToolProblem(f"No run was started in {folder}.")
    status = _wait(job, wait_seconds)
    text = job.log()[0]
    data = {"model_folder": folder, "run": status.get("id"), "state": status["state"],
            "target": (status.get("target") or {}).get("name"), "message": status.get("message", ""),
            "peak_memory_gb": status.get("peak_memory_gb"),
            "steps": [{"label": step["label"], "state": step["state"], "started": step.get("started"),
                       "ended": step.get("ended")} for step in status["steps"]],
            "log_file": job.log_path, "log_end": text.splitlines()[-LOG_LINES:]}
    try:
        simulator, _ = _simulator_of(folder)
        progress = _progress(simulator, text)
    except ToolProblem:
        progress = None
    if progress is not None:
        data["progress"] = {"text": progress.text(), "warnings": list(progress.warnings)}
        data["solver_version"] = progress.solver_version
    return data


def stop_simulation(model_folder: str) -> dict:
    """End the run of a model, with all its processes. Only when the designer says so: what was solved up to
    then is kept, the rest is lost."""
    folder = _folder(model_folder)
    job = run.find(folder)
    if job is None:
        raise ToolProblem(f"No run was started in {folder}.")
    status = job.stop(wait=300)     # on a server, the results so far are copied back before the run has ended
    return {"model_folder": folder, "run": status.get("id"), "state": status["state"],
            "message": status.get("message", "")}


def list_runs() -> dict:
    """The runs of this user that have not ended, whoever started them: this server or setupSim."""
    runs = []
    for job in run.going():
        status = job.status()
        runs.append({"model_folder": job.folder, "run": status.get("id"), "state": status["state"],
                     "target": (status.get("target") or {}).get("name"), "submitted": status.get("submitted")})
    return {"runs": runs}


# the table of the server: the tools in the order of a session
TOOLS = (list_simulators, describe_settings, check_model, suggest_mesh_size, change_settings, open_in_setupsim,
         build_model, build_status, stop_build, estimate_model, list_targets, check_target, submit_simulation,
         simulation_status, stop_simulation, list_runs, list_results, summarize_results, sparameter_summary,
         passive_values, fit_equivalent_circuit, show_fields, show_sparameters, show_model, list_stackups,
         describe_stackup, show_stackup, inspect_layout, new_settings_file, set_ports, transform_sparameters,
         figures_of_merit, add_ports)
