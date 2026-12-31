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

"""The settings of a model: which ones there are, their defaults and limits, and what they mean for the designer.

Each setting is described once, in _TABLE below. create_model() gets its settings through resolve(), so a default or
a limit that is changed here is changed in the model. Other programs read the same description:

    from gds2sim.core import settings as util_settings
    util_settings.describe("palace")["order"].default       # 2
    util_settings.as_data("elmer_thermal")                  # plain dictionaries, for JSON

    python -m gds2sim.core.settings palace               # the list as text (--json: for_programs(), as JSON)

A new setting: add it to _TABLE and read it in create_model() as settings['name'] (tests/test_settings.py compares
the two). This module doesn't need gmsh.
"""

import dataclasses
import difflib
import numbers

__version__ = "1.0.0"

SIMULATORS = {"palace": "Palace", "elmer": "Elmer EM", "elmer_thermal": "Elmer thermal", "openems": "openEMS",
              "mom25d": "MoM 2.5D"}

# The format of what other programs read: for_programs() here, as_data() of gds2sim.simulators. One more when a field is
# removed, renamed or gets another meaning. A new field or a new setting doesn't change it. See doc/FOR_OTHER_TOOLS.md
DATA_FORMAT = 1

SIDES = ("xmin", "xmax", "ymin", "ymax", "zmin", "zmax")


class SettingsError(ValueError):
    """A setting that the model can't be built with. create_model() prints the text and stops."""

    def __init__(self, text, setting=None):
        super().__init__(text)
        self.setting = setting      # its key


@dataclasses.dataclass(frozen=True)
class Setting:
    """One setting of one simulator. Only plain values, so that it can be written to a file."""
    key: str                       # settings['key']
    type: str                      # "float", "int", "bool", "text", "list", or "dict" (a value per box side)
    default: object = None         # used when the script doesn't set it. None: no fixed value, see default_text
    default_text: str = ""         # what happens without the setting, where that is not a fixed value
    required: bool = False         # the script must set it
    gui_default: object = None     # setupEM's start value for a new project, if it is not the default
    choices: tuple = ()            # the values that are allowed
    choice_labels: tuple = ()      # what a program calls the choices, in the same order. Empty: the values themselves
    minimum: object = None
    maximum: object = None
    exclusive: bool = False        # minimum and maximum themselves are not allowed
    on_invalid: str = ""           # "stop", "default" (a warning, and the default is used) or "" (not checked)
    limit_note: str = ""           # the reason for a limit, added to the message
    per_side: int = 0              # 4 or 6: a list with one value per box side, in the order of SIDES
    one_for_all: bool = True       # per_side: a single value for all sides is allowed too
    unit: str = ""                 # in scripts. "drawing units": multiples of settings['unit'], normally um
    gui_unit: str = ""             # in setupEM
    label: str = ""                # name of the field in setupEM
    help: str = ""                 # what it does, for the designer
    group: str = ""
    level: str = "basic"           # "basic", "advanced" or "expert"
    active_if: tuple = ()          # only used if another setting has this value: (key, "==" | ">" | "contains", value)
    scope: str = "model"           # "model": changes the result, "run": how the solver runs on this computer,
    #                                "control": what the script does, "preference": one choice for all projects
    read_by: str = "create_model"  # or the function that the script passes it to: "read_gds", "read_substrate"


GMSH = ("palace", "elmer", "elmer_thermal")     # the mesh is made with gmsh
OPENEMS = ("openems",)
ALL = GMSH + OPENEMS
FEM = ("palace", "elmer")                       # EM with finite elements
EM = FEM + OPENEMS
ELMER = ("elmer", "elmer_thermal")
PALACE = ("palace",)
THERMAL = ("elmer_thermal",)
PLANAR = ("mom25d",)                            # flat layers, the solver meshes the conductors itself
EVERY = ALL + PLANAR

LENGTH = dict(unit="drawing units", gui_unit="µm")
FREQUENCY = dict(unit="Hz", gui_unit="GHz")
AMR = ("adaptive_mesh_iterations", ">", 0)
PORT_WALL = ("boundary", "contains", "PORTWALL")
OPENEMS_PORT_WALL = {"openems": dict(active_if=("Boundaries", "contains", "PORTWALL"))}

# (simulators, setting, {simulator: fields that are different there})
_TABLE = []


def _add(simulators, key, type, differs=None, **fields):
    _TABLE.append((simulators, Setting(key, type, **fields), differs or {}))


# ------------------------------------------------------------------------------------------------ layout and stackup
# The script passes most of these to read_gds() and read_substrate(). They are described here because setupEM and
# other programs keep them with the settings.

_group = dict(group="Layout and stackup")
_add(EVERY, "GdsFile", "text", required=True, label="GDSII file", read_by="read_gds", **_group,
     help="The layout. Hand-written scripts use the variable gds_filename.")
_add(EVERY, "SubstrateFile", "text", required=True, label="XML stackup file", read_by="read_substrate", **_group,
     help="The stackup. Hand-written scripts use the variable XML_filename.")
_add(EVERY, "cellname", "text", default="", default_text="the top cell", label="Cellname", read_by="read_gds", **_group,
     help="The cell to simulate.")
_add(EVERY, "purpose", "list", default=[0], label="Read this datatype (purpose)", read_by="read_gds", **_group,
     help="GDSII datatypes to read, for layers without a Datatype in the stackup.",
     differs={"elmer_thermal": dict(gui_default=[0, 20])})
