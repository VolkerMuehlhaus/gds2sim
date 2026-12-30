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

"""The cell size of an openEMS model: what the layout has, and what is known. No value: there is no mesh study
with openEMS that gives a rule, as the six studies of gds2palace do for Palace.

What a cell size costs can be calculated: build the model with it and ask estimate().
"""

from .. import mesh_size

GUIDE = "https://github.com/VolkerMuehlhaus/gds2openEMS/tree/main/doc"
STUDIES = "https://github.com/VolkerMuehlhaus/gds2openEMS/tree/main/more_examples"
# the user's guide of gds2openEMS: "1/5 to 1/10 of your smallest critical dimension" as a place to start
GUIDE_FRACTIONS = (1 / 10, 1 / 5)


def suggest (model):
    """MeshSizeAdvice without values: the measured lines, the place to start that the guide names, and the studies."""
    um = model.unit / 1e-6
    measured = mesh_size.measure_lines(model)
    advice = mesh_size.MeshSizeAdvice(
        means="the cell size at the metal edges. The smallest cell of the grid sets the time step of the whole run.",
        measured=measured.as_dict())
    advice.notes.append(mesh_size.measured_text(measured, um))
    advice.notes.append(mesh_size.HOW_MEASURED)
    if measured.smallest is not None:
        advice.starting_point = tuple(float(f"{measured.smallest * fraction:.3g}") for fraction in GUIDE_FRACTIONS)
    advice.basis.append(
        "There is no value: no mesh study with openEMS gives a rule for the cell size. The values for Palace are "
        "not taken over: the same mesh size doesn't give the same accuracy in both.")
    advice.basis.append(
        "The place to start is from the user's guide of gds2openEMS: 1/5 to 1/10 of the smallest critical "
        f"dimension, here the smallest line width or gap. The guide names no study for it ({GUIDE}).")
    advice.basis.append(
        "Mesh studies with openEMS exist for two structures, an inductor and a MIM capacitor "
        f"({STUDIES}: measured_vs_simulated/more_accurate_models_L6n2, accurate_MIM_modelling). In the first, "
        "the inductance settled at larger cells than the Q factor. In the second, the capacitance needed cells "
        "well below 1 um.")
    advice.notes.append(
        "A smaller cell costs twice: more cells, and a shorter time step, so more time steps for the same pulse. "
        "What a cell size costs can be said before the run: build the model with it and ask for the estimate.")
    advice.notes.append(
        "To see if a cell size is fine enough: solve the model with two cell sizes and compare the value that the "
        "designer needs.")
    return advice
