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
"""One step of a run plan. The simulators write the plan, the code in this folder runs it.

A build leaves the plan of its model in the folder of the model (gds2sim_run/plan.json), so that the model can be run
later, and by another program than the one that built it:

    run.start(run.read_plan(folder), "wsl")

All that a run keeps in the folder of a model is in this one folder gds2sim_run, apart from the files of the solver:
the plan, the record of the run (status.json), its log (log.txt) and, while a step runs, the files that start it.
"""

import dataclasses
import json
import os

RUN_FOLDER = "gds2sim_run"      # in the folder of a model. With "/" in the names below: also on a server
PLAN_FILE = RUN_FOLDER + "/plan.json"
PLAN_FORMAT = 1


@dataclasses.dataclass(frozen=True)
class Step:
    """One step of a run plan: a program that is started in the folder of the model."""
    label: str              # for the designer
    program: str            # 'palace', 'ElmerSolver', or 'python' for a module of this package
    arguments: tuple
    folder: str
    makes: tuple = ()       # files that exist after the step, relative to the folder
    processes: int = 0      # MPI processes. 0: as many as the computer is set up for. Elmer needs the number that
    #                         its mesh was divided for
    key: str = None         # a file that names what the step solves. If the folder in result_of holds a copy of it
    #                         with the same content (cal.key), the result there is still good and the step is left out
    result_of: str = None
    needs: tuple = ()       # the files and folders that the program reads, relative to the folder. A run on a server
    #                         copies them there
    results: tuple = ()     # what a server sends back: files and folders, a name may have a * in it
    large: tuple = ()       # names in the results that a server only sends back on request: field output
    also_after_failure: bool = False    # run it also when an earlier step failed or was stopped, on what is there


class Plan (list):
    """The steps of a run plan as read_plan() found them in the folder of a model"""
    simulator = ""      # the name of the simulator that built the model


def write_plan (folder, steps, simulator=""):
    """Keep a run plan in the folder of its model. The folder itself is not written into the file: the plan stays
    good when the folder is moved or copied."""
    steps = list(steps)
    if any(os.path.abspath(step.folder) != os.path.abspath(folder) for step in steps):
        raise ValueError("The steps of a run plan must be in the folder of its model.")
    data = {"format": PLAN_FORMAT, "simulator": simulator,
            "steps": [{name: value for name, value in dataclasses.asdict(step).items() if name != "folder"}
                      for step in steps]}
    path = os.path.join(folder, *PLAN_FILE.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".new", "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    os.replace(path + ".new", path)
    return path


def step_file (index, kind):
    """The name of a file of one step of a run, relative to the folder of the model: its script ('sh') and the
    session number of its processes ('session'), on a server also its 'log' and its 'exit' code. Numbered as in
    the log: step 1 is the first."""
    return f"{RUN_FOLDER}/step_{index + 1}.{kind}"


def read_plan (folder):
    """The run plan that a build left in the folder of a model.

    Returns:
        Plan: a list of Step, with the name of the simulator. None: no model was built in this folder, or by a
        version that left no plan.
    """
    from .targets import RunError
    path = os.path.join(folder, *PLAN_FILE.split("/"))
    if not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if data["format"] != PLAN_FORMAT:
            raise RunError(f"{path} was written by a newer version of gds2sim (format {data['format']}). "
                           "Build the model again.")
        known = {field.name: field.type for field in dataclasses.fields(Step)}
        plan = Plan()
        plan.simulator = data.get("simulator", "")
        for raw in data["steps"]:
            values = {name: tuple(value) if isinstance(value, list) else value
                      for name, value in raw.items() if name in known}
            plan.append(Step(folder=os.path.abspath(folder), **values))
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise RunError(f"{path} can't be read ({type(e).__name__}: {e}). Build the model again.") from None
    return plan
