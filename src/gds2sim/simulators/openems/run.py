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
"""Solve an openEMS model that the simulator class has built, and write its S-parameters.

    python -m gds2sim.simulators.openems.run [folder of the model] [--force | --combine]

In the folder of a model, run_openems (Windows: run_openems.bat) starts this command, as run_sim does for Palace.

The run plan of the simulator is this command (run_plan() in __init__.py). It does what runSimulation() and the end of
a model script do in gds2openEMS, with the same functions: for each port that is excited it loads the model file
sub-N/<name>.xml and runs openEMS, with the resonance estimation if the model asks for it. Then it calculates the
S-parameters from the port signals and writes <name>.sNp, and <name>_deembedded.sNp without the estimated inductance of
the ports (settings['deembedding'] = 'none': only the first).

A port whose results are of the same model file is not simulated again (--force: simulate anyway). Before another port
is simulated, the S-parameter file of the earlier model is removed: a run that fails or is stopped must not leave it
there as if it were of this model. Such a run leaves no mark either, so the port is simulated again next time. --combine only writes the S-parameters, from
the results that are there.

openEMS runs inside this process, through its Python modules. Loading this module doesn't load them.
"""

import glob
import hashlib
import json
import os
import re
import shlex
import socket
import sys
import time

from ...core import messages

RUN_FILE = "openems_run.json"       # written by build(): what this command needs besides the model files
PORT_LINE = "openEMS: port"         # the line that starts a port, for progress()
HASH_FILE = "simulation_model.hash"     # of gds2openEMS, in the folder of a port: the model that its results are of
REUSED_LINE = "Data for this model already exists, skipping simulation!"    # as gds2openEMS prints it
WRITTEN_LINE = "Created S-parameter output file at "
DEEMBEDDED = "_deembedded"          # in the name of the file without the port inductance, as for Palace

_PORT_RE = re.compile(re.escape(PORT_LINE) + r" ([\d, ]+) \((\d+) of (\d+)\), ends at (-?[\d.]+) dB")
_CELLS_RE = re.compile(r"FDTD simulation size: .*--> *(\d+) FDTD cells")
_ENERGY_RE = re.compile(r"Energy:[^(]*\(- *([\d.]+) *dB\)")       # openEMS: "|| Energy: ~7.76e-22 (- 0.00dB)"


def read_progress (line, state):
    """One line of the log of this command into the Progress of the run, for OpenEMS._progress()."""
    found = _PORT_RE.search(line)
    if found:
        state.port = (int(found[2]), int(found[3]))     # which of the runs: one for each port that is excited
        state.private["limit"] = float(found[4])
        # the port numbers only where they are not the number of the run: one port alone is solved, or two together
        numbers = found[1].strip()
        state.private["port"] = "" if numbers == found[2] else f"port {numbers} excited: "
        state.phase = state.private["port"] + "starting"
        return
    port = state.private.get("port", "")
    found = _CELLS_RE.search(line)
    if found:
        state.cells = int(found[1])
        return
    found = _ENERGY_RE.search(line)
    if found:
        level = 0.0 - float(found[1])
        state.phase = port + f"energy {level:.1f} dB, ends at {state.private.get('limit', 0):g} dB"
    elif line.startswith(REUSED_LINE):
        state.phase = port + "results are there already"
    elif line.startswith("[resonance_estimation] Extrapolated S-parameters converged"):
        state.phase = port + "S-parameters have settled, stopped early"
    elif line.startswith(WRITTEN_LINE):
        state.port = None
        state.phase = "S-parameters written"
    elif line.startswith("[ERROR]") or line.startswith("[resonance_estimation] Monitor stopped after an error"):
        state.warnings.append(line)


def ports_without_own_run (excitations, numbers):
    """The ports that are not excited alone in one of the runs. The S-parameter file needs every port excited alone:
    column j of the matrix comes from the run of port j."""
    alone = {excitation[0] for excitation in excitations if len(excitation) == 1}
    return [number for number in numbers if number not in alone]


def write_run_file (model, excitations, model_files):
    """For build(): the part of the settings that says how the model is run and what is calculated from it.

    Args:
        model (Model)
        excitations: [[1], [2]]
        model_files: the model file of each excitation, in the same order
    """
    settings = model.settings
    data = {"name": model.model_basename,
            "excitations": [list(numbers) for numbers in excitations],
            "models": [os.path.relpath(path, model.sim_path).replace(os.sep, "/") for path in model_files],
            "fstart": settings["fstart"], "fstop": settings["fstop"], "numfreq": settings["numfreq"],
            "energy_limit": settings["energy_limit"], "resonance_estimation": bool(settings["resonance_estimation"]),
            "numThreads": settings["numThreads"], "engine": settings.get("engine"), "gpu_device": settings.get("gpu_device"),
            "force_simulation": bool(settings.get("force_simulation")), "deembedding": settings.get("deembedding")}
    path = model.file(RUN_FILE)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4)
    return path


