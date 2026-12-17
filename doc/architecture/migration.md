# Migration

Status: design draft, 17 December 2026. Part of the [gds2sim architecture](README.md).

This document describes the way from today's packages to gds2sim. Each step can be released on its own. Each step is useful even if the next one never comes.

## 1. Overview

| Step | What | Where | Main benefit |
|---|---|---|---|
| 1 | Describe the settings once | gds2palace, setupEM, MCP server | settings stay in line everywhere |
| 2 | Split `create_model()` | gds2palace | code that can be read and tested in parts |
| 3 | Simulator classes for Palace and Elmer | gds2palace | one interface for all programs |
| 4 | Move the code to gds2sim | gds2sim, gds2palace becomes thin | one home for the code |
| 5 | Bring in openEMS | gds2sim, gds2openEMS becomes thin | no more copies by hand |
| 6 | One setupEM | setupEM | new simulators without GUI work |
| 7 | Electro-thermal analysis | gds2sim, setupEM | new feature |

**Why steps 1 to 3 are done in gds2palace.** The tests with stored results are there. A change of the structure and a move to another repository at the same time would make it hard to find the cause of a difference.

**Why openEMS comes before the new setupEM.** It is the simulator that is least like the others. If setupEM is built first, it will fit gmsh simulators only.

## 2. What must keep working

### Model scripts

| Script | Must work |
|---|---|
| gds2palace | `from gds2palace import *` with `stackup_reader`, `gds_reader`, `simulation_setup`, `utilities`, `calibration` and the `util_...` modules |
| | `create_palace()`, `create_elmer()`, `create_elmer_thermal()` and `create_model()` with a `settings` dictionary |
| | `create_run_script()`, `create_elmer_run_script()` |
| gds2openEMS | `from gds2openEMS import *` |
| | `setupSimulation()` and `runSimulation()`, with a `settings` dictionary and with single parameters |
| | `runOpenEMS()` |
| | functions of `util_meshlines`, which scripts pass as settings |
| | `calculate_Sij()` and `write_snp()` |

Scripts with their own copy of the `modules` folder don't use the package and are not affected.

### Programs and files

| User | Uses |
|---|---|
| setupEM | the modules above, also `util_calibration`, `util_thermal_map`, `util_thermal_devices` |
| MCP server | reader, ports, `create_model()` through scripts |
| Chiplet composer | `stackup_reader`, `utilities`, `util_thermal_map` |
| EMStudio | scripts made from templates, package names `gds2palace` and `gds2openEMS` |
| KLayout plug-in | no import, but files: settings file, thermal map, stackup |
| Command line | `python -m gds2palace.scripts...`, `python -m gds2palace.util_thermal_map`, `convert2settings` |
| Data in the package | stackups, test models, device data, guide for AI agents |

Some programs also use names that start with an underscore, for example `_parse_schema_version` in setupEM and the chiplet composer. These are replaced by public names before step 4.

### Thin packages

After the move, `gds2palace` contains only imports from gds2sim and the functions above. It needs a minimum version of gds2sim and no maximum. So it needs a new release only when its own list of names changes.

`gds2palace.__version__` stays, because scripts and programs read it.

## 3. The steps

### Step 1: describe the settings once

1. Add the `Setting` class and the descriptions for Palace, Elmer EM and Elmer thermal to gds2palace, from the list in [settings.md](settings.md).
2. Add a test that compares the descriptions with the settings the code reads.
3. Let `create_model()` read its settings through the description. The many single checks at its beginning go away.
4. Let setupEM take start values, limits, choices and tooltips from there. The tabs stay as they are. The constants that tell setupEM what the installed gds2palace supports, for example `CONDUCTOR_MODELS`, are no longer needed.
5. Let the MCP server use it. Today it searches the source code of gds2palace for settings.
6. Generate the settings tables of the user's guide, and the lists for EMStudio.

The openEMS description is written in step 5. Otherwise the `Setting` class would be one more file to copy by hand.

