# gds2sim architecture

Status, 22 December 2026: the structure in this document is built, for Palace, Elmer EM, Elmer thermal and openEMS, with the GUI setupSim. Not built yet: the electro-thermal simulation ([section 13](#13-electro-thermal-simulation)). What else is missing is listed in the sections as "Not there yet". Test versions of the packages are on PyPI, the release is not there yet.

This document describes the structure of gds2sim and the reasons for it. It is written for the developers of the tools, people and AI coding agents.

- [settings.md](settings.md): how settings are described, and the full list for all simulators
- [migration.md](migration.md): the steps from the copy of gds2palace to this structure, and what each one showed
- [gds2sim for other tools](../FOR_OTHER_TOOLS.md): what programs such as EMStudio can read

## 1. Purpose

gds2sim builds simulation models from a chip layout (GDSII) and a stackup file (XML). It supports several field solvers: Palace, Elmer for EM, Elmer for thermal, and openEMS. It took over the code of gds2palace and gds2openEMS, and has its own GUI, setupSim, which started as a copy of setupEM.

The goals, in order of importance:

1. **Easier maintenance.** A fix is made once, in one place.
2. **Easier extension.** A new simulator is added to the library. setupSim needs no change for it.
3. **Existing model scripts keep running**, without changes.
4. **Simulations can build on each other.** The first case is a thermal simulation followed by an EM simulation at the calculated temperature.

Not planned: a new script language, or a command line version of setupSim.

## 2. Decisions

| Topic | Decision | State |
|---|---|---|
| Packages | One library package for all simulators | done |
| Name | gds2sim for the library | done |
| Separate development | All new work is in this repository. gds2palace, gds2openEMS, setupEM and the MCP server are not changed for it | decided |
| openEMS | Part of gds2sim | done |
| GUI | One program for EM and thermal with the name setupSim, made from a copy of setupEM and setupThermal | done |
| Stackup code | A package of its own, simstackup, with the Apache 2.0 license, so that other groups can use it | done, gds2sim uses it |
| EMStudio | Can read its settings lists from gds2sim, as JSON | done in gds2sim; using it needs the EMStudio maintainer |
| Old scripts | Keep running: the old package names forward to gds2sim | done |
| Settings tab of setupSim | Generated from the settings description | done |
| MCP server | A new server on gds2sim, `gds2sim_mcp`, in this repository, built before the release. `gds2palace_mcp` is not converted ([section 15](#15-mcp-server)) | decided |
| Stackup | One stackup file for all simulators. The files for one kind of simulator are legacy files. setupSim never changes the file that the designer chose | done, see [migration.md](migration.md#the-unified-stackup) |
| Installation | Packages on PyPI, and start scripts that make the Python environment. The solvers are not included. What helps to install them is in the packages | done, see [Installation](../installation.md) |
| Structure of simulators | One flat class per simulator, no deep inheritance | done |
| Order of the work | See [migration.md](migration.md) | steps 1 to 6 done |

Open questions are in [section 16](#16-open-questions).

## 3. The starting point

These points of the released packages are the reason for gds2sim. The numbers are from gds2palace 0.17.0, gds2openEMS 0.10.0 and setupEM 0.27.0. The last sentence of each point says how it is in gds2sim.

**One function does everything.** `create_model()` in gds2palace has about 2,200 lines. It reads the settings, builds the geometry, writes the files for Palace or Elmer, and runs the mesher. In gds2sim, each step is a function ([section 8](#8-building-a-gmsh-model)).

**Solver knowledge sits in the GUI.** About 100 lines in 10 files of setupEM ask whether the model is for Palace or Elmer. One example: "FEM order 3 is for Palace only" is programmed in the Mesh tab. In gds2sim, the window asks the simulator ([section 12](#12-setupsim)).

**Settings are described in several places.** Names, defaults and limits are in gds2palace, in the tabs of setupEM, in its script writer, in the settings check of the MCP server, and in the keyword lists of EMStudio. Nothing keeps them in line. In gds2sim, one description is the source for all of them ([section 6](#6-settings)).

**Code is copied by hand.** gds2palace and gds2openEMS each have a stackup reader and a GDSII reader. They are nearly the same. A test reports when the copies drift apart, but every fix still has to be made twice. gds2sim has one reader of each kind.

**Errors end the program.** About 80 places in each of the two packages call `exit()`. The reason is only printed. A program that uses the library can't show it properly. In gds2sim, a program gets the error with the setting or layer it belongs to ([Messages](#messages)).

## 4. Structure

```
Programs      setupSim         model scripts        MCP server (planned)
                  \                  |                  /
                   \                 |                 /
Library  gds2sim    simulators   palace | elmer_em | elmer_thermal | openems
                    mesh         gmsh (3D FEM)                     | grid (FDTD)
                    run          local, WSL, remote: start, progress, stop
                    results      Touchstone, de-embedding, fields, temperatures
                    core         layout, ports, heat sources,
                                 settings description

simstackup                       reader and writer of the XML stackup

Old names     gds2palace, gds2openEMS: stand-ins that forward to gds2sim
```

### Folders

The repository:

```
src/gds2sim/       the library
gui/              setupSim, a package of its own
installer/        the start scripts for users, see doc/installation.md
compat/           stand-ins for the old package names
tools/            bring over changes of gds2palace, gds2openEMS and setupEM
tests/
doc/
```

The library:

```
gds2sim/
  palace.py         what Palace and Elmer model scripts import: from gds2sim.palace import *
  openems.py        what openEMS model scripts import: from gds2sim.openems import *
  scripting/        what a model script calls: create_palace(), create_model(), the port classes ...,
                    and old_names.py: where the modules of gds2palace and gds2openEMS are now
  simulators/
    base.py         the interface Simulator
    palace/         the simulator, config.py for Palace's config.json, results.py for its result files
    elmer_em/       the simulator, and files.py for the Elmer input files
    elmer_thermal/  the same for thermal models, and results.py for their result files
    elmer_files.py  the file formats of Elmer, for both Elmer simulators
    elmer_progress.py   the lines of Elmer's log, for both
    elmer_results.py    result files of Elmer, for both
    openems/        the simulator and the code of gds2openEMS that it builds its models with. Also:
                    run.py (the command that solves a model), calibration_lines.py (the lines of port walls as
                    models of their own), fields.py (field output), engines.py (which engines work here),
                    python_modules.py (installs the Python modules of openEMS) and this_computer.py (what is
                    stored for this computer)
  mesh/
    gmsh/
      build.py      geometry, groups, mesh sizes, mesh
      model.py      the data that the steps pass on: Model, Geometry, Groups, MeshRequest
      repair.py     mesh repair
      surface_impedance.py  conductor model 'hybrid': surface impedance by trace width
    grid/
      meshlines.py  mesh lines of a rectangular grid, for openEMS
      port_walls.py the same mesh lines at a port wall for a model and its calibration lines
      model.py      the data of a model on a grid: Model
  run/
    plan.py         Step: one step of a run plan; the plan file in the folder of a model
    targets.py      where a plan can run: this computer, WSL, a server
    job.py          start, status, log, stop
    worker.py       the process that goes through the steps
    shell.py        commands through bash, files to a server and back
  results/
    data.py         Result, and what reading returns: SParameters, Fields, RunSummary, Temperatures ...
    touchstone.py   reads S-parameter files
    deembedding.py  takes the estimated port inductance out of S-parameters
    port_calibration.py   port walls: the ports from the two calibration lines, taken out of S-parameters
    vtk.py          reads the files for ParaView: steps, names of the values, points
  core/
    layout/         GDSII reader, via merging, derived layers, polygon repair
    ports.py        ports, in-plane and via
    port_walls.py   port walls: the checks, the gaps, and the calibration standards
    thermal/        objects.py: heat sources and fixed temperatures; map.py: thermal map; devices.py: device data
    settings.py     Setting, reading and checking of settings
    messages.py     errors, warnings and notes for the designer
    utilities.py    paths of the stackups, run scripts for the model folder
  util_stackup_reader.py   forwards to simstackup
  scripts/          programs that also run on their own: set-up and check of the solvers, conversion and summary
                    of results
  XML_stackups/     the IHP stackup files, the ones for one kind of simulator in legacy/
  guide/            the guide for AI agents
  testdata/, thermal_data/   test models of the solver checks, device data of coarse thermal models
```

The folders are listed from top to bottom. `scripting` is on top: it is the part for model scripts, as setupSim is a program on top of the library. It has the module name `util_simulation_setup` and all names of that gds2palace module.

### Rules for dependencies

- A layer uses only the layers below it. `core` knows no simulator.
- `core` never imports gmsh, Qt, openEMS or scikit-rf. It must load on a machine without a display.
- No simulator imports another simulator. What two of them need goes into `mesh`, `run`, `results` or `core`.
- No part of the library imports Qt. Windows belong to setupSim.
- Solver packages are loaded when they are needed, not when gds2sim is imported. gds2palace works this way already.

`tests/test_import_rules.py` checks these rules by reading the imports of every file, also those inside functions. What doesn't follow them yet is listed there with the reason. Today that is one file: `core/utilities.py` writes the run scripts into the model folder, and asks the Elmer files for names. It moves to `run`.

`simulators/elmer_files.py` and `elmer_progress.py` are used by both Elmer simulators. They are not simulators, so the rule allows it.

### The stackup package: simstackup

The XML stackup describes a chip process for a field solver: layers, materials, and their thermal data. Other groups that write such tools need the same data. With a package of its own they can read and write the same files, without the rest of gds2sim.

- **Content:** reader, writer, checks, the description of the format, and the example files. No simulator code, no GUI, and not the IHP stackup files.
- **License:** Apache 2.0. Programs with other licenses can use it, also commercial ones. gds2sim stays GPL-3 and can use it too.
- **Requirements:** only Python's standard library, as today.
- **Errors:** the reader raises an exception with a text for the user. In gds2palace it ends the program with `exit()` in 50 places, which another program can't use.
- **Repository:** its own, with its own version. The format belongs to all users of the package, not to gds2sim.

The released packages keep their copies of the reader under GPL-3.

### What stays separate

- **setupSim**: a package of its own, so that the library can be installed without Qt. It is in the same repository, because library and GUI change together during the development.
- **MCP server**: a package of its own in this repository, like setupSim ([section 15](#15-mcp-server)). `gds2palace_mcp` stays with gds2palace.
- **gds_prepare_for_EM**: prepares layouts before any simulator is chosen.
- **KLayout plug-in**: runs inside KLayout's own Python and can't import the library. They work together through the settings files, which the plug-in writes and setupSim opens.
- **Chiplet composer**: uses the stackup package.

## 5. Model and settings file

A **model** is one simulation of a layout: the layout and stackup, a simulator, its settings, and the ports or heat sources. The designer has it as a **settings file**, `.simcfg` for an EM model and `.tsimcfg` for a thermal model. The simulator gets it as an object, with the layout as read and the settings checked.

A simulator never changes the model or the user's settings. In gds2palace it does: for a sweep that starts at 0 Hz, `create_model()` adds two frequencies to the user's own `fpoint` list.

### Settings file and script

**The settings file is the model, the model script is what Create Model makes of it.** The exception is a script that the designer opens to edit it: then the script is the model, and the settings file that it was made from is a copy of the settings, for the layout tool. Save and Create Model write both.

The format is the one of setupEM and setupThermal (1.0): a flat list of values, the ports or thermal objects, and `elmer_mode`. The KLayout plug-in, setupEM and EMStudio write and read the same files. setupSim adds two keys:

| Key | Meaning |
|---|---|
| `simulator` | the name of the simulator, only if it is not Palace or Elmer (`"openems"`). setupEM up to 0.27.0 doesn't read it and opens such a file as a Palace model; later versions refuse it |
| `script_state` | checksum of the script in `written_with` as Create Model wrote it, or `"edited in place"`. So setupSim can tell whether the script was changed by hand |

`written_with`, the file name of the script, is a key of setupEM. The KLayout plug-in uses it for Create Circuit and for its check of old scripts.

The rules:

- Keys that gds2sim doesn't know are kept when the file is saved. Other tools store their own data there.
- **One model, one name.** The settings file, the script, the model folder and the results have the model name. A new name is a new model. A copied settings file still has the name of the first one, so it gets the name of its file when it is opened.
- **Several models of one layout** are several settings files in one folder. There is no file above them.
- A split region is a set of settings files that the layout tool writes. It opens with the file of the region.

**Why there is no project file.** For two days in December 2026 there was one (`.simproj`), with one layout and a list of analyses. A project was a second copy of what the layout tool writes: ports, layout, heat sources, powers. So it needed a link to each settings file, a state to notice a new export, and a way back for the powers that the KLayout plug-in reads. A designer had three files for one model and had to know which one counts. The settings file alone needs none of this, because the layout tool writes into the model itself. What the project did better, several models of one layout in view, is the menu Models.

## 6. Settings

Each setting is described once, in `core/settings.py`, for all simulators:

```python
Setting("amr_tol", "float", default=1e-2, minimum=0, exclusive=True,
        label="AMR goal (relative error tolerance)",
        help="Refinement stops at this value of Palace's error estimate.",
        group="Adaptive mesh refinement", level="advanced",
        active_if=("adaptive_mesh_iterations", ">", 0))
```

Everything else is derived from this description:

| Who | Uses it for | State |
|---|---|---|
| The library | defaults, checks, warning for an unknown name | done |
| setupSim | rows of the settings tab, tooltips, start values, limits | done |
| Other programs, such as EMStudio | their list of settings for each solver, [as JSON](../FOR_OTHER_TOOLS.md) | done in gds2sim, not used yet |
| MCP server | check of a model ([section 15](#15-mcp-server)) | planned |
| User's guide | the settings tables | open |

The description is plain data, without functions, so it can be written to a file.

The fields, the rules and the full list are in [settings.md](settings.md).

## 7. Simulators

### The interface

```python
class Simulator:
    name = "palace"            # in settings files and scripts
    label = "AWS Palace"       # for the designer
    physics = "em"             # "em" or "thermal"
    settings = {...}           # the Setting entries
    capabilities = ...         # what it supports, see below
    model_folder = "palace_model"       # what its model scripts do: the folder of the models ...
    script_function = "create_palace"   # ... and the function that builds a model
    viewer = "gmsh"            # what shows the model in a preview

    def installed(self):               # what is missing here to build and solve models
    def read(self, settings):          # the checked settings and the prepared layout: a model
    def check(self, model):            # messages, before anything is built
    def preview(self, model):          # show the geometry
    def build(self, model):            # mesh and input files
    def run_plan(self, built):         # the commands that solve it
    def estimate(self, folder):        # what solving it will need: size, memory, run time
    def suggest_mesh_size(self, model):    # a mesh size for this model, with its reasons
    def progress(self, line, state):   # one line of the log of a run, in a common form
    def results(self, folder):         # what there is to look at
```

setupSim and the model scripts work through these functions, and the MCP server will too. They never ask for the name of the simulator to decide something.

The simulators are in the package `simulators`:

```python
from gds2sim import simulators

simulator = simulators.get("palace")
model = simulator.read(settings)         # settings as in a model script, with layout, stackup and ports
messages = simulator.check(model)
built = simulator.build(model)           # built.files, built.standards
steps = simulator.run_plan(built)
cost = simulator.estimate(built.folder)  # see Estimates below
job = run.start(steps, "wsl")            # gds2sim.run, see section 10
found = simulator.results(built.folder)
data = found[0].read()                   # gds2sim.results, see section 11
```

The folder of a model is still a setting, `sim_path`.

### Estimates

`estimate(folder)` says what solving a model will need, before the run. It reads the files of the model, so it also works in a program that did not build the model. It returns an `Estimate`: the size (unknowns or cells), the peak memory as typical value and upper bound, and the part of the run time that can be calculated. `text()` is one line for a log.

Every number has its basis, as sentences in `basis`: the runs behind a fit, or what was measured on this computer, with the limits of that. A number that nothing supports is left out, and `notes` say so.

| Simulator | Size | Memory | Run time |
|---|---|---|---|
| Palace | unknowns, from the tetrahedra of the mesh and the order | from the unknowns, fitted to 207 runs. Typical: Palace 0.20, upper bound: Palace 0.19 | none: it depends on how many frequencies the adaptive sweep solves |
| openEMS | cells of the grid | from the cells, a straight line for each engine through measured runs. For the GPU engine also the memory of the graphics card | the excitation pulse of each port: a run takes at least that long |
| Elmer EM | unknowns, from the tetrahedra of the Elmer mesh and the order | for order 2 with the direct solver (the default), a line through 4 measured runs. None for order 1 and the iterative solver: two runs each | none: every frequency is solved by itself, and the time for one depends on the computer. The estimate names the number of frequencies |
| Elmer thermal | unknowns: the nodes of the Elmer mesh | for the iterative solver (the default), a line through 5 measured runs. None for the direct solver: two runs | none |

**The memory of an openEMS model** grows with its cells, and each engine has its own line (`MEMORY_GB` in `openems/estimate.py`, with the measured values). The runs behind it, of 30 December 2026: a line and an inductor model at 0.6, 2, 7 and 20 million cells with each engine, and nine examples of setupSim with the GPU engine, all with openEMS 0.37 on one Windows computer with an NVIDIA graphics card. The upper value is 10 % and 0.1 GB above the line, which is above every one of these runs. What was not measured: models with PML boundaries, other graphics cards, Linux, and models above 20 million cells (the estimate says when it extrapolates).

**The Elmer estimates** (`simulators/elmer_estimate.py`, with the measured values) come from runs of 30 December 2026 with Elmer 26.2, one process each, on one server. Elmer EM: a microstrip line and a 2 nH inductor at two mesh sizes each, 230,000 to 530,000 unknowns, which needed 4.3 to 9.7 GB. Elmer thermal: one heat source model from 22,000 to 670,000 nodes, 0.18 to 4.2 GB. The upper value is 10 % above the line, which is above every one of these runs. The direct solver of Elmer EM needs more memory per unknown as the model grows, so the estimate says when a model is larger than the measured ones. Not measured: runs with several processes, and other computers.

**The run time of an openEMS model** is the number of time steps times the time for one step.

- The time for one step is the number of cells divided by the speed of the engine. The speed test of the engines ([openEMS in the window](#openems-in-the-window)) measures the speed on this computer, in million cells per second, and stores it in `~/.gds2sim/openems.json`. The estimate takes the test model that is closest in size.
- openEMS itself says the time step and the length of the excitation pulse: `estimate()` starts it with the model file and `--no-simulation`, which takes seconds.
- How many time steps follow the pulse can't be calculated: the run ends when the energy has decayed, and a structure that resonates needs many times the pulse. So the estimate is the time for the excitation pulses, and says that the run takes at least that long.

`run.check(plan, target, memory_gb=estimate.memory_gb)` compares the memory with what is free on the target ([section 10](#10-running)).

### Mesh size advice

`suggest_mesh_size(model)` proposes a value for `refined_cellsize`. It returns a `MeshSizeAdvice`: the values for an accurate and a quick model, what was measured in the layout, and the basis of the values as sentences. `by_layer` is a cheaper way to the same accuracy: the small value only for the layers or heat sources that need it, as entries of `refined_cellsize_override`.

A value needs a study that supports it. Where there is none, `values` is empty, and the advice says what is known. So a program can show the suggestion and its reasons, and never passes on a guess as a rule.

| Simulator | Starts from | Values |
|---|---|---|
| Palace | the smallest width of a line or gap between coupled lines, on the two highest conductor layers | for the IHP SG13 stackups, from the six [mesh studies of gds2palace](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/tree/main/more_examples/mesh_convergence). For other stackups: the width or gap itself |
| Elmer EM | the same | those of Palace: the mesh is made by the same code. No mesh study with Elmer confirms them, and the advice says so |
| openEMS | the same | none: no mesh study with openEMS gives a rule. The advice names the place to start of the gds2openEMS guide, 1/5 to 1/10 of the smallest width or gap, and the two studies that exist |
| Elmer thermal | the smallest side of each heat source | per heat source, where the device data of the technology have a rule with its study (`thermal_data/`): a resistor from its width, the footprint of a coarse transistor model up to a largest size. None for other heat sources |

The measuring is in `core/layout/measure.py` and knows no simulator. It is the measuring of `suggest_mesh_size` in `gds2palace_mcp`, and gives the same widths, gaps and values for the Palace examples of setupSim (compared on 30 December 2026). One difference: `by_layer` gives each layer the value for its own lines; today's server gives all of them the smallest value.

What a cell size costs in openEMS is a question for `estimate()`: build the model with that cell size, which takes seconds, and ask.

### Why one flat class per simulator

Two things vary between the simulators, and they vary independently:

| | EM | Thermal |
|---|---|---|
| gmsh mesh | Palace, Elmer EM | Elmer thermal |
| FDTD grid | openEMS | |

Elmer thermal shares its mesh with Palace, its file format with Elmer EM, and its physics with neither. In a class tree it would need three parents. Every change to a shared parent would then have to be checked against all its children.

So shared work is done by functions in `mesh`, `run`, `results` and `core`, and the simulator calls what it needs. The base class holds only the interface and simple defaults.

### Capabilities

The limits of each simulator are data too. setupSim uses them to offer only what works, and `check()` uses them for its messages. Programs that are not in Python get them with `python -m gds2sim.simulators --json`, see [gds2sim for other tools](../FOR_OTHER_TOOLS.md).

| Feature | Palace | Elmer EM | Elmer thermal | openEMS |
|---|---|---|---|---|
| In-plane ports and via ports | yes | yes | | yes |
| Several shapes on one port layer | yes | no | | yes |
| Port walls (calibrated ports) | yes | no | | yes |
| Solve only some ports | yes | no, always all | | yes |
| Heat sources, fixed temperatures | | | yes | |
| Sheet resistors | yes | yes | left out | yes |
| Dielectric loss tangent | yes | yes | | yes |
| FEM order | 1, 2, 3 | 1, 2 | | |
| Conductor models | 3 | 3 | always volumes | always volumes |
| Adaptive frequency sweep | yes | no | | not needed |
| Adaptive mesh refinement | yes | no | no | no |
| Open boundary | `ABC` | `ABC` | | `MUR`, `PML_8` |
| PEC and PMC boundaries | yes | yes | | yes |
| Field output | at chosen frequencies | at all solved frequencies | always | at chosen frequencies |

The Elmer column comes from [EM model limitations with Elmer](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/doc/EM_model_limitations_Elmer.md).

### Messages

The library doesn't call `exit()`. A message has a level (error, warning, note), a text for the designer, and the setting or layer it belongs to. setupSim can then mark the field in question.

- `check()` returns a list of messages.
- `read()` and `build()` raise `ModelError` with one message, when the model can't be built. So do the port classes in `core`, and `read_layout()` of the GDSII reader.
- Warnings and notes are in `model.messages` after `read()`, and in `built.messages` after `build()`.

**A model script behaves as before.** `create_palace()` and the port classes of `scripting` print the message of an error and stop. So does `read_gds()`: it is `read_layout()` for model scripts, and the only place in `core` that ends the program. Warnings and notes are printed where they come up, with the same lines as before.

**Warnings outside of a model.** The GDSII reader also has warnings, for example on via layers where nothing was merged. A program gets them like this:

```python
from gds2sim.core import messages
from gds2sim.core.layout import gds_reader

with messages.collect() as found:
    layout = gds_reader.read_layout(...)
```

A printed line is a message if it starts with `WARNING:` or `Note:`. Other lines tell what is being done, and are only printed.

**Reading changes nothing.** `read()` doesn't change the settings, the layout or the ports that it gets. At port walls, the port gaps are cut into copies. So the same settings can be read again, for example for another simulator. `create_model()` of model scripts is the exception: it reads with `in_place=True`, and the script then has the port gaps in its layout, as in gds2palace.

## 8. Building a gmsh model

Palace and both Elmer simulators use the same steps. Each one is a function:

| Step | Function | In | Result | Called by |
|---|---|---|---|---|
| 1. Read and check settings | `read_model()` | `mesh/gmsh/build.py` | `Model`: checked settings, layout, stackup, ports | `read()` |
| 2. Build the 3D geometry | `build_geometry()` | `mesh/gmsh/build.py` | `Geometry`: shapes in gmsh | `build_gmsh_model()` |
| 3. Define groups | `define_groups()`, `find_outer_boundary()` | `mesh/gmsh/build.py` | `Groups`: named volumes and surfaces | `build_gmsh_model()` |
| 4. Write port information | `write_port_information()` | `mesh/gmsh/build.py` | `port_information.json` | Palace, Elmer EM |
| 5. Write the Palace file | `palace_config()` | `simulators/palace/config.py` | `config.json` | Palace |
| 6. Write the Elmer files | `write_elmer_em_model()`, `write_elmer_thermal_model()` | `simulators/elmer_em/files.py`, `simulators/elmer_thermal/files.py` | `.sif` files | Elmer EM, Elmer thermal |
| 7. Set the mesh sizes | `set_mesh_sizes()` | `mesh/gmsh/build.py` | size fields in gmsh | `build_gmsh_model()` |
| 8. Mesh, repair, save | `generate_mesh()` | `mesh/gmsh/build.py` | `.msh` file | `build_gmsh_model()` |
| 9. Convert the mesh | `convert_mesh_to_elmer()` | `simulators/elmer_files.py` | Elmer mesh folder | Elmer EM, Elmer thermal |
| 10. Calibration standards | `calibration_standards()` | `mesh/gmsh/build.py` | a model for each standard | `build()` |

`build_gmsh_model()` runs steps 2, 3, 7 and 8 in gmsh. Between 3 and 7 it calls the simulator, which writes its input files. `build()` of the base class runs the whole list. A simulator adds only what is its own: its input files, and for Elmer the mesh conversion.

Steps 2, 3, 7 and 8 are the shared part in `mesh/gmsh`. The functions of steps 5 and 6 are in the folders of the simulators. `build.py` still has a few values that only one simulator uses, for example the equivalent conductivity of a PEC via: they are needed for the groups as well, and stay where gds2palace has them, so that its fixes can be merged.

### What the simulator asks for

The shared steps don't know the simulator. They get a `MeshRequest` with what it needs:

| Property | Palace | Elmer EM | Elmer thermal |
|---|---|---|---|
| `airbox`: air around the stackup | yes | yes | no |
| `markers`: shapes on marker layers | ports | ports | heat sources, fixed temperatures |
| `faces_for_viewing`: conductors are volumes, their faces are kept for viewing | no | no | yes |
| `fine_mesh`: where the mesh is fine | conductor edges | conductor edges | heat sources |
| `highest_group`: highest group number | no limit | 999 volumes, 3999 surfaces | the same as Elmer EM |

The last row is there because ElmerGrid keeps group names only up to a certain number. How EM conductors are modelled (surface, volume, or volume with skin layers) is a setting, `conductor_model`.

### What the simulator gets back

A list of groups. Each `Group` has a number, a name, its stackup layer, and a role: dielectric, conductor, via, sheet, port, outer boundary, heat source or fixed temperature. It also has the fill factor of merged vias, and tells if a conductor lost its top or bottom face at the side of the box, which Palace needs to know.

The simulator writes its input files from this list, the stackup and the settings. It doesn't call gmsh.

### Still connected

- **The viewer.** `build()` opens no window. `preview()` shows the geometry. A model script gets its gmsh window from `create_model()`, which passes a function that is called between step 7 and step 8, and after the mesh.
- **Port walls.** A build returns the model and its calibration standards, and the run plan has a step for each. For model scripts, reading a model with port walls still changes the layout object of the script: the port gaps are cut into it, as in gds2palace.

## 9. openEMS

openEMS is different from the other three in almost every step. That makes it the real test of the interface.

| | gmsh simulators | openEMS |
|---|---|---|
| Geometry and mesh | gmsh | boxes and polygons on a grid, made with CSXCAD |
| Runs | one for all ports | one for each port |
| End of a run | all frequencies solved | energy decayed, or results converged |
| S-parameters | from the solver's tables | calculated from voltages and currents over time |

**Built** (step 5 of the [migration plan](migration.md)): the simulator class `OpenEMS` with the whole interface, the description of its settings, and the command that runs a model.

**One code for scripts and programs.** The class builds a model with the functions of gds2openEMS, `setupSimulation()` and the ones below it. Model scripts call the same functions. So both give the same model file, and a fix from gds2openEMS reaches both. Where a model can't be built, these functions raise `ModelError`: a script ends with the message as before, and a program gets the error.

**Reading.** `read()` checks the settings against their description and fills in the defaults. It needs no openEMS. The ports can be the ones of gds2openEMS or the ones that the other simulators use: `build()` makes its own port objects from them.

**Building.** `build()` writes one model file for each port that is excited, `sub-1/<name>.xml` and so on, and `port_information.json`. With openEMS 0.37 and newer it is a complete file that the openEMS program can run. It also writes `openems_run.json`: how the model is run (energy limit, resonance estimation, threads, engine) and the frequencies of the S-parameters. Nothing is simulated.

**Layout.** openEMS models are built from the polygons as drawn, without the repair for gmsh (`repair_polygons` of the class, `repair_for_gmsh` of `read_layout()`).

**Running.** The run plan is one Python command, `python -m gds2sim.simulators.openems.run <folder>` (`run.py`). It loads the model file of each port and runs openEMS on it, one port after another, watches for convergence (resonance estimation), and writes the Touchstone file. It is a separate process, so setupSim can show its log and stop it, like Palace. It uses the functions that `runSimulation()` of a model script uses, and prints the same lines.

- openEMS runs inside the Python process of the command, through its Python modules. So the step runs on this computer only: `run.start()` refuses a server or WSL for it, and takes this computer when no target is given. Its memory is measured like that of a solver.
- A port whose results are of the same model file is not solved again. The mark is `simulation_model.hash` in the folder of the port, as in gds2openEMS, but of the model file alone (without the colours that CSXCAD gives the materials at random, with the resonance estimation), because there is no script. So results of a script are solved once more, and the other way round. A run that is stopped leaves no mark.
- The S-parameters are calculated from the port signals by `calculate_Sij()` of gds2openEMS. It needs port objects, which a script has from building the model. The command makes them from `port_information.json`: number, impedance and elements of each port are enough to find its signal files.
- A model where not every port is excited alone gets no Touchstone file, and a note. A script reads single S-parameters from such a model itself.
- Progress: the run of which port, the energy with its end value, the cells of the grid, and whether results were there already or the run ended early.

**A model file is not exactly the model in memory.** A script runs the model that it has in memory. The command runs the model file, as the openEMS program does. CSXCAD writes coordinates with 7 digits into the file. The current probe of a port is in the middle of the port, and where a grid line is exactly there, the rounded coordinate can lie in the next cell. Seen with the test line: the voltages are the same in all digits, the port currents differ by about 0.1 %, the S-parameters by up to 0.002. With the rounded coordinate set in memory, both give the same signals in all digits, so this is the only difference there.

**Installation.** openEMS runs inside the Python environment of gds2sim, so its Python modules must be there. They are not on PyPI: the package openEMS there is only a placeholder. On Windows, `python_modules.py` installs them from the folder of openEMS, and `this_computer.py` remembers the folder and sets `CSXCAD_INSTALL_PATH`, which the modules need. On Linux, the user builds them. Another Python environment for openEMS alone was thought about and is not needed with this.

**Old scripts.** Many openEMS scripts create the openEMS object themselves and pass it to `setupSimulation()` and `runSimulation()`. The stand-in keeps these functions.

**The short form.** New in gds2sim: a script that reads layout and stackup, sets the ports and ends with `simulation_setup.create_openems(excite_ports, settings)`, like a script for Palace or Elmer. The function builds the model through the class: it writes the model files and the run plan, and solves nothing. With `preview_only` it shows the model in the viewer AppCSXCAD. The model is solved by its run plan, from setupSim or with `python -m gds2sim.simulators.openems.run <folder>`. setupSim writes this form. It needs gds2sim: the package gds2openEMS from PyPI doesn't have the function. So such a script starts with `from gds2sim.openems import *` and not with the old name.

## 10. Running

setupEM and the MCP server of gds2palace each have their own code to start Palace, follow its log and measure its memory. The package `run` has one version of it, for every simulator.

A **run plan** is a list of steps. Each step has a program with its arguments, a folder, and the files it makes. `run_plan()` of the simulators returns it. A step doesn't say how the program is started, for example in a container or with how many processes: that belongs to the target. A step also says which files the program reads and which results it leaves, so that a server gets a copy and sends the results back.

A **target** is where the plan runs:

| Type | Where | How a step runs |
|---|---|---|
| `local` | this computer | started directly, on Windows too (Elmer) |
| `wsl` | Linux on this Windows computer | through bash in WSL (Palace) |
| `ssh` | a server | the files are copied there, the step runs there on its own, the results are copied back |

Targets are defined in a file by the designer, `~/.gds2sim/targets.toml`, as in the MCP server today. A program can only choose from this list. Without the file there is `local`, and on Windows also `wsl`. A target can say how a program is started there:

```toml
[targets.server]
type = "ssh"
host = "simserver"
remote_dir = "gds2sim_runs"

[targets.server.programs]
palace = "run_palace {arguments}"
ElmerSolver = "mpirun -np {processes} ElmerSolver {arguments}"
```

Without this, Palace is started with the designer's script `run_palace`, as today.

### A run

```python
from gds2sim import run

job = run.start(simulator.run_plan(built), "wsl", memory_limit_gb=24)
job.status()             # state, step, memory
text, position = job.log(position)
state = simulator.progress(line, state)      # for each new line of the log
job.stop()
```

- **One folder for the run.** All that a run keeps in the folder of a model is in its folder `gds2sim_run`, apart from the files of the solver: the plan (`plan.json`), the record of the run (`status.json`), its log (`log.txt`) and, while a step runs through bash, the script that starts it (`step_1.sh`, with `step_1.session`). A run on a server has the same folder there, with the log and the exit code of each step.
- **The plan is in the folder of the model.** A build leaves it there, `gds2sim_run/plan.json`, and `run.read_plan(folder)` returns it. So a model can be run later, and by another program than the one that built it: setupSim builds a model by running its script in a process of its own and starts the run from the folder. A preview leaves no plan. The folder itself is not in the file: a model that was moved or copied still runs.
- **A process of its own** goes through the steps, the worker. The run goes on when the program that started it is closed. `run.find(folder)` finds it again.
- **The record of the run** is a file in the folder of the model, `gds2sim_run/status.json`: target, steps with their state, memory. Every program reads the same file.
- **One log** for all steps, `gds2sim_run/log.txt` in the folder of the model, also for a step on a server. Lines of `run` itself start with `[gds2sim]`.
- **Stop** ends the running step with all its processes. They are found by a name in their environment, because MPI starts each solver process in a session of its own, and other runs on the same computer are not ours.
- **Memory** of the running step is measured, not read from the log. With a limit, the step is stopped when it uses more.
- **After a stop or a failure**, the later steps are left out, except those that make results from what is there. Palace has then written the frequencies and mesh refinements that it finished.
- **A result that is still good** is not solved again: a step can name a key file, and is left out when its result folder has a copy with the same content. The calibration standards of port walls use this, as in `run_sim` today.
- **`python` steps** are modules of this package, for example the one that writes the S-parameter files. They always run on this computer, after the results are here. A server needs no Python. A plan that has only such steps (openEMS, which runs inside Python) runs on this computer: `start()` refuses another target for it, and takes this computer when no target is given.
- **An interrupted run**: when the computer is switched off, a step on a server goes on. `resume()` follows it again and then finishes the plan. A run is also interrupted when its server doesn't answer and the designer stops it, or when the results can't be copied back after several tries (`ServerLost`). The step keeps its state "running" then, and `stop()` or `resume()` work when the server is back.
- **Whose process is it?** A system uses the number of a process again, after a restart very soon. So the record has the start time of the worker and of the running step next to their numbers (`worker_mark`, `pid_mark`), and a process is only ended when both fit. On Linux, in WSL and on a server, the session of a step counts only in the same start of the system.
- **The target on this computer**: `run.target_here(plan)` returns the computer itself, or its WSL for a program that does not run on Windows. A program that offers no choice of the target uses it.
- **A look at the target before a run**: `run.look_at(target, plan)` returns what is there now: whether the target answers, whether the programs of the plan are found, the free memory, the real cores, the solver processes that run there, and the runs of this user that are going on there. `run.check(plan, target, memory_gb)` makes messages of it. An error: the target doesn't answer, a program is missing, or the target is busy. A warning: the model needs more memory than is free, or a step asks for more processes than the target has real cores. Of other users, only the number of their solver processes and their login names are read.
- **One run at a time**: a target is busy while a solver program runs there, whoever started it, or while a run of this user is going on there. `run.start(..., if_busy="refuse")` then starts nothing and says what runs. Without the option, a run starts as before: a program with a window can ask its user.
- **The runs that have not ended**: `run.going()` lists them, for a program that doesn't know their folders, such as a server that was started again. Each start leaves a small file with the folder of the model in `~/.gds2sim/runs`. An entry is removed when its run has ended.

`run` knows no simulator. The simulator's `progress()` turns the log lines into a common form, `Progress`: the step, the phase, port and frequency, mesh refinement, unknowns, processes, and warnings such as a solve that did not converge.

### Not there yet

- setupSim doesn't use the look at the target and the [estimate](#estimates) of a model yet: it starts a run without them.
- Removing the copy on the server. It stays until the designer deletes it.
- Several runs in a queue, and the pieces of a split region. This is in setupSim, on top of `run`: it starts the next run when one has ended.

### From a model script

A model script solves its model with `simulation_setup.run_simulation(settings, run_command)`, after the function that builds it. It takes the run plan of the model folder and `target_here()`, as setupSim does, prints the log and waits for the end. An error ends the script with a message, so a sweep doesn't go on with missing results. `run_command` is for a command of the designer's own. Scripts of setupSim call it when `start_simulation` is set. When setupSim itself runs the script, it starts the solver afterwards: `run_with_overrides.py` sets `gds2sim.run.script.started_by_program`, and the function starts nothing.

### Without setupSim

Every model can also be started without setupSim: `run_sim` (Palace), `run_elmer` (Elmer) and `run_openems` (openEMS) are in the folder of the model. Both ways solve the same model. With `--combine`, the run scripts of EM models only write the S-parameter files from the results that are there. The scripts for Palace and Elmer are written by the model script, as in gds2palace; `run_openems` is written by `OpenEMS.build()`, and starts the same command as the run plan.

## 11. Results

`results()` of a simulator returns a list of what was found in the folder of a model. Each entry has a kind, the path of the file and a note, for example "de-embedded". `read()` returns the content, in the same form for all simulators:

```python
for result in simulators.get("palace").results(folder):
    print(result.kind, result.note, result.path)
    data = result.read()
```

| Kind | `read()` returns | Content |
|---|---|---|
| S-parameters | `SParameters` | frequencies in Hz, the complex matrix for each frequency, the reference impedance. One entry each for the raw file, the de-embedded one and the one with a DC point |
| fields | `Fields` | the saved states with their frequency, the port that was excited, and if the file has the volume or the boundaries. After mesh refinement, Palace adds a state with its error indicator: it is marked as such |
| run summary | `RunSummary` | unknowns, mesh elements, time, memory and iterations per solve. With mesh refinement one row per pass, with the largest change of the S-parameters from the pass before. `warnings()` has a text when the solver needed many iterations |
| temperatures | `Temperatures` | lowest and highest temperature, and where the highest is |
| temperatures | `Fields` | the file with the temperature of all mesh nodes, for a viewer |
| device temperatures | `DeviceTemperatures` | one row per heat source, with the device temperature where device data are known |
| heat flow | `HeatFlow` | the heat that leaves through each fixed temperature, and the input power |

What a file doesn't tell stays `None`. A file that is missing or not finished raises `ResultError`, with a text for the designer. So a program can also read results while a run goes on.

**Where the code is.** `results` has the classes of the table, and the readers for file formats that no simulator owns: Touchstone, and the VTK files for ParaView. The files of one simulator are read in its folder: `simulators/palace/results.py`, `simulators/elmer_thermal/results.py`, and `simulators/elmer_results.py` for both Elmer simulators. `results()` gives each entry its reader.

**Only numpy.** The readers need no scikit-rf, no meshio and no VTK library. A program that wants a scikit-rf network makes it from the path of the entry.

setupSim opens the matching viewer for the kind. The viewers are part of setupSim.

**Not there yet**

- A run summary for Elmer. Elmer writes these numbers into its log only.
- Converting the results of Palace and Elmer is still done by the script `combine_extend_snp.py`, as a step of the run plan: Touchstone files from the solver output, de-embedding, the DC point. For openEMS, the run command writes both Touchstone files, the raw and the de-embedded one (`results/deembedding.py` for the estimated port inductance, `results/port_calibration.py` for port walls). There is no DC point for openEMS.
- The scripts `palace_summary.py` and `thermal_summary.py` keep their own readers. They also run by themselves on a server, and fixes from gds2palace merge into them.
- Plots as pictures. They belong to the programs that show results. Numbers from S-parameters are in `results/numbers.py`, for programs that report without a plot: frequency range, passivity, dB and phase at frequencies, and L or C, R, Q and self-resonance of an inductor or capacitor. It also tells the ports that were not excited in a run: a Touchstone file has a fixed place for their S-parameters, and what fills it (0, or 0 dB, which reads as 1) is no result.

`port_information.json` is written by both packages today, and stays the link between a model and its result files.

## 12. setupSim

setupSim is one program for EM and thermal. It started as a copy of setupEM and setupThermal, with their history. setupEM stays as it is and works with gds2palace only.

**Why another name.** With the same name, only one of the two programs can be installed in a Python environment. Their commands would overwrite each other, and they would share the stored preferences. And a user who reports a problem could mean either one.

**Where.** The copy is in the folder `gui/` of this repository, as the package setupsim (step 6 of the [migration plan](migration.md)). It is a package of its own, with its own `pyproject.toml` and tests, and gets the fixes of setupEM by `tools/update_from_setupem.py`. Today's setupEM can still be started on top of gds2sim to try the library, see [CLAUDE.md](../../CLAUDE.md).

**What keeps the name setupEM.** A settings file says which program it is for: `setupEM` in a `.simcfg` file, `setupThermal` in a `.tsimcfg` file. The KLayout plug-in writes such files. setupSim reads and writes them with the same names.

| Part | In setupSim |
|---|---|
| Files tab | as today, shared |
| Frequencies tab | shown for EM |
| Ports tab, Thermal tab | ports for EM, heat sources for thermal |
| Mesh tab | generated from the settings description |
| Create Model tab | one version, uses run plan and progress |
| Code tab | as today |
| Preferences | start values generated from the settings description |
| Stackup Editor, layout preview, viewers | as today |

### The simulator of the window

The window has one simulator, an object of the library, and the tabs ask it what to show. They don't ask for its name:

| The tab shows | when |
|---|---|
| port walls | the simulator can do them (capability) |
| element order 3 | it is one of its orders (capability) |
| adaptive mesh refinement | capability |
| field output as a list of frequencies, as one switch, or not at all | the kind of field output (capability) |
| frequency step, single frequencies | the simulator has these settings |
| number of Elmer processes | the simulator has this setting |
| the fields and the window for the box sides | the simulator has `margin`, `air_around` and a setting with one choice per box side: `boundary` (Palace, Elmer) or `Boundaries` (openEMS). The lists show the choices of that setting, with their `choice_labels` |
| Port wall as the boundary of a side | capability. It is never in the list for all sides |

Any other setting of a simulator gets a generated row: in the Mesh tab, or in the Frequencies tab for a setting of the group "Frequencies" (the number of frequency points of openEMS).

The Simulator menu is made from the simulators that setupSim offers. Two things are choices of setupSim and not properties of a simulator: which simulators it offers, and which settings it holds back for one of them (the conductor model for Elmer EM; the wall extension, which the split of a region sets for its pieces). Both are short tables, with the reason: in the library (`scripting/simulator_offer.py`), because the script writer asks them too, and under the names of `simulator_choice.py` in setupSim.

### Start Simulation

The Create Model tab has no solver command and no log format of its own. Start Simulation is one function for all simulators, also for thermal models:

1. It reads the run plan from the folder of the model (`run.read_plan`). Without a plan it says that the model must be built first.
2. It takes the target on this computer (`run.target_here`) and checks that the programs of the plan are there (`run.missing_programs`). A missing program is named, with what to install.
3. It asks whether results of an earlier run are deleted. Which files these are is read from the plan: the results of its solver steps and the S-parameter files. Results of calibration standards stay, because the run solves a standard again only when it has changed. openEMS is not asked about: its run takes care of old results itself.
4. It starts the run (`run.start`), with the memory limit of the preferences.

`run_follower.py` follows the run: it reads the log and the record of the run with a timer and passes them on as signals. Each line goes to the log of the tab and to `simulator.progress()`. The status line is `Progress.text()` with the memory of the run. Stop asks the run to stop.

The run does not belong to the window. When the window is closed, it asks whether the simulation keeps running. Start Simulation for a model whose run is going on shows that run again. For a simulator whose mesh takes no time (openEMS), Start Simulation creates the model files first.

Several models of one script and the pieces of a split region run one after another, as in setupEM: the end of a run arrives where the end of the solver process arrived before.

After the run, the tab asks `simulator.results(folder)` which files are field output and whether there is a run summary.

### The generated settings tab

The description gives each setting a group, a level and a label. The tab shows the groups as boxes. Settings with the level "advanced" appear with "Show advanced settings".

What a row takes from the description:

| In the row | From |
|---|---|
| label, with the unit | `label`, `gui_unit` |
| a text field, a list or a No / Yes list | `type`, `choices`, and `choice_labels` for the texts of the choices |
| check boxes, one for each choice | a setting of `type` "list" with `choices` (for example `fdump_fields`) |
| one list for each box side | `per_side` with `choices`. setupSim doesn't use it for the boundary conditions: they have the fields for the box sides |
| tool tip | `help` |
| yellow field | `required` |
| start value | the stored preference, else `gui_default`, else `default` |
| which values are refused, and the message | `minimum`, `maximum`, `choices`, `limit_note` |
| greyed when another setting makes it unused | `active_if`; the condition "set" for a setting that must have a value, such as `fdump`, also when that setting is a field outside the form (`set_outside()`) |
| hidden until "Show advanced settings" | `level` |

Not in a form: settings of the level "expert" (they are for model scripts), settings that are preferences of the user (`scope` "preference": the tab takes them from the Preferences), and settings that the program sets itself when it builds a model (`scope` "control").

The form (`settings_form.py`) names no setting. The Mesh tab uses it for all settings that have no other tab, for EM models and for thermal models.

The number of rows doesn't set the height of the window: the boxes scroll, "Show advanced settings" stays in view, and the mouse wheel over a list scrolls and changes no setting. A simulator should still have few rows of the level "basic" (about 6 to 8).

**Start values.** The Preferences window has one tab for each simulator that the program offers, made by the same form (`start_values.py`): every setting of the Mesh tab, also the advanced ones, the settings with `scope` "preference", and one boundary for all box sides. A start value is stored for one simulator, under `<simulator>/<setting>`, and only when it differs from the built-in one (`gui_default`, else `default`). So a new simulator has its tab without work, and a mesh size for Palace is not the start value of an openEMS model. Purpose, via merge distance and frequency range are one value for all simulators: they belong to the layout and the design.

Some settings need more than a text field. setupSim has a window for them:

- box sides: boundary, `margin` and `air_around`. One boundary, one oversize and one air layer for all sides are fields of the tab, and "Advanced..." opens the window for single sides. A model is shown the same way: the most common value is the one of the tab, the sides that differ are in the window. The settings file and the script get the list of six for the boundary (`boundary` or `Boundaries`, the name that the simulator has)
- mesh size per layer: `refined_cellsize_override`
- port walls: `reference_plane_shift`, `port_wall_extension`

A setting that needs a window which setupSim doesn't have is shown as text, written as in a model script. So a new simulator always works, and can get a nicer window later.

### One program for EM and thermal

The Simulator menu lists the simulators of both kinds of model: AWS Palace and Elmer EM, and Elmer thermal. The tabs follow the kind: Frequencies and Ports for an EM model, Thermal Sources + Boundaries for a thermal model.

Today this is done with two windows, the one of setupEM and the one of setupThermal (`one_window.py`). A model is of one kind, so one of them is open. When the designer chooses a simulator of the other kind, or opens a file of it, the other window takes the place of the open one: same position and size, same layout and stackup. The designer sees one window whose tabs change. The reason is the copy: the two window classes stay as they are in setupEM, so fixes from there still merge.

- **Files of both kinds open everywhere**: `.simcfg` and `.tsimcfg` settings files and model scripts, from the menu, the recent files, by drag and drop and from the command line.
- **What goes over** when the kind changes: layout, stackup, cell, stackup variables, and purposes that the designer changed.
- **What is remembered**: each kind keeps its values while the program runs, with ports or heat sources. Coming back shows them again as long as the layout is the same. A settings file or a script edited in place is opened again.
- **Questions as for Open**: unsaved changes are offered for saving, a running simulation can go on, and a window in which a model is being built stays.

### Settings files in the window

- **Opening a settings file opens it**, also if it has a script. A bar at the top says when the script is not as Create Model wrote it (`script_of_settings()` in `config_update.py`), with a button that opens the script. A settings file of setupEM has no checksum, so the bar leaves it to the designer: "If you changed coil.py by hand, open the script instead".
- **Create Model and Preview save the settings file** (`model_settings_file()`, `save_model()`). The open one, if the model name is still the one that the file had. Else a new one: next to the open file, or next to the script if the target folder was changed too, or if no file was open. It is the open file from then on.
- **One question before something is overwritten** (`_may_overwrite()`): a script that is not as Create Model wrote it, or a settings file that is not the open one. A copy of the script is kept. An EM and a thermal model of one layout file have the same model name at first, so the question says whose script it is.
- **The menu Models** lists the settings files of the folder (`models_in_folder()` in `one_window.py`). It is read each time it opens.
- **A simulator of the other kind** offers the models of that kind in the folder, or a new one with the layout of the window. Back to the model that was open before for the same layout, there is no question.
- **A new export** changes the settings file that is open: the bar offers ports, heat sources and layout settings ("Update from it"), also when the window gets the focus again, and Save and Create Model ask. Boundaries are not taken over: a note says when the port walls are at other sides.
- **A new export and the other models of the layout**: KLayout and EMStudio name the settings file like the layout file. So a model that reads `coil.gds` is compared with `coil.simcfg`, without a link (`variant_differences()`): ports, places of the heat sources, cell, and purposes that the model doesn't read. The update takes only these. The stackup is not compared: it is the choice of the designer for each model.

### Changing the simulator

Layout, stackup, ports and frequencies are shared and stay. Mesh and solver settings belong to the simulator. The same mesh size doesn't give the same accuracy in Palace and openEMS, so copying it would mislead. setupSim remembers the settings of each simulator while the model is open.

The rule follows the kind of mesh, which each simulator names (`mesh_kind`: "gmsh" for tetrahedra, "grid" for the boxes of openEMS):

- **The same kind of mesh** (Palace and Elmer EM): a setting that both have keeps its value, as in setupEM. What was entered for settings of only one of them is there again after changing back.
- **Another kind of mesh** (to or from openEMS): the mesh, solver and box rows show the start values of the new simulator. What a simulator had before in this model is there again after changing back.

A file that is opened shows its own values, whatever was in the window before.

**The stackup is the designer's choice.** setupSim never changes the stackup file when the simulator changes. The unified stackups are for all simulators, except that MoM 2.5D can't take `passi3D` and has two files of its own for MIM capacitors. There is a note in two cases: a file that names its simulators (`Simulators`, stackup format 4.0) and not this one, or a file name with only `FEM` for an openEMS model or only `FDTD` for a Palace or Elmer model. The model is built with the file that the designer chose.

### openEMS in the window

openEMS is one of the simulators of the Simulator menu (step 6, item 7).

- **Tabs.** Frequencies: start, stop and the number of frequency points. Mesh: cell size at metal edges, cells per wavelength, energy limit, stop on convergence, threads, the engine (advanced), and the box as for Palace: one boundary for all six sides (PEC, PMC, Absorbing (MUR), Absorbing (PML_8)), dielectric oversize and air layer, with "Advanced..." for single sides. A boundary that the list doesn't have (a PML of another thickness in a script) gets an entry and is kept. The start values are the values that most example scripts of gds2openEMS use. The correction for the via array cross section is offered as for the other simulators.
- **Create Model** writes a script in the [short form](#9-openems) and runs it. Preview shows model and mesh in the viewer AppCSXCAD. "Create openEMS model files" writes the model files and the run plan.
- **Start Simulation** first creates the model files from the current settings, because the mesh of openEMS takes no time (`mesh_is_a_step = False` in the simulator). So it never runs an old model. If the files can't be created, nothing is started. A run that is still going on is only shown again. For Palace and Elmer, meshing can take long and stays a step of its own.
- Then it runs the plan, as for every simulator: status line with port, energy and cells, memory, stop. The S-parameter file is written into the model folder, and there is no question about the results of an earlier run (`reuses_results = True` in the simulator): unchanged ports are reused, and the old S-parameter file is removed as soon as a port is simulated again.
- **Scripts.** A script in the short form is read back and can be edited in place. An openEMS script that sets up the simulation itself (`setupSimulation()`, `runSimulation()`) can't be written back in its form: its settings give a new openEMS model next to it, and the script is not changed.
- **Check openEMS Installation** says what is missing: the Python modules, or the folder of openEMS that they need. On Windows, a button installs the modules from this folder. If nothing is missing, it opens the window with the engines. No test model is solved and compared with stored results.
- **The engine belongs to the computer, not to the model.** `simulator.engines` is the module `simulators/openems/engines.py` (None for the other simulators). `probe_command()` sets up a tiny model with each engine, in a process of its own: what counts is the line "Create FDTD engine (...)", because older versions silently take another engine. `measure_command()` runs a test model for some seconds. The choice is in `~/.gds2sim/openems.json`, and the run command takes it if neither the model nor `OPENEMS_ENGINE` names an engine, so it also holds for `run_openems`. An engine of the model must work; one that is only chosen for the computer falls back to the default engine with a warning. The window and the note at the top are `gui/src/setupsim/engine_window.py`; the note comes once for each version of openEMS.

**Port walls belong to the layout**, not to the simulator. They go along when the simulator of the window is changed, the other boundaries don't. A layout tool writes them into `boundary`, also in the file of an openEMS model, which has its own boundaries in `Boundaries`. So `boundary` counts where a file has both, and saving keeps the port walls of both the same (`simulator_choice.port_wall_sides()`, `same_port_walls()`).

Limits today:

- The Python modules of openEMS must be in the Python environment of setupSim.
- Field output of openEMS: the frequencies in `fdump`, as for Palace, and the fields in `fdump_fields`, check boxes under them, in the group "Field output", which the Frequencies tab hosts. Always over the whole simulation box, for each excited port; `simulators/openems/fields.py` adds the dumps to the model and converts the files of openEMS after each port into VTK files for 1 W incident (`fields/excitation_<port>/fields.pvd`), which the field viewer opens with the source "openems".
- The split of a region is for Palace only.
- No easyMesh: the mesher is not in gds2sim. Its settings are left out when a file is opened, with one line in the log of Create Model if it was switched on.
- Only the EM window offers openEMS.

### Model scripts

setupSim writes a model script and can edit an existing script in place, as setupEM does. The scripts for Palace and Elmer look as setupEM writes them, but they start with `from gds2sim.palace import *`, and openEMS scripts with `from gds2sim.openems import *`. So a new script says which library it is for. A script with one of the old names, gds2palace or gds2openEMS, is read, edited and run with gds2sim too, and keeps its line when it is edited in place.

**A script that is edited in place can also be changed by typing in the Code tab.** The script is the model there, and the other tabs show what it says. What was typed is read when the Code tab is left, and before Save, Preview and Create Model. The script is only read as text for this, not run. A value that the script computes is grey in the tabs, as after opening. If the text can't be read, for example because of a syntax error, the Code tab stays open and shows the line, and the script can't be saved until it is right. File > Export writes such a text as it is. A change in a tab replaces only its line in the text, and Ctrl+Z also takes that back. The script that setupSim generates from the tabs stays read-only: there the tabs are the model. The button "Edit this script in place" above it changes that: the script is written as Create Model writes it, and from then on the script is the model. It needs at least one port (or heat source), because the tabs can add one only to a script that has one. A split region doesn't have the button, because its settings are in its own files.

**Colours and tooltips** come from the description of the settings, so a new setting needs nothing in the Code tab. `script_hints.py` (no Qt) reads the text and gives each setting, value and layer name a look and a tooltip; `code_editor.py` draws them a moment after the last key. A line that is not valid yet is left out, so the other hints stay while somebody types. What can't be known without running the script gets no hint: a wrong warning is worse than none. Checked with the example scripts of gds2palace and gds2openEMS: none of them gets a red line. The same module says what can be typed at a place (`suggest()`): names, values and layers. Nothing is chosen in the list until something was typed or asked for, so Enter stays a new line.

**The examples** (File > Examples) are folders in `gui/src/setupsim/examples`, a part of the package: the settings file, layout and stackup of a model, `example.json` (title, keywords, text, model size) and `layout.png`. A new example is a new folder, the program stays as it is. `example_files.py` (no Qt) reads, searches and copies them, `examples_browser.py` is the window. They are settings files and not scripts, because a settings file is the model; only an example that the tabs can't show (field output of openEMS) is a script. An example is never opened in place, always as a copy.

A field that the script sets itself is grey, and the line above the fields names it as a link to its place in the Code tab. The other way is Ctrl+click on the name of a setting, also in a generated script (`show_field_of_setting()`). It finds generated rows by itself; a setting with a field of its own needs its entry in `SETTING_WIDGETS`, or in `OTHER_FIELDS` if the script can't grey it out.

An openEMS script in the old form, which sets up and runs the simulation itself, is only read: importing it must not start a simulation. Its settings and ports give a new model, its own code is not taken over.

The simulator says what its scripts look like, so the script writer has no table of simulators: the package that the script imports (`script_package`), the function that builds the model (`script_function`), the folder of the models (`model_folder`), and the run script that it writes (`script_start`). The start of the solver is the same for all simulators. There is one form of the script, for the Code tab, File > Export and Create Model. It runs by itself, and with `start_simulation = True` it also starts the solver. What Preview and Create Mesh need (`preview_only`, `no_preview`) is not in the file: setupSim passes it on when it starts the script. A setting that the model had for another simulator is not written. A setting that the script writer doesn't list comes under the heading of its group in the description.

## 13. Electro-thermal simulation

Not built yet (step 7 of the [migration plan](migration.md)).

The resistance of a metal line rises with temperature. A thermal simulation gives the temperature, and the EM simulation after it uses the matching conductivity.

The plan: the settings file of the EM model names the one of the thermal model, for example `"temperature_from": "amp_thermal.tsimcfg"`. Both are models as any other.

There are two ways to hand the temperature over:

- **Average per conductor piece.** Each piece of metal gets one temperature, and the pieces are grouped by conductivity. The code does the same for the fill factor of vias today. This works for every EM simulator.
- **Temperature field.** The solver reads the temperature at every point. This is more exact inside large pieces, but only possible where the solver supports it, for example in Elmer.

The average per piece comes first, because it doesn't depend on the solver.

What gds2sim needs for this:

- results that can be read for another simulation: temperatures and fields can be read since step 4
- a conductivity per group, not only per layer: open
- the link between the two models, in the library and in setupSim: open

The temperature coefficients of the metals and poly resistors are in the unified stackups, with the process specification as the source, and `settings['temperature']` uses them for one temperature of the whole model. There is no source yet for silicon and vias.

## 14. Adding a simulator

A new simulator is one folder in `simulators` with:

1. the settings description
2. the capabilities
3. `build()`, using `mesh` where it fits
4. the run plan and the reader for the log, and what its model scripts do (package, folder, function, start of the solver) and its kind of mesh
5. the reader for the results
6. a small test model with stored results, for the check of the solver in the menu Simulator
7. a page in the user's guide about its limits

It is registered in one list in `simulators/__init__.py`, and setupSim offers it by one entry in its list of offered simulators. Nothing else in setupSim or the MCP server should change. If something has to change there, the interface has a gap, and the gap is fixed instead. What openEMS showed is listed in the [migration plan](migration.md#step-6-setupsim), item 7.

The interface doesn't assume a 3D mesh. A solver for 2D cross-sections or a method-of-moments solver would add its own part to `mesh`.

### MoM 2.5D: a solver that changes fast

**State:** started on 30 December 2026. It works from model scripts (`create_mom25d()`, [MoM 2.5D](../mom25d.md)) and, since 31 December 2026, in setupSim. The simulator is marked `experimental`: setupSim shows it as "MoM 2.5D (experimental)", and `as_data()` and the server don't list it.

[mom25d](https://github.com/erdarnel/mom25d) by Eric Darnel is a method-of-moments solver for flat layers. Its fast solver for chips solves an inductor in seconds where Palace takes minutes. It is the first simulator that was added through the steps above, and the first whose code changes almost daily, with results that change too. So the rule here is: **gds2sim must stay right when mom25d changes, and say so when it can't.**

**Decided (31 December 2026):**

1. **gds2sim never imports mom25d.** `build()` writes one model file of gds2sim's own (`mom25d_model.json`): the model as flat layers (`mesh/planar/layers.py`, which names no solver), plus mesh sizes and frequencies. Building and checking need no mom25d, so they are tested like the rest.
2. **One file knows mom25d's interface**: `simulators/mom25d/runner.py`. It lists what it calls (`CALLS`) and checks that list against the installed mom25d before it builds anything. A change upstream gives one message, not a wrong result.
3. **mom25d has its own Python environment.** It needs numba, and a new mom25d can be tried there without touching gds2sim. The run command (`run.py`, in gds2sim's Python) starts the runner with that environment's python and writes the Touchstone file from what comes back.
4. **The newest release gets installed, and one release is the tested one** (`this_computer.TESTED`; changed on 1 January 2027, before it was one commit). A designer gets what the author released last. A result from an older one than the tested release gets a warning in the log, from a newer one a note. The tested release moves with a version of gds2sim, after the gate below.
5. **The code comes from the repository of its author** (`environment.SOURCE`, since 1 January 2027: thin films are solved there from 0.3.1 on, so no copy with a fix is needed). Versions of gds2sim up to 0.1.0b13 install from a mirror, [VolkerMuehlhaus/mom25d](https://github.com/VolkerMuehlhaus/mom25d), by commit: it must stay there for them.
6. **What the solver can't have is refused, never approximated**: a dielectric drawn in the layout (with it MIM capacitors and a passivation that follows the metal), sheet resistors (mom25d has one conductivity per metal height, a poly resistor has a body and silicided ends at one height; a resistor of one sheet resistance alone, tried as a thin metal of conductivity 1 / (Rs t), agreed with Palace), port walls, ports of several shapes. There is no field output. A limit that only an earlier mom25d has is refused by the runner, which is the one that sees the solver: a thin film between two metals (below).
7. **Runs on this computer only** at first.

**The gate for a new mom25d:** its own tests of the chip solver; the interface check of the runner; and the reference models, solved with the old and the new release, as a table of what changed in L, Q, self-resonance and S. The reference models are also compared with Palace (conductors meshed with skin layers, same stackup). The designer decides on the table.

**Tested so far.** `5a7102e` (30 December 2026, mom25d 0.2.0). `36d820c` (31 December 2026): mom25d 0.3.0 and the same cells for the two plates of a thin film, which is pull request 16 of the original and is in the mirror. **0.3.1** (1 January 2027): the first release that is installed from the original. The four reference models at 2 and 1 um edge cells: largest difference in S 7e-4 to the earlier ones, the distance to Palace is the same or smaller; the test model of the check is the same (3e-10). Of the 15 examples of setupSim that this simulator solves, 14 are within 0.004, and the finger capacitor is not (below, "Conductors that are too close").

**When a release doesn't fit.** `install()` asks GitHub for the newest release (the address `/releases/latest` leads to it, no account or API needed), installs its archive, and checks the interface (`CALLS`). If that fails, the tested release is installed in its place, and the other one is stored as `unfit`, so that setupSim doesn't offer it again. Without an answer from GitHub, the tested release is taken. What the runner reads besides `CALLS` (attributes of the mesh, the limits of the checks) is promised to nobody: without it, a check or the preview is left out, and the model is solved.

**Thin films.** The capacitance of a film between two metals is a small difference of two large potentials, whose errors cancel only if both plates have the same cells. mom25d gave each metal cells of its own: the RF MIM capacitor of SG13G2 (two plates 24 nm apart in plain oxide, legacy stackup) had 444 to 615 fF by the mesh size, where the PDK model has 682 fF. More integration points did not help. From 0.3.1 on, mom25d puts the outline of each metal into the mesh of the other one, and the capacitor has 677 to 688 fF. So `layers.describe()` refuses no film. `runner.refuse_thin_films()` does, for a film below 0.2 um, with a mom25d before 0.3.1 (`FILMS_FROM`; the patched 0.3.0 of gds2sim 0.1.0b13 is known by `SHARED_CELLS`). mom25d does this only for a film below 1/16 of its inner cell size (`FILM_LIMIT`, a name of its module), and says nothing above that. Plates 10 x 10 and 30 x 15 um, 0.2 and 0.4 um apart, came out up to 28 % too small there, and within 2 % with inner cells large enough for the limit. The designer's decision: a warning (`runner.film_notes()`, up to 0.5 um), which names the inner cell size that is enough, and mom25d stays as its author made it.

**Stackups** (1 January 2027). The flat unified stackups are marked `MOM`. Their MIM capacitor, a film with an outline and a resistive sheet, can't be a model here, so there are two files more, `SG13G2_MoM_300um.xml` and `IntM4TM2_MoM_300um.xml`, with the same capacitance and resistance as two conductors in plain oxide. gds2sim does not turn one into the other by itself: the designer must be able to see the model in the stackup file. The refusal names the right file (`utilities.mom_stackup()`, found by the layers). `tests/test_mom_stackups.py` compares the EM data of each file with its unified one: a change there belongs into both. What only thermal models need is not in the two files (since 2 January 2027). The layers of the poly resistors and LBE stay in the SG13G2 file, so that `layers.describe()` refuses them: shapes on a layer that is not in the stackup are left out of a model without a message. With `passicut`, the 2 nH inductor ends by "noise" with an estimated error of 1.7e-2. Cause: a sheet of TopMetal2 0.1 um above the surface of the passivation. Fewer sheets end cleanly, but with another Q, so they are no cure.

**Updates of mom25d.** The environment of an earlier gds2sim stays on a computer until the designer installs again. setupSim replaces only a mom25d that `install()` put there (`installed_by_gds2sim()`: the address in `direct_url.json` is a release of `SOURCE` and the environment is the one that `install()` stored as `installed`, or the address is a commit of the mirror; read from the files, since starting that python takes seconds). It offers that once at Start or Preview for one that is older than the tested release (`earlier()`, `update_to_offer()`, stored as `offered`), and for every newer release in Help > Check for updates (`update.solvers()`, `update.newest_solver()`). It goes into the environment where the earlier one is (`install_folder()`), and `install()` replaces a mom25d of the same version number, which pip alone would keep. A mom25d that the designer installed is never replaced: it gets the warning only.

**Ports:** the voltage of a port counts from plus to minus, and the field of a port points along its direction, as in a volume mesh. So plus is the lower metal for Z, and the edge at the low coordinate for X and Y. Checked with a line that has a port of each kind: at a low frequency S21 is -1 by the circuit alone, and Palace and mom25d both give it (`tests/test_mom25d.py`, the last test).

**Mesh sizes:** gds2sim tells the solver every size of its mesh, also the two that it has no setting for (`LARGEST_CELL`, `LARGEST_ASPECT`, with the values of the tested mom25d), and the sheets of every metal: another default upstream must not change a model. The cells inside a conductor are three times the edge cell, at most 6 um (`LARGEST_INNER_CELL`, from mom25d's documentation: wide metal with one cell between its edge cells had too much loss).

**The preview** shows the mesh that the solver makes, since gds2sim has no mesh of its own for this simulator. `runner.py <model file> --mesh <file>` meshes as a run does, solves nothing, and writes the cells as plain data (`runner.mesh_data()`): points, the triangles and cells of each sheet of a metal, the vertical currents. It reads attributes of mom25d's mesh object for that, which mom25d promises to nobody. They are listed in `MESH`, and a mom25d that has them differently gives one message and no preview; solving doesn't depend on them. `mesh_file.py`, in gds2sim's Python, makes an MSH file of the record (no gmsh loaded): the two triangles of a cell as one quadrilateral, the vertical currents as lines, one named group for each sheet, via layer and port. `run.mesh_for_preview(folder)` does both (`python -m gds2sim.simulators.mom25d.run --mesh <folder>`). `Mom25d.preview()` shows the file in the gmsh window of its own process, as the other previews do, so that a program which ends the preview closes the window. `viewer_command(folder)` makes the mesh before it returns the command (a second or two): a model that the solver refuses is a `ModelError` there, not a window that never comes. `preview_numbers(folder)` gives cells and unknowns of the last preview, which setupSim shows in the step. The record names its model file by a checksum (`run.current_mesh()`): each Start builds the model file again, and the mesh and its numbers stay those of the model as long as the file comes out the same. Not built: the cells in the Layout Preview of setupSim, which could read the same record. Tests: `tests/test_mom25d_preview.py`.

**Conductors with a single cell across.** mom25d gives a conductor edge cells only if it is at least two of them wide, and says nothing where it is not: with setupSim's start value of 1 um that is every line below 2 um. `runner.single_cell_notes()` reads this from the mesh that mom25d made, not from the layout: a cell with two opposite sides on the outline of its sheet (`single_cells()`). So mom25d's other rules need no copy here, above all that it makes the edge cells smaller at narrow gaps. One note for the model, which names the metals, only where the designer can act: for widths below two edge cells of the model, and from 1.3 um (`EDGE_CELLS_FROM`, below which mom25d never makes edge cells; the one number copied from mom25d, which a test with the solver checks). Not for a layer of `ground_plane_layers`, and not for the cells that mom25d adds beside the metal for a port at its edge. It runs with the gap check in `tell_notes()`, where each check that fails says so in one line and stops nothing.

**The port check.** A port between two layers is a vertical current on the line at the low edge of its shape (`layers.describe()`), also where the shape has an area. A gmsh model has a tube there, the four side walls of the shape. So `Mom25d.port_elements()` gives the port check the sheet, not the tube: a shape that is a little wider than its conductor got a warning about a wall that this model doesn't have (the openEMS 2 nH inductor example).

**Conductors that are too close.** mom25d makes the sheets of a metal wider than the metal (ln 2 / pi times the distance of the sheets, for the field at the side walls). Before 0.3.1 it never looked at the neighbours: with a gap of less than twice that, the sheets of two conductors overlapped, and the model was solved without a word. From 0.3.1 on they stay apart, and mom25d warns below half the metal thickness that the capacitance comes out too small. It does: the finger capacitor example `palace_mom_cmos5l` has 17 fF with 2 sheets for each metal, 20 fF with 4, the same with edge cells from 1 down to 0.07 um, and 26 fF with Palace. (Before 0.3.1 it had 25 fF, with overlapping sheets.) So the runner gives a warning of its own there, in the designer's words. mom25d also closes gaps below 0.1 um, which connects the two sides. So the runner looks at the model file after meshing (`gap_notes()`): `narrowest_gap()` finds, for each metal, the narrowest gap between two edges that face each other, between two conductors or within one, without the gap that a port within the layer bridges. A gap counts as narrower than the metal is thick from 0.01 um less (`GRID`): the corners of oblique edges lie on the layout grid, and the turns of an octagon coil drawn 3 um apart in 3 um metal are 2.998 um apart. The lines are warnings and a note, never an error: a wrong verdict must not cost the designer the result, and a check that fails says so in one line. Whether two sheets overlap is seen in the mesh (`covered()`: a cell lies in the middle of the gap), so that the rule of mom25d is not copied. The limit `SMALLEST_GAP` of its module is promised to nobody; without it, that part is left out. The lines are kept with the warnings of mom25d in the result and mesh records, and a preview that takes the mesh of the last one prints them again. In the picture, each conductor of a sheet (what its cells connect, `mesh_file.conductors()`) is an entity of its own, and gmsh colours by entity: two combs whose sheets overlap looked like one plate in one colour. A conductor has the same colour on all sheets of its metal (the user's wish): gmsh takes the colour from the number of the entity modulo 20, so `mesh_file.write()` chooses the numbers for that. The groups in the list of gmsh stay one per sheet. Found with the MOM capacitor example of Palace solved as MoM 2.5D (fingers 0.21 um apart in metal of 0.49 um).

**Tests:** all but one need no mom25d. The last test of `tests/test_mom25d.py` solves a small model, where `GDS2SIM_TEST_MOM25D_PYTHON` names the python of a mom25d environment.

**The environment** (`simulators/mom25d/environment.py`, `Simulator.own_environment`): `python -m gds2sim.simulators.mom25d.environment` says which mom25d is on this computer and solves a stored test model (`testdata/mom25d_smoke`); with `--install` it makes the environment in `~/.gds2sim/mom25d_env` and installs the newest release with pip, from its archive in `SOURCE` (`--release` names another one). No git is needed. setupSim shows the lines of this program in its check window, and its button starts the installation.

**What setupSim needed** (31 December 2026). It was one entry in the list of offered simulators, and these gaps, which are closed for every simulator:

| Gap | Now |
|---|---|
| a simulator without a preview | `viewer = ""`: the step Preview is off and says so |
| a solver with a Python environment of its own | `Simulator.own_environment`, a module with `command()`, `ready()`, `NOT_READY`. The check window and Start Simulation ask it |
| a simulator without `merge_polygon_size` | the script doesn't pass it to `read_gds()`, and the row is hidden |
| a simulator without a simulation box | the box "Boundary settings" is hidden when it has no rows |
| a first frequency that the simulator doesn't take (0) | the Frequencies tab asks the settings description, and sets the start value of the simulator |
| an experimental simulator | the menu says "(experimental)", with a tool tip |
| the stackup of a model of flat layers | by its name as for FEM (`STACKUP_KIND` in `simulator_choice.py`), by its header for MoM (`Simulators`) |

The lists of script functions (`script_probe.CREATE_FUNCTIONS`, `script_model.CREATE_CALLS`) got one name each, as for every simulator.

**Still to do:** estimates; mesh size advice from a study; the server.

## 15. MCP server

**State:** decided on 29 December 2026. A first version is in `mcp_server/` since 30 December 2026: the package `gds2sim_mcp` with the tools that only call what the library has. See [What is built](#what-is-built).

An MCP server lets an AI assistant work with the tools: look at a layout, set up and check a model, run it and read the results. Today's server is `gds2palace_mcp`. It works with gds2palace, and Palace is the only solver it runs.

### A new server

gds2sim gets a server of its own, `gds2sim_mcp`, built on the library. `gds2palace_mcp` is not converted: it stays with gds2palace, gets its normal fixes, and ends together with gds2palace.

**Where:** a third package in this repository, like `gui/`, with the same version number. Server and library change together.

**When:** before the release, as a test version. The server is the second program that uses the interface of the library, after setupSim. A gap that it finds is cheap to close only before the release.

- **Users of today's server keep what they have.** An update never puts another library under their scripts.
- **Names are the interface.** Assistants, their configuration files and their prompts refer to the name of the server and of each tool. With a new name, old and new stay apart.
- **The separate development stays** as it is ([section 2](#2-decisions)).

### What makes it last

1. **A thin server.** It has no knowledge of models of its own. It calls the library, as setupSim does, so a new simulator needs no change in it ([section 14](#14-adding-a-simulator)). Today's server has its own version of what gds2sim has once:

   | In `gds2palace_mcp` | In gds2sim |
   |---|---|
   | code that starts Palace, follows its log and copies files to a server | the package `run` ([section 10](#10-running)) |
   | a targets file of its own | `~/.gds2sim/targets.toml` |
   | the list of settings, found by reading the source files of gds2palace | the settings description ([section 6](#6-settings)) |
   | an import hook that switches off the windows of gmsh in a model script | the interface of the simulators ([section 7](#7-simulators)) |

2. **Tool names without a simulator in them**, such as `submit_simulation`. The simulator is an argument. The names are chosen once: a later change breaks the prompts of users.
3. **Runs and targets shared with setupSim.** A run that the assistant started shows up in setupSim, and the other way round.
4. **Advice belongs into the library.** The proposals for ports and mesh size and the checks of a layout are useful in setupSim too. The tools for S-parameters (plots, mixed mode, figures of merit, circuit fit) come over as they are: they use no solver library.
5. **One guide for assistants**: `AGENTS.md`, which ships with gds2sim.

### What gets better

1. **All simulators.** One set of tools for Palace, Elmer EM, Elmer thermal and openEMS, with the temperature of each device as a result.
2. **The model of the assistant opens in setupSim.** The assistant saves the model as a settings file, which is the model for setupSim too ([section 5](#5-model-and-settings-file)). When the model is set up, the assistant asks the designer how to go on: open it in setupSim, or stay with the assistant. This question is part of the server's instructions for assistants. For setupSim, a tool starts it with the settings file. The file is the same in both cases, so the designer can change over later, and setupSim is not needed to build or run the model. A model that needs code of its own, such as a loop over a variable, stays a script, which setupSim edits in place. The function that makes a model from a settings file is in the library (`scripting/settings_file.py`, see [What is built](#what-is-built)).
3. **Checks that know the settings.** The settings description has the allowed values and limits of each setting, and the closest name for a misspelled one. The check of a model returns messages with the setting or layer they belong to ([Messages](#messages)).
4. **Stop and memory limit.** Today's server can't stop a run. `run` ends exactly its own processes, and stops a run that uses more memory than a limit. The assistant stops a run only when the designer says so.
5. **Runs that outlast the server.** Today's server keeps a model that is being meshed only in its memory, so a restart of the server loses it. It shows progress in windows, which need a display. `run` keeps the record of a run in files and gives progress as data. Building the model must become a step of the same kind. Done, see [What is built](#what-is-built).
6. **The assistant sees the model.** The field viewer of setupSim writes pictures without a window, so the assistant can get pictures of the mesh and of the fields.

### Mesh size and choice of the simulator

Two kinds of advice need more than a copy of today's tools.

**A mesh size for each simulator.** The same mesh size doesn't give the same accuracy in Palace and openEMS ([Changing the simulator](#changing-the-simulator)), and `refined_cellsize` doesn't even mean the same everywhere. Today's tool `suggest_mesh_size` has one rule, made for Palace: it measures the widths and gaps of the lines on the two top metal layers, and uses the values of the mesh studies of gds2palace, for the SG13 stackups only.

| Simulator | What `refined_cellsize` is | Rule |
|---|---|---|
| Palace, Elmer EM | the mesh size at metal edges. The mesh is fine only there | today's rule |
| openEMS | the cell size at metal edges. The smallest cell sets the time step of the whole run | none yet |
| Elmer thermal | the mesh size at the heat sources | none yet. It starts from the smallest heat source, not from the lines |

In the library since 30 December 2026: [Mesh size advice](#mesh-size-advice) says what each simulator returns today.

- The rules are in the library, as a question to the simulator, so that setupSim can show the same suggestion.
- A suggestion names what it is based on: the measured width or gap, and the study or the technology that its values come from.
- A number that no study supports is not invented. For openEMS, the first version says what was measured and what a cell size costs, see below. A rule with values needs a study like the one for Palace.
- **What a cell size costs in openEMS** can be calculated before the run. The mesh gives the number of cells and the time step, which follows from the smallest cell. The speed test of the engines ([openEMS in the window](#openems-in-the-window)) measures how many million cells per second each engine does on this computer. Cells divided by speed is the time for one time step, so two cell sizes can be compared in run time, for each port. Two limits: the speed test is a rough guide, since real models can be slower than its test models, and the number of time steps until the energy limit depends on the structure. A structure that resonates needs more of them. After the first minutes of a run, its own speed and the decay of the energy give a better estimate.

**Which simulator fits.** The assistant proposes a simulator with its reasons, and the designer decides.

- **What the library knows**: what each simulator supports ([Capabilities](#capabilities)), whether it is installed here, and where it can run. openEMS runs only on this computer, Palace also on a server.
- **What each one is typically used for**: the table [Which solver should I use?](../FAQ.md#which-solver-should-i-use) of the FAQ. The server gives the assistant this table, so that there is one text.
- **No ranking by accuracy.** How accurate a result is depends on the model and its mesh, not on the name of the simulator.

### What the library needs first

Today's server has these, and gds2sim has them not yet, or only in setupSim:

- the check of a target before a run: free memory, number of cores. Done: `run.look_at()` and `run.check()` ([section 10](#10-running))
- the estimate of the memory that a model needs: in setupSim and in today's server, not in the library. Done ([Estimates](#estimates))
- a server that refuses a second run while one is going on. Done: `run.start(if_busy="refuse")`
- the advice tools of item 4 above, with a mesh size rule for each simulator. The mesh size is there ([Mesh size advice](#mesh-size-advice)). The proposals for ports and the checks of a layout are not
- an estimate of memory and run time for every simulator, to compare what a model costs in each. Memory: done for Palace, both Elmer simulators and openEMS, each for its default solver settings ([Estimates](#estimates)). Run time: done for openEMS, as the least a run takes, from the cells, the time step and the speed of the engine; the engine test stores the speeds that it measures. Palace and Elmer have no run time estimate

### What is built

`mcp_server/` is the third package of this repository, with `tools.py` (one function per tool), `server.py` (offers the functions of the table `TOOLS`) and its tests. It is not released and not added to an assistant.

| Tool | Calls |
|---|---|
| `list_simulators`, `describe_settings` | `simulators.as_data()`, `installed()`, the settings description |
| `check_model`, `suggest_mesh_size` | `scripting/read_script.py`: the script runs up to its first model, in a process of its own; then `read()`, `check()` and `suggest_mesh_size()` of the simulator |
| the same three tools with a settings file | `scripting/settings_file.py`: writes the model script of the file first, then as above |
| `change_settings` | `settings_file.change()` |
| `open_in_setupsim` | starts setupSim with the settings file or the script, as a program of its own |
| resource `gds2sim://agents-guide` | `AGENTS.md`, which ships with gds2sim |
| resource `gds2sim://choosing-settings` | sections 9 and 10 of `AGENTS.md`: what mesh size, FEM order and conductor model are for and what they cost, and what to ask the designer. Short, so that it is read before every model |
| `summarize_results` | `read()` of each result of the folder: the run summary, temperatures, device temperatures, heat flow, and what each S-parameter file holds |
| `sparameter_summary`, `passive_values` | `results/numbers.py`: range, passivity, dB and phase; L or C, R, Q and self-resonance of an inductor or capacitor |
| `transform_sparameters`, `figures_of_merit` | `results/networks.py`, `results/figures.py`: the modules of today's server, with frequencies in Hz and without its plots. The Touchstone reader takes the files they write (version 2, one reference impedance per port) |
| `fit_equivalent_circuit` | `results/circuit.py`: starts snp2le in its batch mode and returns the netlist, the element values and what snp2le says about the fit |
| `inspect_layout` | `core/layout/inspect.py`: the layers of a layout against the stackup, and the shapes on port layers |
| `add_ports` | `core/layout/inspect.py` `add_port_shapes()`: lines or rectangles on free layers, into a copy of the layout. No proposals: the designer says where |
| `new_settings_file`, `set_ports` | `settings_file.new()`, `settings_file.set_ports()`: the file that New of setupSim leaves, and the ports as its Ports tab saves them |
| `list_stackups`, `describe_stackup`, `show_stackup` | `core/stackup_summary.py`: the stackups that ship, and a stackup file as plain data, with the heights that simstackup resolves. The Stackup Editor of setupSim as a program of its own |
| `show_model` | `viewer_command()` of the simulator: gmsh on the mesh file, AppCSXCAD on the model of the first port, started as a program of its own |
| `show_fields`, `show_sparameters` | start the field viewer and the result viewer of setupSim as programs of their own (`python -m setupsim.field_viewer`, `setupsim.result_viewer`). With `picture_file`, the field viewer writes a picture without a window and ends |
| `build_model`, `build_status`, `stop_build` | `scripting/build_script.py`: the first model of the script is read and built by its simulator, without a window, as a run of its own |
| `estimate_model`, `list_results` | `estimate()` and `results()` of the simulator that the run plan of the folder names |
| `list_targets`, `check_target` | `run.load_targets()`, `run.look_at()`, `run.check()` with the memory of the estimate |
| `submit_simulation`, `simulation_status`, `stop_simulation`, `list_runs` | `run.start(if_busy="refuse")`, the record and the log of the run, `progress()` of the simulator (with the version of the solver, where its log names it), `run.going()`. Before a run: `earlier_results()` of the simulator, the list that setupSim asks about too |

**Building a model** is a run with one step, `python -m gds2sim.scripting.build_script model.py`, started with `run.start()` on this computer. So it has what a solver run has: it goes on when the server ends, it has a log, a state and a stop, and its memory is measured.

- Its record is in `<model folder>/gds2sim_build`, not in the model folder itself. There, the record is the one of the solver run, and setupSim shows it as that.
- The script runs up to its first `create_...()`, and that model is built with `build()` of its simulator, for the ports that the script passes. What the script does afterwards doesn't happen: a script that builds several models gets the first one built.
- No build starts while the model is being built or solved.
- The server reads the script first, in a process of its own, to check it and to know the folder of the model. The build reads it once more.

**A settings file as the model** (`.simcfg`, `.tsimcfg`): `settings_file.write_script()` writes the model script that setupSim writes with Create Model, to the same place, and notes in the settings file that this is its script. Then the tools work on the script. setupSim opens the file and finds the script as its own.

- The script writer is in the library for this: `scripting/script_writer.py`, with the questions about the simulator that it asks (`scripting/simulator_offer.py`). setupSim uses the same files, so both write the same script. `gui/tests/test_settings_file_script.py` compares the two for examples of each simulator.
- A script that was changed since it was written from the settings file is the model. It is kept, and the tool says so.
- A setting that the file doesn't have gets the start value that setupSim comes with, and the tool names these settings. A file that a layout tool wrote has only the layout, the stackup and the ports, so the frequency range is among them: the assistant asks the designer. The start values that a designer set in the Preferences of setupSim are not used: they are stored by Qt, for the window.
- `change_settings` writes values into the file (`settings_file.change()`), e.g. the frequency range or the mesh size that the designer agreed to, or another simulator. Each value is checked against the settings description, and nothing is written if one can't be used. A file whose script was changed by hand is refused: its change would not reach the model.
- How the solver runs on this computer (the engine of openEMS, the number of threads) is not written into the script. setupSim writes it there; without it, the choice for the computer holds, which is the same.

**With the assistant or in setupSim**: when a model is set up and checked, the assistant asks the designer how to go on, as the server's instructions say. `open_in_setupsim` opens the model there. It needs setupSim in the Python environment of the server and a screen; without them it says so, and the designer opens the file themselves.

Not built yet, in the order in which the server needs it:

1. **The other advice**: the checks of a layout (complexity, repeated patterns). Built: a new settings file from a layout, port shapes written into a copy of a layout, and the check of ports against the conductors, which is part of `check()` of every simulator (`core/port_check.py`) and not of the server. Port proposals are left out on purpose (2026-12-30): they are rules of thumb with many exceptions, and a designer with a layout tool draws the ports there. If tries show that assistants can't place ports, the simplest case comes first: a pin or label over a ground plane.
2. **More of the results**: plots of S-parameters and a picture of the model as pictures for the assistant (the fields have one, the plots and the model open only as windows). The other S-parameter tools of today's server (mixed mode, figures of merit) are built.

### From one server to the other

- **Scripts for gds2palace keep running.** The new server runs them through the old names (`redirect()` in `scripting/old_names.py`), as setupSim does. Not tried in a server yet.
- **Fixes** go into `gds2palace_mcp` first and come over with a tool, as from setupEM, as long as both exist.
- **One of the two servers in an assistant, not both**: their tools are nearly the same, and the assistant could not tell which one to take.
- **At the end**, the last release of `gds2palace_mcp` names the new server. If the PyPI package gds2palace becomes a stand-in ([open question 2](#16-open-questions)), that release must ask for a gds2palace older than the stand-in.

## 16. Open questions

1. **Next simulator.** Is there a candidate? A 2D or method-of-moments solver would be a good check of the interface on paper, before it is programmed.
2. **End of the separate development.** When gds2sim is ready, do the PyPI packages gds2palace and gds2openEMS become stand-ins, or do they stay as they are, next to gds2sim? What happens to their GitHub repositories, with examples, guides, issues and DOIs? Proposal: decide when all examples run with gds2sim.
3. **Stackup Editor.** gds2openEMS ships its own copy. Is it enough to have it in setupSim only?
4. **EMStudio.** Would the maintainer read the settings from gds2sim ([as JSON](../FOR_OTHER_TOOLS.md)) in place of the keyword lists? EMStudio also installs gds2palace by name, so the stand-in matters there.
