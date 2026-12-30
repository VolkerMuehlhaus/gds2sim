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
"""Build the model of a model script, without a window.

    python -m gds2sim.scripting.build_script model.py [--set KEY=VALUE ...]

    build(script, overrides)                    read the first model of the script and build it: (ScriptModel, Built)
    start(script, model_folder, overrides)      the same as a run of its own, which goes on when the program that
                                                started it ends: with log, state and stop, see gds2sim.run
    find(model_folder)                          that run, or None

The script runs up to the place where it would build its first model (read_script.py). That model is built by its
simulator: mesh, input files of the solver, the calibration standards of port walls, and the run plan. No window
opens, and nothing is solved: what the script does after its first create_...() doesn't happen, so a script that
builds several models gets only the first one built here.

A build as a run keeps its record in <model folder>/gds2sim_build, not in the folder of the model itself: there, the
record is the one of the solver run, and setupSim shows it as that.
"""

import os
import sys

from ..core import messages
from ..core.messages import ModelError
from . import read_script

BUILD_FOLDER = "gds2sim_build"      # in the folder of a model: the record and the log of a build that ran as a run
STEP_LABEL = "Build the model"
BUILT_LINE = "[gds2sim] Model built: "      # in the log, in front of the folder of the model


def build (script, overrides=None):
    """Read the first model of a model script and build it.

    Returns:
        (ScriptModel, Built)

    Raises ModelError if the model can't be read or built, or if the check of its simulator has an error.
    """
    found = read_script.read_model(script, overrides)
    if found.model is None:
        raise found.error
    wrong = [message for message in found.simulator.check(found.model) if message.level == messages.ERROR]
    if wrong:
        raise ModelError(wrong[0].text, wrong[0].setting, wrong[0].layer)
    before = os.getcwd()
    try:
        os.chdir(os.path.dirname(found.script))     # as the script would build it: in its own folder
        os.makedirs(found.model.sim_path, exist_ok=True)
        built = found.simulator.build(found.model, found.excite_ports)
    finally:
        os.chdir(before)
    return found, built


def job_folder (model_folder):
    return os.path.join(os.path.abspath(model_folder), BUILD_FOLDER)


def find (model_folder):
    """The build of a model folder that was started with start(), as a Job of gds2sim.run, or None"""
    from .. import run
    return run.find(job_folder(model_folder))


def step (script, model_folder, overrides=None):
    """The step of a run that builds the model of a script"""
    from ..run import Step
    arguments = ["-m", "gds2sim.scripting.build_script", os.path.abspath(script)]
    for key, value in (overrides or {}).items():
        arguments += ["--set", f"{key}={value!r}"]
    return Step(STEP_LABEL, "python", tuple(arguments), job_folder(model_folder))


def start (script, model_folder, overrides=None, detached=True):
    """Build the model of a script as a run on this computer, which goes on when this program ends.

    Args:
        model_folder: the folder that the model of the script is built in (sim_path of the model that
            read_script.read_model() or report() gave)
        detached: False ends the build with the program that started it (for tests)

    Returns:
        Job of gds2sim.run: status(), log(), stop(), wait()

    Raises RunError while the model is being built or solved already.
    """
    from .. import run
    solving = run.find(model_folder) if os.path.isdir(model_folder) else None
    if solving is not None and solving.status()["state"] in run.job.GOING:
        raise run.RunError(f"The model in {model_folder} is being solved. Stop that run first, or wait.")
    building = find(model_folder)
    if building is not None and building.status()["state"] in run.job.GOING:
        raise run.RunError(f"The model in {model_folder} is being built already.")
    os.makedirs(job_folder(model_folder), exist_ok=True)
    return run.start([step(script, model_folder, overrides)], detached=detached)


def main (argv=None):
    import argparse
    parser = argparse.ArgumentParser(prog="python -m gds2sim.scripting.build_script",
                                     description="Build the first model of a model script, without a window.")
    parser.add_argument("script")
    parser.add_argument("--set", action="append", default=[], metavar="KEY=VALUE",
                        help="another value for a setting, as a Python literal")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)     # a log that is followed while the model is built
    try:
        found, built = build(args.script, read_script.overrides_of(args.set))
    except ModelError as error:
        print(error.message, flush=True)
        return error.exit_code or 1
    for message in built.messages:
        print(message)
    print(BUILT_LINE + built.folder, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
