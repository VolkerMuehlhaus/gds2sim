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
"""What an openEMS model will need: its cells, its time step, and the time that the excitation pulse takes.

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
from ..base import Estimate, amount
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
    found = Estimate(size=cells, counted="cells", numbers={"ports_to_solve": ports},
                     basis=["Cells: the grid of the model, as openEMS counts them."])
    if "time_step_s" not in said or "pulse_time_steps" not in said:
        if ask:
            found.notes.append(NO_PROGRAM)
        return found
    found.numbers.update(time_step_s=said["time_step_s"], pulse_time_steps=said["pulse_time_steps"])
    found.basis.append("Time step and length of the excitation pulse: openEMS itself, which set up the model without "
                       "solving it.")
    engine = run.get("engine") or engines.chosen()
    speed, size = engines.speed_for(engine, cells)
    found.numbers["engine"] = engine or "default"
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
