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

A model with port walls has calibration lines, each a model of its own in a folder of the device's folder
(calibration_lines.py). They are solved first, and <name>_deembedded.sNp is then calibrated with them.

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
from . import fields

RUN_FILE = "openems_run.json"       # written by build(): what this command needs besides the model files
PORT_LINE = "openEMS: port"         # the line that starts a port, for progress()
HASH_FILE = "simulation_model.hash"     # of gds2openEMS, in the folder of a port: the model that its results are of
REUSED_LINE = "Data for this model already exists, skipping simulation!"    # as gds2openEMS prints it
WRITTEN_LINE = "Created S-parameter output file at "
SETTLED_LINE = "The port signals are over"
NOT_FOLLOWED = "[WARNING] The port signals could not be followed"           # a warning: the run goes on
ENGINE_OF_COMPUTER_LINE = "Engine chosen for this computer: "
_failed_engines = set()             # chosen for this computer, but openEMS could not start them in this run
DEEMBEDDED = "_deembedded"          # in the name of the file without the port inductance, as for Palace

_PORT_RE = re.compile(re.escape(PORT_LINE) + r" ([\d, ]+) \((\d+) of (\d+)\), ends (?:at (-?[\d.]+) dB|"
                      r"when the port signals are over)(?:, calibration line (\S+))?")
_CELLS_RE = re.compile(r"FDTD simulation size: .*--> *(\d+) FDTD cells")
_VERSION_RE = re.compile(r"openEMS 64bit -- version v?(\S+)")      # openEMS: " | openEMS 64bit -- version v0.37.0-69-g1b46454"
_ENERGY_RE = re.compile(r"Energy:[^(]*\(- *([\d.]+) *dB\)")       # openEMS: "|| Energy: ~7.76e-22 (- 0.00dB)"


def read_progress (line, state):
    """One line of the log of this command into the Progress of the run, for OpenEMS._progress()."""
    found = _PORT_RE.search(line)
    if found:
        state.port = (int(found[2]), int(found[3]))     # which of the runs: one for each port that is excited
        state.private["limit"] = f", ends at {float(found[4]):g} dB" if found[4] else ""
        # the port numbers only where they are not the number of the run: one port alone is solved, or two together
        numbers = found[1].strip()
        if found[5]:
            # "port 5/6" would be wrong for a model with two ports: the calibration lines count too
            state.private["counted"] = "simulation"
        if found[5] != state.private.get("line"):
            state.private["line"], state.cells = found[5], None     # another model
        state.private["port"] = "" if numbers == found[2] and "counted" not in state.private else \
            f"port {numbers} excited: "
        if found[5]:
            state.private["port"] = f"calibration line {found[5]}, port {numbers}: "
        state.phase = state.private["port"] + "starting"
        return
    port = state.private.get("port", "")
    found = _VERSION_RE.search(line)
    if found:
        state.solver_version = found[1]
        return
    found = _CELLS_RE.search(line)
    if found:
        state.cells = int(found[1])
        return
    found = _ENERGY_RE.search(line)
    if found:
        level = 0.0 - float(found[1])
        state.phase = port + f"energy {level:.1f} dB{state.private.get('limit', '')}"
    elif line.startswith(REUSED_LINE):
        state.phase = port + "results are there already"
    elif line.startswith(SETTLED_LINE):
        state.phase = port + "port signals are over"
    elif line.startswith("[resonance_estimation] Extrapolated S-parameters converged"):
        state.phase = port + "S-parameters have settled, stopped early"
    elif line.startswith(WRITTEN_LINE):
        state.port = None
        state.phase = "S-parameters written"
    elif line.startswith(("[ERROR]", NOT_FOLLOWED)) or line.startswith("[resonance_estimation] Monitor stopped after an error"):
        state.warnings.append(line)


def ports_without_own_run (excitations, numbers):
    """The ports that are not excited alone in one of the runs. The S-parameter file needs every port excited alone:
    column j of the matrix comes from the run of port j."""
    alone = {excitation[0] for excitation in excitations if len(excitation) == 1}
    return [number for number in numbers if number not in alone]


