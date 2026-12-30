########################################################################
#
# Copyright 2026 Volker Muehlhaus and IHP PDK Authors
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
"""The engines of openEMS on this computer: which ones work, how fast they are, and which one is used.

    python -m gds2sim.simulators.openems.engines                which engines work, and which one is chosen
    python -m gds2sim.simulators.openems.engines --compare      their speed with a small and a large test model
    python -m gds2sim.simulators.openems.engines --use gpu      use this one for all models that name no engine

Which engine is fast depends on the computer, so the choice belongs to the computer and not to a model. It is in a
file, ~/.gds2sim/openems.json (or the file that GDS2SIM_OPENEMS names). The run command (run.py) reads it. A model
with settings['engine'] keeps its own engine.

The speeds that --compare measures are stored in the same file. The estimate of a model (estimate.py) takes the time
for one time step from them.

openEMS itself is asked what works: a tiny model is set up with each engine, which takes less than a second. That
covers the hardware, its driver and the version of openEMS. openEMS without an engine either stops with an error or
silently takes another one, so the line about the engine in its output counts, not that it runs.

openEMS runs in a process of its own here: an engine that crashes must not end the program that asks.
"""

import dataclasses
import os
import re
import subprocess
import sys

from . import this_computer
from .this_computer import CHOICE_ENV, choice_path, read_choice     # noqa: F401  (also used from here)

DEFAULT, CPU, GPU = "", "cpu", "gpu"
ENGINES = (DEFAULT, CPU, GPU)
LABELS = {DEFAULT: "openEMS default engine", CPU: "new CPU engine (experimental)", GPU: "GPU engine"}

# The test models of --compare: cells along x and y, along z. The test is a rough guide, not a prediction. Which engine
# is fastest can depend on the size of the model: one that fits into the cache of the processor is much faster with the
# CPU engine. And real models can differ: on an AMD Ryzen AI Max+ PRO 395 the GPU built into the processor was faster than
# the CPU engine with both test models, but slower in all examples of setupSim (2026-12-21; its speed was the same with
# and without metals and dielectrics, so it is something else in those models, not found).
SIZES = {"small": (92, 60), "large": (290, 60)}
SIZE_LABELS = {"small": "small model", "large": "large model"}
GRADED = 0.28               # this part of the cells along x and y have a size of their own
SECONDS = 4.0               # that each engine runs with each model

ASKED_LINE = "Engine asked for: "
ENGINE_LINE = re.compile(r"^Create FDTD engine \((.*)\)\s*$", re.MULTILINE)
SPEED_LINES = (re.compile(r"^Speed after the trials: ([\d.eE+]+) MCells/s", re.MULTILINE),
               re.compile(r"^Speed: ([\d.eE+]+) MCells/s", re.MULTILINE))


# -------------------------------------------------------------------------------- the engine chosen for this computer

def chosen ():
    """The engine for models that name none: "cpu", "gpu", or "" for the default engine of openEMS"""
    engine = read_choice().get("engine")
    return engine if engine in ENGINES else DEFAULT


def store (**values):
    """Change what is stored: engine, or seen (the version of openEMS that the designer was asked about)."""
    if values.get("engine", DEFAULT) not in ENGINES:
        raise ValueError(f"There is no engine {values['engine']!r}. Engines: cpu, gpu, or nothing for the default.")
    this_computer.store(**values)


def installed_version ():
    """The version of openEMS in this Python environment, "" if it is not installed. Doesn't load openEMS."""
    from importlib import metadata
    try:
        return metadata.version("openEMS")
    except metadata.PackageNotFoundError:
        return ""


def is_new ():
    """Is this an openEMS that the designer was not asked about yet? False without openEMS."""
    version = installed_version()
    return bool(version) and read_choice().get("seen") != version


# ----------------------------------------------------------------------------- the speeds measured on this computer

def store_speeds (speeds):
    """Keep what the speed test measured: {engine: {size: million cells per second, or None if it failed}}, with the
    version of openEMS and the day. A new test replaces the old one."""
    import datetime
    kept = {engine or "default": {size: speed for size, speed in by_size.items() if speed}
            for engine, by_size in speeds.items()}
    this_computer.store(speeds={engine: by_size for engine, by_size in kept.items() if by_size},
                        speeds_of=installed_version(), speeds_on=datetime.date.today().isoformat())


def stored_speeds ():
    """{engine: {size: million cells per second}} of the last speed test of this computer. {} without one, or if it
    was made with another version of openEMS."""
    stored = read_choice()
    speeds = stored.get("speeds")
    if not isinstance(speeds, dict) or stored.get("speeds_of") != installed_version():
        return {}
    return {DEFAULT if engine == "default" else engine: dict(by_size) for engine, by_size in speeds.items()
            if isinstance(by_size, dict)}