_add(EVERY, "variable_overrides", "dict", default={}, label="Stackup variables", read_by="read_substrate",
     level="advanced", **_group, help="Other values for Variables of the stackup, e.g. {'total_thickness': 200}.")
_add(EVERY, "preprocess_gds", "bool", default=False, gui_default=True, label="Preprocess GDSII file", read_by="read_gds",
     **_group, help="Needed for polygons with holes or cutouts.")
_add(ALL, "merge_polygon_size", "float", default=0, gui_default=2.0, minimum=0, label="Merge via arrays with spacing",
     read_by="read_gds", **LENGTH, **_group,
     help="Vias closer together than this become one block, for a smaller model. 0: no merging.")
_add(EVERY, "unit", "float", default=1e-6, unit="m", label="Drawing unit", level="expert", **_group,
     help="Length of one drawing unit of the layout.")
_add(ALL, "fill_factor_correction", "bool", default=False, gui_default=True, level="advanced",
     label="Correction for via array cross section", **_group,
     help="A merged via array has more metal than the single vias. With the correction, its conductivity is scaled so "
          "that it conducts like the original array.")
_add(THERMAL, "via_rectangles", "bool", default_text="on for coarse device models", level="expert",
     label="Via arrays as rectangles", **_group,
     help="Draws merged via arrays as simple rectangles, for a coarse mesh.")

# ------------------------------------------------------------------------------------------------------- frequencies

_group = dict(group="Frequencies")
_add(EM + PLANAR, "fstart", "float", default_text="no sweep", gui_default=0.0, minimum=0, label="fstart", **FREQUENCY,
     **_group,
     help="First frequency of the sweep. A model needs fstart and fstop, or fpoint, or fdump. 0 is replaced by a low "
          "frequency.",
     differs={"openems": dict(required=True, default_text="", help="Lowest frequency of the excitation pulse and of "
                              "the results."),
              "mom25d": dict(required=True, default_text="", gui_default=0.1e9, exclusive=True, on_invalid="stop",
                             help="Lowest frequency of the results. It must be above 0.")})
_add(EM + PLANAR, "fstop", "float", default_text="no sweep", gui_default=50e9, minimum=0, label="fstop", **FREQUENCY,
     **_group,
     help="Last frequency of the sweep.",
     differs={"openems": dict(required=True, default_text="", help="Highest frequency of the excitation pulse and of "
                              "the results. The largest mesh cell is calculated for it."),
              "mom25d": dict(required=True, default_text="", help="Highest frequency of the results.")})
_add(FEM, "fstep", "float", default_text="1/100 of the range from fstart to fstop", minimum=0, exclusive=True,
     label="fstep", **FREQUENCY, **_group, help="Frequency step in the results.",
     differs={"palace": dict(help="Frequency step in the results. With the adaptive sweep, not every step is solved.")})
_add(FEM, "fpoint", "list", default=[], default_text="none", label="fpoint", **FREQUENCY, **_group,
     help="Single frequencies, in addition to the sweep or instead of it.")
_add(EM, "fdump", "list", default=[], default_text="none", label="fdump", **FREQUENCY, **_group,
     help="Single frequencies with field output, in addition to the sweep or instead of it.",
     differs={"openems": dict(help="Frequencies with field output, over the whole simulation box, for each excited "
                              "port, between fstart and fstop. The S-parameters stay as they are. Each frequency, "
                              "field and port needs 32 bytes per mesh cell. A model with field output runs until the "
                              "energy limit: resonance estimation is not used."),
              "elmer": dict(help="Single frequencies. If there are any, the fields are written at all solved "
                                 "frequencies.")})
_add(OPENEMS, "fdump_fields", "list", default=["E"], choices=("E", "H", "J", "rotH"), on_invalid="stop",
     choice_labels=("E field", "H field", "Current density J", "Total current (curl H)"),
     label="Fields", group="Field output", active_if=("fdump", "set", None),
     help="Which fields are written at the frequencies of fdump. J is the current density in conductors, curl H the "
          "total current density, also through capacitances. Each component is the value that openEMS calculates on "
          "the cell edge that starts at its mesh point: voltages and currents taken from it are right, the place can "
          "be up to half a cell off.")
_add(OPENEMS + PLANAR, "numfreq", "int", default=401, minimum=2, label="Frequency points", **_group,
     help="Number of frequencies in the results, from fstart to fstop. It doesn't change the simulation time.",
     differs={"mom25d": dict(help="Number of frequencies in the results, from fstart to fstop. Only some of them are "
                                  "solved, the others are calculated from those.")})
_add(PLANAR, "sweep_accuracy", "float", default=1e-3, minimum=0, maximum=1, exclusive=True, on_invalid="stop",
     level="advanced", label="Accuracy of the sweep", **_group,
     help="The solver adds frequencies until its estimate of the largest error of an S-parameter (linear) is below "
          "this. It is an estimate of the solver and the sweep only: it says nothing about the mesh.")
_add(PALACE, "adaptive_sweep", "bool", default=True, level="expert", label="Adaptive frequency sweep", **_group,
     help="Solves a few frequencies and calculates the others from them.")

# ---------------------------------------------------------------------------------------------------- simulation box

_group = dict(group="Simulation box")
_add(ALL, "margin", "float", required=True, gui_default=200, minimum=0, per_side=4, on_invalid="stop",
     label="Dielectric stackup: oversize", **LENGTH, **_group,
     help="How far the dielectrics reach beyond the layout. Not added to a dielectric whose outline is drawn.",
     differs={"elmer_thermal": dict(gui_default=100), "openems": dict(gui_default=50)})
