########################################################################
#
# Copyright 2025 Volker Muehlhaus and IHP PDK Authors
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
"""What an openEMS model will need: its cells, its memory, its time step, and the time that the excitation pulse takes.

The memory follows from the cells and the engine: a straight line for each engine, through measured runs (MEMORY_GB).

The run time of an openEMS model is the number of time steps times the time for one step:

- The time for one step is the number of cells divided by the speed of the engine. The speed test of the engines
  (engines.py) measures that speed on this computer, in million cells per second, and stores it.
- The time step follows from the smallest cell, and the length of the excitation pulse from the frequency range.
  openEMS itself says both when it sets up the model, without solving it: that takes seconds.
- How many time steps the run needs after the pulse depends on the structure: it ends when the energy has decayed
  to the energy limit, and a structure that resonates needs many times the pulse. This part can't be calculated.

So the estimate is the time for the excitation pulse of each port: a run takes at least that long.

Loads no openEMS: the program openEMS is started in a process of its own.
"""

import json
import os
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree

from ...core.messages import ModelError
from ..base import Estimate, amount, gb
from . import this_computer

_DIMENSIONS_RE = re.compile(r"FDTD simulation size: *(\d+)x(\d+)x(\d+) *--> *(\d+) FDTD cells")
_TIMESTEP_RE = re.compile(r"FDTD timestep is: *([\d.eE+-]+) s")
_PULSE_RE = re.compile(r"Excitation signal length is: *(\d+) timesteps")

NO_PROGRAM = ("The program openEMS was not found on this computer, so the time step and the length of the excitation "
              "pulse are not known.")
NO_SPEED = ("The speed of the openEMS engines on this computer is not known yet, so there is no run time estimate. "
            "Measure it once: in setupSim with Simulator > openEMS Engines, or with "
            "'python -m gds2sim.simulators.openems.engines --compare'.")
ROUGH = ("The speed test is a rough guide: real models can be slower than its test models, and the run goes on after "
         "the pulse until the energy has decayed, which takes longer for a structure that resonates.")

# The peak memory of a run in GB: (offset, per million cells) for each engine, "" is the default engine of openEMS.
# Straight lines by least squares through runs of 2026-12-30: openEMS 0.37.0.post1.dev69 on Windows, a line and an
# inductor model at four mesh sizes with each engine, and nine examples of setupSim (0.26 to 9.0 million cells) with the
# GPU engine. Boundaries PEC and MUR: no model with PML was measured.
#   million cells      0.61   2.00   7.24  20.49
#   default engine     0.11   0.16   0.78   2.05 GB
#   new CPU engine     0.11   0.14   0.45   1.19 GB
#   GPU engine         0.21   0.27   0.54   1.60 GB    and of an NVIDIA graphics card: 124, 165, 303, 670 MiB
MEMORY_GB = {"": (0.0, 0.101), "cpu": (0.032, 0.0566), "gpu": (0.178, 0.0651)}
GRAPHICS_CARD_GB = (0.105, 0.0268)      # what the GPU engine takes of the memory of the graphics card
# The upper value is the line times MEMORY_MARGIN[0] plus MEMORY_MARGIN[1] GB: every measured run is below that
# (tests/test_estimates.py has the runs).
MEMORY_MARGIN = (1.1, 0.1)
MEMORY_LEAST = 0.1                      # GB: no measured run needed less
MEASURED_UP_TO = 20.5e6                 # cells of the largest measured model
MEMORY_BASIS = ("Memory: a straight line through measured runs with the {engine} (openEMS 0.37 on Windows, models of "
                "0.3 to 20 million cells with PEC and MUR boundaries, none with PML). The upper value lies above every "
                "one of these runs.")
GRAPHICS_CARD_BASIS = "Memory of the graphics card: measured in the same runs, with one NVIDIA graphics card."
GRAPHICS_CARD_NOTE = "The GPU engine also needs about {memory} GB of the memory of the graphics card."
LOSS_TANGENT = ("The model has dielectrics with a loss tangent, which need more memory and time. None of the measured runs had "
                "any, so there is no estimate of the memory.")
EXTRAPOLATED = ("This model is larger than the largest one that was measured (20 million cells): its memory is "
                "extrapolated.")


def program ():
    """The program openEMS of this computer with its folder, None if it is not found"""
    this_computer.use_folder()
    folder = os.environ.get(this_computer.VARIABLE) if this_computer.WINDOWS else None
    if folder and os.path.isfile(os.path.join(folder, "openEMS.exe")):
        return os.path.join(folder, "openEMS.exe")
    return shutil.which("openEMS")


def grid_cells (model_file):
    """The cells of the grid of a model file, as openEMS counts them: the product of the numbers of its mesh lines"""
    try:
        grid = xml.etree.ElementTree.parse(model_file).getroot().find(".//RectilinearGrid")
        cells = 1
        for axis in "XYZ":
            cells *= len(grid.find(axis + "Lines").text.split(","))
        return cells
    except (OSError, AttributeError, xml.etree.ElementTree.ParseError) as error:
        raise ModelError(f"The openEMS model {model_file} can't be read ({type(error).__name__}: {error}). "
                         "Build it again.") from None


def has_loss_tangent (model_file):
    """Does a model file have dielectrics with a loss tangent (util_debye_fit.py)?"""
    try:
        with open(model_file, encoding="utf-8", errors="replace") as f:
            return any("<DebyeMaterial" in line for line in f)
    except OSError:
        return False