def speed_for (engine, model_cells):
    """(million cells per second, size of the test model) that the speed test measured for an engine, with the test
    model that is closest in size to a model with this number of cells. (None, "") without such a measurement."""
    import math
    by_size = {size: speed for size, speed in stored_speeds().get(engine, {}).items()
               if size in SIZES and isinstance(speed, (int, float)) and speed > 0}
    if not by_size:
        return None, ""
    size = min(by_size, key=lambda size: abs(math.log(cells(size) / max(model_cells, 1))))
    return float(by_size[size]), size


# ------------------------------------------------------------------------------------------------- which engines work

@dataclasses.dataclass
class Found:
    """What openEMS said about its engines"""
    engines: tuple = ()     # those that work, of ENGINES
    gpu: str = ""           # the name of the GPU that the GPU engine uses
    has_gpu_engine: bool = False    # this openEMS has a GPU engine, with or without a GPU that it can use

    @property
    def faster (self):
        """Is there an engine besides the default one?"""
        return any(engine != DEFAULT for engine in self.engines)


def _command (*arguments):
    return [sys.executable, "-u", "-m", __spec__.name if __spec__ else __name__, *arguments]


def probe_command ():
    """The command that sets up a tiny model with each engine. read_probe() reads its output."""
    return _command("--probe")


def engine_of (line_text):
    """Which engine openEMS made, from the name in its output"""
    if line_text.startswith("GPU"):
        return GPU if "reference" not in line_text.lower() else None    # the reference backend runs on the CPU
    return CPU if line_text.startswith("CPU") else DEFAULT


def read_probe (text):
    """The output of probe_command(), or as much of it as there is. Returns Found."""
    engines, gpu, has_gpu_engine = [], "", False
    for part in text.replace("\r\n", "\n").split(ASKED_LINE)[1:]:
        asked, _, output = part.partition("\n")
        asked = "" if asked.strip() == "default" else asked.strip()
        made = ENGINE_LINE.search(output)
        if asked == GPU:
            has_gpu_engine = "GPU devices:" in output or bool(made and engine_of(made.group(1)) == GPU)
        if made is None or engine_of(made.group(1)) != asked:
            continue        # an error, or openEMS took another engine without a word
        engines.append(asked)
        if asked == GPU:
            name = re.search(r"backend: \w+ \((.*)\)$", made.group(1))
            gpu = name.group(1) if name else made.group(1)
    return Found(tuple(engines), gpu, has_gpu_engine)


def probe (timeout=60):
    """Ask openEMS which engines work on this computer. Returns Found."""
    return read_probe(_output(probe_command(), timeout))


def _output (command, timeout):
    try:
        result = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                timeout=timeout, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        raw = result.stdout
    except subprocess.TimeoutExpired as error:
        raw = error.stdout or b""
    return raw.decode("utf-8", errors="replace")


# ---------------------------------------------------------------------------------------------------- how fast they are

def cells (size):
    """The number of cells of a test model"""
    xy, z = SIZES[size]
    return xy * xy * z


def measure_command (engine, size):
    """The command that runs a test model with one engine. read_speed() reads its output."""
    return _command("--measure", engine or "default", size)


def read_speed (text, engine):
    """Million cells per second from the output of measure_command(), None if this engine didn't run"""
    text = text.replace("\r\n", "\n")
    made = ENGINE_LINE.search(text)
    if made is None or engine_of(made.group(1)) != engine:
        return None
    for line in SPEED_LINES:        # the GPU engine tries out variants first: the speed after that is what counts
        found = line.search(text)
        if found:
            return float(found.group(1))
    return None


def fastest (speeds, sizes=None):
    """The engine to recommend. speeds: {engine: {size: speed or None}}. An engine counts as fast as it is against the
    default one, on average over the sizes (or only those named); the default one stays if no other is clearly faster."""
    sizes = tuple(sizes or SIZES)

    def gain (engine):
        ratio = 1.0
        for size in sizes:
            own, default = speeds[engine].get(size), speeds[DEFAULT].get(size)
            if not own or not default:
                return 0.0
            ratio *= own / default
        return ratio ** (1 / len(sizes))
    if DEFAULT not in speeds:
        return DEFAULT
    best = max(speeds, key=gain)
    return best if gain(best) > 1.3 else DEFAULT


