# gds2sim architecture

Status: design draft, 17 December 2026. There is no code yet.

This document describes the planned structure of gds2sim. It is written for the developers of the tools, people and AI coding agents.

- [settings.md](settings.md): how settings are described, and the full list for all simulators
- [migration.md](migration.md): the way from today's packages to gds2sim, step by step

Line numbers and counts refer to gds2palace 0.17.0, gds2openEMS 0.10.0 and setupEM 0.27.0.

## 1. Purpose

gds2sim builds simulation models from a chip layout (GDSII) and a stackup file (XML). It supports several field solvers: Palace, Elmer for EM, Elmer for thermal, and openEMS. It takes over the code of gds2palace and gds2openEMS.

The goals, in order of importance:

1. **Easier maintenance.** A fix is made once, in one place.
2. **Easier extension.** A new simulator is added to the library. setupEM needs no change for it.
3. **Existing model scripts keep running**, without changes.
4. **Analyses can build on each other.** The first case is a thermal analysis followed by an EM analysis at the calculated temperature.

Not planned: a new stackup format, a new script language, or a command line version of setupEM.

## 2. Decisions

| Topic | Decision | State |
|---|---|---|
| Packages | One library package instead of several | decided |
| Name | gds2sim for the library | decided |
| openEMS | Part of gds2sim | decided |
| setupEM and setupThermal | Become one program | decided |
| EMStudio | Its settings lists can be generated from gds2sim | decided, needs the EMStudio maintainer |
| Old scripts | Keep running through thin packages `gds2palace` and `gds2openEMS` | decided |
| Mesh tab of setupEM | Generated from the settings description | probably |
| Structure of simulators | One flat class per simulator, no deep inheritance | proposed |
| Order of the work | See [migration.md](migration.md) | proposed |

