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

"""Read the model of a model script without building it.

    python -m gds2sim.scripting.read_script model.py            what was read, the checks, a mesh size
    python -m gds2sim.scripting.read_script model.py --json     the same for a program

The script runs as itself, up to the place where it builds its first model: create_palace(), create_elmer(),
create_elmer_thermal(), create_openems(), create_mom25d() or create_model(). There, the model is read and checked
with the simulator (read() and check()), and the script ends. Nothing is meshed, written for the solver or solved.

A script is code and runs as code: a program that reads scripts for someone else starts this module as a process of
its own, with the command above. A script of gds2openEMS that calls setupSimulation() itself builds no model through
these functions, so there is nothing to read from it.
"""

import contextlib
import dataclasses
import importlib
import io
import json
import os
import runpy
import sys

from ..core import messages
from ..core import settings as util_settings
from ..core.messages import ModelError

# the modules whose create_model() builds a model, with the simulator if the module builds for one only
WORKFLOW_MODULES = {"gds2sim.scripting.util_simulation_setup": None,
                    "gds2sim.simulators.openems.util_simulation_setup": "openems"}


class _ModelFound (BaseException):
    """Ends the script where it would build its model. Not an Exception: a script's own try/except must not catch
    it."""


@dataclasses.dataclass
class ScriptModel:
    """The first model of a script."""
    script: str
    simulator: object           # the Simulator
    settings: dict              # as the script passed them to create_...()
    model: object = None        # from read() of the simulator. None: reading failed, see error
    error: ModelError = None
    excite_ports: list = None   # the ports that the script solves, as it passed them to create_...(). None: all

    @property
    def messages (self):
        """The warnings and notes of reading the model, what the simulator can't do with it, and the error if
        reading failed: list of Message"""
        if self.model is None:
            return [self.error.message]
        return list(self.model.messages) + list(self.simulator.check(self.model))


def read_model (script, overrides=None):
    """Run a model script up to its first model, and read that model.

    Args:
        script: path of the model script
        overrides (dict): other values for some settings, e.g. {'refined_cellsize': 1.0}

    Returns:
        ScriptModel

    Raises ModelError if the script ends without building a model through create_...(). An error of the script
    itself is raised as it is.

    The script runs in this process, in its own folder, with its output printed. Afterwards the working folder, the
    arguments and the functions of the library are as before.
    """
    from . import old_names
    from .. import simulators
    old_names.redirect()        # a script that says gds2palace or gds2openEMS runs with gds2sim

    script = os.path.abspath(script)
    if not os.path.isfile(script):
        raise ModelError(f"The model script {script} doesn't exist.")
    replaced = []
    for name, simulator in WORKFLOW_MODULES.items():
        try:
            module = importlib.import_module(name)
        except ImportError:
            continue        # openEMS without its Python modules: such a script fails by itself, with its message

        def create_model (*args, _simulator=simulator, **kwargs):
            settings = kwargs.get("settings")
            if settings is None:
                settings = next((value for value in reversed(args) if isinstance(value, dict)), None)
            excite_ports = kwargs.get("excite_ports", args[0] if args and isinstance(args[0], (list, tuple)) else None)
            raise _ModelFound(_simulator, settings, excite_ports)

        replaced.append((module, module.create_model))
        module.create_model = create_model

    before = (os.getcwd(), list(sys.argv), list(sys.path))
    found = None
    try:
        # as "python model.py" in the folder of the script
        os.chdir(os.path.dirname(script))
        sys.argv = [script]
        sys.path.insert(0, os.path.dirname(script))
        runpy.run_path(script, run_name="__main__")
    except _ModelFound as stop:
        found = stop.args
    finally:
        for module, original in replaced:
            module.create_model = original
        os.chdir(before[0])
        sys.argv[:], sys.path[:] = before[1], before[2]
    if found is None or found[1] is None:
        raise ModelError(f"{os.path.basename(script)} ended without building a model through create_palace(), "
                         "create_elmer(), create_elmer_thermal(), create_openems() or create_mom25d().")

    name, settings, excite_ports = found
    settings.update(overrides or {})
    simulator = simulators.get(name or util_settings.simulator_of(settings))
    result = ScriptModel(script, simulator, settings, excite_ports=list(excite_ports) if excite_ports else None)
    try:
        result.model = simulator.read(settings)
    except ModelError as error:
        result.error = error
    return result


def report (script, overrides=None):
    """What a program wants to know about the model of a script, as plain data: the simulator, the messages of
    reading and checking it, and the mesh size that the simulator suggests. The output of the script is in 'output'.
    A script that can't be read gives 'error'."""
    output = io.StringIO()
    try:
        with contextlib.redirect_stdout(output):
            found = read_model(script, overrides)
            advice = found.simulator.suggest_mesh_size(found.model) if found.model is not None else None
    except ModelError as error:
        return {"script": os.path.abspath(script), "error": str(error), "output": output.getvalue()}
    except SystemExit as stop:      # a script that stops itself with a message, as read_gds() does
        return {"script": os.path.abspath(script), "output": output.getvalue(),
                "error": f"The script stopped before it built a model{'' if stop.code in (None, 0) else f': {stop.code}'}."}
    said = found.messages
    data = {"script": found.script, "simulator": found.simulator.name, "simulator_label": found.simulator.label,
            "messages": [dataclasses.asdict(message) for message in said],
            "errors": sum(message.level == messages.ERROR for message in said),
            "mesh_size": None, "output": output.getvalue()}
    if found.model is not None:
        model = found.model
        data.update(model={"name": model.model_basename, "folder": model.sim_path, "unit_m": model.unit,
                           "refined_cellsize": model.settings.get("refined_cellsize"),
                           "ports": len(getattr(model.simulation_ports, "ports", None) or [])},
                    mesh_size={**advice.as_dict(), "text": advice.text()})
    return data


def overrides_of (items):
    """{'refined_cellsize': 1.0} of ['refined_cellsize=1.0']: the values of --set, as Python literals where they are"""
    import ast
    overrides = {}
    for item in items:
        key, _, value = item.partition("=")
        try:
            overrides[key.strip()] = ast.literal_eval(value.strip())
        except (ValueError, SyntaxError):
            overrides[key.strip()] = value.strip()
    return overrides


def main (argv=None):
    import argparse
    parser = argparse.ArgumentParser(prog="python -m gds2sim.scripting.read_script",
                                     description="Read and check the model of a model script, without building it.")
    parser.add_argument("script")
    parser.add_argument("--set", action="append", default=[], metavar="KEY=VALUE",
                        help="another value for a setting, as a Python literal")
    parser.add_argument("--json", action="store_true", help="print the result as JSON, for a program")
    args = parser.parse_args(argv)
    data = report(args.script, overrides_of(args.set))
    if args.json:
        print(json.dumps(data, indent=1, default=str))
    elif "error" in data:
        print("ERROR:", data["error"])
    else:
        print(f"{os.path.basename(data['script'])}: {data['simulator_label']} model")
        for message in data["messages"]:
            print(" ", messages.Message(**message))
        if data["mesh_size"]:
            print(" ", data["mesh_size"]["text"])
            for line in data["mesh_size"]["basis"] + data["mesh_size"]["notes"]:
                print("   ", line)
    return 1 if data.get("error") or data.get("errors") else 0


if __name__ == "__main__":
    sys.exit(main())