def verdict (speeds):
    """(engine to recommend, text). The text names both sizes when another engine is fastest for each."""
    best = fastest(speeds)
    each = {size: fastest(speeds, (size,)) for size in SIZES}
    if len(set(each.values())) == 1:
        text = f"Fastest here: {LABELS[best]}."
    else:
        parts = [f"{LABELS[engine]} for a {SIZE_LABELS[size]}" for size, engine in each.items()]
        text = f"Fastest here: {', '.join(parts)}."
    return best, text + " A rough guide: your own models can be faster with another engine."


# ---------------------------------------------------------------------------------------------------- graphics cards

def graphics_card ():
    """The name of a graphics card that the GPU engine can be expected to use, also when this openEMS has none. ""
    if there is none, or if it can't be told. Not for GPUs that are built into a processor: their gain is small, and an
    advice to install another openEMS would often be wrong."""
    names = _windows_cards() if os.name == "nt" else _nvidia_cards()
    return next((name for name in names
                 if re.search(r"NVIDIA .*(GTX|RTX|Quadro|Tesla|TITAN)|Radeon\S* (\(TM\) )?(RX|PRO)", name, re.IGNORECASE)), "")


def _windows_cards ():
    import winreg
    names = []
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Class"
                                                       r"\{4d36e968-e325-11ce-bfc1-08002be10318}") as key:
            for index in range(winreg.QueryInfoKey(key)[0]):
                try:
                    with winreg.OpenKey(key, winreg.EnumKey(key, index)) as card:
                        names.append(str(winreg.QueryValueEx(card, "DriverDesc")[0]))
                except OSError:
                    continue        # not a card, or not readable
    except OSError:
        pass
    return names