def write_run_file (model, excitations, model_files, calibration_lines=(), stop_on_port_signals=False):
    """For build(): the part of the settings that says how the model is run and what is calculated from it.

    Args:
        model (Model)
        excitations: [[1], [2]]
        model_files: the model file of each excitation, in the same order
        calibration_lines: folders of the calibration lines, in the folder of the model, which are solved first
        stop_on_port_signals: end a simulation when the port signals are over, not at the energy limit
    """
    settings = model.settings
    data = {"name": model.model_basename,
            "excitations": [list(numbers) for numbers in excitations],
            "models": [os.path.relpath(path, model.sim_path).replace(os.sep, "/") for path in model_files],
            "fstart": settings["fstart"], "fstop": settings["fstop"], "numfreq": settings["numfreq"],
            "energy_limit": settings["energy_limit"], "resonance_estimation": bool(settings["resonance_estimation"]),
            "numThreads": settings["numThreads"], "engine": settings.get("engine"), "gpu_device": settings.get("gpu_device"),
            "force_simulation": bool(settings.get("force_simulation")), "deembedding": settings.get("deembedding")}
    if calibration_lines:
        data["calibration_lines"] = list(calibration_lines)
    if stop_on_port_signals:
        data["stop_on_port_signals"] = True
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


def engine_of_this_computer (run):
    """The engine that the designer chose for this computer (engines.py), "" if it doesn't count: the model or
    OPENEMS_ENGINE names one, or it did not start for a port before."""
    if run["engine"] or os.environ.get("OPENEMS_ENGINE"):
        return ""
    from . import engines
    engine = engines.chosen()
    return "" if engine in _failed_engines else engine


def solve_port (run, folder, index, force=False, number=None, count=None, line="", device=None):
    """Run openEMS for one excitation. Returns False if openEMS could not be set up.

    number, count: which of the runs this is, for the log (default: of this model). line: the name of a calibration
    line. device: (run, folder) of the model that the calibration line belongs to, whose S-parameters get old."""
    from . import util_simulation_setup as setup
    from . import util_utilities as utilities
    from . import util_resonance_estimation as estimation

    excitation = run["excitations"][index]
    numbers = ", ".join(str(number) for number in excitation)
    print(f"{PORT_LINE} {numbers} ({number or index + 1} of {count or len(run['excitations'])}), ends "
          + ("when the port signals are over" if run.get("stop_on_port_signals") else f"at {run['energy_limit']:g} dB") + (f", calibration line {line}" if line else ""), flush=True)
    path = utilities.get_excitation_path(folder, excitation, create=False)
    model_file = os.path.join(folder, run["models"][index])
    key = model_key(model_file, run["resonance_estimation"])
    if not force and key == setup.get_hash_from_data_folder(path):
        print(REUSED_LINE, flush=True)
        return True
    if os.path.exists(os.path.join(path, HASH_FILE)):
        os.remove(os.path.join(path, HASH_FILE))        # the results in the folder are no longer of one model
    fields.remove(folder, excitation)
    remove_s_parameters(*(device or (run, folder)))

    FDTD = setup.openEMS()
    if not hasattr(FDTD, "ReadFromXML"):
        print("[ERROR] The installed openEMS can't load a model file (ReadFromXML). This needs a newer openEMS; the "
              "model scripts of gds2openEMS run with this one.")
        return False
    if FDTD.ReadFromXML(model_file) is False:
        print(f"[ERROR] openEMS could not read {model_file}")
        return False

    options = {"numThreads": run["numThreads"], "verbose": 1}
    own_choice = engine_of_this_computer(run)
    engine_options, used_engine = setup._engine_options(run["engine"] or own_choice, run["gpu_device"])
    options.update(engine_options)
    if own_choice:
        print(f"{ENGINE_OF_COMPUTER_LINE}{own_choice}", flush=True)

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
    elif run.get("stop_on_port_signals"):
        monitor = signal_monitor(FDTD, folder, path, excitation)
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
        if own_choice:
            # the model didn't ask for this engine, so it must not fail because of it
            messages.tell(f"WARNING: openEMS could not start the engine '{own_choice}', which is chosen for this computer. "
                          "The default engine of openEMS is used. See the openEMS messages above for the reason.")
            sys.stdout.flush()
            _failed_engines.add(own_choice)
            return solve_port(run, folder, index, force, number, count, line, device)
        print(f"[ERROR] openEMS setup failed for excitation {excitation}, error code {error_code}, see the openEMS "
              "messages above")
        return False
    if monitor is not None:
        monitor.finish()
    if monitor is not None or run["resonance_estimation"]:
        if os.path.exists(os.path.join(path, "ABORT")):
            os.remove(os.path.join(path, "ABORT"))
    if ended_unstable(folder, path):
        print(f"[ERROR] The simulation is not stable: the signals of the ports grow without end, so there are no results "
              f"for port {numbers}. This can happen with absorbing sides PML_8 next to silicon or metal. Use MUR for "
              "these sides, or PEC with more margin.", flush=True)
        return False
    if run["resonance_estimation"]:
        estimation.finalize(folder, path, excitation, monitor)
    print("FDTD simulation completed successfully for excitation ", str(excitation), flush=True)
    setup.write_hash_to_data_folder(path, key)
    write_fields(run, folder, index)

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


