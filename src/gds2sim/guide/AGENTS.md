# AGENTS.md: helping users with gds2sim

This file is for AI coding agents (Claude Code, Codex, Copilot, Cursor, ...)
that help a user build and run EM or thermal simulation models with gds2sim.
It explains the workflow, links to the right documentation for each topic, and
lists the rules and pitfalls that matter when you write or change a model
script for a user.

Read it before you write a model script. When this file and the code
disagree, the code is right: read the source instead of guessing.

gds2sim was made from gds2palace and gds2openEMS. Their documents and examples
are still the best source for many topics, so this file links to them. What
you have to change in an example of theirs is the import line, see section 4.
Version numbers of gds2palace in this file say since when a feature exists;
gds2sim has all of them.

## 1. What gds2sim does

gds2sim turns a **GDSII layout** plus an **XML stackup file** (metal, via
and dielectric layers with their materials) into a simulation model:

- **AWS Palace**: full-wave EM with finite elements, S-parameters. gds2sim
  writes the gmsh mesh (`.msh`) and the Palace `config.json`. The Palace
  solver itself only runs on Linux (native, WSL, or a remote Linux host).
- **openEMS**: full-wave EM in the time domain on a rectangular grid,
  S-parameters. Runs on Windows and Linux, inside Python. See section 8.
- **Elmer FEM, EM mode**: S-parameters with a second FEM solver, for
  cross-checks.
- **Elmer FEM, thermal mode**: steady-state temperature from heat sources and
  constant-temperature boundaries.

The user always provides three things: the GDSII file, the XML stackup file,
and a **model script** in Python. Running it reads the stackup and the layout,
builds and meshes the geometry, and writes the solver input files. The solver
run is a separate step.

If the user works with the GUI setupSim, the model is its **settings file**
(`.simcfg`, `.tsimcfg`), and the script is written from it. Ask which one they
use. A script that you write is opened there with File > Edit \*.py model in
place.

```
GDSII + XML stackup + model script (.py)
        |  python model.py
        v
palace_model/<model>_data/  config.json, <model>.msh, port_information.json, run_sim, gds2sim_run/plan.json
        |  run_sim  (run_palace, then the S-parameter files; on Linux)
        v
output/<model>/  port-S.csv, palace.json, ...  ->  <model>.sNp (Touchstone)
```

The picture is for Palace. The target technology is IHP SG13G2 (and SG13CMOS5L),
but any GDSII + stackup works, e.g. PCB layouts.

## 2. Where things are

The repository is <https://github.com/VolkerMuehlhaus/gds2sim>. With
`pip install gds2sim`, the documents are not on the user's disk, except this
file: `utilities.get_agents_guide_path()` returns its path, and it matches the
installed version.

The IHP stackups for all simulators ship with the package:
`utilities.get_stackup_path('SG13G2_FEM_FDTD_300um.xml')` returns the full path
of one, and `utilities.get_stackup_path()` without an argument prints the folder
and the available files. The earlier FEM and FDTD stackups are in its subfolder
`legacy`: found by name, with a note that names the stackup to use instead.

To see the installed version and code: `pip show gds2sim`; the source is in the
folder `gds2sim` of the environment's `site-packages`.

### Documentation map