_add(EM, "air_around", "float", default_text="same as margin, above and below the largest margin", minimum=0,
     per_side=6, on_invalid="stop", label="Air layer thickness around stackup", **LENGTH, **_group,
     help="Air between the dielectrics and the simulation boundary. With 0, the boundary is right at the stackup, "
          "e.g. for a ground plane on the backside.",
     differs={"openems": dict(default=0, default_text="")})
_add(FEM, "boundary", "text", default=["ABC"] * 6, per_side=6, one_for_all=False,
     choices=("ABC", "PML", "PEC", "PMC", "PORTWALL"), on_invalid="stop", label="Boundary conditions", **_group,
     help="ABC: open, PEC: metal wall, PMC: symmetry plane, PORTWALL: ports at this layout edge are calibrated. "
          "PML is the same as ABC.",
     differs={"elmer": dict(choices=("ABC", "PML", "PEC", "PMC"),
                            limit_note="Port walls are for Palace and openEMS, Elmer doesn't support them yet.",
                            help="ABC: open, PEC: metal wall, PMC: symmetry plane. PML is the same as ABC.")})
_add(OPENEMS, "Boundaries", "text", required=True, gui_default=["PEC"] * 6, per_side=6, one_for_all=False,
     choices=("PEC", "PMC", "MUR", "PML_8", "PORTWALL"), label="Boundary conditions", **_group,
     choice_labels=("PEC", "PMC", "Absorbing (MUR)", "Absorbing (PML_8)", "Port wall"),
     help="PEC: metal wall, PMC: symmetry plane, MUR: open, PML_8: open with less reflection, and much slower. "
          "Antennas and other radiating layouts need open boundaries at some distance. PORTWALL: ports at this layout "
          "edge are calibrated.")
_add(FEM, "wall_extension", "dict", default_text="none", level="advanced", label="Wall extension", **LENGTH, **_group,
     help="Continues the metals at a layout edge outward by this length, e.g. {'xmax': 2000}. For the pieces of a "
          "split layout.")

# ------------------------------------------------------------------------------------------ port walls, de-embedding

_group = dict(group="Port walls and de-embedding")
_add(PALACE + OPENEMS, "reference_plane_shift", "dict", default_text="no shift", level="advanced", active_if=PORT_WALL,
     differs=OPENEMS_PORT_WALL,
     label="Reference plane shift", **LENGTH, **_group,
     help="Moves the reference plane of a port wall into the layout, e.g. {'xmin': 60}.")
_add(PALACE + OPENEMS, "port_wall_extension", "dict", default_text="none", level="advanced", active_if=PORT_WALL,
     differs=OPENEMS_PORT_WALL,
     label="Port wall extension", **LENGTH, **_group,
     help="Moves a port wall outward and continues the feed line, e.g. {'ymin': 'auto'}: 'auto' or a length.")
_add(PALACE + OPENEMS, "deembedding_length", "float", default_text="from the size of the port and the wavelength", minimum=0,
     differs=OPENEMS_PORT_WALL,
     exclusive=True, level="expert", active_if=PORT_WALL, label="Length of the calibration line", **LENGTH, **_group,
     help="Length of the shorter one of the two calibration lines of a port wall.")
_add(FEM + OPENEMS, "deembedding", "text", default_text="on", choices=("none",), level="expert", label="De-embedding",
     **_group,
     help="'none': only the raw S-parameters, no de-embedded file.")

# -------------------------------------------------------------------------------------------------------------- mesh

_group = dict(group="Mesh")
# the conductor model comes first: it decides what the mesh has to resolve, and it is the first field in setupEM
_add(FEM, "conductor_model", "text", default="surface", choices=("surface", "hybrid", "solve_inside", "solve_inside_skin"),
     choice_labels=("Surface impedance (fastest)", "Hybrid (by trace width, experimental)", "Solve inside (volume mesh)",
                    "Solve inside + skin layers"),
     on_invalid="stop", label="Conductor model", **_group,
     help="'surface': fastest, good for inductance, coupling, resonances and match; Q is too high. 'hybrid' (experimental): "
          "an impedance that fits the width of each trace, thin layers and planes meshed inside, for Q and loss while "
          "designing. 'solve_inside': all conductors meshed as volumes. 'solve_inside_skin': with thin layers for the "
          "skin effect, for final Q and loss. The models that mesh the conductors are much larger: more memory and run "
          "time.",
     differs={"elmer": dict(
         choices=("surface", "solve_inside", "solve_inside_skin"), limit_note="'hybrid' is for Palace models only.",
         choice_labels=("Surface impedance (fastest)", "Solve inside (volume mesh)", "Solve inside + skin layers"),
         help="'surface': fastest, good for inductance, coupling, resonances and match. 'solve_inside': conductors "
              "meshed as volumes, for Q and loss. 'solve_inside_skin': with thin layers for the skin effect. The "
              "models that mesh the conductors are much larger: more memory and run time.")})
_add(PLANAR, "ground_plane_layers", "list", default=[], default_text="none", level="advanced",
     label="Layers with ground planes", **_group,
     help="Names of metal layers that hold wide planes, e.g. ['Metal1']. Such a layer gets fine cells only below the "
          "other conductors. A layer of ideal metal without a thickness is always taken as a plane.")