def write_run_script (folder):
    """Write run_openems into the folder of a model, on Windows run_openems.bat: what run_sim is for Palace. It starts
    this command with the Python that built the model, where openEMS is installed. Returns the path."""
    python = sys.executable
    command = f"-u -m {__package__}.run ."
    usage = ["Start the openEMS simulation of this model: all ports one after another, then the S-parameter file.",
             "    run_openems            a port whose results are of this model is not simulated again",
             "    run_openems --force    simulate all ports again",
             "    run_openems --combine  only write the S-parameter file, from the results that are there"]
    if sys.platform == "win32":
        if os.path.basename(python).lower() == "pythonw.exe":       # has no output
            python = os.path.join(os.path.dirname(python), "python.exe")
        python = python.replace("%", "%%")
        lines = ["@echo off", *("rem " + line for line in usage), "setlocal", 'cd /d "%~dp0"',
                 f'set "PYTHON={python}"', 'if not exist "%PYTHON%" set "PYTHON=python"', f'"%PYTHON%" {command} %*']
        path = os.path.join(folder, "run_openems.bat")
        # cmd.exe reads the file in the code page of the console
        with open(path, "w", encoding="oem", errors="replace", newline="\r\n") as f:
            f.write("\n".join(lines) + "\n")
    else:
        lines = ["#!/bin/bash", *("# " + line for line in usage), 'cd "$(dirname "$0")" || exit 1',
                 f"python={shlex.quote(python)}", '[ -x "$python" ] || python=python3', f'exec "$python" {command} "$@"']
        path = os.path.join(folder, "run_openems")
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(lines) + "\n")
        os.chmod(path, 0o755)
    return path


def model_key (model_file, resonance_estimation=False):
    """What tells the results of one model from those of another: the model file, and whether the run ends early
    with extended port signals. CSXCAD gives each material a random colour, which doesn't count."""
    with open(model_file, encoding="utf-8", errors="replace") as f:
        text = re.sub(r"<(Fill|Edge)Color [^>]*>", "", f.read())
    if resonance_estimation:
        text += "resonance_estimation"
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def ports_for_results (folder):
    """The ports of a model as gds2openEMS needs them to read the port signals, from port_information.json.

    Building a model makes these objects, but the model was built by another process. Reading the signals of a port
    needs its number, its impedance and the number of its elements: the names of its files follow from them.
    """
    from CSXCAD import ContinuousStructure
    from openEMS.ports import LumpedPort
    from . import util_simulation_setup as setup
    with open(os.path.join(folder, "port_information.json"), encoding="utf-8") as f:
        records = json.load(f)["ports"]
    by_number = {}
    for record in records:
        by_number.setdefault(record["portnumber"], []).append(record)
    CSX = ContinuousStructure()     # only holds the ports, nothing is simulated with it
    ports = setup.all_simulation_ports()
    for number in sorted(by_number):
        elements = by_number[number]
        Z0 = elements[0]["Z0"]

        def lumped (record, R, **more):
            start = [record["xmin"], record["ymin"], record["zmin"]]
            stop = [record["xmax"], record["ymax"], record["zmax"]]
            return LumpedPort(CSX, number, R, start, stop, record["direction"].lower(), 0, **more)

        port = setup.simulation_port(number, 1, Z0, None)
        if len(elements) == 1 and "element" not in elements[0]:
            port.set_CSXport(lumped(elements[0], Z0))
        else:
            # as addPorts_to_CSX(): N elements of N*Z0 in parallel, each with its own file names
            parts = [lumped(record, Z0 * len(elements), PortNamePrefix=f"e{record['element']}_")
                     for record in sorted(elements, key=lambda record: record["element"])]
            port.set_CSXport(setup.MultiElementPort(parts, Z0))
        ports.add_port(port)
    return ports