def _nvidia_cards ():
    try:
        text = subprocess.run(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"], capture_output=True, text=True,
                              timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    return [name if name.startswith("NVIDIA") else "NVIDIA " + name for name in text.splitlines() if name.strip()]


# ------------------------------------------------------------------------------- what the processes do, with openEMS

def _options (engine):
    return {"verbose": 1, **({"engine": engine} if engine else {})}


def _set_up_each_engine ():
    import tempfile
    import numpy as np
    from CSXCAD import ContinuousStructure
    from openEMS import openEMS
    os.environ.pop("OPENEMS_ENGINE", None)
    for engine in ENGINES:
        print(ASKED_LINE + (engine or "default"), flush=True)
        FDTD = openEMS(NrTS=300, EndCriteria=1e-9)
        FDTD.SetGaussExcite(5e9, 4e9)
        FDTD.SetBoundaryCond(["PEC"] * 6)
        CSX = ContinuousStructure()
        FDTD.SetCSX(CSX)
        grid = CSX.GetGrid()
        grid.SetDeltaUnit(1e-3)
        for axis in "xyz":
            grid.AddLine(axis, np.linspace(0, 10, 12))
        FDTD.AddLumpedPort(1, 50, [4, 4, 4], [5, 5, 5], "z", 1.0)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            try:
                FDTD.Run(folder, setup_only=True, **_options(engine))
            except Exception as error:      # an openEMS that doesn't know the engine
                print(f"[ERROR] {error}", flush=True)
            os.chdir(os.path.expanduser("~"))       # openEMS changes into the folder, which is removed now


def _test_model (openEMS, ContinuousStructure, engine, size):
    """Three metal loops in oxide above a silicon substrate, in a closed box with an absorbing top, as most examples"""
    import numpy as np
    # openEMS looks at the ports, and can stop, a few times per period of the highest frequency. The default engine can
    # need a minute for such an interval at 100 GHz, so it gets a shorter one. Its speed doesn't depend on it
    f = 50e9 if engine else 500e9
    FDTD = openEMS(NrTS=10**8, EndCriteria=1e-30)
    FDTD.SetGaussExcite(f, f)
    FDTD.SetBoundaryCond(["PEC"] * 5 + ["MUR"])
    cells_xy, cells_z = SIZES[size]
    graded = round(GRADED * cells_xy)
    CSX = ContinuousStructure()
    FDTD.SetCSX(CSX)
    grid = CSX.GetGrid()
    grid.SetDeltaUnit(1e-6)
    # Cells of changing size in a part of the box, as next to metal edges. The CPU engine takes equal neighbours together,
    # so its speed depends on the mesh. With equal cells everywhere, it was twice as fast as in many real models. This
    # part makes groups of about 20 cells; the examples of setupSim have 3 (no gain over the default engine) to 100
    widths = np.ones(cells_xy - 1)
    widths[cells_xy // 2:][:graded] = np.linspace(0.6, 1.4, graded)
    line = np.concatenate([[0], np.cumsum(widths)])
    for axis in "xy":
        grid.AddLine(axis, 600 * line / line[-1] - 300)
    # the oxide with fine cells, coarser ones below and above
    grid.AddLine("z", np.concatenate([-200 * np.linspace(1, 0, 20) ** 2, np.linspace(0.5, 15, cells_z - 35),
                                      15 + 185 * np.linspace(0, 1, 16)[1:] ** 2]))
    CSX.AddMaterial("Si", epsilon=11.9, kappa=2.0).AddBox([-300, -300, -200], [300, 300, 0], priority=1)
    CSX.AddMaterial("SiO2", epsilon=4.1).AddBox([-300, -300, 0], [300, 300, 15], priority=1)
    metal = CSX.AddMaterial("TopMetal2", kappa=3e7)
    for a in (80, 120, 160):
        for x1, y1, x2, y2 in ((-a, -a, -a, a), (a, -a, a, a), (-a, -a, a, -a), (-a, a, a, a)):
            metal.AddBox([x1 - 5, y1 - 5, 11], [x2 + 5, y2 + 5, 14], priority=10)
    FDTD.AddLumpedPort(1, 50, [-5, -120, 0], [5, -110, 11], "z", 1.0)
    return FDTD


def _measure (engine, size):
    import tempfile
    import threading
    import time
    from CSXCAD import ContinuousStructure
    from openEMS import openEMS
    os.environ.pop("OPENEMS_ENGINE", None)
    FDTD = _test_model(openEMS, ContinuousStructure, engine, size)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        done = threading.Event()

        def stop_later ():
            # openEMS opens the signal files when it starts to calculate: preparing the model doesn't count
            while not os.path.exists(os.path.join(folder, "port_ut_1")):
                if done.wait(0.05):
                    return
            if not done.wait(SECONDS):
                if hasattr(FDTD, "SetAbort"):
                    FDTD.SetAbort(True)
                else:
                    open(os.path.join(folder, "ABORT"), "w").close()

        timer = threading.Thread(target=stop_later, daemon=True)
        timer.start()
        start = time.monotonic()
        try:
            FDTD.Run(folder, **_options(engine))
        except Exception as error:
            print(f"[ERROR] {error}", flush=True)
        done.set()
        timer.join()
        print(f"This took {time.monotonic() - start:.1f} s", flush=True)
        os.chdir(os.path.expanduser("~"))


# -------------------------------------------------------------------------------------------------------- the command

def _compare (found):
    print("Speeds in million cells per second.")
    print(f"{'':32}" + "".join(f"{f'{SIZE_LABELS[size]}, {cells(size) / 1e6:.1f} M':>28}" for size in SIZES), flush=True)
    speeds = {}
    for engine in found.engines:
        print(f"{LABELS[engine]:32}", end="", flush=True)
        speeds[engine] = {}
        for size in SIZES:
            speed = read_speed(_output(measure_command(engine, size), 300), engine)
            speeds[engine][size] = speed
            print(f"{'failed' if speed is None else format(speed, '.0f'):>28}", end="", flush=True)
        print()
    store_speeds(speeds)        # for the run time estimate of a model
    best, text = verdict(speeds)
    print(text + (f" To use {LABELS[best]}: --use {best}" if best else ""))


def main (argv=None):
    import argparse
    parser = argparse.ArgumentParser(prog="python -m gds2sim.simulators.openems.engines",
                                     description=__doc__.splitlines()[0])
    what = parser.add_mutually_exclusive_group()
    what.add_argument("--compare", action="store_true", help="measure the speed of the engines with a test model")
    what.add_argument("--use", choices=("default", CPU, GPU), help="the engine for all models that name none")
    what.add_argument("--probe", action="store_true", help=argparse.SUPPRESS)
    what.add_argument("--measure", nargs=2, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.probe:
        _set_up_each_engine()
        return 0
    if args.measure:
        _measure(args.measure[0].replace("default", DEFAULT), args.measure[1])
        return 0
    if not installed_version():
        print("openEMS is not installed in this Python environment.")
        return 1
    found = probe()
    print(f"openEMS {installed_version()}")
    if args.use:
        engine = args.use.replace("default", DEFAULT)
        if engine not in found.engines:
            print(f"This doesn't work here: {LABELS[engine]}.")
            return 1
        store(engine=engine, seen=installed_version())
    for engine in ENGINES:
        print(f"  {LABELS[engine]:32}" + ("works" + (f", {found.gpu}" if engine == GPU else "") if engine in found.engines
                                           else "not available" if engine != GPU or not found.has_gpu_engine
                                           else "no GPU that it can use"))
    print(f"Models that name no engine use: {LABELS[chosen()]}")
    if args.compare:
        _compare(found)
    return 0


if __name__ == "__main__":
    sys.exit(main())