_add(PLANAR, "inner_cellsize", "float", default_text="three times refined_cellsize, at most 6 um", minimum=0,
     exclusive=True, label="Mesh size between metal edges (optional)", **LENGTH, **_group,
     help="This solver meshes only the metal: one row of narrow cells along each conductor edge, and wider cells "
          "between the two rows. This is the largest width of the cells between them, seen from above. Empty: three "
          "times the size at the edges, at most 6 um. Wide metal needs two or more of these cells, for the currents "
          "that the field of other conductors drives in it.")
_add(PLANAR, "thick_metal_sheets", "int", default=4, minimum=1, maximum=8, on_invalid="stop", level="advanced",
     label="Sheets of a thick metal", **_group,
     help="This solver replaces a metal by several sheets of current above each other. The documentation of the solver "
          "recommends 4 for metals of 1 to 4 um; more sheets can make the loss worse at high frequencies. Used for "
          "metals of 1 um and more; thinner ones have 2.")
_add(EVERY, "refined_cellsize", "float", required=True, gui_default=5, minimum=0, exclusive=True,
     label="Mesh refinement at metal edges", **LENGTH, **_group, help="Mesh size at conductor edges.",
     differs={"elmer_thermal": dict(label="Mesh size at heat sources", help="Mesh size in a box around each heat "
                                    "source. Away from the sources the mesh grows slowly to the maximum size. Choose "
                                    "it from the smallest heat source, e.g. the emitter fingers of a transistor."),
              "openems": dict(gui_default=1),
              "mom25d": dict(gui_default=2, help="This solver meshes only the metal: one row of narrow cells "
                                                 "along each conductor edge, where the current crowds, and wider "
                                                 "cells between the two rows. This is the width of the cells at "
                                                 "the edges. The solver makes them narrower where another "
                                                 "conductor is close.")})
_add(GMSH, "refined_cellsize_override", "list", default=[], default_text="none", level="advanced",
     label="Mesh refinement of single layers", **LENGTH, **_group,
     help="Another mesh size for single layers, e.g. [['Metal3', 10], ['Metal2', 2]].",
     differs={"elmer_thermal": dict(label="Mesh size of single heat sources or layers", help="Another mesh size for "
                                    "single heat sources, or for the edges of a metal layer, e.g. [['source_201', 1], "
                                    "['Metal1', 5]].")})
_add(EM, "cells_per_wavelength", "float", default=10, minimum=10, on_invalid="default",
     label="Mesh cells per wavelength", **_group, help="Mesh size away from the conductors, at the highest frequency.",
     differs={"openems": dict(default=None, default_text="max_cellsize is used", gui_default=20, minimum=0,
                              exclusive=True, on_invalid="")})
_add(GMSH, "meshsize_max", "float", default=70, gui_default=100, minimum=0, exclusive=True,
     label="Mesh cell maximum size absolute", **LENGTH, **_group,
     help="Upper limit of the mesh size, in addition to the cells per wavelength.",
     differs={"elmer_thermal": dict(label="Mesh cell maximum size", help="Upper limit of the mesh size.")})
_add(OPENEMS, "max_cellsize", "float", default_text="from cells_per_wavelength at fstop", minimum=0, exclusive=True,
     level="expert", label="Mesh cell maximum size absolute", **LENGTH, **_group,
     help="Largest mesh cell. Only used if it can't be calculated from fstop, unit and cells_per_wavelength.")
_ORDERS = ("faster, less accurate (N=1)", "recommended (N=2)", "slower, most accurate (N=3)")
_add(FEM, "order", "int", default=2, choices=(1, 2, 3), choice_labels=_ORDERS, on_invalid="default",
     label="Mesh basis function", **_group,
     help="1: only for a quick check, 2: recommended, 3: most accurate and slowest.",
     differs={"elmer": dict(choices=(1, 2), choice_labels=_ORDERS[:2],
                            limit_note="Elmer EM models support FEM order 1 and 2 only.",
                            help="1: only for a quick check, 2: recommended.")})
_add(GMSH, "substrate_refinement", "bool", default=False, level="expert", label="Finer mesh in the substrate", **_group,
     help="Finer mesh at the top of the substrate. Rarely needed.")
_add(THERMAL, "stacked_edge_refinement", "bool", default=True, level="expert", label="Finer mesh at stacked metal edges",
     **_group,
     help="Finer mesh where edges of several metal layers are on one line, e.g. at pads. A number sets the mesh size.")
_add(GMSH, "mesh_random_seed", "int", default_text="gmsh's own (1)", minimum=1, on_invalid="stop", level="expert",
     label="Random seed of the mesher", **_group,
     help="Set it only if the program says so, after a failed mesh.")

# ------------------------------------------------------------------------------------------ adaptive mesh refinement

_group = dict(group="Adaptive mesh refinement")
_add(PALACE, "adaptive_mesh_iterations", "int", default=0, minimum=0, label="Adaptive mesh iterations", **_group,
     help="How often Palace refines the mesh and solves again. 0: off.")
_add(PALACE, "amr_tol", "float", default=1e-2, minimum=0, exclusive=True, level="advanced", active_if=AMR,
     label="AMR goal (relative error tolerance)", **_group,
     help="Refinement stops at this value of Palace's error estimate. It is not the change of the S-parameters.")
_add(PALACE, "amr_max_dof", "int", default=2e6, minimum=0, exclusive=True, level="advanced", active_if=AMR,
     label="AMR maximum DOF", **_group, help="Refinement stops at this number of unknowns. It limits the memory.")