def signal_monitor (FDTD, folder, path, excitation):
    """A monitor that ends a simulation when its port signals are over, whatever energy is left in the box. The energy
    says little about the S-parameters. It can be too high for ever: a static field stays in a box with absorbing sides,
    and the ports don't see it. And it can be low too early: a capacitor of 0.7 pF was still being charged at -50 dB, and
    S21 was 0.15 at 0 Hz in place of 0 (2026-12-20)."""
    from . import util_resonance_estimation as estimation

    class SignalMonitor (estimation.Monitor):
        def run (self):
            try:
                impedances = estimation.read_port_information(self.sim_path)
                elements = estimation.read_port_elements(self.sim_path)
                excitation_signal, last = None, 0
                while not self.done.wait(SIGNAL_INTERVAL):
                    signals = estimation.read_signals(self.excitation_path, sorted(impedances), elements)
                    if not signals:
                        continue
                    # after the signals: openEMS writes the excitation before the first timestep, so it is complete now
                    excitation_signal = excitation_signal or estimation.read_excitation(self.excitation_path)
                    if not excitation_signal:
                        continue
                    signals = estimation.combine_elements(signals)
                    n = min(len(t) for t, _ in signals.values())
                    if n == last:
                        continue
                    last = n
                    if is_unstable(signals, n, *excitation_signal):
                        self.stop_reason = "unstable"
                        self._stop_openEMS()
                        return
                    if signals_are_over(signals, n, *excitation_signal, self.excited, impedances):
                        t = next(iter(signals.values()))[0]
                        self.stop_reason = f"port signals over after {t[n - 1] * 1e12:.1f} ps"
                        print(f"{SETTLED_LINE} after {t[n - 1] * 1e12:.1f} ps, stopping openEMS", flush=True)
                        self._stop_openEMS()
                        return
            except Exception as error:      # the monitor must never break the simulation itself
                self.error = repr(error)
                print(f"{NOT_FOLLOWED}, openEMS continues to its energy limit:", error, flush=True)

    return SignalMonitor(FDTD, folder, path, excitation)


SIGNAL_INTERVAL = 1.0       # seconds between two looks at the port signals
# The signals are over when the last fifth of the record is this small against their peak (first number), and the
# S-parameters without the last fifth differ by less than this (second number). Below a fifth of the highest frequency,
# that limit rises with 1/f up to the third number: a static field that leaves the box slowly gives the ports a tail of
# 1e-6 that falls only with 1/t. It changes nothing but the lowest frequencies, and kept a short line with MUR sides
# running for minutes (2026-12-20). The model needs the same limits as its calibration lines: every model has a slow tail
# (the current spreads in wide metal), and a part of it is worse than none. With 5 times higher limits for the model, the
# error of a line below 10 GHz was 0.002 in place of 0.0003.
SIGNAL_LEVEL, SIGNAL_CHANGE, LOW_SIGNAL_CHANGE = 1e-4, 2e-5, 5e-4


