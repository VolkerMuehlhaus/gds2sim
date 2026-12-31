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
    python -m gds2sim.simulators.mom25d.run --mesh <folder of the model>     only mesh it, for the preview

It runs in the Python of gds2sim, starts runner.py with the python of the mom25d environment (this_computer.py),
passes on its lines, and writes the Touchstone file from what the runner returns. An earlier result is removed
first, so that the folder never keeps the result of another model after a run that failed.

With --mesh, the solver meshes the conductors as for a run and solves nothing: the folder then has the mesh as plain
data (MESH_RECORD) and as a file that gmsh shows (mesh_file.py). mesh_for_preview() is the same for a program. The
record names the model file that it is the mesh of, by a checksum: current_mesh() is None for another model.
"""

import glob
import hashlib
import json
import os
import re
import subprocess
import sys

from ...core import messages
from ...core.messages import ModelError
from ...results import touchstone
from . import mesh_file, this_computer

MODEL_FILE = "mom25d_model.json"        # written by build(): the flat layers, and under "solve" mesh and sweep
RESULT_DATA = "mom25d_model.result.npz"     # written by the runner, see runner.py
RESULT_RECORD = "mom25d_model.result.json"
MESH_RECORD = "mom25d_mesh.json"        # written by the runner with --mesh: the cells of the conductors, see runner.py
MESH_WRITTEN_LINE = "Created mesh file for the preview at "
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


def mesh_files (folder):
    """The mesh of a preview in the folder of a model: the record of the runner, and the files for gmsh."""
    found = [os.path.join(folder, MESH_RECORD)] + glob.glob(os.path.join(glob.escape(folder), "*.msh"))
    return [path for path in found if os.path.isfile(path)]


def model_checksum (folder):
    """What tells the model file of a folder from another one, None without a model file."""
    try:
        with open(os.path.join(folder, MODEL_FILE), "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except OSError:
        return None


def current_mesh (folder):
    """The mesh of a preview, if it is the one of the model file that the folder has now.

    Returns:
        the path of the file for gmsh and the mesh record without its points and cells, or None
    """
    try:
        with open(os.path.join(folder, MESH_RECORD), encoding="utf-8") as f:
            record = json.load(f)
        path = os.path.join(folder, f"{record['name']}.msh")
        if record["model"] != model_checksum(folder) or not os.path.isfile(path):
            return None
        return path, {name: value for name, value in record.items() if name not in ("points", "sheets", "barrels")}
    except (OSError, ValueError, KeyError, TypeError):
        return None


def mesh_numbers (folder):
    """Cells and unknowns of the model in a folder, as its last preview counted them. None without a preview, and
    when the model was built again with other settings since."""
    try:
        record = current_mesh(folder)[1]
        return int(record["cells"]), int(record["unknowns"])
    except (ValueError, KeyError, TypeError):
        return None


def _solver_python (folder):
    """The python program of mom25d's environment, for the model of a folder.

    Raises ModelError without a model or without mom25d.
    """
    if not os.path.isfile(os.path.join(folder, MODEL_FILE)):
        raise ModelError(f"{folder} has no model of this simulator ({MODEL_FILE}): build the model first.")
    python = this_computer.python()
    if python is None:
        raise ModelError(
            "the Python environment of mom25d is not known on this computer. It is the solver of MoM 2.5D "
            "models and has an environment of its own. setupSim installs it (Simulator > Check MoM 2.5D "
            f"Installation), or `python -m {__package__}.environment --install`. An environment that is there "
            f"already: its python program belongs into {this_computer.choice_path()} as "
            "{\"python\": \"<path>\"}.")
    return python


def _start_runner (python, folder, *more):
    """Start the runner for the model of a folder, and pass on its lines. Returns its exit code."""
    runner = os.path.join(os.path.dirname(os.path.abspath(__file__)), "runner.py")
    # -I: nothing of this environment (PYTHONPATH) and of the folder reaches the other one
    process = subprocess.Popen([python, "-I", "-u", runner, MODEL_FILE, *more], cwd=folder, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    for line in process.stdout:
        print(line.rstrip("\r\n"), flush=True)
    return process.wait()


def mesh_for_preview (folder):
    """Let the solver mesh the model in a folder as it does for a run, without solving it, and write the mesh as a
    file for gmsh.

    Returns:
        the path of that file, <name of the model>.msh in the folder

    Raises ModelError: no model, no mom25d on this computer, or the solver refuses the model (its lines say why).
    """
    python = _solver_python(folder)
    for path in mesh_files(folder):
        os.remove(path)
    if _start_runner(python, folder, "--mesh", MESH_RECORD) != 0:
        raise ModelError("the solver made no mesh of this model: its lines above say why.")
    record = mesh_file.read(os.path.join(folder, MESH_RECORD))
    with open(os.path.join(folder, MODEL_FILE), encoding="utf-8") as f:
        model = json.load(f)
    path = os.path.join(folder, f"{record['name']}.msh")
    mesh_file.write(record, path, model)
    record["model"] = model_checksum(folder)        # the model file that this is the mesh of
    with open(os.path.join(folder, MESH_RECORD), "w", encoding="utf-8") as f:
        json.dump(record, f)
    print(MESH_WRITTEN_LINE + path, flush=True)
    return path


def solve (folder):
    """Solve the model in a folder. Returns the exit code."""
    import numpy as np
    try:
        python = _solver_python(folder)
    except ModelError as error:
        print(f"ERROR: {error}", flush=True)
        return 1
    for path in earlier_results(folder):
        os.remove(path)
    code = _start_runner(python, folder)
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
    folders = [argument for argument in arguments if argument != "--mesh"]
    if len(folders) != 1 or len(arguments) > 2:
        print(__doc__)
        return 1
    folder = os.path.abspath(folders[0])
    try:
        if len(arguments) == 2:
            mesh_for_preview(folder)
            return 0
        return solve(folder)
    except ModelError as error:
        print(f"ERROR: {error}", flush=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