_add(PALACE, "adaptive_mesh_conformal", "bool", default=False, level="advanced", active_if=AMR,
     label="Conformal AMR (experimental)", **_group,
     help="Refines without hanging nodes. May need fewer iterations, but the mesh grows faster.")
_add(PALACE, "save_adaptive_mesh", "bool", default=False, level="expert", active_if=AMR,
     label="Save the refined mesh", **_group, help="Keeps the refined mesh, to use it again.")

# ------------------------------------------------------------------------------------------------------------ solver

_group = dict(group="Solver")
_add(PALACE, "complex_coarse_solve", "bool", default=True, level="advanced", label="Complex coarse solve", **_group,
     help="Keep it on. Off needs less memory, but some frequencies may not converge and then have wrong S-parameters.")
_add(PALACE, "solver_maxits", "int", default=400, minimum=1, on_invalid="default", level="expert", scope="preference",
     label="Maximum solver iterations", **_group,
     help="Iteration limit per frequency. If it is reached, the result at that frequency is not reliable.")
_add(PALACE, "solver_tol", "float", default=1e-6, minimum=0, maximum=1, exclusive=True, on_invalid="default",
     level="expert", scope="preference", label="Solver tolerance (relative residual)", **_group,
     help="A smaller value such as 1e-8 is more exact and slower.")
_add(OPENEMS, "energy_limit", "float", required=True, gui_default=-40, maximum=0, exclusive=True, on_invalid="stop",
     unit="dB", gui_unit="dB", label="Energy limit", **_group,
     help="The simulation ends when the energy in the model has decayed to this level, e.g. -40. If it is too high, "
          "the S-parameters have ripple. Not used with port walls: the simulation then ends when the port signals are "
          "over.")
_add(OPENEMS, "resonance_estimation", "bool", default=False, label="Resonance estimation", **_group,
     help="Ends the simulation as soon as the S-parameters, calculated ahead from the signals so far, no longer "
          "change. The energy limit stays as the upper limit.")
_add(ELMER, "iterative", "bool", default=False, label="Iterative solver", **_group,
     help="On: iterative solver, off: direct solver.",
     differs={"elmer": dict(active_if=("order", ">", 1),
                            help="On: iterative solver, off: direct solver. Only with order 2: models of order 1 "
                                 "always use the same solver."),
              "elmer_thermal": dict(default=True, gui_default=False, help="On: iterative solver, off: direct solver. "
                                    "Both give the same temperatures.")})

# ------------------------------------------------------------------------------------------------------- temperature

_add(EM + PLANAR, "temperature", "float", default_text="the values of the stackup", unit="°C", gui_unit="°C",
     label="Model temperature", group="Temperature",
     help="Metals and resistors with temperature coefficients in the stackup get their "
          "conductivity and sheet resistance at this temperature. Empty: the values of the stackup as they are.")

# ----------------------------------------------------------------------------------------------------------- thermal

_group = dict(group="Thermal")
_add(THERMAL, "device_heat_sources", "text", default="detailed", choices=("detailed", "coarse"), on_invalid="stop",
     label="Device heat sources", **_group,
     help="'detailed': the heat shapes of each device, which need a mesh fine enough for them. For single devices "
          "and cells. 'coarse': each transistor as one rectangle, its footprint, and the device temperature from a "
          "correction in the results. For whole chips; resistors stay detailed. It needs the thermal map of the "
          "KLayout thermal export with footprints, and device data for its technology.")
_add(THERMAL, "thermal_map", "text", default_text="<layout name>_thermalmap.json next to the layout", level="expert",
     label="Thermal map", **_group, help="The list of devices from the KLayout thermal export.")
_add(THERMAL, "heat_flux_output", "bool", default=False, label="Heat flux and temperature gradient", **_group,
     help="Also writes the heat flux (W/m²) and the temperature gradient (K/m) to the result file, which gets "
          "larger.")

# ----------------------------------------------------------------------------------------------------------- running

_add(ELMER, "ELMER_MPI_THREADS", "int", default_text="1", minimum=1, scope="run", label="Multithreading",
     group="Running", help="Number of parallel Elmer processes. The mesh is divided for them when the model is built.",
     differs={"elmer": dict(gui_default=4)})
_add(OPENEMS + PLANAR, "numThreads", "int", default=0, default_text="automatic", minimum=0, scope="run",
     label="Threads", group="Running", help="Number of threads of openEMS. 0: openEMS decides.",
     differs={"mom25d": dict(help="Number of threads of the solver. 0: the solver decides.")})
# not checked (no on_invalid): a script can name any engine that its openEMS has, the value is passed on as it is
_add(OPENEMS, "engine", "text", default_text="the one chosen for this computer", scope="run", level="advanced",
     choices=("cpu", "gpu"), choice_labels=("cpu: the new CPU engine", "gpu: the GPU engine"),
     label="openEMS engine", group="Running",
     help="'gpu' for the GPU engine, 'cpu' for the new CPU engine. Both need an openEMS that is newer than 0.37.0. "
          "Without this setting, the engine chosen for the computer is used, or the default engine of openEMS.")
_add(OPENEMS, "gpu_device", "int", default_text="the best GPU", minimum=0, scope="run", level="expert",
     active_if=("engine", "==", "gpu"), label="GPU number", group="Running",
     help="Which GPU the GPU engine uses.")

# ---------------------------------------------------------------------------------------------------- script control

