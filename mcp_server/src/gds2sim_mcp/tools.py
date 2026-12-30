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
CHOICES = "gds2sim://choosing-settings"    # the resource with its sections on choosing settings
CHOICES_SECTIONS = ("## 9. Choosing settings", "## 11. ")      # from the first heading up to the second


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
    """The simulators of gds2sim: what each one supports, and what is missing on this computer to build or to
    solve its models. Also the versions of this server and of gds2sim. Propose a simulator by what it supports
    and where it can run, never by a ranking of accuracy."""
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
    """All settings of a model for one simulator (palace, elmer, elmer_thermal, openems): name, type, default,
    unit, allowed values, limits, and what the setting does."""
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
    """Read a model without building it and say what is wrong: errors, warnings and notes, each with the
    setting or layer it belongs to. With an error, the model can't be built.

    model_script: a model script, or a settings file of setupSim (.simcfg, .tsimcfg); the same in
    suggest_mesh_size and build_model. For a settings file, its script is written first, as Create Model of
    setupSim does. settings_file in the result: state 'kept' means that the script was changed by hand and is the
    model now; start_values are settings that the file doesn't have: name them to the designer, and ask for the
    frequency range if fstart or fstop is among them.
    settings: other values for some settings, to try them without changing the model."""
    data = _read_script(model_script, settings)
    return {key: data.get(key) for key in ("script", "simulator", "simulator_label", "model", "messages", "errors",
                                           "settings_file")}


def suggest_mesh_size(model_script: str, settings: dict | None = None) -> dict:
    """A value for refined_cellsize of a model, with its reasons, by the rule of its simulator.

    values: 'accurate' for final numbers, 'quick' for design work; by_layer: a cheaper way to the same. Propose
    these, never a larger one, unless the designer asks for it. Empty values: no study gives a value for this
    simulator or model. Say so, pass on basis and notes, and don't make up a number."""
    data = _read_script(model_script, settings)
    return {"script": data["script"], "simulator": data["simulator"], "simulator_label": data["simulator_label"],
            "refined_cellsize_now": (data.get("model") or {}).get("refined_cellsize"), **(data["mesh_size"] or {}),
            "settings_file": data["settings_file"]}


def change_settings(settings_file: str, settings: dict | None = None, simulator: str = "") -> dict:
    """Write values into a settings file of setupSim, or choose another simulator for its model. Only what the
    designer agreed to: the file is their model.

    settings: {name: value} as describe_settings has them (frequencies in Hz); null takes a setting out. With a
    value that can't be used, nothing is written. simulator: palace, elmer or openems for an EM model.
    Run check_model afterwards. A model whose script was changed by hand is refused: change the script then."""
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
    """Build the model of a model script or settings file: the mesh, the input files of the solver and the run
    plan. Nothing is solved, no window opens. It is checked first, as check_model does.

    Returns at once with model_folder: follow the build with build_status. It goes on when this server ends.
    settings: other values for some settings, e.g. {"refined_cellsize": 2.0}; they are not written into the model."""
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
    """The stackup files that ship with gds2sim, with path and description. A designer can have their own."""
    return {"stackups": stackup_summary.shipped()}


def describe_stackup(stackup_file: str, variables: dict | None = None) -> dict:
    """What a stackup file holds: layers with GDS layer, material and heights, dielectrics, materials,
    variables, and GDS layers that are free for ports. Use this for every question about a stackup; never work
    out heights from the XML file yourself.

    variables: {name: value} for variables of the file; the heights are those for these values. Heights are in
    the unit of the stackup (um in the files of gds2sim), from the bottom."""
    path = os.path.abspath(os.path.expanduser(stackup_file))
    if not os.path.isfile(path):
        raise ToolProblem(f"{path} is not a file.")
    try:
        return stackup_summary.describe(path, variables)
    except ModelError as error:
        raise ToolProblem(error.message.text) from None


