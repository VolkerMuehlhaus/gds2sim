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
"""What a run leaves behind, in the same form for all simulators. A simulator finds its files and says how each is
read (Result); read() returns one of the classes below. What a file doesn't tell stays None."""

import dataclasses
import math


class ResultError(ValueError):
    """A result file is missing, not finished or not readable. The text is for the designer."""


@dataclasses.dataclass(frozen=True)
class Result:
    """One thing to look at after a run."""
    kind: str               # 'S-parameters', 'fields', 'run summary', 'temperatures', 'device temperatures', 'heat flow'
    path: str
    note: str = ""          # e.g. 'de-embedded'
    reader: object = dataclasses.field(default=None, repr=False, compare=False)     # the function that reads the path

    def read (self):
        """The content of the file: SParameters, Fields, RunSummary, Temperatures, DeviceTemperatures or HeatFlow.
        Raises ResultError for a file that is not there or not readable."""
        reader = self.reader
        if reader is None and self.kind == 'S-parameters':
            from .touchstone import read_touchstone
            reader = read_touchstone
        if reader is None:
            raise ResultError(f"Don't know how to read {self.kind}: {self.path}")
        try:
            data = reader(self.path)
        except OSError as e:
            raise ResultError(f"{self.path} is not readable: {e}")
        if not data.note:
            data.note = self.note
        return data


@dataclasses.dataclass
class SParameters:
    """S-parameters over frequency. s[k, i-1, j-1] is S_ij at frequencies[k]: the wave out of port i for a wave into
    port j."""
    path: str
    frequencies: object     # in Hz, numpy array
    s: object               # complex numpy array [frequency, port, port]
    z0: object = 50.0       # reference impedance in ohm: one value, or a tuple with one per port
    note: str = ""

    @property
    def ports (self):
        return self.s.shape[1]

    def value (self, i, j):
        """S_ij over frequency, complex. Ports count from 1."""
        return self.s[:, i - 1, j - 1]

    def db (self, i, j):
        """|S_ij| in dB over frequency."""
        import numpy as np
        with np.errstate(divide='ignore'):
            return 20 * np.log10(np.abs(self.value(i, j)))


@dataclasses.dataclass
class FieldStep:
    """One saved state in a field file."""
    number: int             # counts from 1, in the order of the file
    what: str               # 'fields', 'temperatures', 'error indicator' (of mesh refinement) or 'geometry'
    frequency_hz: float = None
    file: str = ""          # the file with the data of this step


@dataclasses.dataclass
class Fields:
    """A file with fields for a viewer, and what it holds."""
    path: str
    steps: list = dataclasses.field(default_factory=list)   # of FieldStep
    port: int = None        # the port that was excited
    where: str = ""         # 'volume' or 'boundaries'
    note: str = ""

    @property
    def frequencies (self):
        """The saved frequencies in Hz."""
        return [step.frequency_hz for step in self.steps if step.frequency_hz is not None]


@dataclasses.dataclass
class Pass:
    """One solve of a model. With adaptive mesh refinement a run has one pass per mesh."""
    label: str              # 'iteration1', ..., 'Final'
    unknowns: int = None
    mesh_elements: int = None
    seconds: float = None
    peak_ram_gb: float = None
    solves: int = None                  # linear solves
    iterations_per_solve: float = None  # of the iterative solver, on average
    error_norm: float = None            # error indicator of the simulator: a relative value, not an accuracy
    error_max: float = None
    max_delta_s: float = None           # largest |S - S of the pass before|, over all ports and frequencies


# Iterations per solve above which a summary warns. The models of gds2palace need 10 to 40.
HIGH_ITERATIONS = 100


@dataclasses.dataclass
class RunSummary:
    """Size, time and memory of a run."""
    path: str
    passes: list = dataclasses.field(default_factory=list)  # of Pass; the last one is the result
    max_iterations: int = None          # the limit of the iterative solver in this run
    complex_coarse_solve: bool = None
    note: str = ""

    @property
    def final (self):
        return self.passes[-1] if self.passes else None

    @property
    def refined (self):
        """True if the mesh was refined during the run."""
        return len(self.passes) > 1

    def warnings (self):
        """Texts for the designer, e.g. on an iterative solver that works poorly for this model."""
        values = [p.iterations_per_solve for p in self.passes if p.iterations_per_solve is not None]
        if not values or max(values) <= HIGH_ITERATIONS:
            return []
        limit = f" ({self.max_iterations})" if self.max_iterations else ""
        text = (f"{max(values):.0f} iterations per solve on average, where 10 to 40 are usual. This costs run time, "
                f"and a solve that reaches settings['solver_maxits']{limit} ends without convergence: search the "
                "log for 'did NOT converge'.")
        if self.complex_coarse_solve is False:
            text += " This run was made without settings['complex_coarse_solve'], which brings such models down."
        return [text]


@dataclasses.dataclass
class Temperatures:
    """Lowest and highest temperature of a thermal model."""
    path: str
    lowest_k: float = None
    highest_k: float = None
    highest_at_um: tuple = None     # (x, y, z) of the hottest mesh node, in µm
    note: str = ""


@dataclasses.dataclass
class DeviceTemperatures:
    """Temperature per heat source, and per device where device data are known."""
    path: str
    rows: list = dataclasses.field(default_factory=list)        # a dict per heat source, keys: columns
    columns: list = dataclasses.field(default_factory=list)
    messages: list = dataclasses.field(default_factory=list)    # what to keep in mind, for the designer
    reference_k: float = None       # the temperature that the rises (dT) refer to
    note: str = ""


@dataclasses.dataclass
class HeatFlowRow:
    name: str                       # of the fixed temperature
    temperature_k: float = None
    heat_out_w: float = None        # negative: heat flows into the model there

    def share (self, power):
        """Part of the input power that leaves here, 0..1, or None without power."""
        return self.heat_out_w / power if power else None


@dataclasses.dataclass
class HeatFlow:
    """Where the heat leaves a thermal model: one row per fixed temperature. The rows add up to the input power on
    any mesh, so they show where the heat goes, not how accurate the mesh is."""
    path: str
    rows: list = dataclasses.field(default_factory=list)    # of HeatFlowRow
    input_power_w: float = None
    note: str = ""

    @property
    def total_w (self):
        return math.fsum(row.heat_out_w for row in self.rows)