_group = dict(group="Script control", scope="control")
_add(EVERY, "preview_only", "bool", default=False, label="Preview only", **_group,
     help="Shows the geometry without mesh, then stops.",
     differs={"openems": dict(help="Shows the model in the viewer AppCSXCAD, then stops without simulating."),
              "mom25d": dict(help="Shows the mesh that the solver makes of the conductors in gmsh, then stops "
                                  "without simulating.")})
_add(EVERY, "no_preview", "bool", default=False, label="No preview", **_group,
     help="Doesn't show the geometry before meshing.",
     differs={"openems": dict(help="Not used: a model that is built opens no viewer. Programs can set it for every "
                                   "simulator."),
              "mom25d": dict(help="Not used: a model that is built opens no viewer. Programs can set it for every "
                                  "simulator.")})
_add(EVERY, "no_gui", "bool", default=False, label="No gmsh window", **_group,
     help="No gmsh window at all, for runs without a user.",
     differs={"openems": dict(label="No viewer window", help="No viewer window, for runs without a user. The "
                              "simulation starts right away, also with preview_only."),
              "mom25d": dict(label="No viewer window", help="No viewer window, for runs without a user: with "
                                                            "preview_only, only the model file is written.")})
_add(GMSH, "save_gmsh_unrolled", "bool", default=False, level="expert", label="Save the geometry", **_group,
     help="Also saves the geometry without mesh.")
_add(OPENEMS, "postprocess_only", "bool", default=False, label="Results only", **_group,
     help="Reads the results of an earlier simulation, without simulating again.")
_add(OPENEMS, "force_simulation", "bool", default=False, label="Simulate again", **_group,
     help="Simulates also if the model has not changed since the last simulation.")
_add(FEM, "config_suffix", "text", default="", default_text="none", level="expert", label="Suffix of the file names",
     **_group, help="Added to the names of the written files, e.g. '_fine' for config_fine.json.")


# Also in the settings dictionary, but not settings: what the script has read or created, the choice of the simulator,
# and the list of layers, which scripts keep there.
INPUTS = ("materials_list", "dielectrics_list", "metals_list", "allpolygons", "layernumbers", "simulation_ports",
          "thermal_objects", "sim_path", "model_basename", "elmer", "elmer_thermal", "mom25d",
          # openEMS scripts: the port that is excited, the field dumps, and their own functions for the mesh lines
          "excite_portnumbers", "field_dumps", "z_mesh_function", "xy_mesh_function")

# The mesher easyMesh4openEMS is no longer supported (gds2openEMS has it): its switch and the settings that were
# passed on to it. A model that names them is built with the standard mesh lines.
EASYMESH_SETTINGS = ("easyMesh", "mesh_resolution", "boundary_distance", "handle_closely_placed_edges",
                     "use_circle_detection")
EASYMESH_REMOVED = "settings['easyMesh'] is no longer supported, the model is built with the standard mesh."

# Settings of older versions, handled in _translate_replaced()
REPLACED = ("filled_metals", "skin_layers", "z_thickness_factor") + EASYMESH_SETTINGS


# ---------------------------------------------------------------------------------------------------- read the table

def describe(simulator):
    """{key: Setting} of a simulator: 'palace', 'elmer' (EM), 'elmer_thermal' or 'openems'."""
    if simulator not in SIMULATORS:
        raise ValueError(f"unknown simulator {simulator!r}, use one of {', '.join(SIMULATORS)}")
    return {setting.key: dataclasses.replace(setting, **differs.get(simulator, {}))
            for simulators, setting, differs in _TABLE if simulator in simulators}


def as_data(simulator):
    """The settings of a simulator as a list of plain dictionaries, e.g. for json.dumps()."""
    return [dataclasses.asdict(setting) for setting in describe(simulator).values()]


def for_programs(simulator):
    """What --json prints: the settings of a simulator, with the format of the data and the version of gds2sim."""
    from .. import __version__ as version
    return {"format": DATA_FORMAT, "gds2sim": version, "simulator": simulator, "settings": as_data(simulator)}


def simulator_of(settings):
    """Which simulator the settings are for. create_elmer(), create_elmer_thermal() and create_mom25d() set the
    flags."""
    if settings.get("elmer_thermal"):
        return "elmer_thermal"
    if settings.get("mom25d"):
        return "mom25d"
    return "elmer" if settings.get("elmer") else "palace"


STACKUP_FILE = "SubstrateFile"


def stackup_file(settings):
    """The stackup file that the settings name, as setupSim and its scripts do. "" for a script that reads its stackup
    without naming it in the settings. No model is built from this setting: read_substrate() of the script reads the
    file. So it is not in the list of settings that the stand-in for gds2palace shows to other programs."""
    return settings.get(STACKUP_FILE) or ""


# ---------------------------------------------------------------------------------------------------------- checking

def _listed(values):
    """'a', 'b' or 'c'"""
    texts = [repr(value) for value in values]
    return texts[0] if len(texts) == 1 else f"{', '.join(texts[:-1])} or {texts[-1]}"