def show_stackup(stackup_file: str) -> dict:
    """Open a stackup file in the Stackup Editor of setupSim, a window on the screen of this computer, when the
    designer wants to see or change it. You don't see the window; for numbers use describe_stackup."""
    path = os.path.abspath(os.path.expanduser(stackup_file))
    if not os.path.isfile(path):
        raise ToolProblem(f"{path} is not a file.")
    command = _viewer_command("stackupEditor")
    _needs_a_screen()
    _open_window(command + [path], os.path.dirname(path), "The Stackup Editor")
    return {"opened": path, "in": "the Stackup Editor of setupSim, on the screen of this computer"}


# ------------------------------------------------------------------------------------- a model from a layout

def inspect_layout(layout_file: str, stackup_file: str = "", cellname: str = "") -> dict:
    """What a GDSII layout holds: cell, extent, and per layer the shapes, extent, smallest side and gap. With
    stackup_file: what the stackup reads each layer as.

    port_shapes: the shapes on layers 201 to 299 that the stackup doesn't use, with their extent (xmin, ymin,
    xmax, ymax). Ports and heat sources are made from them. None: the layout has no ports yet. Coordinates are in
    the unit of the file (unit_m)."""
    try:
        return layout_inspect.describe(os.path.abspath(os.path.expanduser(layout_file)),
                                       os.path.abspath(os.path.expanduser(stackup_file)) if stackup_file else "",
                                       cellname)
    except ModelError as error:
        raise ToolProblem(error.message.text) from None


def add_ports(layout_file: str, shapes: list[dict], output_file: str = "", stackup_file: str = "",
              cellname: str = "") -> dict:
    """Draw port shapes into a copy of a layout that has none; the layout itself is never changed. Only where
    the designer has no layout tool for it. Ask the designer where each port is; never choose a place yourself,
    and say the coordinates before you write them.

    shapes: [{"layer": 201, "box": [xmin, ymin, xmax, ymax]}, ...] in the unit of the layout, one free layer from
    201 to 299 per port.
    - A port between two layers (a line end over a ground plane): a line across the line, a box without width.
    - A port in the plane of one layer: the rectangle of the gap between two metal ends.
    output_file: default <name>_ports.gds. Then new_settings_file with that file, set_ports, check_model."""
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
    """Start a model from a layout: write a new settings file of setupSim with layout and stackup, after the
    designer said which stackup and simulator. A file that exists is refused.

    settings_file: .simcfg for an EM model, .tsimcfg for a thermal one, next to the layout.
    simulator: palace, elmer or openems for an EM model. Empty: palace, elmer_thermal.
    Then: set_ports, change_settings for frequency range and mesh size, check_model."""
    try:
        found = library_settings_file.new(os.path.abspath(os.path.expanduser(settings_file)),
                                          os.path.abspath(os.path.expanduser(layout_file)),
                                          os.path.abspath(os.path.expanduser(stackup_file)), simulator or None, cellname)
    except ModelError as error:
        raise ToolProblem(error.message.text) from None
    return {**_settings_file_result(found), "start_values": found.filled}


def set_ports(settings_file: str, ports: list[dict]) -> dict:
    """Write the ports of an EM model into its settings file, in place of those it has. Only ports that the
    designer agreed to: ask where the ports are and what they refer to.

    ports: one entry per port:
      portnumber: 1, 2, ...
      source_layernum: the GDS layer with its shape (inspect_layout: port_shapes), one layer per port
      direction "Z" with from_layername and to_layername: between two layers of the stackup, e.g. ground to signal
      direction "X" or "Y" ("-X", "-Y": other polarity) with target_layername: in the plane of a metal layer,
      where the shape fills a gap
      port_Z0: ohm, default 50. voltage: default 1; 0: not excited
    Run check_model afterwards. A model whose script was changed by hand is refused."""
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
    """Open a model (settings file or model script) in setupSim, the program with a window, on the screen of the
    computer where this server runs. Only when the designer asked for it. setupSim shows the same model, its
    build, its run and its results, and stays open when this server ends."""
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


