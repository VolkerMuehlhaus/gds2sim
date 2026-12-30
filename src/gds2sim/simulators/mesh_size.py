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

"""What suggest_mesh_size() of a simulator returns, and the rule for a mesh that is fine at the metal edges (Palace,
Elmer EM).

A suggestion names what it is based on: what was measured in the layout, and the study that its values come from.
A value that no study supports is not given: `values` is then empty, and the notes say what is known.

The rule for metal edges is the one of suggest_mesh_size in gds2palace_mcp (meshsize.py): a fix goes into both.
"""

import dataclasses
import math
import os

from ..core import settings as util_settings
from ..core.layout import measure

TOP_LAYERS = 2                 # conductor layers that are measured, from the top of the stackup

# refined_cellsize in um for the IHP SG13 stackups, from the mesh studies of gds2palace
ACCURATE_UM = 2.0
QUICK_UM = 5.0
PALACE_STUDIES = "https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/tree/main/more_examples/mesh_convergence"


@dataclasses.dataclass
class MeshSizeAdvice:
    """A mesh size for a model, with its reasons. Lengths are in drawing units, as the setting."""
    setting: str = "refined_cellsize"
    means: str = ""             # what this setting is in this simulator
    values: dict = dataclasses.field(default_factory=dict)      # {'accurate': 1.0, 'quick': 2.0}. Empty: no study
    #                                                             gives a value for this simulator or this model
    by_layer: dict = dataclasses.field(default_factory=dict)    # a cheaper way to the same: {'accurate': {setting:
    #                                                             value, 'refined_cellsize_override': [[name, value]]}}
    starting_point: tuple = None    # (from, to): where to start if there is no value. Not from a study: see basis
    measured: dict = dataclasses.field(default_factory=dict)    # what was found in the layout
    basis: list = dataclasses.field(default_factory=list)       # sentences: where the values come from
    notes: list = dataclasses.field(default_factory=list)       # sentences: what the designer should know

    def text (self):
        """One line for a log."""
        if self.values:
            return f"{self.setting}: " + ", ".join(f"{value:g} ({name})" for name, value in self.values.items())
        if self.starting_point:
            return f"{self.setting}: no value from a study. A place to start: {self.starting_point[0]:g} to {self.starting_point[1]:g}"
        return f"{self.setting}: no value from a study"

    def as_dict (self):
        return dataclasses.asdict(self)


def is_ihp_stackup (stackup_file):
    """The values of the mesh studies are for IHP chips: they are used with the SG13... stackups only."""
    return os.path.basename(str(stackup_file or "")).upper().startswith("SG13")


def round_down_125 (value):
    """Down to a 1-2-5 step (..., 0.5, 1, 2, 5, 10, 20, 50, ...)."""
    exponent = math.floor(math.log10(value))
    for mantissa in (5, 2, 1):
        step = mantissa * 10 ** exponent
        if step <= value * (1 + 1e-9):
            return float(f"{step:.6g}")
    return value


def round_down_cellsize (value_um):
    """Down to 0.5 um (to 0.1 um below 0.5 um), never above the value."""
    step = 0.5 if value_um >= 0.5 else 0.1
    rounded = math.floor(value_um / step + 1e-9) * step
    return round(max(rounded, 0.1 if value_um >= 0.1 else value_um), 3)


def cellsize_for_feature (feature_um, ihp):
    """The largest mesh size for a smallest width or gap: 0.5 um steps on IHP chips, 1-2-5 steps elsewhere."""
    return round_down_cellsize(feature_um) if ihp else round_down_125(feature_um)


def accurate_cellsize (feature_um, ihp):
    """Mesh size for final numbers. IHP chips: 2 um, and half the width or gap from 2 um down: one cell across a
    2 um gap was the design point of the D-band balun study, its final numbers needed half of it. Other
    technologies: the width or gap itself."""
    if not ihp:
        return cellsize_for_feature(feature_um, ihp)
    if feature_um > ACCURATE_UM:
        return ACCURATE_UM
    return cellsize_for_feature(feature_um / 2, ihp)


def quick_cellsize (feature_um, ihp):
    """Mesh size for design work: at most the smallest width or gap, one cell across it."""
    if not ihp:
        return cellsize_for_feature(feature_um, ihp)
    return QUICK_UM if feature_um >= QUICK_UM else cellsize_for_feature(feature_um, ihp)


def stackup_file_of (model, stackup_file=None):
    return stackup_file or util_settings.stackup_file(model.settings)