def allowed_text(setting):
    """What is allowed for a setting, as text: "1, 2 or 3", "a whole number of 1 or more"."""
    if setting.choices:
        text = _listed(setting.choices)
    else:
        text = {"int": "a whole number", "float": "a number"}.get(setting.type, setting.type)
        if setting.minimum is not None and setting.maximum is not None:
            text += f" between {setting.minimum:g} and {setting.maximum:g}"
        elif setting.minimum is not None:
            text += f" above {setting.minimum:g}" if setting.exclusive else f" of {setting.minimum:g} or more"
        elif setting.maximum is not None:
            text += f" below {setting.maximum:g}" if setting.exclusive else f" of {setting.maximum:g} or less"
    if setting.per_side:
        sides = f"{setting.per_side} values [{', '.join(SIDES[:setting.per_side])}]"
        text = f"one value or {sides}, each {text}" if setting.one_for_all else f"{sides}, each {text}"
    return text


def is_allowed(setting, value):
    """Is this value within the limits of the setting? Also for settings that resolve() doesn't check."""
    if setting.per_side and isinstance(value, (list, tuple)):
        single = dataclasses.replace(setting, per_side=0)
        return len(value) == setting.per_side and all(is_allowed(single, item) for item in value)
    if setting.per_side and not setting.one_for_all:
        return False
    if setting.type in ("int", "float"):
        if isinstance(value, bool) or not isinstance(value, numbers.Real):
            return False
        if setting.type == "int" and value != int(value):
            return False
        # written so that nan is refused
        if setting.minimum is not None and not (value > setting.minimum or value == setting.minimum and not setting.exclusive):
            return False
        if setting.maximum is not None and not (value < setting.maximum or value == setting.maximum and not setting.exclusive):
            return False
    if setting.type == "list" and setting.choices:
        values = [value] if isinstance(value, str) else value
        return isinstance(values, (list, tuple)) and all(item in setting.choices for item in values)
    return not setting.choices or value in setting.choices


def is_active(setting, values):
    """Is the setting used, with these values of the other settings? values: {key: value}; a setting that is not in
    there decides nothing."""
    if not setting.active_if:
        return True
    other, condition, wanted = setting.active_if
    if other not in values:
        return True
    value = values[other]
    try:
        if condition == "==":
            return value == wanted
        if condition == ">":
            return value is not None and value > wanted
        if condition == "contains":
            return wanted in (value or ())
        if condition == "set":
            return value not in (None, "", [], (), {})
    except TypeError:
        pass
    return True


def closest(name, names):
    """The one of these names that looks like this one, e.g. a mistyped one, or ''. Capitals don't count."""
    lower = {other.lower(): other for other in names}
    found = difflib.get_close_matches(name.lower(), lower, n=1, cutoff=0.7)
    return lower[found[0]] if found else ""


def look_up(name, simulator):
    """What a name in the settings of a script is, for programs that show a script. Capitals don't count.

    Returns:
        (kind, key, meant). kind: "setting", "other" (only other simulators have it), "input" (INPUTS), "replaced"
        (of an older version) or "unknown". key: the name as it is spelled here. meant: for "other" and "unknown",
        the name that was probably meant, or ''."""
    own = describe(simulator)
    others = [key for other in SIMULATORS if other != simulator for key in describe(other) if key not in own]
    for kind, names in (("setting", own), ("input", INPUTS), ("replaced", REPLACED), ("other", others)):
        for key in names:
            if key.lower() == name.lower():
                return kind, key, closest(name, own) if kind == "other" else ""
    return "unknown", name, closest(name, own) or closest(name, [*others, *INPUTS, *REPLACED])


def _checked(setting, value, report):
    """The value for the model: checked, with lists copied, so that the model never changes the script's own."""
    if setting.on_invalid and not is_allowed(setting, value):
        text = f"settings['{setting.key}'] must be {allowed_text(setting)}, not {value!r}."
        if setting.limit_note:
            text += " " + setting.limit_note
        if setting.on_invalid == "stop":
            raise SettingsError(text, setting.key)
        report(f"WARNING: {text} The default {setting.default!r} is used.")
        return setting.default
    if setting.per_side and isinstance(value, (list, tuple)):
        return list(value)
    if setting.type == "list":
        return [value] if isinstance(value, (numbers.Number, str)) else list(value)
    if setting.type == "int" and setting.on_invalid:
        return int(value)
    return value


def _translate_replaced(values, simulator, report):
    """Settings of older versions, in values: translated to today's, or a message."""
    wanted_easymesh = bool(values.get("easyMesh"))
    for key in EASYMESH_SETTINGS:
        values.pop(key, None)
    if wanted_easymesh and simulator == "openems":
        report("WARNING: " + EASYMESH_REMOVED)
    if "skin_layers" in values:
        raise SettingsError("settings['skin_layers'] was replaced by settings['conductor_model'] = 'solve_inside_skin'",
                            "conductor_model")
    if values.pop("z_thickness_factor", 1) != 1:
        report("WARNING: settings['z_thickness_factor'] was removed in gds2palace 0.9.0 and is ignored (full metal "
               "thickness on all faces). Results differ from earlier versions that used it. For accurate conductor "
               "loss, use settings['conductor_model'].")
    if "filled_metals" not in values:
        return
    # the setting before conductor_model: True = 'solve_inside', False = 'surface'
    filled = values.pop("filled_metals") or False
    if simulator == "elmer_thermal":
        return      # a thermal model always has solid conductors
    if filled not in (True, False):
        raise SettingsError(f"settings['filled_metals'] = {filled!r} is not supported, use settings['conductor_model'] "
                            "= 'surface', 'hybrid', 'solve_inside' or 'solve_inside_skin'", "conductor_model")
    model = "solve_inside" if filled else "surface"
    given = values.get("conductor_model")
    if given is None:
        report(f"Note: settings['filled_metals'] = {filled} is the same as settings['conductor_model'] = '{model}'")
        values["conductor_model"] = model
    elif given != model:
        raise SettingsError(f"settings['filled_metals'] = {filled} contradicts settings['conductor_model'] = "
                            f"'{given}', remove filled_metals", "conductor_model")