def show_fields(model_folder: str, field: str = "", frequency_number: int | None = None,
                range_db: float | None = None, cut_layer: str = "", view: str = "", picture_file: str = "",
                zoom: float | None = None, center_um: list[float] | None = None) -> dict:
    """Show fields, currents or temperatures of a result in the field viewer of setupSim. Use this whenever the
    designer wants to see them; never write a plot script of your own.

    Without picture_file a window opens on the screen of this computer, where the designer chooses everything
    else; you don't see it. With picture_file (.png), no window opens and you can read the picture; for a
    confidential design, ask first.

    model_folder: a model that was solved with field output.
    field: e.g. E_real, B_real, J_s_real; a wrong name is answered with the names that the files have.
    frequency_number: for several frequencies, counted from 1.
    range_db: logarithmic colors, this many dB down from the largest value.
    cut_layer: cut the model open just above this layer of the stackup, e.g. TopMetal2: needed to see a metal
    layer from above (view Z+), where the simulation box hides it.
    view: X+, X-, Y+, Y-, Z+ (from above), Z-, ISO.
    zoom, center_um: for a picture: zoom 3 shows the model three times as large, around [x, y, z]."""
    folder = _folder(model_folder)
    simulator, _ = _simulator_of(folder)
    files = [result.path for result in simulator.results(folder) if result.kind == "fields"]
    if not files:
        raise ToolProblem(f"{folder} has no fields: the field output must be set before the model is solved "
                          "(describe_settings: the settings of the field output).")
    view = view.upper()
    if view not in ("",) + VIEWS:
        raise ToolProblem(f"view is one of {', '.join(VIEWS)}.")
    if frequency_number is not None and frequency_number < 1:
        raise ToolProblem("frequency_number counts from 1.")
    if range_db is not None and range_db <= 0:
        raise ToolProblem("range_db is a positive number of dB.")
    options = ["--simulator", simulator.name]
    for name, value in (("--array", field), ("--cycle", frequency_number), ("--log-range-db", range_db),
                        ("--clip-layer", cut_layer), ("--view-axis", view)):
        if value not in ("", None):
            options += [name, str(value)]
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
    """Show the S-parameter files of a model as plots in the result viewer of setupSim, a window on the screen of
    this computer, when the designer wants to see curves. You don't see the window; for numbers, use
    sparameter_summary and passive_values."""
    folder = _folder(model_folder)
    command = _viewer_command("result_viewer")
    _needs_a_screen()
    _open_window(command + [folder], folder, "The result viewer")
    return {"opened": folder, "in": "the result viewer of setupSim, on the screen of this computer"}


def show_model(model_folder: str) -> dict:
    """Show a model that was built in the viewer of its simulator (gmsh, AppCSXCAD), a window on the screen of
    this computer, when the designer wants to see the model or its mesh. You don't see the window."""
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


def choosing_settings() -> str:
    """The sections of the guide on choosing settings and on what to ask the designer: short enough to be read
    before every model, which the whole guide is not. The server offers them as the resource CHOICES."""
    guide = agents_guide()
    first, after = CHOICES_SECTIONS
    start = guide.find(first)
    end = guide.find(after, start)
    if start < 0 or end < 0:
        raise ToolProblem("The guide for assistants of this installation has no section on choosing settings.")
    return guide[start:end].strip() + "\n"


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
    """Where the build of a model is: state (waiting, running, finished, failed, stopped, interrupted), the last
    lines of its log, and when it has finished, what solving the model will need.

    wait_seconds: answer when the build has ended, or after this time (at most 300 s). Use it in place of a shell,
    ask again while it is running, and tell the designer when it takes long. With failed, the log says why."""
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
    """End the build of a model, when the designer says so. The model is not there then."""
    folder = _folder(model_folder)
    status = _build_of(folder).stop(wait=60)
    return {"model_folder": folder, "state": status["state"], "message": status.get("message", "")}


# -------------------------------------------------------------------------------------------- a model that is built

def estimate_model(model_folder: str) -> dict:
    """What solving a model that was built will need: its size, the peak memory, and what can be said about the
    run time, each with what it is based on. A value that is None is not known: don't fill it in. For openEMS the
    time is the least that a run takes."""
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
    """The results of a model in numbers, also while its run goes on: size, time and memory of the run, the
    S-parameter files with ports and frequency range, temperatures (in kelvin) of the model, of each heat source
    and device, and where the heat leaves the model. problem: why a file could not be read. null: not in the file."""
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