def solve_port (run, folder, index, force=False):
    """Run openEMS for one excitation. Returns False if openEMS could not be set up."""
    from . import util_simulation_setup as setup
    from . import util_utilities as utilities
    from . import util_resonance_estimation as estimation

    excitation = run["excitations"][index]
    numbers = ", ".join(str(number) for number in excitation)
    print(f"{PORT_LINE} {numbers} ({index + 1} of {len(run['excitations'])}), ends at {run['energy_limit']:g} dB", flush=True)
    path = utilities.get_excitation_path(folder, excitation, create=False)
    model_file = os.path.join(folder, run["models"][index])
    key = model_key(model_file, run["resonance_estimation"])
    if not force and key == setup.get_hash_from_data_folder(path):
        print(REUSED_LINE, flush=True)
        return True
    if os.path.exists(os.path.join(path, HASH_FILE)):
        os.remove(os.path.join(path, HASH_FILE))        # the results in the folder are no longer of one model
    remove_s_parameters(run, folder)

    FDTD = setup.openEMS()
    if not hasattr(FDTD, "ReadFromXML"):
        print("[ERROR] The installed openEMS can't load a model file (ReadFromXML). This needs a newer openEMS; the "
              "model scripts of gds2openEMS run with this one.")
        return False
    if FDTD.ReadFromXML(model_file) is False:
        print(f"[ERROR] openEMS could not read {model_file}")
        return False

    options = {"numThreads": run["numThreads"], "verbose": 1}
    engine_options, used_engine = setup._engine_options(run["engine"], run["gpu_device"])
    options.update(engine_options)

    estimation.remove_results(path)     # extended signals of an earlier run would be used for the new data
    monitor = None
    if run["resonance_estimation"]:
        with open(model_file, encoding="utf-8", errors="replace") as f:
            has_dumps = "<DumpBox" in f.read()
        if has_dumps:
            print("[resonance_estimation] Model has field dumps or nf2ff: openEMS runs to its energy limit, only the "
                  "port signals are extended afterwards")
        else:
            monitor = estimation.Monitor(FDTD, folder, path, excitation)
            monitor.start()

    print("Starting FDTD simulation for excitation ", str(excitation))
    sys.stdout.flush()      # openEMS writes without Python's buffer
    start = time.perf_counter()
    try:
        error_code = FDTD.Run(path, **options)
    except AssertionError as e:
        print("[ERROR] AssertionError during FDTD simulation: ", e)
        return False
    seconds = int(time.perf_counter() - start)
    if error_code:
        if monitor is not None:
            monitor.finish()
        print(f"[ERROR] openEMS setup failed for excitation {excitation}, error code {error_code}, see the openEMS "
              "messages above")
        return False
    if run["resonance_estimation"]:
        if monitor is not None:
            monitor.finish()
        if os.path.exists(os.path.join(path, "ABORT")):
            os.remove(os.path.join(path, "ABORT"))
        estimation.finalize(folder, path, excitation, monitor)
    print("FDTD simulation completed successfully for excitation ", str(excitation), flush=True)
    setup.write_hash_to_data_folder(path, key)

    with open(os.path.join(path, "time_information.txt"), "w") as f:
        if run["numThreads"] == 0:
            f.write("Simulation using automatic thread count set by solver\n")
        else:
            f.write(f"Simulation enforcing numThreads={run['numThreads']} in model file\n")
        if used_engine:
            f.write(f"Simulation using openEMS engine={used_engine}\n")
        f.write(f"Host name: {socket.gethostname()} \n")
        f.write(f"openEMS solve time for this excitation: {seconds} seconds\n")
    return True


def remove_s_parameters (run, folder):
    """Remove the Touchstone files that write_s_parameters() wrote for an earlier model."""
    for name in (run["name"], run["name"] + DEEMBEDDED):
        for path in glob.glob(os.path.join(glob.escape(folder), glob.escape(name) + ".s*p")):
            if re.fullmatch(r"\.s\d+p", os.path.splitext(path)[1], re.IGNORECASE):
                os.remove(path)


def write_s_parameters (run, folder):
    """The Touchstone file from the signals of all ports, and the de-embedded one. Returns the path of the first, or
    None if not every port was excited."""
    import numpy as np
    from . import util_utilities as utilities

    ports = ports_for_results(folder)
    count = ports.portcount
    missing = ports_without_own_run(run["excitations"], [port.portnumber for port in ports.ports])
    if missing:
        messages.tell("Note: no S-parameter file, it needs every port excited alone. Not excited alone: port "
                      + ", ".join(str(number) for number in missing), setting="excite_portnumbers")
        sys.stdout.flush()
        return None
    f = np.linspace(run["fstart"], run["fstop"], run["numfreq"])
    s_params = np.empty((count, count, run["numfreq"]), dtype=object)
    for i in range(1, count + 1):
        for j in range(1, count + 1):
            s_params[i - 1, j - 1] = utilities.calculate_Sij(i, j, f, folder, ports)
    name = os.path.join(folder, f"{run['name']}.s{count}p")
    remove_s_parameters(run, folder)        # no de-embedded file of an earlier run next to the new one
    utilities.write_snp(s_params, f, name, z0=ports.get_reference_impedance())
    print(WRITTEN_LINE + name, flush=True)
    if run.get("deembedding") != "none":
        write_deembedded(run, folder, f, s_params, ports.get_reference_impedance())
    return name