UNSTABLE_GROWTH = 10.0      # a port signal this much larger at the end than up to the end of the excitation pulse


def is_unstable (signals, n, te, e):
    """Do the port signals grow without end? A passive model never does this, the simulation can (seen with PML sides
    on silicon, 2026-12-20). Same parameters as signals_are_over()."""
    import numpy as np
    t = next(iter(signals.values()))[0]
    pulse = np.flatnonzero(abs(e) > abs(e).max() * 1e-3)[-1]
    end = int(np.searchsorted(t, 1.5 * te[pulse]))
    if n < 30 or end >= int(0.8 * n):
        return False
    for quantity in "ui":
        of_quantity = [x[:n] for (_, q), (_, x) in signals.items() if q == quantity]
        if not all(np.isfinite(x).all() for x in of_quantity):
            return True
        if max(abs(x[end:]).max() for x in of_quantity) > UNSTABLE_GROWTH * max(abs(x[:end]).max() for x in of_quantity):
            return True
    return False


def ended_unstable (folder, path):
    """is_unstable() for the files of a finished run"""
    from . import util_resonance_estimation as estimation
    excitation_signal = estimation.read_excitation(path)
    signals = estimation.read_signals(path, sorted(estimation.read_port_information(folder)),
                                      estimation.read_port_elements(folder))
    if not signals or not excitation_signal:
        return False
    signals = estimation.combine_elements(signals)
    return is_unstable(signals, min(len(t) for t, _ in signals.values()), *excitation_signal)


def signals_are_over (signals, n, te, e, excited, impedances):
    """Have the port signals decayed, so that the rest of them doesn't change the S-parameters?

    signals: {(port, 'u' or 'i'): (t, x)}, n: samples that all of them have, te, e: the excitation signal"""
    import numpy as np
    from . import util_resonance_estimation as estimation
    t = signals[(excited, "u")][0]
    end_of_pulse = te[np.flatnonzero(abs(e) > abs(e).max() * 1e-3)[-1]]
    early = int(0.8 * n)
    if n < 30 or t[early - 1] < end_of_pulse:
        return False
    for quantity in "ui":
        peak = abs(signals[(excited, quantity)][1][:n]).max()
        if any(abs(x[early:n]).max() > SIGNAL_LEVEL * peak for (_, q), (_, x) in signals.items() if q == quantity):
            return False
    freqs, band = estimation._band(te, e, t[1] - t[0])
    now, before = (estimation._column(estimation.truncate(signals, m), excited, impedances, freqs, band) for m in (n, early))
    change = abs(now - before).max(axis=0)
    f = np.maximum(freqs[band] / freqs[band].max(), 1e-6)
    return bool(np.all(change < np.clip(SIGNAL_CHANGE * 0.2 / f, SIGNAL_CHANGE, LOW_SIGNAL_CHANGE)))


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
    if information.get("port_walls"):
        return write_calibrated(run, folder, f, s_params, z0, information)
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