_not_solved = result_numbers.ports_not_solved_in_the_run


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
    """Numbers from S-parameter files (Touchstone), of a model or from elsewhere: ports, frequency range,
    reference impedance, whether the data are passive and reciprocal, and per S-parameter the lowest and highest
    dB value with its frequency, and dB and phase at frequencies_hz (at the nearest point of the file).

    files: several to compare, e.g. raw and de-embedded. parameters: e.g. ["S11", "S21"].
    passive false: tell the designer, with the frequency: the result is wrong there.
    ports_not_solved: ports that the run did not excite; passive is null then."""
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
    """Inductance or capacitance, resistance, Q and self-resonance of an inductor or capacitor, from an
    S-parameter file with one or two ports. Units are in the names (inductance_h, capacitance_f).

    device: "inductor" or "capacitor".
    connection, for two ports: "differential", "single_ended" (port 2 grounded) or "series" (the series branch
    of the pi model). Q and self-resonance differ a lot between them: ask the designer how the device is
    connected in the circuit, don't choose one yourself."""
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
    """Write the S-parameters of a file (all ports solved) in another form, as a new Touchstone file that the
    other tools take. Use this, never a script of your own.

    operation:
    - "mixed_mode": pairs = [[positive port, negative port], ...]; ports in no pair stay single-ended. Ask the
      designer which ports form a pair. names says what each S-parameter of the output is (S21 -> Sdd21); cmrr is
      the common-mode rejection.
    - "renormalize": z0_ohm, one value or one per port.
    - "terminate": terminations = {"3": 50, "2": "short"} (ohm, "open" or "short"); the other ports are numbered
      again.
    - "cascade": second_file, whose port 1 is connected to port 2 of file.
    output_file: default <name>_<operation>.sNp next to the input."""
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
    """The figures of merit of a device, from an S-parameter file with all ports solved. Use this, never
    formulas of your own. notes has the definitions.

    device and ports (role -> port number, defaults in brackets):
    - "transformer": primary (1), secondary (2)
    - "balun": input (1), outputs ([2, 3], positive first)
    - "coupler": input, through, coupled, isolated: no defaults, ask the designer
    - "power_divider": input (1), outputs ([2, 3])
    - "line": input (1), output (2), with length_um between the ports
    pairs: for a differential transformer or line in a file with four ports, [[+, -], [+, -]], primary first.
    frequencies_hz: values at these frequencies. fmin_hz, fmax_hz: the band for lowest and highest values; ask
    the designer for the band of the device."""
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
    """Fit an equivalent circuit to an S-parameter file (all ports solved) and write it as a SPICE netlist,
    with snp2le. Use this for every circuit model; never write a fit yourself. Pass on notes: they say how good
    the model is.

    structure: "?" returns the list (inductor-pi, inductor-wideband, mim-cap, tline-rlgc, ...); "" is a universal
    passive fit without physical elements. Ask the designer which circuit they want when the device does not say
    it: snp2le does not check that the structure fits the device.
    extraction_frequency_hz: for structures with values at one frequency. fit_from_hz, fit_to_hz: the range.
    netlist_format: "ngspice", "xyce" or "vacask". show_plot: also opens snp2le's window with data and model."""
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
    (~/.gds2sim/targets.toml), which setupSim uses too."""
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
    """A look at a target before a run: does it answer, free memory, real cores, a solver that runs there
    already. With model_folder: are the programs of the model there, and does its estimated memory fit. An error
    in messages: the run can't start there."""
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
    estimate (check_target, estimate_model). The run goes on when this server ends, and setupSim shows it too;
    follow it with simulation_status.

    target: a name of list_targets. Empty: this computer, or its Linux for a solver that needs it.
    memory_limit_gb: the run is stopped when it uses more. fields: a server also sends back the large field files.
    earlier_results: when the folder has results of an earlier run, the run is refused with their list. Ask the
    designer: "delete" removes them first, "keep" lets the run overwrite what it writes again."""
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
    """Where the run of a model is: state (waiting, running, finished, failed, stopped, interrupted), steps,
    progress, peak memory, the version of the solver, and the last lines of the log.

    wait_seconds: answer when the run has ended, or after this time (at most 300 s). Use it in place of a shell,
    and ask again while it is running."""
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