def write_deembedded (run, folder, f, s_params, z0):
    """<name>_deembedded.sNp: the S-parameters without the estimated inductance of the ports, as for Palace and Elmer
    models. Returns its path, or None if there is no port with an inductance to remove."""
    import numpy as np
    from ...results import deembedding
    from . import util_utilities as utilities

    with open(os.path.join(folder, "port_information.json"), encoding="utf-8") as file:
        information = json.load(file)
    inductances = deembedding.port_inductances(information["ports"], information.get("unit", 1e-6))
    numbers = range(1, len(s_params) + 1)
    for number in numbers:
        if inductances.get(number) is None:
            print(f"Port {number}: inductance not removed, a via port drawn with area stands for a conductor")
    if not any(inductances.values()):
        print("No de-embedded S-parameter file: there is no port inductance to remove")
        return None
    values = [inductances.get(number) or 0.0 for number in numbers]
    s = deembedding.remove_series_inductance(np.moveaxis(s_params.astype(complex), 2, 0), f, values, z0)
    name = os.path.join(folder, f"{run['name']}{DEEMBEDDED}.s{len(values)}p")
    utilities.write_snp(np.moveaxis(s, 0, 2), f, name, z0=z0)
    removed = ", ".join(f"port {number}: {value * 1e12:.2f} pH" for number, value in zip(numbers, values) if value)
    with open(name, encoding="utf-8") as file:
        text = file.read()
    with open(name, "w", encoding="utf-8") as file:
        file.write(f"! De-embedded: estimated port inductance removed, {removed}\n{text}")
    print(f"Estimated port inductance removed, {removed}")
    print(f"Created de-embedded S-parameter file at {name}", flush=True)
    return name


def missing_results (run, folder):
    """Why the S-parameters can't be calculated from what is in the folders of the ports: a list of texts, empty if
    they can. The results must be of the model file that is there now. A run that was stopped, and openEMS started by
    hand, leave no mark of their model: such results are used, with a warning, if they are newer than the model file.
    """
    from . import util_simulation_setup as setup
    from . import util_utilities as utilities
    problems = []
    for excitation, model in zip(run["excitations"], run["models"]):
        port = "port " + ", ".join(str(number) for number in excitation)
        path = utilities.get_excitation_path(folder, excitation, create=False)
        model_file = os.path.join(folder, model)
        signals = glob.glob(os.path.join(glob.escape(path), "*port_[ui]t_*"))
        if not signals:
            problems.append(f"{port} has no results")
            continue
        mark = setup.get_hash_from_data_folder(path)
        if mark == model_key(model_file, run["resonance_estimation"]):
            continue
        if mark or min(os.path.getmtime(name) for name in signals) < os.path.getmtime(model_file):
            problems.append(f"the results of {port} are of an earlier version of the model")
        else:
            messages.tell(f"WARNING: the run of {port} was not finished, or was not started by this program. Its "
                          "results are used as they are: check the S-parameters for ripple.")
    return problems


def combine (run, folder):
    """Only the S-parameters, from results that are there. Returns the exit code."""
    problems = missing_results(run, folder)
    if problems:
        print("[ERROR] No S-parameter file written: " + "; ".join(problems) + ". Start the run without --combine: it "
              "simulates only the ports that need it.")
        return 1
    return 0 if write_s_parameters(run, folder) else 1


def solve (folder, force=False, only_combine=False):
    """Solve all ports of the model in a folder and write its S-parameters, or only the second (only_combine).
    Returns the exit code."""
    folder = os.path.abspath(folder)
    try:
        with open(os.path.join(folder, RUN_FILE), encoding="utf-8") as f:
            run = json.load(f)
    except OSError:
        print(f"[ERROR] {os.path.join(folder, RUN_FILE)} not found: build the model with the openEMS simulator of "
              "gds2sim first.")
        return 2
    if only_combine:
        return combine(run, folder)
    for index in range(len(run["excitations"])):
        if not solve_port(run, folder, index, force or run.get("force_simulation")):
            return 1
    write_s_parameters(run, folder)
    return 0


def main (argv=None):
    import argparse
    parser = argparse.ArgumentParser(prog="python -m gds2sim.simulators.openems.run", description=__doc__.splitlines()[0])
    parser.add_argument("folder", nargs="?", default=".", help="folder of the model, with " + RUN_FILE)
    what = parser.add_mutually_exclusive_group()
    what.add_argument("--force", action="store_true", help="simulate also the ports whose results are there already")
    what.add_argument("--combine", action="store_true",
                      help="only write the S-parameter file from the results that are there, without simulating")
    args = parser.parse_args(argv)
    return solve(args.folder, args.force, args.combine)


if __name__ == "__main__":
    sys.exit(main())