def measure_lines (model, top_layers=TOP_LAYERS):
    """The lines and coupled lines on the top conductor layers of a model: Measured, see core/layout/measure.py"""
    layers = measure.top_conductors(model.allpolygons, model.metals_list, top_layers)
    stackup_layers = {metal.layernum for metal in model.metals_list.metals}
    return measure.lines_and_gaps(model.allpolygons, layers, model.unit,
                                  size=measure.layout_size(model.allpolygons, stackup_layers))


def measured_text (measured, um):
    """What was measured, as a sentence. um: drawing units to um"""
    names = ", ".join(name for name, shapes in measured.layers if shapes)
    if measured.smallest is None:
        return f"No lines or coupled lines were found on {names or 'the top conductor layers'}."
    return (f"The smallest line width or gap on {names} is {measured.smallest * um:g} um "
            f"(lines and coupled sections from {measured.relevant_length * um:.0f} um length).")


HOW_MEASURED = (
    f"Measured: the {TOP_LAYERS} highest conductor layers that have shapes. Lines: metal at least "
    f"{measure.TRACE_ASPECT:g} times longer than wide and {measure.RELEVANT_FRACTION:.0%} of the larger side of the "
    f"layout long. Coupled lines: parallel edges across a gap of at most {measure.COUPLING_GAP_FACTOR:g} times the "
    "width of the narrower line, over the same length.")


def at_metal_edges (model, stackup_file=None, not_studied_with=""):
    """The mesh size for a mesh that is fine at the metal edges and coarse elsewhere, from the lines of the layout.

    Args:
        model: from read() of the simulator
        stackup_file: the stackup of the model, if its settings don't name it (SubstrateFile)
        not_studied_with: label of a simulator that takes these values without a mesh study of its own

    Returns:
        MeshSizeAdvice
    """
    um = model.unit / 1e-6
    measured = measure_lines(model)
    ihp = is_ihp_stackup(stackup_file_of(model, stackup_file))
    smallest = None if measured.smallest is None else measured.smallest * um

    advice = MeshSizeAdvice(means="the mesh size at the metal edges. The mesh is fine only there.",
                            measured=measured.as_dict())
    advice.notes.append(measured_text(measured, um))
    advice.notes.append(HOW_MEASURED)
    if smallest is None:
        if ihp:
            advice.values = {"accurate": ACCURATE_UM / um, "quick": QUICK_UM / um}
    else:
        advice.values = {"accurate": accurate_cellsize(smallest, ihp) / um, "quick": quick_cellsize(smallest, ihp) / um}

    if ihp:
        advice.basis.append(
            "The values are from the mesh studies of gds2palace on six IHP structures, made with Palace "
            f"({PALACE_STUDIES}). A mesh size above the smallest gap or line width gave clearly wrong results or a "
            f"solver crash there. Quick: at most that width or gap, and at most {QUICK_UM:g} um. Accurate: "
            f"{ACCURATE_UM:g} um, and half the width or gap from {ACCURATE_UM:g} um down: in the D-band balun study a "
            "2 um gap needed 1 um for final numbers.")
        advice.notes.append("Don't use a larger mesh size than these, also not for a quick model, unless the "
                            "designer asks for it.")
        # cheaper: the small mesh size only on the layers that have the small lines
        for level, default, rule in (("accurate", ACCURATE_UM, accurate_cellsize), ("quick", QUICK_UM, quick_cellsize)):
            if advice.values[level] * um < default:
                override = []
                for name, shapes in measured.layers:
                    on_layer = measured.smallest_on(name)
                    if on_layer is not None and rule(on_layer * um, ihp) < default:
                        override.append([name, rule(on_layer * um, ihp) / um])
                advice.by_layer[level] = {advice.setting: default / um, "refined_cellsize_override": override}
        if advice.by_layer:
            advice.notes.append("by_layer is a cheaper way to the same: the small mesh size only on the layers with "
                                "the small lines (refined_cellsize_override), the usual one elsewhere.")
    else:
        advice.basis.append(
            "This is not an IHP SG13 stackup: the values of the mesh studies of gds2palace (2 um, 5 um) are for IHP "
            f"chips and are not used ({PALACE_STUDIES}). What those studies found in general: a mesh size above the "
            "smallest gap or line width gave clearly wrong results or a solver crash. So the value is that width or "
            "gap, rounded down to a 1-2-5 step, for both.")
        if smallest is None:
            advice.notes.append("So there is no value: ask the designer for the mesh size.")
    if not_studied_with:
        advice.basis.append(f"No mesh study was made with {not_studied_with}. Its mesh is made by the same code as "
                            "the one of Palace, so the values of Palace are taken. They are not confirmed for "
                            f"{not_studied_with}.")
    return advice