def _is_default(key, value):
    """Is this a default of the setting, in any simulator? Then it needs no note in a model that doesn't use it."""
    if value is None:
        return True
    try:
        return any(value == describe(simulator)[key].default for simulator in SIMULATORS if key in describe(simulator))
    except ValueError:      # an array
        return False


def _report_names(settings, simulator, own, known, report):
    """A warning for each name that is not known, and one note for the settings of other simulators."""
    names = [*known, *INPUTS, *REPLACED]
    for key in settings:
        if not isinstance(key, str) or key in names or key.startswith("_"):
            continue
        meant = closest(key, names)
        hint = f" Did you mean settings['{meant}']?" if meant else ""
        report(f"WARNING: settings['{key}'] is not a known setting and is ignored.{hint}")
    unused = [key for key in settings if key in known and key not in own and not _is_default(key, settings[key])]
    if unused:
        # the name of another simulator for the same thing, e.g. Boundaries for boundary
        for index, key in enumerate(unused):
            meant = closest(key, own)
            if meant:
                unused[index] = f"{key} (did you mean {meant}?)"
        report(f"Note: not used in {SIMULATORS[simulator]} models: {', '.join(unused)}")


def _same(a, b):
    try:
        return bool(a == b)
    except Exception:       # e.g. arrays
        return a is b


def _as_spelled_here(settings, names, report):
    """A copy of the settings with each name as this module spells it. Capitals don't count: No_GUI is no_gui, and
    numthreads is numThreads. A name that the script gives in several spellings: the exact one counts, else the
    first one, with a warning if the values differ."""
    spelled = {name.lower(): name for name in names}
    given = {}      # name here: its spellings in the script
    for key in settings:
        name = spelled.get(key.lower(), key) if isinstance(key, str) else key
        given.setdefault(name, []).append(key)
    values = {}
    for name, keys in given.items():
        key = name if name in keys else keys[0]
        values[name] = settings[key]
        if key != name:
            report(f"Note: settings['{key}'] is used as settings['{name}']")
        for other in keys:
            if other != key and not _same(settings[other], settings[key]):
                report(f"WARNING: settings['{key}'] and settings['{other}'] are both set, with different values. "
                       f"Using settings['{key}'] = {settings[key]!r}")
    return values


def resolve(settings, report=print, simulator=None):
    """The settings that a model is built with.

    Args:
        settings (dict): the settings of the model script. Not changed. Capitals in the names don't count.
        report: called with each warning and note, a line of text
        simulator (str): name of the simulator. Default: the one that the flags in the settings name, simulator_of(),
            which is never openEMS

    Returns:
        dict: a copy with checked values, and the default for each setting that is not given. A setting without a
        fixed default (default is None) is only in there if the script has set it. A setting that this simulator
        doesn't use has its default, whatever the script says.

    Raises SettingsError for a value the model can't be built with.
    """
    simulator = simulator or simulator_of(settings)
    own = describe(simulator)
    # every setting of any simulator. Where simulators differ in one, the first one in SIMULATORS counts: that is
    # the default of a setting that this simulator doesn't use
    known = {}
    for name in SIMULATORS:
        for key, setting in describe(name).items():
            known.setdefault(key, setting)
    settings = _as_spelled_here(settings, [*known, *INPUTS, *REPLACED], report)
    if not settings.get("_calibration_standard"):       # made from a device whose settings were reported already
        _report_names(settings, simulator, own, known, report)

    values = {key: value for key, value in settings.items() if key not in known or key in own}
    _translate_replaced(values, simulator, report)
    for key, setting in {**known, **own}.items():
        if setting.read_by != "create_model":
            continue
        # None is "not set", but Python's "no" for a yes/no setting
        if key not in values or (values[key] is None and setting.type != "bool"):
            values.pop(key, None)
            if setting.required and key in own:
                raise SettingsError(f"settings['{key}'] is missing, it has no default. {setting.help}", key)
            if setting.default is not None:
                values[key] = list(setting.default) if isinstance(setting.default, list) else setting.default
        else:
            values[key] = _checked(setting, values[key], report)
    return values


# --------------------------------------------------------------------------------------------------- list for reading

def as_text(simulator):
    """The settings of a simulator as text, in groups."""
    lines = []
    group = None
    for setting in describe(simulator).values():
        if setting.group != group:
            group = setting.group
            lines += ["", group]
        default = "required" if setting.required else f"default {setting.default_text or repr(setting.default)}"
        unit = f", in {setting.unit}" if setting.unit else ""
        lines += [f"  {setting.key}  ({default}{unit})", f"      {setting.help}"]
    return "\n".join([f"Settings for {SIMULATORS[simulator]}", *lines])


def main(argv=None):
    import argparse
    import json
    parser = argparse.ArgumentParser(prog="python -m gds2sim.core.settings", description="List the settings of a model.")
    parser.add_argument("simulator", nargs="?", default="palace", choices=list(SIMULATORS))
    parser.add_argument("--json", action="store_true", help="as data for other programs, with all fields")
    args = parser.parse_args(argv)
    print(json.dumps(for_programs(args.simulator), indent=2, allow_nan=False) if args.json else as_text(args.simulator))


if __name__ == "__main__":
    main()