def write_calibrated (run, folder, f, s_params, z0, information):
    """<name>_deembedded.sNp of a model with port walls: calibrated at the walls, without the estimated inductance of the
    other ports, and <name>_deembedding.json with what was found. Returns the path, or None if it is not possible."""
    import numpy as np
    from ...results import deembedding
    from ...results import port_calibration as calibration
    from . import calibration_lines
    from . import util_utilities as utilities

    path = os.path.join(folder, f"{run['name']}_deembedding.json")
    if os.path.exists(path):
        os.remove(path)
    problems = []
    try:
        for line in calibration_lines.line_names(information):
            problems += [f"{line}: {text}" for text in missing_results(read_run(os.path.join(folder, line)),
                                                                        os.path.join(folder, line))]
        if not problems:
            walls = calibration_lines.calibrate(information, folder, f, run["fstart"], run["fstop"])
    except (OSError, ValueError, np.linalg.LinAlgError) as error:
        problems.append(str(error))
    if problems:
        messages.tell("WARNING: no de-embedded S-parameter file, the calibration of the port walls is not possible: "
                      + "; ".join(problems))
        sys.stdout.flush()
        return None
    s, lines = calibration.deembed(f, np.moveaxis(s_params.astype(complex), 2, 0), z0, walls,
                                   deembedding.port_inductances(information["ports"], information.get("unit", 1e-6)),
                                   information.get("unit", 1e-6))
    name = os.path.join(folder, f"{run['name']}{DEEMBEDDED}.s{len(s_params)}p")
    utilities.write_snp(np.moveaxis(s, 0, 2), f, name, z0=z0)
    with open(name, encoding="utf-8") as file:
        text = file.read()
    with open(name, "w", encoding="utf-8") as file:
        file.write("".join(f"! {line}\n" for line in lines) + text)
    calibration_lines.write_json(path, os.path.basename(name), walls, lines)
    print("\n".join(lines))
    for group, found in walls:
        for line in calibration.describe(group, found):
            if line.startswith("WARNING"):
                messages.tell(line)
            else:
                print(line)
    print(f"Created de-embedded S-parameter file at {name}", flush=True)
    return name


FIELDS_LINE = "Fields written to "


def write_fields (run, folder, index):
    """The field output of one excitation as files for the viewer (fields.py), if openEMS wrote any. A problem is a
    warning: the S-parameters don't depend on it."""
    excitation = run["excitations"][index]
    from . import util_utilities as utilities
    path = utilities.get_excitation_path(folder, excitation, create=False)
    if not fields.raw_files(path):
        return None
    try:
        port = ports_for_results(folder).get_port_by_number(excitation[0])
        written = fields.convert(folder, excitation, path, port)
    except Exception as error:      # noqa: BLE001 - the run itself is fine
        messages.tell(f"WARNING: the field output of port {excitation[0]} could not be converted for the viewer "
                      f"({error}). The files of openEMS are kept in {path}.", setting="fdump")
        return None
    if len(excitation) > 1:
        messages.tell(f"Note: the fields of the run that excites ports {excitation} are for 1 W incident at port "
                      f"{excitation[0]}.", setting="fdump")
    print(FIELDS_LINE + written, flush=True)
    return written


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
    for index in range(len(run["excitations"])):
        write_fields(run, folder, index)       # left over from a run whose conversion failed
    return 0 if write_s_parameters(run, folder) else 1


def read_run (folder):
    """The run file of a model"""
    with open(os.path.join(folder, RUN_FILE), encoding="utf-8") as f:
        return json.load(f)


def port_numbers (folder):
    with open(os.path.join(folder, "port_information.json"), encoding="utf-8") as f:
        return sorted({record["portnumber"] for record in json.load(f)["ports"]})


def solve (folder, force=False, only_combine=False):
    """Solve all ports of the model in a folder and write its S-parameters, or only the second (only_combine).
    Returns the exit code."""
    folder = os.path.abspath(folder)
    try:
        run = read_run(folder)
    except OSError:
        print(f"[ERROR] {os.path.join(folder, RUN_FILE)} not found: build the model with the openEMS simulator of "
              "gds2sim first.")
        return 2
    if only_combine:
        return combine(run, folder)
    models = []
    incomplete = ports_without_own_run(run["excitations"], port_numbers(folder)) if run.get("calibration_lines") else []
    if incomplete:
        messages.tell("Note: the calibration lines of the port walls are not simulated. They need every port excited "
                      "alone, and these are not: port " + ", ".join(str(number) for number in incomplete))
    elif run.get("deembedding") != "none":
        models = [(read_run(os.path.join(folder, line)), os.path.join(folder, line), line)
                  for line in run.get("calibration_lines", [])]
    models.append((run, folder, ""))
    count = sum(len(model["excitations"]) for model, _, _ in models)
    number = 0
    for model, path, line in models:
        for index in range(len(model["excitations"])):
            number += 1
            if not solve_port(model, path, index, force or run.get("force_simulation"), number, count, line,
                              (run, folder)):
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