Open questions are in [section 15](#15-open-questions).

## 3. Where we are today

**One function does everything.** `create_model()` in gds2palace has about 2,200 lines. It reads the settings, builds the geometry, writes the files for Palace or Elmer, and runs the mesher.

**Solver knowledge sits in the GUI.** About 100 lines in 10 files of setupEM ask whether the model is for Palace or Elmer. One example: "FEM order 3 is for Palace only" is programmed in the Mesh tab.

**Settings are described in several places.** Names, defaults and limits are in gds2palace, in the tabs of setupEM, in its script writer, in the settings check of the MCP server, and in the keyword lists of EMStudio. Nothing keeps them in line.

**Code is copied by hand.** gds2palace and gds2openEMS each have a stackup reader and a GDSII reader. They are nearly the same. A test reports when the copies drift apart, but every fix still has to be made twice.

**Errors end the program.** About 80 places in each of the two packages call `exit()`. The reason is only printed. A program that uses the library can't show it properly.

## 4. Structure

```
Programs      setupEM          model scripts        MCP server
                  \                  |                  /
                   \                 |                 /
Library  gds2sim    simulators   palace | elmer_em | elmer_thermal | openems
                    mesh         gmsh (3D FEM)                     | grid (FDTD)
                    run          local, WSL, remote: start, progress, stop
                    results      Touchstone, de-embedding, fields, temperatures
                    core         stackup, layout, ports, heat sources,
                                 settings description, project file

Old names     gds2palace, gds2openEMS: thin packages that forward to gds2sim
```

### Folders

```
gds2sim/
  core/
    stackup/        reader and writer of the XML stackup
    layout/         GDSII reader, via merging, derived layers, polygon repair
    ports.py        ports, in-plane and via
    thermal.py      heat sources, fixed temperatures, thermal map, device data
    settings.py     Setting, reading and checking of settings
    project.py      project file, analyses
    messages.py     errors, warnings and notes for the designer
  mesh/
    gmsh/           geometry, groups, mesh sizes, mesh repair, port walls
    grid/           mesh lines for FDTD
  simulators/
    palace/  elmer_em/  elmer_thermal/  openems/
  run/
  results/
  stackups/         the IHP stackup files
```

### Rules for dependencies

- A layer uses only the layers below it. `core` knows no simulator.
- `core` never imports gmsh, Qt, openEMS or scikit-rf. It must load on a machine without a display.
- No simulator imports another simulator. What two of them need goes into `mesh`, `run`, `results` or `core`.
- No part of the library imports Qt. Windows belong to setupEM.
- Solver packages are loaded when they are needed, not when gds2sim is imported. gds2palace works this way already.

A test checks these rules by reading the imports.

### What stays separate

- **setupEM**: the GUI. It has its own release cycle.
- **MCP server**: uses the library, like setupEM.
- **gds_prepare_for_EM**: prepares layouts before any simulator is chosen.
- **KLayout plug-in**: runs inside KLayout's own Python and can't import the library. The link is the project file.
- **Chiplet composer**: uses the stackup code in `core`.

## 5. Model, project and analysis

Three terms are used in the whole document.

- A **project** is what the designer works on: layout, stackup, ports, heat sources, and one or more analyses.
- An **analysis** is one simulation of the project: a simulator, its settings, and a region.
- A **model** is what a simulator gets: the layout and stackup as read, the ports or heat sources, and the checked settings.

```
project
  layout, stackup, ports, heat sources            shared
  analyses
    "em"        simulator palace          its own settings
    "thermal"   simulator elmer_thermal   its own settings
```

Most projects have one analysis, and setupEM shows them as it does today. The list is there from the start because a project file format is hard to change later.

A simulator never changes the model or the user's settings. Today it does: for a sweep that starts at 0 Hz, `create_model()` adds two frequencies to the user's own `fpoint` list.

### Project file

setupEM's settings file `.simcfg` (format 1.0) has a flat list of values, the ports, and `elmer_mode`. setupThermal has the same with thermal objects, as `.tsimcfg`.

The new format 2.0 names the simulator and holds the list of analyses. Three rules:

- Files in format 1.0, `.simcfg` and `.tsimcfg`, can always be opened. The KLayout plug-in writes them.
- Keys that gds2sim doesn't know are kept when the file is saved. Other tools store their own data there, for example the pieces of a split region.
- Paths inside the project folder are stored relative to the file, as today.

## 6. Settings

Each setting is described once, next to the simulator that uses it:

```python
Setting("amr_tol", float, default=1e-2, minimum=0, maximum=1,
        label="Target error", help="Refinement stops at this relative error.",
        group="Adaptive mesh refinement", level="advanced",
        active_if=("adaptive_mesh_iterations", ">", 0))
```

Everything else is derived from this description:

| Who | Uses it for |
|---|---|
| The library | defaults, checks, warning for an unknown name |
| setupEM | rows of the settings tab, tooltips, start values, limits |
| MCP server | check of a model script |
| User's guide | the settings tables |
| EMStudio | its list of keywords for each solver |

The description is plain data, without functions. It can be written to a JSON or CSV file.

The fields, the rules and the full list are in [settings.md](settings.md).

## 7. Simulators

### The interface

```python
class Simulator:
    name = "palace"            # in project files and scripts
    label = "AWS Palace"       # for the designer
    physics = "em"             # "em" or "thermal"
    settings = (...)           # the Setting entries
    capabilities = ...         # what it supports, see below

    def installed(self):               # can it build and run here? if not: why
    def check(self, model):            # messages, before anything is built
    def preview(self, model):          # show the geometry
    def build(self, model, folder):    # mesh and input files
    def run_plan(self, built):         # the commands that solve it
    def progress(self, line, state):   # one line of the solver's log
    def results(self, folder):         # what there is to look at
```

setupEM, the MCP server and the scripts use only these functions. They never ask for the name of the simulator to decide something.

### Why one flat class per simulator

Two things vary between the simulators, and they vary independently:

| | EM | Thermal |
|---|---|---|
| gmsh mesh | Palace, Elmer EM | Elmer thermal |
| FDTD grid | openEMS | |

Elmer thermal shares its mesh with Palace, its file format with Elmer EM, and its physics with neither. In a class tree it would need three parents. Every change to a shared parent would then have to be checked against all its children.

So shared work is done by functions in `mesh`, `run`, `results` and `core`, and the simulator calls what it needs. The base class holds only the interface and simple defaults.

### Capabilities

The limits of each simulator are data too. setupEM uses them to offer only what works, and `check()` uses them for its messages.

| Feature | Palace | Elmer EM | Elmer thermal | openEMS |
|---|---|---|---|---|
| In-plane ports and via ports | yes | yes | | yes |
| Several shapes on one port layer | yes | no | | yes |
| Port walls (calibrated ports) | yes | no | | no |
| Solve only some ports | yes | no, always all | | yes |
| Heat sources, fixed temperatures | | | yes | |
| Sheet resistors | yes | no | left out | yes |
| Dielectric loss tangent | yes | no | | no |
| FEM order | 1, 2, 3 | 1, 2 | | |
| Conductor models | 3 | 3 | always volumes | always volumes |
| Adaptive frequency sweep | yes | no | | not needed |
| Adaptive mesh refinement | yes | no | no | no |
| Open boundary | `ABC` | `ABC` | | `MUR`, `PML_8` |
| PEC and PMC boundaries | yes | yes | | yes |
| Field output | at chosen frequencies | at all solved frequencies | always | defined in the script |

The Elmer column comes from [EM model limitations with Elmer](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/doc/EM_model_limitations_Elmer.md).

### Messages

The library doesn't call `exit()`. `check()` and `build()` return messages with a level (error, warning, note), a text for the designer, and the setting or layer they belong to. setupEM can then mark the field in question.

The thin packages print these messages and stop on an error, so a script behaves as before.

## 8. Building a gmsh model

Palace and both Elmer simulators use the same steps. Today they are sections of `create_model()`:

| Step | Lines today | Result |
|---|---|---|
| 1. Read and check settings | 2126–2472 | checked settings |
| 2. Build the 3D geometry | 2474–2810 | shapes in gmsh |
| 3. Define groups | 2812–3150 | named volumes and surfaces |
| 4. Write port information | 3153–3176 | `port_information.json` |
| 5. Write the Palace file | 3179–3636 | `config.json` |
| 6. Write the Elmer files | 3640–3724 | `.sif` files |
| 7. Set the mesh sizes | 3731–4040 | size fields in gmsh |
| 8. Mesh, repair, save | 4046–4212 | `.msh` file |
| 9. Follow-up | 4213–4270 | viewer, ElmerGrid, calibration standards |

Steps 2, 3, 7 and 8 become the shared part in `mesh/gmsh`. Steps 5 and 6 go to the simulators.

### What the simulator asks for

Today the flag `elmer_thermal` stands for five different things. Each one becomes a property of the request, so the mesh code doesn't need to know the simulator:

| Property | Palace | Elmer EM | Elmer thermal |
|---|---|---|---|
| Conductors | surface, volume, or volume with skin layers | the same | volume, faces kept for viewing |
| Air box | yes | yes | no |
| Objects from marker layers | ports | ports | heat sources, fixed temperatures |
| Mesh size rule | fine at conductor edges | the same | fine at heat sources |
| Group numbers | by gmsh | volumes and surfaces counted separately | the same as Elmer EM |

The last row is there because ElmerGrid keeps group names only up to a certain number.

### What the simulator gets back

A list of groups. Each group has a number, a name, its stackup layer, and a role: dielectric, conductor, via, sheet, port, outer boundary, heat source or fixed temperature. Vias also carry their fill factor.

The simulator writes its input files from this list, the stackup and the settings. It doesn't call gmsh.

### Knots to untie

Four places connect the steps today and need care:

- **The outer boundary.** The faces on the six box sides are found inside the Palace section, and the Elmer section uses the result. This moves to step 3.
- **The viewer.** The gmsh window opens between step 7 and step 8. The shared code gets a place where the caller can show the geometry, and doesn't open windows itself.
- **Port walls.** After the device, `create_model()` calls itself for the calibration standards. In gds2sim, a build can return several models that are solved one after another.
- **Conductors with one open face.** Palace needs to know when a conductor lost its top or bottom face at the box side. This becomes a property of the group.

## 9. openEMS

openEMS is different from the other three in almost every step. That makes it the real test of the interface.

| | gmsh simulators | openEMS |
|---|---|---|
| Geometry and mesh | gmsh | boxes and polygons on a grid, made with CSXCAD |
| Runs | one for all ports | one for each port |
| End of a run | all frequencies solved | energy decayed, or results converged |
| S-parameters | from the solver's tables | calculated from voltages and currents over time |

**Building.** `build()` writes one model file for each port. With openEMS 0.37 and newer, gds2openEMS already writes a complete file that the openEMS program can run.

**Running.** The run plan is one Python command. It runs the ports one after another, watches for convergence (resonance estimation), and writes the Touchstone file. It is a separate process, so setupEM can show its log and stop it, like Palace.

**Installation.** The Python modules of openEMS are not on PyPI. They are often installed in another Python environment than setupEM. So `installed()` must be able to look in a Python environment that the user chose in the preferences.

**Old scripts.** Many openEMS scripts create the openEMS object themselves and pass it to `setupSimulation()` and `runSimulation()`. The thin package keeps these functions.

## 10. Running

setupEM and the MCP server each have their own code to start Palace, follow its log and measure its memory. The MCP server also knows remote servers. Both move to `run`.

A **run plan** is a list of steps. Each step has a command, a folder, the programs it needs, and the files it makes.

A **target** is where the plan runs: this computer, WSL, or a server over ssh. Targets are defined in a file by the user, as in the MCP server today. A program can only choose from this list.

`run` starts the steps, passes the log on, and stops them on request. It knows no simulator. The simulator's `progress()` turns log lines into a common form: the phase, how much is done, unknowns, memory, and warnings such as "solver did not converge".

## 11. Results

`results()` returns a list of what was found in the folder, with a type for each entry:

- S-parameters, raw and de-embedded
- fields, at which frequencies
- temperatures, also as a table per device
- heat flow through the fixed temperatures

setupEM opens the matching viewer for the type. The viewers stay in setupEM. Reading and converting the files is done in `results`.

`port_information.json` is written by both packages today, and stays the link between a model and its result files.

## 12. setupEM

setupEM becomes one program for EM and thermal. `setupThermal` stays as a command. It opens the same window with Elmer thermal selected.

| Part | In the new setupEM |
|---|---|
| Files tab | as today, shared |
| Frequencies tab | shown for EM |
| Ports tab, Thermal tab | ports for EM, heat sources for thermal |
| Mesh tab | generated from the settings description |
| Create Model tab | one version, uses run plan and progress |
| Code tab | as today |
| Preferences | start values generated from the settings description |
| Stackup Editor, layout preview, viewers | as today |

### The generated settings tab

The description gives each setting a group, a level and a label. The tab shows the groups as boxes. Settings with the level "advanced" appear with "Show advanced settings".

Some settings need more than a text field. They name a special editor, and setupEM has a window for it:

- box sides: `boundary`, `margin` and `air_around` per side
- mesh size per layer: `refined_cellsize_override`
- port walls: `reference_plane_shift`, `port_wall_extension`

A setting with an editor that setupEM doesn't know is shown as text. So a new simulator always works, and can get a nicer window later.

### Changing the simulator

Layout, stackup, ports and frequencies are shared and stay. Mesh and solver settings belong to the simulator. The same mesh size doesn't give the same accuracy in Palace and openEMS, so copying it would mislead. setupEM remembers the settings of each simulator while the project is open.

### Model scripts

setupEM still writes a model script and can edit an existing script in place. The script writer uses the settings description instead of its own lists of names. At first, the scripts look exactly as they do today.

## 13. Electro-thermal analysis

The resistance of a metal line rises with temperature. A thermal analysis gives the temperature, and the EM analysis after it uses the matching conductivity.

In a project this is a link between two analyses:

```
analyses
  "thermal"   simulator elmer_thermal
  "em"        simulator palace          temperature from "thermal"
```

There are two ways to hand the temperature over:

- **Average per conductor piece.** Each piece of metal gets one temperature, and the pieces are grouped by conductivity. The code does the same for the fill factor of vias today. This works for every EM simulator.
- **Temperature field.** The solver reads the temperature at every point. This is more exact inside large pieces, but only possible where the solver supports it, for example in Elmer.

The average per piece comes first, because it doesn't depend on the solver.

What gds2sim needs for this, and should have from the start:

- a list of analyses in the project file
- results that can be read by another analysis
- a conductivity per group, not only per layer

What is missing is data. The change of conductivity with temperature has no source yet for silicon, vias and resistors.

## 14. Adding a simulator

A new simulator is one folder in `simulators` with:

1. the settings description
2. the capabilities
3. `build()`, using `mesh` where it fits
4. the run plan and the reader for the log
5. the reader for the results
6. a small test model with stored results, for "check solver installation"
7. a page in the user's guide about its limits

It is registered in one list in `simulators/__init__.py`. Nothing in setupEM or the MCP server changes. If something has to change there, the interface has a gap, and the gap is fixed instead.

The interface doesn't assume a 3D mesh. A solver for 2D cross-sections or a method-of-moments solver would add its own part to `mesh`.

## 15. Open questions

1. **Next simulator.** Is there a candidate? A 2D or method-of-moments solver would be a good check of the interface on paper, before it is programmed.
2. **Repositories.** What happens to the GitHub repositories of gds2palace and gds2openEMS, with their examples, guides, issues and DOIs? Proposal: they stay the home of examples and guides until openEMS has moved, and we decide then.
3. **MCP server.** Does `gds2palace_mcp` get a new name when it supports all simulators?
4. **Stackup Editor.** gds2openEMS ships its own copy. Is it enough to have it in setupEM only?
5. **openEMS in setupEM.** Is a separate Python environment for openEMS acceptable for users, or is one common installation needed?
6. **EMStudio.** Would the maintainer take generated keyword lists? EMStudio also installs gds2palace by name, so the thin package matters there.
