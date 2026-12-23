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
"""run_simulation(): a model script starts the solver for the model that it has just built, waits for the end and shows
the log. Used by the last lines of the scripts that setupSim writes, as simulation_setup.run_simulation().

The run is the one that setupSim starts: the run plan in the folder of the model, on this computer or in its WSL.
"""

import os
import subprocess
import sys
import time

from .job import GOING, missing_programs, start
from .plan import read_plan
from .targets import RunError, target_here

INSTALLATION = "https://github.com/VolkerMuehlhaus/gds2sim/blob/main/doc/installation.md"

# A program that runs a model script and starts the solver itself (setupSim) sets this to True: run_simulation() then
# only says that it was called
started_by_program = False


def run_simulation (settings, run_command=None):
    """Solve the model that a script has built, and wait for the end. For model scripts: after an error, the script
    ends with a message. Ctrl+C stops the simulation.

    Args:
        settings (dict): the settings of the model, after create_palace(), create_elmer(), create_elmer_thermal() or
            create_openems()
        run_command (string or list): your own command that starts the solver, run in the folder of the model. None:
            gds2sim starts the solver, for Palace on Windows in WSL

    Returns:
        string: the folder of the model, with the results. None if nothing was solved here: for a preview, and when a
            program such as setupSim runs the script, because it starts the solver after the script
    """
    values = {str(name).lower(): value for name, value in settings.items()}
    folder = os.path.abspath(values["sim_path"])
    if started_by_program:
        print("The solver is not started by the script: the program that runs the script does that.")
        return None
    if values.get("preview_only"):
        print("Note: nothing to solve, this is only a preview (settings['preview_only']).")
        return None
    try:
        if run_command:
            _own_command(folder, run_command)
        else:
            _run_plan(folder)
    except RunError as error:
        print(f"ERROR: {error}", flush=True)
        sys.exit(1)
    return folder


def _own_command (folder, command):
    print(f"Starting the simulation with {command!r} in {folder}", flush=True)
    # a list needs the shell on Windows only, for .bat files and commands such as "start"
    shell = isinstance(command, str) or sys.platform == "win32"
    try:
        code = subprocess.run(command, shell=shell, cwd=folder).returncode
    except OSError as error:
        raise RunError(f"The command {command!r} could not be started: {error}") from None
    if code:
        raise RunError(f"The command {command!r} ended with exit code {code}.")


def _run_plan (folder):
    plan = read_plan(folder)
    if plan is None:
        raise RunError(f"No model to solve in {folder}.")
    target = target_here(plan)
    where = "in WSL" if target.type == "wsl" else "on this computer"
    missing = missing_programs(plan, target)
    if missing:
        raise RunError(f"{', '.join(os.path.basename(name) for name in missing)} was not found {where}. "
                       f"How to install the solver: {INSTALLATION}")
    job = start(plan, target)
    print(f"Simulation started {where}, Ctrl+C stops it. Its log is {job.log_path}", flush=True)
    position = 0
    try:
        while True:
            status = job.status()       # before the log, so that no line written until the end is missed
            text, position = job.log(position)
            _show(text)
            if status["state"] not in GOING:
                break
            time.sleep(0.3)
    except KeyboardInterrupt:
        print("Stopping the simulation ...", flush=True)
        job.stop()
        raise RunError("The simulation was stopped.") from None
    if status["state"] != "finished":
        ended = "failed" if status["state"] == "failed" else f"is {status['state']}"
        raise RunError(f"The simulation {ended}. {status['message']}".rstrip())


def _show (text):
    if text:
        # a console or log file of Windows doesn't have every character of a solver's log
        encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
        text = text.replace("\r\n", "\n")       # Windows makes line ends of its own out of each \n
        sys.stdout.write(text.encode(encoding, "replace").decode(encoding))
        sys.stdout.flush()