def ask_openems (model_file, timeout=600):
    """What openEMS says about a model when it sets it up, without solving it.

    Returns:
        {'cells', 'time_step_s', 'pulse_time_steps'}, without the values that it did not print. {} if the program
        openEMS is not found on this computer, or does not answer.
    """
    openems = program()
    if openems is None:
        return {}
    # openEMS writes the files of its probes into the folder where it runs: not into the folder of the model
    with tempfile.TemporaryDirectory(prefix="gds2sim_estimate_", ignore_cleanup_errors=True) as folder:
        shutil.copy(model_file, os.path.join(folder, "model.xml"))
        try:
            text = subprocess.run([openems, "model.xml", "--no-simulation", "-v"], cwd=folder, stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
                                  ).stdout.decode("utf-8", errors="replace")
        except (OSError, subprocess.SubprocessError):
            return {}
    found = {}
    for name, pattern, group, kind in (("cells", _DIMENSIONS_RE, 4, int), ("time_step_s", _TIMESTEP_RE, 1, float),
                                       ("pulse_time_steps", _PULSE_RE, 1, int)):
        match = pattern.search(text)
        if match:
            found[name] = kind(match[group])
    return found


def memory (engine, cells):
    """What a run with this engine needs for a model with so many cells.

    Returns:
        ((typical, upper) in GB, GB of the graphics card or None). (None, None) for an engine that was not measured.
    """
    if engine not in MEMORY_GB:
        return None, None
    offset, per_million = MEMORY_GB[engine]
    typical = max(offset + per_million * cells / 1e6, MEMORY_LEAST)
    factor, more = MEMORY_MARGIN
    card = GRAPHICS_CARD_GB[0] + GRAPHICS_CARD_GB[1] * cells / 1e6 if engine == "gpu" else None
    return (typical, typical * factor + more), card


def read_run (folder):
    """What build() wrote about the run of the model in a folder (run.py)"""
    from .run import RUN_FILE
    try:
        with open(os.path.join(folder, RUN_FILE), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        raise ModelError(f"{folder} has no openEMS model: build it first.") from None


def estimate (folder, ask=True):
    """The Estimate of the openEMS model in a folder.

    Args:
        ask: False: don't start openEMS for the time step, only count the cells of the grid
    """
    from . import engines
    run = read_run(folder)
    model_file = os.path.join(folder, run["models"][0])
    ports = len(run["models"])
    cells = grid_cells(model_file)
    said = ask_openems(model_file) if ask else {}
    cells = said.get("cells", cells)
    engine = run.get("engine") or engines.chosen()
    found = Estimate(size=cells, counted="cells", numbers={"ports_to_solve": ports, "engine": engine or "default"},
                     basis=["Cells: the grid of the model, as openEMS counts them."])
    lossy = has_loss_tangent(model_file)
    if lossy:
        found.notes.append(LOSS_TANGENT)
    found.memory_gb, card = (None, None) if lossy else memory(engine, cells)
    if found.memory_gb:
        found.basis.append(MEMORY_BASIS.format(engine=engines.LABELS[engine]))
        if card:
            found.numbers["graphics_card_memory_gb"] = round(card, 2)
            found.basis.append(GRAPHICS_CARD_BASIS)
            found.notes.append(GRAPHICS_CARD_NOTE.format(memory=gb(card)))
        if cells > MEASURED_UP_TO:
            found.notes.append(EXTRAPOLATED)
    if "time_step_s" not in said or "pulse_time_steps" not in said:
        if ask:
            found.notes.append(NO_PROGRAM)
        return found
    found.numbers.update(time_step_s=said["time_step_s"], pulse_time_steps=said["pulse_time_steps"])
    found.basis.append("Time step and length of the excitation pulse: openEMS itself, which set up the model without "
                       "solving it.")
    speed, size = engines.speed_for(engine, cells)
    if speed is None:
        found.notes.append(NO_SPEED)
        return found
    per_step = cells / (speed * 1e6)
    found.seconds = per_step * said["pulse_time_steps"] * ports
    found.time_is = (f"the excitation pulse{'s' if ports > 1 else ''} of {ports} port{'s' if ports > 1 else ''} "
                     f"({amount(said['pulse_time_steps'])} time steps each): the run takes at least that long")
    found.numbers.update(speed_mcells_per_s=speed, seconds_per_1000_time_steps=round(per_step * 1000, 3))
    found.basis.append(f"Time for one time step: cells divided by the speed of the engine. The speed test of this "
                       f"computer measured {speed:.0f} million cells per second for the {engines.LABELS[engine]} with "
                       f"its {engines.SIZE_LABELS[size]} ({amount(engines.cells(size))} cells).")
    found.notes.append(ROUGH)
    if run.get("calibration_lines"):
        count = len(run["calibration_lines"])
        found.notes.append(f"The {count} calibration line{'s' if count > 1 else ''} of the port walls are solved "
                           "first. They are small models, and are not in this estimate.")
    return found


def main (argv=None):
    import argparse
    parser = argparse.ArgumentParser(prog="python -m gds2sim.simulators.openems.estimate", description=__doc__.splitlines()[0])
    parser.add_argument("folder", help="the folder of an openEMS model")
    args = parser.parse_args(argv)
    try:
        found = estimate(args.folder)
    except ModelError as error:
        print(error.message)
        return 1
    print(found.text() or "No estimate.")
    for line in found.basis + found.notes:
        print(" - " + line)
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main())