| Topic | Document |
|---|---|
| Overview of gds2sim | [README](https://github.com/VolkerMuehlhaus/gds2sim/blob/main/README.md) |
| Installation of gds2sim and of each solver | [Installation](https://github.com/VolkerMuehlhaus/gds2sim/blob/main/doc/installation.md) |
| User's guide of gds2sim and setupSim | [User's guide](https://github.com/VolkerMuehlhaus/gds2sim/blob/main/doc/users_guide.md) |
| Short answers for users | [FAQ](https://github.com/VolkerMuehlhaus/gds2sim/blob/main/doc/FAQ.md) |
| Every setting, for all simulators | [Settings](https://github.com/VolkerMuehlhaus/gds2sim/blob/main/doc/architecture/settings.md), or `python -m gds2sim.core.settings palace` |
| Running a model from Python, on this computer, in WSL or on a server | [Running](https://github.com/VolkerMuehlhaus/gds2sim/blob/main/doc/architecture/README.md#10-running) |
| Reading results in Python | [Results](https://github.com/VolkerMuehlhaus/gds2sim/blob/main/doc/architecture/README.md#11-results) |
| What differs from gds2palace and gds2openEMS | [Changes](https://github.com/VolkerMuehlhaus/gds2sim/blob/main/doc/CHANGES.md) |
| The related tools (KLayout plug-in, setupEM, gds2openEMS, layout clean-up, result plots, circuit models) and which one to use | [`doc/toolchain_overview.md`](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/doc/toolchain_overview.md) |
| User's guide of gds2palace (workflow, ports, conductor loss, examples, Elmer) | [`doc/userguide_md_format/gds2palace_workflow_userguide.md`](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/doc/userguide_md_format/gds2palace_workflow_userguide.md) |
| FAQ of gds2palace, including an "Automation and AI-agent-driven workflows" chapter | [`doc/FAQ.md`](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/doc/FAQ.md) |
| Code structure | [Architecture](https://github.com/VolkerMuehlhaus/gds2sim/blob/main/doc/architecture/README.md) |
| openEMS models: user's guide of gds2openEMS | [`userguide_md_format`](https://github.com/VolkerMuehlhaus/gds2openEMS/tree/main/doc/userguide_md_format) |
| What Elmer EM models don't support or do differently than Palace models | [`doc/EM_model_limitations_Elmer.md`](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/doc/EM_model_limitations_Elmer.md) |
| Which stackup file to use | [`XML_stackups/README.md`](../XML_stackups/README.md) |
| XML stackup format reference | [`doc/XML_stackup_format/XML_stackup_format.md`](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/doc/XML_stackup_format/XML_stackup_format.md) |
| Files shared with setupEM and the KLayout plug-in (`.simcfg`, `.tsimcfg`, port map, thermal map) and the layer conventions inside the GDS (port layers, EM region, fill factor) | [`doc/file_formats/README.md`](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/doc/file_formats/README.md) |
| Derived layers (layers computed by boolean operations) | [`doc/XML_stackup_format/derived_layers.md`](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/doc/XML_stackup_format/derived_layers.md) |
| Stackup format tutorial, step by step | [`more_examples/XML_stackup_format_examples/`](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/tree/main/more_examples/XML_stackup_format_examples/) |
| Installing the Palace solver | `python -m gds2sim.scripts.setup_palace`, see [Installation](https://github.com/VolkerMuehlhaus/gds2sim/blob/main/doc/installation.md#palace) |
| Running Palace, Touchstone conversion, run summary | [`scripts/README.md`](../scripts/README.md) |
| Basic example scripts | [`workflow/`](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/tree/main/workflow/) (see [`workflow/README.md`](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/workflow/README.md)) |
| Advanced examples, index | [`more_examples/README.md`](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/more_examples/README.md) |
| Mesh size, FEM order, adaptive mesh refinement: measured advice | [`more_examples/mesh_convergence/README.md`](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/more_examples/mesh_convergence/README.md) |
| Running a mesh convergence study as an agent | [`more_examples/mesh_convergence/AGENTS.md`](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/more_examples/mesh_convergence/AGENTS.md) |
| Elmer thermal simulation | [`more_examples/thermal_simulation_using_Elmer/Elmer_Thermal_Workflow.md`](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/more_examples/thermal_simulation_using_Elmer/Elmer_Thermal_Workflow.md) |
| Thermal models of whole chips: meshing, coarse device models, dies in an assembly | [`doc/thermal_whole_chip_models.md`](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/doc/thermal_whole_chip_models.md) |

### Code map (read these instead of guessing)

| File | Contents |
|---|---|
| [`scripting/util_simulation_setup.py`](../scripting/util_simulation_setup.py) | What a script calls: `create_palace()`, `create_elmer()`, `create_elmer_thermal()`, ports, thermal objects |
| [`core/settings.py`](../core/settings.py) | Every `settings` key with its default, limits and meaning, per simulator (`palace`, `elmer`, `elmer_thermal`, `openems`); the check of a script's settings |
| [`mesh/gmsh/build.py`](../mesh/gmsh/build.py) | Geometry, mesh sizes and mesh of Palace and Elmer models |
| [`simulators/openems/util_simulation_setup.py`](../simulators/openems/util_simulation_setup.py) | `create_openems()`, ports and model of openEMS |
| [`core/layout/gds_reader.py`](../core/layout/gds_reader.py) | `read_gds()`, GDSII reading, via array merging, derived layers |
| [`core/utilities.py`](../core/utilities.py) | output paths, `get_stackup_path()`, `create_run_script()` |
| [simstackup](https://github.com/VolkerMuehlhaus/simstackup) | `read_substrate()`, XML stackup parsing (a package of its own) |

## 3. Input files

### GDSII layout

- `read_gds()` reads the cell named `cellname`, or else the design cell: the
  top-level cell with the largest bounding box, never KLayout's
  `$$$CONTEXT_INFO$$$` (gds2palace 0.11 and newer; before, the first top-level
  cell). Hierarchy is flattened.
- Only the layer numbers in `layerlist` and the datatypes in `purposelist` are
  read. IHP drawing data is datatype 0: use `purposelist=[0]`. A stackup layer
  with a `Datatype` in the XML is read from that datatype instead, whatever
  `purposelist` says (gds2palace 0.13.0 and newer). `read_gds()` prints a note
  when shapes on a stackup layer's number are not read: check it.
- Units: the GDSII coordinates are used as they are, in units of
  `settings['unit']` (normally `1e-6`, i.e. microns).
- **Ports** are polygons on extra layers that are not in the stackup, by
  convention 201 and up, one layer per port (see section 5).
- Holes and cutouts are handled automatically. The `preprocess` argument of
  `read_gds()` is obsolete and only prints a note. (Older documentation says
  it is required for cutouts; that is no longer true.)
- A user can generate GDSII by code, e.g. with gdstk (which gds2sim itself
  uses) or gdspy:
  [`more_examples/inductor_synthesis_no_external_library/`](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/tree/main/more_examples/inductor_synthesis_no_external_library/)
  builds layouts entirely in Python. That example and the pcLab examples use
  gdspy, which is not installed with gds2sim: `pip install gdspy`.

### XML stackup

- **For new models, use the stackups for all simulators in [`XML_stackups/`](../XML_stackups/)**:
  `SG13G2_FEM_FDTD_300um.xml` (planar passivation), `SG13G2_FEM_FDTD_300um_passicut.xml`
  (passivation 3 µm lower, TopMetal2 in the air), `SG13G2_FEM_FDTD_300um_passi3D.xml`
  (conformal passivation), `SG13CMOS5L_FEM_FDTD_300um.xml`, and
  `IntM4TM2_FEM_FDTD_300um.xml` for IHP's interposer. They work for Palace, Elmer EM,
  Elmer thermal and openEMS, and need the stackup reader of gds2sim (format 4.0).
  The two files with `MoM` in their name are only for MoM 2.5D models with MIM
  capacitors: don't use them for the other simulators.
  300 µm is IHP's default total chip height. For chips ordered at 200 µm
  (or any other height), set `total_thickness` (see below).
- **Legacy stackups** (`XML_stackups/legacy/`): the earlier files for one kind
  of simulator, `SG13G2_FEM_300um.xml`, `SG13G2_FEM_200um.xml` (+ `_passi3D`),
  `SG13CMOS5L_300um.xml`, `IntM4TM2_FEM_300um.xml` (FEM: Palace, Elmer) and
  `SG13G2_FDTD_300um.xml` (+ `_passicut`), `SG13CMOS5L_FDTD_300um.xml` (FDTD:
  openEMS). Only for existing models; `get_stackup_path()` finds them for their
  own kind of simulator and prints which unified file replaces them, see the
  table "Legacy stackups" in [`XML_stackups/README.md`](../XML_stackups/README.md). A FEM legacy
  file must not be used for openEMS or an FDTD one for Palace/Elmer: it gives
  meshing errors or wrong results. Older names (`SG13G2_200um.xml`,
  `SG13G2_nosub.xml`, `SG13CMOS5L_200um.xml`, `IntM4TM2_FEM_250um.xml`, ...)
  are not included: a script with one of them stops with the list of available
  files; the table "Older files and their replacement" there gives the file to
  use and the `total_thickness` that keeps the old height.
- Chip and air thickness are `<Variables>` in the latest files. Change them
  from the script without editing the XML:
  `stackup_reader.read_substrate(XML_filename, variable_overrides={'total_thickness': 100})`.
  Unknown variable names stop with an error.
- Layer types: `conductor` (metal), `via`, `sheet` (zero thickness, e.g.
  resistors and ground sheets), `dielectric` (a brick drawn in GDSII). **Two
  conductor layers must never touch directly** in an EM model; there is always
  a via layer between them. Thermal models accept touching bodies (heat crosses
  the shared face).
- Reserved material names: `PEC` (ideal conductor, no `<Materials>` entry
  needed) and `AIR`.
- Extra layers in the IHP stackups:
  - `SUBGND` (GDS 250): PEC sheet on top of the EPI layer.
  - `BACKSIDEGND` (GDS 251): PEC sheet at the bottom of the substrate.
  - `REF_FOR_TRANSISTOR` (GDS 300): PEC sheet used as a port reference for
    transistor ports, see [`more_examples/core_transistor_3port_bce/`](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/tree/main/more_examples/core_transistor_3port_bce/).
  - Resistor sheets `RHIGH`, `RPPD`, `RSIL`, created by derived layers from
    the drawn PDK layers. They have the drawn size and the nominal sheet
    resistance, without the PDK's width offset and contact end resistance:
    rhigh and rppd come out about 10 % below their PDK value (small ones
    most), rsil within about 2 %. When the value matters, put ports at the
    resistor's Metal1 heads and use the PDK model in the circuit instead.
  - `HEAT_TRANSISTOR` (GDS 320) and `HEAT_RESISTOR` (GDS 321): target layers
    for heat sources in thermal models (the top 40 nm of Activ; a 0.16 µm
    polysilicon body above the Activ level). Nothing is drawn on them in EM
    models; in a thermal model a resistor's unheated poly heads may be drawn
    on `HEAT_RESISTOR`, without the contact footprints (see "Thermal-only
    layers" in [`XML_stackups/README.md`](../XML_stackups/README.md)).
  - `HEAT_TFR` (IntM4TM2, GDS 146, the drawn thin film resistor): the 80 nm
    resistor as a volume in thermal models, the target of a heat source in
    it. EM models have the resistive sheet `TFR` (25 Ω per square) instead.
  - In thermal models, an npn13G2's emitter windows (EmWind) are drawn on
    `Cont`: the emitter's direct connection to Metal1, which the layout has
    no contact for (see "Transistors" in the same README). The stackups of
    gds2palace 0.13.2 and 0.13.3 had a copy of `Cont` for them,
    `EMITTER_CONTACT` (GDS 322); layouts and stackups from then still work
    together.

  These layers only appear in the model if the layout has shapes on them (or,
  for derived layers, on their source layers).
- Layers that are not drawn directly (resistors, conformal passivation) are
  `<DerivedLayers>`: boolean operations on other layers. `read_gds()` resolves
  them automatically from the stackup.
- For a new technology, the user writes or adapts a stackup XML. setupSim's
  Stackup Editor (`Tools > Edit Stackup XML...`) is a GUI for this. Validate a
  new stackup with a structure that has a known answer, e.g. a 50 Ω line.

## 4. Writing a model script

Start from the example closest to what the user wants (same port type, similar
structure), not from scratch. Good starting points:

| Use case | Example |
|---|---|
| Simplest model: thru line with two via ports | [`workflow/palace_line_viaport.py`](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/workflow/palace_line_viaport.py) |
| Inductor | [`workflow/palace_L2n0.py`](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/workflow/palace_L2n0.py), [`more_examples/measured_vs_simulated/`](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/tree/main/more_examples/measured_vs_simulated/) |
| MIM capacitor | [`workflow/palace_rfcmim.py`](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/workflow/palace_rfcmim.py) |
| Many ports, field dump | [`workflow/palace_butlermatrix.py`](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/workflow/palace_butlermatrix.py), [`workflow/palace_butlermatrix_dump93.py`](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/workflow/palace_butlermatrix_dump93.py) |
| Transistor parasitics, ports to an artificial ground | [`more_examples/core_transistor_3port_bce/`](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/tree/main/more_examples/core_transistor_3port_bce/) |
| Two stacked chips (flip-chip): one model, or two models split at the pillars | [`more_examples/chiplet_split_at_pillars/`](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/tree/main/more_examples/chiplet_split_at_pillars/) |
| Resistors from derived layers, stackup variables | [`more_examples/derived_layers_and_resistors/`](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/tree/main/more_examples/derived_layers_and_resistors/) |
| Several model variants from one script | [`more_examples/EM_temperature_coefficient/`](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/tree/main/more_examples/EM_temperature_coefficient/) |
| PCB instead of RFIC | [`workflow/palace_pcb_lowpass.py`](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/workflow/palace_pcb_lowpass.py) |
| Elmer thermal | [`more_examples/thermal_simulation_using_Elmer/`](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/tree/main/more_examples/thermal_simulation_using_Elmer/) |

**Change the import line of these examples**: `from gds2palace import *` becomes
`from gds2sim.palace import *` (for openEMS, `from gds2openEMS import *` becomes
`from gds2sim.openems import *`). The rest works without changes. Some add a
local folder `gds2palace` to `sys.path` before the import: remove that line.
setupSim runs such a script without the change.

### Template

This is a complete model script for Palace. Every value marked `# ASK` is design intent: get it from the user,
don't invent it.

```python
import os, sys
from gds2sim.palace import *     # stackup_reader, gds_reader, simulation_setup, utilities

# ---------- input files ----------
gds_filename = "my_layout.gds"           # ASK
XML_filename = utilities.get_stackup_path("SG13G2_FEM_FDTD_300um.xml")   # all simulators; 300 um = IHP default chip height, ASK (other height: total_thickness); ships with gds2sim; or a path to the user's own copy
cellname = ""                            # "" = the design cell (largest top-level cell)
merge_polygon_size = 0                   # via array merging distance in um, 0 = off (see below)

script_path = utilities.get_script_path(__file__)
model_basename = utilities.get_basename(__file__)
sim_path = utilities.create_sim_path(script_path, model_basename)   # palace_model/<model>_data
os.chdir(os.path.dirname(os.path.abspath(__file__)))

# ---------- settings ----------
settings = {}
settings['unit'] = 1e-6              # GDSII coordinates are in microns
settings['margin'] = 50              # um, dielectric oversize around the layout (not for dielectrics with a drawn Boundary outline)
settings['fstart'] = 0               # Hz, 0 is replaced by a small value (no DC in FEM)    # ASK
settings['fstop'] = 50e9             # Hz    # ASK
settings['fstep'] = 1e9              # Hz, output step (adaptive sweep interpolates)
settings['refined_cellsize'] = 2     # um, mesh size at metal edges
settings['cells_per_wavelength'] = 10
settings['meshsize_max'] = 70        # um
settings['order'] = 2                # FEM order, 2 for reportable results
settings['no_gui'] = True            # no gmsh window: required for unattended runs

# ---------- ports ----------
simulation_ports = simulation_setup.all_simulation_ports()
# via port between two metals: zero-width line drawn on GDS layer 201
simulation_ports.add_port(simulation_setup.simulation_port(
    portnumber=1, voltage=1, port_Z0=50, source_layernum=201,
    from_layername='Metal1', to_layername='TopMetal2', direction='z'))
# in-plane port on one metal: rectangle drawn on GDS layer 202
simulation_ports.add_port(simulation_setup.simulation_port(
    portnumber=2, voltage=1, port_Z0=50, source_layernum=202,
    target_layername='TopMetal2', direction='x'))

# ---------- read stackup and layout ----------
materials_list, dielectrics_list, metals_list = stackup_reader.read_substrate(XML_filename)
layernumbers = metals_list.getlayernumbers()
layernumbers.extend(simulation_ports.portlayers)
allpolygons = gds_reader.read_gds(gds_filename, layernumbers, purposelist=[0],
                                  metals_list=metals_list, merge_polygon_size=merge_polygon_size,
                                  gds_boundary_layers=dielectrics_list.get_boundary_layers(),
                                  cellname=cellname)

# ---------- create the model ----------
settings['simulation_ports'] = simulation_ports
settings['materials_list'] = materials_list
settings['dielectrics_list'] = dielectrics_list
settings['metals_list'] = metals_list
settings['layernumbers'] = layernumbers
settings['allpolygons'] = allpolygons
settings['sim_path'] = sim_path
settings['model_basename'] = model_basename

excite_ports = simulation_ports.all_active_excitations()
config_name, data_dir = simulation_setup.create_palace(excite_ports, settings)
utilities.create_run_script(sim_path)    # writes run_sim into the _data folder
```

Use `simulation_setup.create_elmer(excite_ports, settings)` instead of
`create_palace()` for an Elmer EM model; for thermal, see section 7,
for openEMS section 8.

### Settings

Required: `margin`, `refined_cellsize`, and `fstart` + `fstop` (or only
`fpoint`/`fdump`), plus the model data keys set at the end of the template.
`margin` is one value, or 4 values `[xmin, xmax, ymin, ymax]`, all 0 or more.
`unit` defaults to `1e-6` (microns). The complete list for the installed version
is printed by `python -m gds2sim.core.settings palace` (or `elmer`,
`elmer_thermal`, `openems`; `--json` gives it as data with limits and units). Optional keys
and defaults:

| Key | Default | Meaning |
|---|---|---|
| `fstep` | 1/100 of the span | Output frequency step; the adaptive sweep doesn't solve every point |
| `fpoint` | `[]` | Extra discrete frequencies (Hz), also usable without fstart/fstop |
| `fdump` | `[]` | Like `fpoint`, plus a field dump for ParaView or setupSim's field viewer |
| `adaptive_sweep` | `True` | Palace adaptive frequency sweep |
| `cells_per_wavelength` | `10` | Coarse mesh away from metal edges, at `fstop`; 10 or more |
| `meshsize_max` | `70` | Upper limit of the mesh size, in `unit` |
| `refined_cellsize_override` | `[]` | Per-layer mesh size, e.g. `[['Metal3', 10], ['Metal2', 2]]` |
| `stacked_edge_refinement` | `True` (5 µm) | Elmer thermal only: mesh size at metal edges that several layers share on one line (0.13.3 and newer). A number sets the size in drawing units, `False` turns it off. See "Mesh at stacked metal edges" in [`doc/thermal_whole_chip_models.md`](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/doc/thermal_whole_chip_models.md) |
| `mesh_random_seed` | `None` (gmsh's 1) | gmsh's `Mesh.RandomSeed` for the 3D mesh (0.14.0 and newer); the retries after a failed 3D mesh or zero-volume elements use the next two seeds. Set another value only when gds2sim says so, after gmsh crashed in 3D meshing |
| `substrate_refinement` | `False` | Extra refinement into the substrate, rarely needed |
| `order` | `2` | FEM basis order: 1 = quick check only, 2 = normal, 3 = most accurate (Palace only) |
| `adaptive_mesh_iterations` | `0` | Palace adaptive mesh refinement (AMR) passes |
| `amr_tol` / `amr_max_dof` | `1e-2` / `2e6` | AMR stop criteria |
| `adaptive_mesh_conformal` | `False` | Conformal instead of hanging-node AMR (experimental) |
| `save_adaptive_mesh` | `False` | Keep the refined mesh for reuse |
| `complex_coarse_solve` | `True` | Full complex coarse solve; keep it on unless RAM runs out |
| `solver_maxits` / `solver_tol` | `400` / `1e-6` | Palace linear solver limits. A smaller `solver_tol` (1e-8) only where the small loss of short lines matters, or when the log says the adaptive sweep did not reproduce the lowest frequency point (`still does not`); it costs run time. See the FAQ |
| `boundary` | 6 × `'ABC'` | xmin, xmax, ymin, ymax, zmin, zmax: `ABC`, `PEC` or `PMC` (`'PML'` is accepted and treated as `'ABC'`); `'PORTWALL'` on xmin, xmax, ymin or ymax makes a port wall, see "Port walls" below (Palace; openEMS: in `Boundaries`) |
| `air_around` | `margin` (a 4-value `margin`: per side, z sides the largest value) | Air around the dielectrics, one value or 6 values; 0 is allowed |
| `conductor_model` | `'surface'` | Conductor model: `'surface'` (surface impedance on all conductor faces, fastest, Q of top metal coils 18-30 % high), `'hybrid'` (experimental: check results that matter against `'solve_inside_skin'`; somewhat slower; the impedance follows the local trace width, and thin layers and planes are meshed inside; for Q and loss while designing; Palace 0.18+ only, not Elmer), `'solve_inside'` (conductors meshed as volumes), `'solve_inside_skin'` (volumes with thin layers along the faces for the skin effect, most accurate loss). See the FAQ "Which conductor model should I use?". Scripts from before 0.9.0 use `filled_metals` (`True` = `'solve_inside'`, `False` = `'surface'`), which still works |
| `fill_factor_correction` | `False` | Scale the conductivity of merged via arrays by their fill factor (needs `merge_polygon_size > 0`, or vias merged by gds_prepare_for_EM 1.10.0 and newer, which store their fill factor) |
| `temperature` | — | Model temperature in °C for materials with temperature coefficients (`TC1`/`TC2`, stackup format 4.0); without it the stackup values are used |
| `no_gui` / `no_preview` / `preview_only` | `False` | gmsh windows: none at all / skip the unmeshed preview / preview and stop |
| `save_gmsh_unrolled` | `False` | Also save the unmeshed gmsh geometry |
| `config_suffix` | `''` | Suffix for `config.json`/`port_information.json`, e.g. `'_fine'` |
| `reference_plane_shift` | none | Port walls: dictionary per port wall, e.g. `{'xmin': 60}`, in drawing units, positive into the layout |
| `port_wall_extension` | none | Port walls: dictionary per port wall, `'auto'` or a length: moves the port wall outward, the feed extended by the cross-section at the wall |
| `deembedding_length` | 4 D, at most λg/5 at `fstop`, at least 2 D | Port walls: length of the shorter calibration standard, in drawing units |
| `wall_extension` | none | Dictionary per side that is not a port wall, e.g. `{'xmax': 2000}`: the layout's cross-section at that edge continued outward (pieces of a split region) |
| `deembedding` | (on) | `'none'`: only the raw result is written, no `_deembedded` file |
| `iterative` | `False` for Elmer EM, `True` for Elmer thermal | Elmer linear solver: iterative or direct (EM: MUMPS, thermal: UMFPACK) |
| `ELMER_MPI_THREADS` | `1` | Elmer: number of MPI processes; the mesh is partitioned for them and `run_elmer` starts `mpirun`/`mpiexec` |
| `heat_flux_output` | `False` | Elmer thermal: also write heat flux (W/m²) and temperature gradient (K/m), per body, to the result file |
| `device_heat_sources` | `'detailed'` | Elmer thermal (0.14.0 and newer): `'coarse'` replaces each transistor's heat shapes by its footprint from the thermal map of the KLayout thermal export, for a coarse mesh; the results command adds the device temperature. See "Coarse device models" below |
| `via_rectangles` | on with `'coarse'` | Elmer thermal (0.14.0 and newer): draws merged via arrays as simple rectangles, for a coarse mesh |
| `thermal_map` | `<gds stem>_thermalmap.json` next to the GDS | Elmer thermal: the thermal map of the KLayout thermal export, for `device_heat_sources` and the device names in the results |

**Read the first lines that the script prints.** An unknown key gives a warning
with the closest known name, e.g. `settings['nogui'] is not a known setting
and is ignored. Did you mean settings['no_gui']?`. The model is still built, with
the default: with `no_gui` at `False`, gmsh opens a window and an unattended run
seems to hang. A note lists settings that the chosen simulator doesn't use, e.g.
`amr_tol` in an Elmer model.

### Ports

- Each port uses its own GDS layer (`source_layernum`), not used by the
  stackup. Add `simulation_ports.portlayers` to `layernumbers` before
  `read_gds()`, or the port shapes are not read.
- **Via port** (vertical): `from_layername` and `to_layername`, `direction='z'`
  or `'-z'`. Draw it as a **zero-width box** (a line) in GDSII: the port is a
  vertical 2D sheet. A long, narrow box (short side up to 10 % of the long
  side) is turned into a sheet along its left edge (xmin) if it is taller than
  wide, else along its bottom edge (ymin), not along its center line.
- **Tube port**: a via port shape whose short side is more than 10 % of its
  long side becomes the four side walls of its bounding box, as one
  multielement port (gds2palace 0.12.0 and newer; before, one sheet along an
  edge). Use it only where the port stands for a real conductor with a cross
  section, e.g. a copper pillar between two chips that are simulated
  separately: draw the conductor's outline. Tube ports are not de-embedded. Palace only, not Elmer. Complete example: two chips split at
  their copper pillars, [`more_examples/chiplet_split_at_pillars/`](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/tree/main/more_examples/chiplet_split_at_pillars/).
- **In-plane port**: `target_layername`, `direction='x'`, `'-x'`, `'y'` or
  `'-y'`. Draw it as a rectangle on that metal's level.
- The sign of `direction` sets the polarity.
- Several shapes on one port layer: one port with one element per shape, in
  parallel (Palace multielement lumped port, port impedance = Z0), e.g. one
  line per source finger of a transistor. Palace and openEMS, not Elmer.
- The same `portnumber` twice, on another `source_layernum`: one port too,
  with the shapes of both layers in parallel and a direction for each. Both
  definitions need the same `port_Z0` and `voltage`. For a GSG pad: two
  in-plane ports from the signal to the ground on each side, `direction='y'`
  and `'-y'`, both with `port_Z0=50`; the result is one 50 ohm port per pad.
  Palace and openEMS, not Elmer, and not at a port wall.
- A port can end on an artificial ground: a `Type="sheet"` layer with
  `Material="PEC"`, like `REF_FOR_TRANSISTOR` in the IHP stackups.
- `voltage` is not a physical voltage here: **voltage 0 means "not excited"**.
  Palace then solves only the excited ports, and the S-parameter rows of the
  others are filled with zeros. For a full S-matrix, give every port a
  non-zero voltage.
- `port_Z0` is the port reference impedance.
- Only lumped ports are supported (no wave ports). Lumped ports add some
  series inductance; the run writes an extra `_deembedded` file with an
  estimate of it removed (not for tube ports, which stay as they are).
- **Port walls** (Palace, and openEMS with
  `settings['Boundaries']`): `'PORTWALL'` on a side in `settings['boundary']` puts a PEC wall right at the layout edge,
  which is the ground of the ports there. gds2sim writes two line
  standards for these ports, the run solves them first and then
  removes the ports by calibration (double delay) instead of an estimated
  inductance. The reference plane is at the layout edge, or moved with
  `reference_plane_shift`. Every port on a port wall must be excited. See
  "Calibrated de-embedding at port walls" in the user's guide and
  [`more_examples/calibrated_boxwall_ports/`](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/tree/main/more_examples/calibrated_boxwall_ports/).

### Via arrays

`merge_polygon_size > 0` merges vias on `Type="via"` layers that are closer
than this distance (µm) into one polygon. This gives far fewer mesh elements
for large via arrays. It never connects vias that land on different metal
shapes above or below (gds2palace 0.8.1 and newer). Typical values are 0.5 to 2 µm, at least the via
pitch of the arrays that should be merged. Merging fills the gaps with via
metal, which overstates the via conductance: set
`settings['fill_factor_correction'] = True` to correct it. If the GDSII file
already contains merged vias (e.g. from gds_prepare_for_EM or setupSim's
Simplify GDS), the original vias are gone: gds_prepare_for_EM 1.10.0 and newer
stores each merged via's fill factor in the GDSII file (a property
`fill_factor=0.1770`), and gds2sim uses it, with or
without `merge_polygon_size`. Vias merged by an older version stay solid
(fill factor 1.0); gds2sim prints a note.

## 5. Running the model and the solver

1. **Generate the model**: `python model.py`. Without `no_gui`, gmsh shows the
   unmeshed geometry first; closing the window continues with meshing. Use
   `preview_only=True` for a quick geometry and port check without meshing.
   For unattended runs, set `no_gui=True` and use `python -u` (otherwise the
   output is buffered and a log file stays empty until the end). On Linux
   without a display (no `DISPLAY` or `WAYLAND_DISPLAY`), gds2sim
   skips the window by itself, but with X forwarding or Xvfb the window
   opens and waits: set `no_gui` there.
2. **Check the output**: `palace_model/<model>_data/` must contain
   `config.json`, `<model>.msh`, `port_information.json` and `run_sim`. Don't
   rely on the exit code alone.
3. **Solve from the script**, if the user wants that: `simulation_setup.run_simulation(settings)`
   after `create_palace()` (also after `create_elmer()`, `create_elmer_thermal()` and `create_openems()`).
   It starts the solver, for Palace on Windows in WSL, prints the log, waits for the end and
   returns the model folder, or None when nothing was solved (a preview, or setupSim runs the
   script): read results only if it returned a folder. An error ends the script. A second argument is the user's own
   command, e.g. for a queue. Ask before a long run. Examples:
   [Running a simulation](https://github.com/VolkerMuehlhaus/gds2sim/blob/main/doc/running.md).
   **Or run Palace** with `run_sim` in that folder, on Linux. It calls
   `run_palace config.json` (a wrapper the user adapts to their Palace
   installation: native, apptainer, number of processes) and then writes the
   S-parameter files. If there is no Palace, `python -m gds2sim.scripts.setup_palace` installs it
   (as a container, or without sudo as the pip package palace-solver; on Windows in WSL),
   writes `run_palace` and solves a test model.
   `run_palace_remote` copies the model to a remote Linux host
   by scp, runs it there and copies the results back; it needs passwordless
   SSH. See [`scripts/README.md`](../scripts/README.md). Ask the user how they run
   Palace; don't assume.
   - Over a non-interactive SSH command, the user's PATH may not include
     `run_palace`: use `ssh host "source ~/.profile && ./run_sim"`.
   - Run several models one after another unless the host has RAM and cores
     for parallel runs; AMR runs can use most of a machine's RAM.
   Before the first run on a machine, check the Palace installation itself:
   `python -m gds2sim.scripts.check_palace` solves a small
   thru line that ships with the package through `run_palace`, compares
   with stored values and prints the run times; `Palace <version> is ready` means the chain
   works. It needs `run_palace` on PATH and scikit-rf.
4. **Check the run**: [`palace_summary.py`](../scripts/README.md#show-simulation-log--report) prints
   degrees of freedom, solve time, peak RAM, GMRES iterations per solve and
   AMR error indicators, and exits non-zero if a run has no results. It warns
   above 100 iterations per solve (models usually need 10 to 40). Start it with
   `python -m gds2sim.scripts.palace_summary <path>`. Search the Palace log for
   `did NOT converge`: S-parameters at those frequencies are unreliable.

## 6. Results

- `run_sim` ends with converting Palace's `port-S.csv` to Touchstone
  `<model>.sNp`. To do only this step again: `run_sim --combine`, or
  `python -m gds2sim.scripts.combine_extend_snp` in the results folder.
  Extra files:
  - `_dc`: a DC point extrapolated from the low-frequency data (FEM can't
    solve at 0 Hz); check it before use.
  - `_deembedded`: ports on port walls calibrated, the estimated lumped-port
    inductance removed at all other ports; tube ports stay as they are.
- Plot with [plot_snp](https://github.com/VolkerMuehlhaus/plot_snp)
  (`python plot_snp.py result.s2p S11 S21`), or with scikit-rf and matplotlib.
  For scripted runs use the `Agg` backend and `savefig()`, not `plt.show()`.
- Field dumps (`settings['fdump']`) are written for ParaView. setupSim has a
  built-in 3D field viewer, also usable from the command line: `setupSimFieldViewer`
  (run it with `--help`; `--screenshot out.png` renders without a window).
- Verify with physics where possible, not only "it ran": e.g. the resistance
  of a line from the stackup conductivity, or a capacitor's nominal value.
  [`more_examples/EM_temperature_coefficient/`](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/tree/main/more_examples/EM_temperature_coefficient/)
  does this.

## 7. Elmer FEM

- **EM**: `create_elmer(excite_ports, settings)` instead of `create_palace()`.
  Elmer solves every frequency point (no interpolation) and always solves all
  ports. Take the S-parameters from the Touchstone file, not from Elmer's own
  `SMatrix.dat`: with ports of unequal size or impedance Elmer's matrix has S21 and S12
  off in opposite directions, which the conversion to Touchstone corrects. The Elmer Windows build
  has no MUMPS, which all Elmer EM solver recipes use, so run Elmer EM models
  on Linux or in WSL. See "Using gds2palace with Elmer FEM for EM simulation"
  in the user's guide and the full list in
  [`doc/EM_model_limitations_Elmer.md`](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/doc/EM_model_limitations_Elmer.md).
- **Thermal**: `settings['elmer_thermal'] = True` and
  `simulation_setup.create_elmer_thermal(settings)`. Heat sources and
  constant-temperature boundaries are polygons on extra GDS layers:

  ```python
  thermal_objects = simulation_setup.all_thermal_objects()
  thermal_objects.add_heatsource(simulation_setup.heatsource(
      power=0.1, source_layernum=201, target_layername='Metal1'))       # W, ASK
  thermal_objects.add_consttemp(simulation_setup.constanttemp(
      temp=298, source_layernum=202, target_layername='BACKSIDEGND'))   # K, ASK
  layernumbers.extend(thermal_objects.layers)        # before read_gds()
  settings['thermal_objects'] = thermal_objects
  ```

  - The power of a heat source is the total for all its polygons.
  - A heat source needs a target layer with a thickness (not a sheet). It takes
    the z range and the material of the target layer, not its shapes. In the
    IHP stackups use `HEAT_TRANSISTOR` for transistors,
    `HEAT_RESISTOR` for resistors, not `Activ`, and `HEAT_TFR` for the thin
    film resistor of IntM4TM2, not `TFR`: see "Thermal-only layers" in
    [`XML_stackups/README.md`](../XML_stackups/README.md).
    For an npn13G2, also draw its emitter windows on `Cont`, the
    emitter's path into Metal1 ("Transistors" in the same README).
  - A constant-temperature boundary uses only the z position of its target
    layer, so a PEC sheet such as `BACKSIDEGND` works.
  - All materials need `ThermalConductivity` in the stackup; the IHP
    stackups have it.
  - The thermal solve is iterative by default (BiCGStabl, ILU3). If Elmer
    stops with `Too many iterations were needed`, set
    `settings['iterative'] = False` for the direct solver (UMFPACK). For
    Elmer EM models, `iterative` is `False` by default. In thermal models (gds2palace 0.8.1 and newer), PEC
    sheets are ignored, and PEC volumes use copper's thermal conductivity.
  - Results (gds2palace 0.13.0 and newer): `thermal_results.dat` (min/max T),
    `thermal_heatflow.dat` (heat flow per constant-temperature boundary, in W,
    negative = out of the model), `thermal_results*.vtu` (with
    `settings['heat_flux_output'] = True` also the vectors `temperature flux`
    and `temperature grad`, per body). `python -m gds2sim.scripts.thermal_summary <path>`
    prints them. The heat flow always adds up to the input power, so it is
    no mesh check: for that, compare with a run with a finer mesh.
  - Coarse device models (0.14.0 and newer): with
    `settings['device_heat_sources'] = 'coarse'`, every device of the thermal
    map with a footprint gets that rectangle as its heat source (on `Activ`
    for SG13G2), so the mesh at the devices can be coarse (`refined_cellsize`
    up to 2 µm). The footprint is one volume. Where the device data name
    `blocks` (npn13G2: its contacts with the emitter windows, and its
    Metal1), the device's shapes on those layers become one block each,
    with a fill factor that keeps their material's share, also without
    `fill_factor_correction`; other devices keep their shapes. The vias
    between the same two metal shapes, closer than `merge_polygon_size`,
    become one rectangle each, also with a fill factor. Every
    thermal run writes `thermal_sources.json` (the model's heat sources)
    and Elmer `thermal_sources.dat` (mean and hottest temperature per heat
    source, also with MPI).
    `python -m gds2sim.core.thermal.devices <run folder>` writes
    `<model>_temperatures.csv`: per heat source its temperature, and for a
    coarse device the device temperature (footprint plus a correction from
    the device data in `gds2sim/thermal_data/`). The read_gds call must
    not mirror or offset the layout. The device data hold for the mesh
    around heat sources at the time of their fit: after a change there
    (`THERMAL_MESH_GROWTH`, the source refinement), run
    `python -m pytest tests -m elmer`; if `test_coarse_thermal` fails, the
    data need a refit (`build_models.py --part calibration`, `run_models.py`,
    `make_figures.py` in the study repo thermal_simulation_IHP,
    `npn13G2_coarse_model`).
  - Assemblies of dies (chiplet_xml_composer, gds2palace 0.16.0 and newer):
    the devices of a die are not found in the assembly layout. Each die is
    exported for thermal on its own layout; the composer merges the exports
    into one thermal map of format 2 with `util_thermal_map.place_export` and
    `merge_exports` (die's layer names in the combined stackup, marker layers
    per die, device names `U2.Q1`). Coarse models work there, on the die's
    renamed layers. Metal wired onto a transistor's emitters (a via stack to
    a pad, a pillar on it) makes its device temperature 3 % to 7 % too hot.
    A powers file of one die needs `--part U2`. Never edit a merged map by
    hand: save the assembly again. See "An assembly of dies" in
    [`doc/file_formats/thermal_model_files.md`](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/doc/file_formats/thermal_model_files.md).
  - A thermal model of a whole chip with its metal planes (layers well under a
    micron thick, hundreds of microns wide) is hard for gmsh's 3D mesher. Up
    to 0.13.3 it meshed or failed by chance (`Could not recover boundary mesh`,
    volumes without mesh, zero-volume elements), depending on gmsh's random
    seed, the polygon order and the operating system, so one passing run
    proved nothing. The cause was gmsh's random move of the surface nodes
    before the 3D step. gds2palace 0.14.0 and newer makes the first 3D mesh
    without it and repairs the nodes that gmsh then adds on a surface ("3D
    mesh repaired at ... node(s)" is normal, not a warning). Only when that
    mesh fails, it meshes again with gmsh's random move and the next two
    seeds, then with the HXT algorithm.
  - Zero-volume elements in a thermal model at metal edges that several layers
    share on one line (pads, octagons, seal rings drawn identically on several
    metals): gds2palace 0.13.3 and newer refines these edges
    (`stacked_edge_refinement`). When zero-volume elements remain after all
    attempts, the message says how many lie at stacked edges, and then a
    smaller `stacked_edge_refinement` is the cure, not `refined_cellsize` or
    `meshsize_max`. No retry helps where the mesh is much coarser than the
    conductors (5 µm at 2 µm traces): use a finer mesh there. When gmsh
    crashes in 3D meshing (an access violation), gds2sim names
    `settings['mesh_random_seed']` to run again with; on Linux the process
    ends with a segmentation fault instead.

  Before the first Elmer model on a machine, check the Elmer installation:
  `python -m gds2sim.scripts.check_elmer` solves a small
  thermal and a small EM model that ship with the package and compares with stored values;
  `--thermal-only` for thermal use only. It also tells whether the Elmer build has MUMPS,
  which Elmer EM models need.

  Full guide: [`Elmer_Thermal_Workflow.md`](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/more_examples/thermal_simulation_using_Elmer/Elmer_Thermal_Workflow.md);
  whole chips: [`doc/thermal_whole_chip_models.md`](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/doc/thermal_whole_chip_models.md).

## 8. openEMS

`from gds2sim.openems import *` gives the modules for openEMS. A script has the
same parts as the template in section 4, with these differences:

```python
from gds2sim.openems import *

settings['fstart'] = 0               # Hz. 0 is fine here
settings['fstop'] = 50e9             # Hz    # ASK
settings['numfreq'] = 401            # number of frequency points, no fstep
settings['refined_cellsize'] = 1     # um, mesh at metal edges
settings['cells_per_wavelength'] = 20
settings['margin'] = 50              # um, or 4 values
settings['Boundaries'] = ['PEC', 'PEC', 'PEC', 'PEC', 'PEC', 'PEC']   # PEC, PMC, MUR, PML_8, PORTWALL
settings['energy_limit'] = -40       # dB, the run ends at this level

sim_path = utilities.create_sim_path(script_path, model_basename, dirname='openems_model')
# read stackup and layout, set the model data keys as in section 4
simulation_setup.create_openems(excite_ports, settings)   # no create_run_script()
```

- This writes the model files, without solving. `run_openems` in the model
  folder solves all ports and writes the S-parameter files, or
  `python -m gds2sim.simulators.openems.run <model folder>`, or in the script
  `simulation_setup.run_simulation(settings)`. There is no
  Palace-like `run_sim`, and no server or WSL run: openEMS runs in the Python
  that has its modules.
- **The Python modules CSXCAD and openEMS** must be in the user's environment.
  Don't install them from PyPI, there is only a placeholder. See
  [Installation](https://github.com/VolkerMuehlhaus/gds2sim/blob/main/doc/installation.md#openems).
- **The smallest cell sets the time step**: one tiny gap makes the whole run
  slower. Don't take `refined_cellsize` from a Palace model.
- `PML_8` absorbs in the 8 outermost mesh cells of its side. They must be
  outside of the layout, or the run can become unstable: if the model build
  warns, set `settings['air_around']` to the value it gives.
- `PML_8` next to silicon or metal can make the run unstable: use `MUR` there.
- `DielectricLossTangent` above 0 in the stackup is simulated, fitted over
  `fstart` to `fstop`. Such a model takes longer, with the GPU engine the least.
- Not in openEMS models: FEM order, conductor model.
- Scripts of gds2openEMS create the openEMS object themselves and call
  `setupSimulation()` and `runSimulation()`. They still work, but write new
  scripts in the short form above.

## 9. Choosing settings

Base these on the layout and on measured data, not on guesses. The numbers are
for Palace:

- **Mesh size** (Palace): `refined_cellsize` 2 to 5 µm is a good start for IHP SG13G2.
  Tightly coupled structures (small gaps, high frequency) need finer meshes.
  [`more_examples/mesh_convergence/README.md`](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/more_examples/mesh_convergence/README.md)
  has measured recommendations for six structures.
- **FEM order**: 2. Order 1 only for checking ports and geometry.
- **Conductor model** (`conductor_model`): it decides how large the model is, more than
  the mesh size. `'surface'` is the smallest and fastest, and right for inductance,
  coupling, resonances and match; its Q is too high. When Q or loss matter, the
  choices are `'hybrid'` (Palace, experimental: Q and loss while designing, somewhat
  slower) and `'solve_inside_skin'` (final Q and loss; the conductors are meshed, so
  the model needs much more memory and run time). Never choose between them
  yourself: tell the user what each one is for and what it costs, and ask. The size
  of a model is known only after it is built, so say that the estimate comes then.
- **AMR**: often not needed with a fine enough initial mesh; see the mesh
  convergence studies.
- **Margin and boundaries**: absorbing (`ABC`) boundaries need some distance
  from the structure; the examples use 30 to 100 µm.
- **Measure the layout** (smallest gap and width, via pitch) before choosing
  the mesh size or merge distance. [`more_examples/mesh_convergence/AGENTS.md` §2.1](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/more_examples/mesh_convergence/AGENTS.md#21-understand-the-geometry-before-choosing-any-mesh-sizes)
  shows how to do this without a GUI, using KLayout in batch mode.

## 10. Ask the user, don't decide

These are design decisions that the files can't tell you:

- Frequency range and points of interest, and whether field dumps are needed.
- Which GDS layers hold the ports, port type (via or in-plane), which metals
  they connect, polarity and reference impedance. For differential structures:
  the real reference impedances, not the convenience `port_Z0` values.
- Which stackup file (technology, chip thickness, planar or conformal
  passivation) and whether variables need overrides.
- Which simulator, and how and where they run it (local Linux, WSL, remote host, cores, RAM).
- Accuracy versus run time (mesh size, order, conductor model, AMR): see section 9.
- For thermal models: heat source powers and the heat sink temperature and
  location.

## 11. Common mistakes

| Symptom | Cause |
|---|---|
| Unattended run "hangs" with no CPU load | `no_gui` not set (often a typo like `nogui`): gmsh waits in an invisible window |
| No output in a log file for a long time | Python buffers stdout: use `python -u` |
| Meshing error between two metals | Two conductor layers touch directly: a via layer must be between them |
| Meshing errors or wrong results with a stackup that "should work" | A legacy stackup of the other kind: an FDTD file used for Palace/Elmer, or a FEM file for openEMS. Use a `FEM_FDTD` stackup |
| Port missing or at the wrong place | Port layer not in `layernumbers`, wrong `source_layernum`, or the via port drawn as a narrow box instead of a line (the sheet is at its edge) |
| A via port has four elements in `config.json` | The port shape was drawn with an area: it is a tube port. Draw a line for a normal via port |
| Zero rows in the S-parameter file | Ports with `voltage=0` are not excited |
| Wrong resistance of narrow lines at low frequency | Surface impedance model: see "Limits of conductor loss calculation" in the user's guide; use `conductor_model = 'hybrid'` or `'solve_inside'` |
| Unreliable S-parameters at some frequencies | `did NOT converge` in the Palace log; keep `complex_coarse_solve` on, raise `solver_maxits`, check the model |

## 12. Related tools

| Tool | Use |
|---|---|
| [setupSim](https://pypi.org/project/setupsim/) (`pip install setupsim`) | GUI of gds2sim: builds models for all simulators without writing Python, runs them, plots results, has a stackup editor, a layout simplifier and a 3D field viewer. Its generated model scripts are normal gds2sim scripts |
| [gds_prepare_for_EM](https://github.com/VolkerMuehlhaus/gds_prepare_for_EM) (`pip install gds_prepare_for_EM`) | Simplifies tape-out GDSII before EM simulation: removes dummy fill and small cutouts, merges via arrays safely, replaces round pads |
| [klayout_em_export](https://github.com/VolkerMuehlhaus/klayout_em_export) | KLayout plug-in: draws ports, exports a part of a layout for simulation, and writes the settings file for setupSim. Also the thermal export with heat sources |
| [plot_snp](https://github.com/VolkerMuehlhaus/plot_snp) | Plots Touchstone files: dB, phase, Smith chart |
| [KLayout](https://www.klayout.de/) | Viewing and editing GDSII, measuring the layout, drawing port shapes |