**Done when:** the tests with stored results pass unchanged, setupEM writes the same scripts as before, and a mistyped setting gives a warning.

### Step 2: split `create_model()`

Cut the function along the steps in [section 8 of the architecture](README.md#8-building-a-gmsh-model). One cut per commit, in this order:

1. Writing the Palace file. It becomes a function like the one that Elmer already has.
2. Finding the outer boundary, which moves from the Palace part to the groups.
3. Mesh sizes.
4. Meshing, repair and saving.
5. Geometry and groups.
6. The flag `elmer_thermal`, replaced by single properties.

The order of the calls to gmsh must not change. gmsh can give another mesh for the same geometry when the order is different.

**Done when:** the tests with stored results pass after every commit, without new stored results.

### Step 3: simulator classes

1. Add the `Simulator` class and the list of simulators.
2. Add Palace, Elmer EM and Elmer thermal with `check()`, `build()`, `run_plan()` and `results()`.
3. Turn `create_palace()` and the others into short functions that call them.
4. Replace `exit()` by messages. The old functions print them and stop.

**Done when:** a short test builds one model with each simulator through the interface, and all examples run unchanged.

### Step 4: move to gds2sim

1. Move the code with its Git history to this repository, in the folders of [section 4 of the architecture](README.md#4-structure).
2. Add the test for the rules about imports.
3. Turn gds2palace into the thin package. Run all its examples and tests against it.
4. Change setupEM, the MCP server and the composer to import gds2sim.
5. Move the code that starts Palace and follows its log from setupEM and the MCP server to `run`.

**Done when:** old scripts run with the thin package in a new Python environment, and setupEM no longer imports gds2palace.

### Step 5: bring in openEMS

Before: the unified stackup ([gds2palace issue 152](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/issues/152)). Today the openEMS stackups differ in the MIM capacitor, in the type of the layer `LBE`, and in the thermal data that openEMS doesn't need.

1. Merge the two GDSII readers. The one of gds2palace also repairs polygons for gmsh, and the one of gds2openEMS marks vias. Check whether the repair changes openEMS models.
2. Move the mesh lines to `mesh/grid`, and the rest to `simulators/openems`.
3. Write the settings description and the capabilities.
4. Add the run command that solves all ports.
5. Turn gds2openEMS into the thin package.

**Done when:** the openEMS examples give the same model files as before, and the test for copies by hand has no stackup reader and no GDSII reader left to compare.

### Step 6: one setupEM

1. Replace the questions "Palace or Elmer?" by the simulator.
2. Generate the settings tab. Compare it with today's tab for each simulator.
3. Use run plan, progress and results of the library in the Create Model tab.
4. Merge setupThermal. Its settings files open in setupEM.
5. Add the project file format 2.0.
6. Add openEMS to the list of simulators.

**Done when:** adding openEMS in the last point needed no change in the code of setupEM. This is the test of the whole design.

### Step 7: electro-thermal analysis

1. Try it with a script first: one line with a temperature gradient, thermal and EM for the same region.
2. Find sources for the missing data: conductivity over temperature for silicon, vias and resistors.
3. Add the link between analyses to the library, then to setupEM.

**Done when:** the result agrees with an independent calculation for the simple line.

## 4. Risks

**Work in parallel.** gds2palace and setupEM get new versions often. Steps 2 and 4 touch most of the code, so other branches would conflict. These two steps start when no pull request is open, and other changes wait until they are merged.

**Different meshes.** A small change in the geometry code can change the mesh and so the results slightly. The stored results show it. If a difference can't be avoided, it is explained and checked with a simulation, not just accepted.

**Two homes during the move.** Between steps 4 and 5, the stackup reader is in gds2sim and in gds2openEMS. The test for copies must compare the new pair until step 5 is done.

**Many releases at once.** Step 4 changes gds2sim, gds2palace, setupEM, the MCP server and the composer. The order on PyPI is: gds2sim, gds2palace, then the others.

**The name on PyPI.** gds2sim was free on 17 December 2026. Only a first upload reserves it.
