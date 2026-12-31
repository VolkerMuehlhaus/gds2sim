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
"""The run command of a MoM 2.5D model, the one step of its run plan:

    python -m gds2sim.simulators.mom25d.run <folder of the model>

It runs in the Python of gds2sim, starts runner.py with the python of the mom25d environment (this_computer.py),
passes on its lines, and writes the Touchstone file from what the runner returns. An earlier result is removed
first, so that the folder never keeps the result of another model after a run that failed.
"""

import glob
import json
import os
import re
import subprocess
import sys

from ...core import messages
from ...results import touchstone
from . import this_computer

MODEL_FILE = "mom25d_model.json"        # written by build(): the flat layers, and under "solve" mesh and sweep
RESULT_DATA = "mom25d_model.result.npz"     # written by the runner, see runner.py
RESULT_RECORD = "mom25d_model.result.json"
WRITTEN_LINE = "Created S-parameter output file at "

_MESH_RE = re.compile(r"^Mesh: (\d+) cells, (\d+) unknowns")
_VERSION_RE = re.compile(r"^mom25d (\S+?)(?:, commit (\S+))?$")
_SOLVED_RE = re.compile(r"^\s*(\d+) frequencies solved")        # mom25d's own line while it sweeps


def read_progress (line, state):
    """One line of the log into the Progress of a run."""
    found = _MESH_RE.match(line)
    if found:
        state.cells, state.unknowns = int(found.group(1)), int(found.group(2))
        return
    found = _VERSION_RE.match(line)
    if found:
        state.solver_version = found.group(1) + (f" ({found.group(2)})" if found.group(2) else "")
        return
    found = _SOLVED_RE.match(line)
    if found:
        state.phase = f"{found.group(1)} frequencies solved"
    elif line.startswith("Meshing"):
        state.phase = "meshing"
    elif line.startswith("Solving"):
        state.phase = "solving"
    elif line.startswith("WARNING: "):
        state.warnings.append(line[len("WARNING: "):])


def touchstone_name (folder, name, ports):
    return os.path.join(folder, f"{name}.s{ports}p")


def earlier_results (folder):
    """The files that a run leaves in the folder of a model."""
    found = [os.path.join(folder, name) for name in (RESULT_DATA, RESULT_RECORD)]
    found += glob.glob(os.path.join(glob.escape(folder), "*.s[0-9]p")) + glob.glob(os.path.join(glob.escape(folder), "*.s[0-9][0-9]p"))
    return [path for path in found if os.path.isfile(path)]


def solve (folder):
    """Solve the model in a folder. Returns the exit code."""
    import numpy as np
    model_file = os.path.join(folder, MODEL_FILE)
    if not os.path.isfile(model_file):
        print(f"ERROR: {folder} has no model of this simulator ({MODEL_FILE}): build the model first.", flush=True)
        return 1
    python = this_computer.python()
    if python is None:
        print("ERROR: the Python environment of mom25d is not known on this computer. It is the solver of MoM 2.5D "
              "models and has an environment of its own. setupSim installs it (Simulator > Check MoM 2.5D "
              f"Installation), or `python -m {__package__}.environment --install`. An environment that is there "
              f"already: its python program belongs into {this_computer.choice_path()} as "
              "{\"python\": \"<path>\"}.", flush=True)
        return 1
    for path in earlier_results(folder):
        os.remove(path)
    runner = os.path.join(os.path.dirname(os.path.abspath(__file__)), "runner.py")
    # -I: nothing of this environment (PYTHONPATH) and of the folder reaches the other one
    process = subprocess.Popen([python, "-I", "-u", runner, MODEL_FILE], cwd=folder, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    for line in process.stdout:
        print(line.rstrip("\r\n"), flush=True)
    code = process.wait()
    if code != 0:
        return code
    with open(os.path.join(folder, RESULT_RECORD), encoding="utf-8") as f:
        record = json.load(f)
    data = np.load(os.path.join(folder, RESULT_DATA))
    commit = (record.get("mom25d") or {}).get("commit", "")
    tested = this_computer.is_tested(commit)
    if tested is not True:
        messages.tell("WARNING: this result is from " + (f"mom25d at commit {commit[:10]}" if commit else "a mom25d "
                      "whose version can't be told") + f", not from the one that gds2sim was tested with "
                      f"({this_computer.TESTED[:10]}).")
    error, asked = record.get("estimated_error"), record.get("accuracy")
    comments = []
    if error is not None and asked is not None and error > asked:
        text = (f"the solver estimates the error of the S-parameters at {error:.1e}, above the accuracy of the sweep "
                f"that was asked for ({asked:g}). It stopped by: {record.get('reason')}.")
        messages.tell("WARNING: " + text, setting="sweep_accuracy")
        comments.append("WARNING: " + text)     # the file is passed on without the log
    name = touchstone_name(folder, record["name"], data["S"].shape[1])
    version = (record.get("mom25d") or {}).get("version", "")
    touchstone.write_touchstone(name, data["freqs"], data["S"], data["z0"], comments=[
        f"gds2sim, MoM 2.5D: mom25d {version} {commit[:10]}".rstrip(),
        f"{record.get('solved')} of {record.get('frequencies')} frequencies solved, the others interpolated",
        *comments])
    print(WRITTEN_LINE + name, flush=True)
    return 0


def main (argv=None):
    arguments = sys.argv[1:] if argv is None else argv
    if len(arguments) != 1:
        print(__doc__)
        return 1
    return solve(os.path.abspath(arguments[0]))


if __name__ == "__main__":
    sys.exit(main())
