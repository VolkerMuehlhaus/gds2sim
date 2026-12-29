# Migration

Status, 22 December 2026: steps 1 to 6 are done. Step 7 (electro-thermal simulation) is not started. For step 8 (release), test versions are on PyPI. The text of each step describes the state at the time it was done; for how things are today, see the architecture document. Part of the [gds2sim architecture](README.md).

This document describes the steps from the copy of gds2palace to the structure of gds2sim, and how the released packages go on in the meantime.

## 1. Separate development

All steps are done in this repository. The released packages gds2palace, gds2openEMS, setupEM and gds2palace_mcp are not changed for gds2sim. They get their normal fixes and releases.

| | Released packages | Next generation |
|---|---|---|
| Library | gds2palace, gds2openEMS | gds2sim |
| GUI | setupEM, setupThermal | setupSim |
| Repositories | their own, unchanged | this one |
| Python environment | as today | its own |
| For | real work | test versions, to try |

### Trying old scripts and programs

gds2sim has another package name, so a script that says `from gds2palace import *` would not find it. The folder `compat/gds2palace` holds a stand-in: a small package with the name gds2palace that gives the modules of gds2sim. It is installed only in the environment of gds2sim, and is never uploaded to PyPI.

So the same script runs with both: in the normal environment with gds2palace, in the other one with gds2sim. The results can be compared directly.

`compat/gds2openEMS` is the same for openEMS model scripts and the name gds2openEMS.

### Fixes in gds2palace

gds2palace will get new versions while gds2sim is developed. A tool brings them over:

1. `tools/update_from_gds2palace.py` takes the new commits of gds2palace and puts them on the branch `from-gds2palace`, with the folders of this repository.
2. `git merge from-gds2palace` merges them.

A problem that is in both is fixed in gds2palace first, and comes over this way.

gds2openEMS has the same: `tools/update_from_gds2openems.py` and the branch `from-gds2openems`. Its modules arrive in `simulators/openems`.

**The limit of this method.** It works well as long as the files look similar. Since step 2, `create_model()` is split into parts. A fix inside this function can give a merge conflict and must be carried over by hand.

Step 4 moved the files. Git follows a moved file, so a fix in the GDSII reader still arrives by itself, in the new place. `util_simulation_setup.py` is merged into `mesh/gmsh/build.py`, which has most of its text. A fix in a part that moved to another file (ports, heat sources, the files of a solver) gives a conflict there, and is carried over by hand. This was tried with the Elmer preview fix and with made-up changes in each part.

## 2. Overview

| Step | What | State | Main benefit |
|---|---|---|---|
| 1 | Describe the settings once | done, for all four simulators | settings stay in line everywhere |
| 1b | Stackup package simstackup | done, test version on PyPI | other groups can use the stackup files |
| 2 | Split `create_model()` | done | code that can be read and tested in parts |
| 3 | Simulator classes for Palace and Elmer | done | one interface for all programs |
| 4 | New folders, `run` and `results` | done | the structure of the architecture document |
| 5 | Bring in openEMS | done | no more copies by hand |
| 6 | setupSim | done: one program for all four simulators, with generated settings and Start Simulation through the library | new simulators without GUI work |
| 7 | Electro-thermal simulation | not started | new feature |
| 8 | Release | test versions on PyPI | gds2sim for all users |

**Why openEMS comes before setupSim.** It is the simulator that is least like the others. If setupSim is built first, it will fit gmsh simulators only.

## 3. What must keep working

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

### How it is checked

- The tests of gds2palace run unchanged with gds2sim, also those that compare complete models with stored results.
- The tests of today's setupEM run with gds2sim.

Both use the stand-in, so they also check the stand-in. The commands are in [CLAUDE.md](../../CLAUDE.md).

## 4. The steps

### Step 1: describe the settings once

1. Done: the `Setting` class and the descriptions for Palace, Elmer EM and Elmer thermal, in `util_settings.py` (since step 4: `core/settings.py`).
2. Done: a test that compares the descriptions with the settings the code reads.
3. Done: `create_model()` reads its settings through the description. The many single checks at its beginning are gone.
4. Done: other programs, such as EMStudio, can read the description as JSON, see [gds2sim for other tools](../FOR_OTHER_TOOLS.md). EMStudio doesn't use it yet: this needs its maintainer.
5. Open: generate the settings tables of a user's guide.

The openEMS description came with step 5. setupSim makes its input fields from the description since step 6.

### Step 1b: stackup package simstackup

1. Done: new repository with the Apache 2.0 license. The reader comes from gds2palace, the writer from setupEM, both with their history. All their commits are by Volker Mühlhaus and Claude.
2. Done: replace `exit()` by exceptions. Give public names to the functions that other programs use with an underscore today.
3. Done: copy the description of the format and its example files there, with tests that read each example.
4. Done: gds2sim uses the package. Its `stackup_reader` stays as a name that forwards to it, prints the error and stops, so that old scripts behave as before.

**Fixes in the meantime:** a change of the reader in gds2palace must then be carried over to the package by hand. This is rare, and the format only changes with both.

**Done when:** every stackup file of gds2palace gives the same materials, dielectrics and metals with both readers (checked by a test in simstackup), and old scripts run with gds2sim on top of it.

### Step 2: split `create_model()`

Done. `create_model()` had 2150 lines and now has less than 100: it calls one function for each step in [section 8 of the architecture](README.md#8-building-a-gmsh-model).

1. Reading and checking the settings.
2. Finding the outer boundary, which moved from the Palace part to the groups.
3. Writing the Palace file.
4. Mesh sizes.
5. Meshing, repair and saving.
6. Geometry, groups and the Elmer files.
7. The flag `elmer_thermal`, replaced by the single properties of a `MeshRequest`.

The order of the calls to gmsh did not change, because gmsh can give another mesh for the same geometry when the order is different. This was checked for 261 small models: the same calls to gmsh and the same files before and after.

All functions stayed in `util_simulation_setup.py`, in the old order and mostly with the old text, so that fixes from gds2palace can be merged. Step 4 moved them to their own files.

### Step 3: simulator classes

Done. The interface is in `simulators/base.py`, see [section 7 of the architecture](README.md#7-simulators).

1. The `Simulator` class and the list of simulators, in the package `simulators`. It loads without gmsh.
2. Palace, Elmer EM and Elmer thermal with `read()`, `check()`, `build()`, `run_plan()` and `results()`.
3. `create_model()` takes the simulator from the settings and builds through it. `create_palace()` and the others call it as before.
4. The 22 places that ended the program inside `create_model()` raise `ModelError` with a message. `create_model()` prints it and stops, with the same exit code as before.

Checked as in step 2, with 261 small models: 258 have the same calls to gmsh and the same files. The other three are Elmer models with a sheet resistor or a port of several shapes. They now stop before the geometry is built, because `check()` finds this from the layout.

**Left for step 4**, where the files move, and done there:

- Warnings and notes were still printed. Only errors were messages.
- The port classes and the GDSII reader still ended the program on an error.
- Reading a model with port walls changed the layout that the script had read: the port gaps were cut into it.
- `run_plan()` and `results()` only described: nothing ran a plan, and nothing read the result files.

### Step 4: new folders, `run` and `results`

1. Done: the files are in the folders of [section 4 of the architecture](README.md#4-structure). The old module names lead to the new places, with a table that is now in `scripting/old_names.py`.
2. Done: `util_simulation_setup.py` is split. Ports and heat sources are in `core`, the gmsh model in `mesh/gmsh/build.py`, the files of each solver in the folder of its simulator, and what a model script calls in `scripting`.
3. Done: the test for the rules about imports, `tests/test_import_rules.py`.
4. Done: `run` starts a run plan on this computer, in WSL or on a server, follows its log, measures the memory and stops it. `progress()` of the simulators reads the log lines. See [section 10 of the architecture](README.md#10-running), also for what is not there yet. Tried with a small line model: Elmer thermal and Elmer EM on Windows, Palace in WSL and on a server.
5. Done: `results` reads the result files. `results()` of a simulator returns entries with `read()`: S-parameters, fields, run summary, temperatures, device temperatures, heat flow. See [section 11 of the architecture](README.md#11-results), also for what is not there yet. Compared with the code of today on the examples of gds2palace: 845 Touchstone files give the same values as scikit-rf, and 144 Palace runs, 14 of them with mesh refinement, the same numbers as `palace_summary.py`.
6. Done: what step 3 left.
   - Warnings and notes are messages: `model.messages` and `built.messages`. They are still printed, with the same lines, so scripts show them as before.
   - The port classes in `core` raise `ModelError`. A model script gets port classes from `scripting` that print the message and stop.
   - The GDSII reader has `read_layout()`, which raises `ModelError`. `read_gds()` calls it, prints the message and stops. The reader stays one module under its old name, because programs and tests replace functions in it.
   - `read()` works on copies of layout and ports where it changes them, at port walls. The same settings can be read again. `create_model()` still changes the layout of the script, as in gds2palace: the tests of gds2palace compare the model with it.

Where the old modules are now:

| gds2palace | gds2sim |
|---|---|
| `util_simulation_setup.py` | `mesh/gmsh/build.py`, and parts in `core/ports.py`, `core/thermal/objects.py`, `simulators/palace/config.py`, `simulators/elmer_em/files.py`, `simulators/elmer_thermal/files.py`, `scripting/util_simulation_setup.py` |
| `util_gds_reader.py` | `core/layout/gds_reader.py` |
| `util_utilities.py` | `core/utilities.py` |
| `util_calibration.py` | `core/port_walls.py` (until 2026-12-20 `mesh/gmsh/port_walls.py`) |
| `util_mesh_repair.py` | `mesh/gmsh/repair.py` |
| `util_elmer.py` | `simulators/elmer_files.py` |
| `util_thermal_map.py`, `util_thermal_devices.py` | `core/thermal/map.py`, `core/thermal/devices.py` |
| `util_stackup_reader.py` | the same, forwards to simstackup |

Checked with the 261 small models of step 2: all have the same calls to gmsh and the same files as before the files were moved.

The MCP server finds the settings that gds2palace reads by looking through the source files in its folder. It doesn't look into the new folders, so the stand-in has a file with these names, written by `tools/update_stand_in.py`. A test fails when it is out of date.

**Done when:** old scripts still run with the stand-in.

### Step 5: bring in openEMS

1. Done: the code of gds2openEMS 0.10.0 is in `simulators/openems`, with its history. `tools/update_from_gds2openems.py` brings over new commits, on the branch `from-gds2openems`. The openEMS stackups were in a folder of their own here, apart from the ones for Palace. Since there is one file for all (below), both kinds are in `XML_stackups/legacy`. Not copied: the Stackup Editor (setupSim gets one, step 6), the tests, the examples and the guide.
2. Done: one GDSII reader and one stackup reader for all simulators.
   - The GDSII reader of gds2openEMS was a hand copy of the one of gds2palace, with a via mark on polygons (`is_via`, which no model reads) and without the repair of polygons for gmsh. The reader in `core/layout` now has the via mark, and the repair is a parameter of `read_layout()`, `repair_for_gmsh`. `simulators/openems/util_gds_reader.py` is a small module that gives openEMS scripts the same reader with the repair off.
   - The repair does change openEMS models: with it, 8 of the 36 example scripts have other polygons and other mesh lines (for example 2172 thousand cells in place of 2173 thousand in `run_line_GSG_complex.py`). openEMS doesn't need valid polygons the way gmsh does, so it stays off there. Whether a simulator wants the repair will be one of its capabilities (item 4).
   - The stackup reader of gds2openEMS, also a hand copy, is gone: `gds2openEMS.util_stackup_reader` is `gds2sim.util_stackup_reader`, which forwards to simstackup, as for gds2palace.
3. Done: the mesh lines are in `mesh/grid/meshlines.py` (was `util_meshlines.py`), unchanged. The module needs only numpy, and gets the grid of CSXCAD from its caller. The rest stays in `simulators/openems`.
4. Done: the settings description, the capabilities and the simulator class.
   - openEMS is in the list of simulators, and its settings are in `core/settings.py`, with the names and defaults of gds2openEMS. Capitals in the name of a setting don't count, as in gds2openEMS, and now for all simulators.
   - The class `OpenEMS` reads and checks a model without openEMS installed, and builds it with `setupSimulation()` of gds2openEMS: one model file for each port. Loading the list of simulators doesn't load the Python modules of openEMS.
   - For this, the code of gds2openEMS got three changes. Warnings and notes are printed with `tell()`, so that programs get them. A model that can't be built raises `ModelError`. The functions that scripts call are marked (`_for_scripts`), and end the script with the message as before.
   - The ports of the other simulators work too: the class makes port objects of gds2openEMS from them.
   - Not yet: the results of field dumps, and `installed()` for another Python environment.
5. Done: the run command that solves all ports, with the run plan and the progress of a run.
   - `python -m gds2sim.simulators.openems.run <folder>` loads the model file of each port, runs openEMS on it and writes the Touchstone file, with the functions that `runSimulation()` uses: resonance estimation, reuse of results, the same files in the folders of the ports. `build()` writes what the command needs besides the model files into `openems_run.json`.
   - The run plan of the class is this one command. It runs on this computer only, since openEMS runs inside Python. `gds2sim.run` refuses another target for such a plan and measures the memory of the step.
   - Checked with the small line of the tests (two via ports, one of them with two elements and in the direction -z): the S-parameters of the command are the ones that the functions of a script calculate from the same port signals. A second run solves nothing again. With resonance estimation on, the signals are extended as in a script, and a model that was loaded from its file can be stopped early.
   - A script runs the model in memory, the command runs the model file, in which coordinates have 7 digits. For the line this moves the current probe of a port into the next cell: port currents differ by about 0.1 %, S-parameters by up to 0.002. See "A model file is not exactly the model in memory" in section 9 of the [design](README.md).
   - Not yet: a run on a server or in WSL. It needs openEMS as a program there, started with the model files (openEMS 0.37 and newer), and the S-parameters calculated here afterwards.
6. Done: the stand-in for the name gds2openEMS, `compat/gds2openEMS`. A module that moves gets an entry in the table of `scripting/old_names.py`.

One check still leaves a file of `simulators/openems` out: that no part of the library imports Qt. The file is the window of `convert2settings`. **Open:** it was planned to move it to setupSim in step 6, which was not done.

How the state of today was checked, with gds2openEMS 0.10.0 and gds2sim side by side:

- The 169 tests of gds2openEMS pass on top of gds2sim.
- All example scripts of gds2openEMS that use the package (`workflow` and `more_examples`, 34 scripts) were run up to the model files, without viewer and solver: the same 62 model files and 34 port lists, byte for byte, and the same printed lines.

Both were repeated after items 2, 3 and 4, with the same result, and the tests again after item 5, which changed nothing in the code of gds2openEMS. After item 4, a model built by the class was also compared with the one of the script functions: the same files, except for the colours that CSXCAD gives the materials at random.

**Done when:** the openEMS examples give the same model files as with gds2openEMS.

#### The unified stackup

Done on 21 December 2026: one stackup file for all simulators ([gds2palace issue 152](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/issues/152)). The files are in [`XML_stackups`](../../src/gds2sim/XML_stackups/README.md), with a description of what is in them. This section is how they came about.

Before, the openEMS stackups differed from the ones for Palace in the MIM capacitor, in the type of the layer `LBE`, in two heights (TopVia1 0.850 and 0.8503, SiO2 15.730 and 15.7303) and in the thermal data that openEMS doesn't need.

Tried on 2026-12-18 with a trial file: `SG13G2_FEM_300um.xml` with its thermal data and heat layers, and the MIM capacitor of the candidate from the MIM study (`more_examples/accurate_MIM_modelling/SG13G2_FDTD_modified.xml` in gds2palace):

- the dielectric as a layer `MIM_DK` of 100 nm above Metal5, material `MIM_equiv` with permittivity 16.87
- the plate `MIM` as a resistive sheet on top of it, 13.36 ohm per square
- `Vmim` from the sheet up to TopMetal1: 0.7503, because TopVia1 is 0.8503 in this file

| Simulator | The MIM capacitor `rfcmim` with the trial file |
|---|---|
| Palace | builds, with `surface` and with `solve_inside` |
| openEMS | builds. The same model as with the candidate, except for 0.3 nm in the heights above Metal5 |
| Elmer EM | stopped at the time of this check, because Elmer models had no sheet layers. They have them now (gds2palace 0.17.1), not tried with this layout yet |
| Elmer thermal | stops: the material `MIM_equiv` has no thermal conductivity. Builds when it has one. The plate is a sheet and has no volume |

`LBE` as `dielectric`, as in the Palace file, works in openEMS: the air volume is the same as with `via`. The mesh lines around it differ, and a trial model with an LBE shape has 720 thousand cells in place of 615 thousand.

Decided by the user on 2026-12-21, and done in gds2sim (in `src/gds2sim/XML_stackups/` and `gui/src/setupsim/data`):

1. The files `SG13G2_FEM_FDTD_300um.xml`, `SG13G2_FEM_FDTD_300um_passicut.xml` and `SG13G2_FEM_FDTD_300um_passi3D.xml`; no 200 µm file. The FEM and FDTD files are in the subfolder `legacy`. The other technologies (IntM4TM2, CMOS5L) followed the same day, see below.
2. Heights as in the PDK (`ihp-sg13g2/libs.tech/parasitics/itf/sg13g2_typ.itf`), rounded: SiO2 15.73, TopVia1 0.85, Vmim 0.75, no more 0.0003. All metal, via and oxide heights match the ITF file.
3. SiO2 thermal conductivity 1.1 W/(m K) as the variable `k_SiO2` (Kleiner, Kühn, Weber 1996, doi:10.1109/16.535354), and `MIM_equiv` `=k_SiO2*100/24.3` (4.527 W/(m K)): the thermal resistance of the 24.3 nm SiO2 between Metal5 and the plate in the FEM file.
4. `LBE` as `dielectric`.
5. Field oxide only under the resistors, as in `SG13G2_FEM_200um_localFOX.xml` of thermal_simulation_IHP (`testcases/resistors/Rth_vs_PDK_localFOX`): `FOX_below_RES`, εr 3.95, 1.4 W/(m K), on the derived layer 315 (the resistor layers grown by 2 µm). The resistor example builds with it in all four simulators; the rfcmim capacitor, which has no resistors, gives the same openEMS and Palace files as without it.

The rfcmim capacitor builds with all three files in Palace (`surface` and `solve_inside`), Elmer EM, Elmer thermal and openEMS, with meshes within about 1 % of the FEM file.

The same for the other technologies, built on 2026-12-21: `SG13CMOS5L_FEM_FDTD_300um.xml` (from `SG13CMOS5L_300um.xml`: `k_SiO2` and the field oxide under the resistors; no MIM capacitor) and `IntM4TM2_FEM_FDTD_300um.xml` (from `IntM4TM2_FEM_300um.xml`: the MIM capacitor and TopVia1 0.85 as in SG13G2, the source of `k_SiO2`; no resistors of the front end; the thin film resistor as a resistive sheet of 25 ohm per square, 1/(5e5 S/m × 80 nm), at the bottom of the former 80 nm volume, with `VTFR` from Metal5 down to it). The heights of both match their ITF files (`sg13cmos5l_typ.itf` of the IHP Open PDK, `intm4tm2_typ.itf` of IHP-GmbH/OpenIntM4TM2). Built in all four simulators: the resistor example with SG13CMOS5L, the rfcmim capacitor with IntM4TM2 (Palace without port walls: the test layout has its ground on Metal1). Meshes against the FEM files: SG13CMOS5L 2512 against 2336 nodes (the field oxide), IntM4TM2 9274 against 9460; openEMS SG13CMOS5L 26,520 against 22,620 cells of the FDTD file. Still to do: gds2palace, gds2openEMS (issue 152) and the IHP repositories, after the files are proven.

The thin film resistor as a sheet, checked with Elmer EM at 1 GHz (cell `TFR_lay` of gds2palace, 20 µm long and 100 µm wide, ports from Metal4 to Metal5): the series branch of the Y parameters has 5.23 Ω with the sheet, where 25 Ω/sq gives 5.0 Ω plus vias and contacts. The 80 nm volume of `IntM4TM2_FEM_300um.xml` gives 0.43 Ω in the same model, far too low. The cause was not looked for; the skin depth at 1 GHz is about 22 µm for 5e5 S/m.

At the bottom of the stack, the stackup has the heights of the ITF file too. In the ITF file a conductor sits at the bottom of the dielectric listed above it, so `Activ` is in `fox`, on top of the `Trench` layer. What differs is below Activ (ITF: 0.4 µm Trench, εr 8.85; stackup: EPI silicon) and the permittivity beside Activ and poly (ITF: fox 3.95 and 50 nm nitride 6.5; stackup: fox 3.95 only under the resistors, grown by 2 µm, and SiO2 4.1 elsewhere, no nitride).

![The bottom of the stack: ITF file and unified stackup, to scale in height](unified_stackup/activ_itf_vs_stackup.png)

### Step 6: setupSim

1. Done: setupEM and setupThermal are in `gui/` with their history, as the package setupsim with the command `setupSim`.
   - `tools/update_from_setupem.py` brings over new commits of setupEM, on the branch `from-setupem`: the repository of setupEM in the folder `gui/`, its package in `gui/src/setupsim`. The copy is setupEM 0.26.0 (c8184e4, main of 2026-12-14).
   - Changed for the new name, in as few lines as possible, so that fixes of setupEM still merge: the name of the package where it is imported, the package definition, the window titles, the version window (no look-up on PyPI, no advice to upgrade gds2palace), and the place of the stored preferences and recent files (`muehlhaus.com-setupSim`).
   - The commands are `setupSim`, `setupSimStackupEditor`, `setupSimResultViewer` and `setupSimFieldViewer`, so that none of them replaces a command of setupEM. The thermal program was a program of its own until item 5.
   - Not changed: the name `setupEM` or `setupThermal` that a settings file (`.simcfg`, `.tsimcfg`) says it is for. The KLayout plug-in writes these files, and setupSim reads them. The new file format came with item 6. The texts of windows and messages also still say setupEM in many places; they are changed with the parts that are rewritten.
   - setupSim imports gds2sim (since 2026-12-19; before, it used the stand-in for gds2palace). A script that says gds2palace or gds2openEMS gets gds2sim in the processes that setupSim starts (`old_names.redirect()`), also when the real package is installed. So setupSim runs without the stand-ins.
   - The tests of setupEM run in `gui/tests`: 468 pass. Four test files don't load, because setupEM 0.26.0 names stackup files that gds2palace 0.17.0 renamed. The new names came with setupEM 0.27.0 on 2026-12-19, and all files load since then.
   - Found by these tests: the port class for scripts hid its parameter names, so "Import from model script" of setupEM lost the ports on top of gds2sim. Fixed in gds2sim.
2. Done: the questions "Palace or Elmer?" are replaced by the simulator. The Create Model tab followed with item 4.
   - The window has one simulator of gds2sim, `window.simulator`, set with `set_simulator(name)`. The Simulator menu is made from the list of simulators that setupSim offers, with their labels.
   - The tabs ask the simulator, not its name: port walls, the order of the elements, adaptive mesh refinement and the kind of field output are capabilities; the number of Elmer processes is shown when the simulator has that setting. The script writer asks the same way, and takes the folder of the models and the function that builds a model from the simulator (new in the library: `model_folder`, `script_function`).
   - What is a choice of setupSim, not a property of a simulator, is in two tables in `simulator_choice.py`: which simulators are offered, and which settings are held back (the conductor model for Elmer EM, as in setupEM).
   - The scripts are the same as before, character by character: the old and the new script writer were compared for 64,800 combinations of settings, simulator, export form and library version.
   - Kept from setupEM, so that its fixes and tests still merge: `setPalaceMode()`, `setElmerMode()`, `PalaceMode`, `ElmerMode` and the two menu entries by name, each one line on top of `set_simulator()`; the option `--elmer` next to the new `--simulator`; and the flag `elmer_mode` in settings files, until the format 2.0. A test lists where these names may still be used.
   - Not done with this item, on purpose: the Create Model tab (which solver to start, where the results are). Item 4 replaced that code by the run plan, so it was not rewritten twice. The start lines of an exported script (`run_sim`, `run_elmer`) are a small table per simulator in the script writer; where they belong is decided with item 7.
   - Seen by the designer: the menu entries are now "AWS Palace" and "Elmer EM" (were "Palace FEM" and "Elmer FEM"), the names that the library has.
3. Done for the EM window: the mesh and solver rows of the Mesh tab are generated. Compared with the tab of setupEM for Palace and Elmer EM.
   - `settings_form.py` makes a form from the description of the settings: one box per group, one row per setting, with label, unit, tool tip, list of choices and limits from the description. It names no setting. The Mesh tab shows the form for the simulator of the window and makes it again when the simulator changes.
   - Kept as they are, with their own fields and windows: the box sides (boundary, dielectric oversize and air per side) and the mesh size of single layers. The tab adds two things to generated rows: the button for the mesh size of single layers, and the memory note at the AMR maximum DOF.
   - New in the description, for the form: the texts of choices (`choice_labels`: "recommended (N=2)", "Surface impedance (fastest)"), the conductor model as the first mesh setting, the AMR maximum DOF as a whole number, and that Elmer EM uses the iterative solver only with order 2.
   - Compared with setupEM's tab, the old and the new tab were given the same 30 sets of values (Palace and Elmer; start values, old files, values per box side, AMR, order 1 to 3, 1 to 16 processes). 28 scripts are the same character by character. The two others had 5 mesh cells per wavelength, below the limit of 10: the new tab refuses the value and shows the limit, where setupEM wrote it to the script and the library then used 10.
   - Different from setupEM's tab, on purpose:
     - "Show advanced settings" is a tick box on top of the tab, for all boxes (was a list in the box of the solver).
     - The boxes have the group names of the description: "Mesh", "Adaptive mesh refinement", "Solver", "Running" (were "Mesh settings", "Solver & Adaptive Mesh Refinement (AMR)", "Elmer solver settings").
     - Elmer: "Iterative solver" No / Yes (was "Solver" direct / iterative), and the number of processes is a number (was a list of 1, 2, 4, 8, 16).
     - Every row has the help text of the description as tool tip. The notes "(min 10)" and "(default is 0, no adaptive mesh refinement)" are gone from the rows.
     - A value outside the limits of the description is refused with the limit.
     - Rows that are not used are grey: the AMR settings without AMR iterations, the Elmer solver at order 1.
     - A settings file gets the mesh and solver settings of its simulator only. setupEM also saved the hidden fields of the other simulator. What was entered for the other simulator is remembered while the project is open.
   - Not done here: the Mesh tab of the thermal window (it comes with item 5), the start values in the Preferences window (still its own list of fields; done after item 7), and the window for the box sides, which knew the boundaries of Palace and Elmer only (done after item 7: it takes the boundaries from the simulator).
4. Done: the Create Model tab uses run plan, progress and results of the library, in the EM program and in the thermal program.
   - **The plan reaches the tab through the folder of the model.** The tab builds a model by running its script in a process of its own, so it never has the built model as an object. Building a model now leaves its run plan in the folder (`gds2sim_run/plan.json`), and `run.read_plan(folder)` returns it to any program. A preview leaves none. The folder is not written into the file, so a model that was moved or copied still runs.
   - **Start Simulation** is one function for all simulators, in the shared tab: read the plan, choose the target on this computer (`run.target_here(plan)`: the computer itself, or its WSL for a program that Windows can't run), check that the programs of the plan are there, start the run with `run.start()`. The tab has no solver command any more: `wsl.exe ... ./run_sim`, `run_elmer.bat` and `ElmerSolver` are gone from it, and so are the checks for the run scripts.
   - **Following the run.** The library runs the steps in a process of its own and keeps log and state as files. `run_follower.py` reads them with a timer and passes them on as Qt signals: each new line, a change of the state, the end. The end arrives at the same function as before (`on_finished()`), so the queue of several models of a script and the pieces of a split region work unchanged.
   - **The status line** is `Progress.text()` of the simulator plus the memory that the run measured. The tab's own reader for Palace's log (15 patterns), its memory measurement by process names and its `pkill` commands are gone: the library reads the log, measures the processes of the run and ends them. The status line is now there for Elmer and for thermal models too.
   - **Stop** asks the run to stop. The memory limit of the preferences is passed to the run.
   - **Results.** Which files are field output and whether there is a run summary is asked from `simulator.results(folder)`. What an earlier run left, for the question "delete the existing results?", is read from the plan: the results of its solver steps and the S-parameter files, but not the results of calibration standards and never a file that a step reads. No question for a simulator that solves only what has changed (`reuses_results`: openEMS); its run removes the old S-parameter file by itself.
   - **Found on the way, fixed in the library:** the plan of a model with port walls had no steps for its calibration standards when a model script built it, because `create_model()` returns nothing for a standard. The build now keeps the record of such a standard. And steps that run through bash switch off hwloc's OpenGL plug-in, as the thermal program did for Elmer (a solver can wait forever on a Linux desktop otherwise).
   - **One folder for the files of a run.** The model folder has a folder `gds2sim_run` with the plan (`plan.json`), the record of the run (`status.json`) and its log (`log.txt`). The script that starts a step through bash is there only while the step runs. The files of the solver stay where they were, and so do `run_sim` and `combine_extend_snp.py`, which a user starts by hand.
   - Tried with a small line model, built by a script and run from the tab without a window on the screen: Elmer EM on Windows with 2 processes, Palace 0.20 in WSL, and a thermal model with Elmer. Each ran its steps, wrote its S-parameter files or temperatures, and showed its summary.
   - Different from setupEM, on purpose:
     - A simulation goes on when the window is closed. The window asks first: keep it running, stop it, or don't close. Start Simulation for a model whose run is still going on shows its log again instead of starting a second run.
     - While a simulation runs, Preview, Create Mesh and a second Start Simulation are refused with a message. Before, they did nothing.
     - The log has the lines of the run itself (`[gds2sim] Step 1 of 2: Palace`), and the status line has another wording: "Running: Palace · frequency sweep · port 1/2 · frequency 3/40 (2 GHz) · 15,319 unknowns · 8 processes · memory 1.20 of at most 100 GB".
     - The memory limit ("Stop the solver if memory exceeds") now holds for Elmer EM runs too.
     - A thermal model that was divided for several processes now runs with them. The thermal program started one ElmerSolver process, whatever the model said.
     - In WSL only `run_palace` is needed. The S-parameter files are written by the Python of setupSim, so `combine_snp` need not be installed there.
     - A model folder that an older program built has no run plan: Start Simulation says "Create mesh ... first".
   - Not done here: a choice of the target in the window (a server of the targets file; the library can run there), showing a run that is going on when a model is opened, and the live preview of the S-parameter viewer, which still reads Palace's files itself.
5. Done: merge the thermal program. Its settings files open in the same window.
   - Done: **one program.** `setupSim` sets up EM and thermal models. The Simulator menu lists the simulators of both kinds: AWS Palace, Elmer EM, Elmer thermal. A settings file of either kind (`.simcfg`, `.tsimcfg`) and a model script of either kind open from File > Open, from the recent files, by drag and drop and from the command line. The message "Wrong application ... open the file with setupThermal" is gone.
   - **How.** The window of setupEM and the window of setupThermal are both in the package, unchanged in their tabs. A model is of one kind, so one of them is open. When the designer chooses a simulator of the other kind or opens a file of it, the other window takes the place of the open one, at the same position and size (`one_window.py`). This keeps the two window classes as they are in setupEM, so fixes from there still merge. Thought about and not done: one window object that changes its tabs and its class, because every value that the window keeps for a model would have to be reset by hand.
   - **What goes over.** Choosing a simulator of the other kind takes layout, stackup, cell and stackup variables along. The purposes go over only when the designer changed them, because thermal models read another start value (0 and 20). Model name, mesh and solver settings are the ones of each kind.
   - **What is remembered.** Each kind keeps what was entered while the program runs. Coming back shows it again, with ports or heat sources, as long as the layout is the same. A settings file or a script edited in place is opened again. With another layout, the kind starts as a new model of that layout.
   - **Questions as for Open.** Unsaved changes are offered for saving first, and Cancel keeps the window. A running simulation can go on without the window. While a model is being built, the window stays.
   - One list of recent files and one stored window size for the program. The Preferences stay apart: they are the start values of each kind of model.
   - The command `setupSimThermal` was removed on 2026-12-23: `setupSim --simulator elmer_thermal` does the same. Check Solver Installation is in the Simulator menu for both kinds; for a thermal model it solves the thermal test model only.
   - Done: **the Mesh tab of thermal models is generated** from the description of the settings, as the one of EM models (left from item 3). Compared with the hand-written tab on 151 sets of values: the same saved settings, in the same order, and the same model scripts. What looks different:
     - The boxes are Mesh, Solver and Thermal. "Device heat sources" moved from the mesh box to Thermal.
     - The solver is the row "Iterative solver" with No / Yes, as for Elmer EM. It was a list with "iterative" and "direct".
     - The heat flux output is a row with No / Yes. It was a tick box.
     - The unit is in the label, and every row has the help text of the description as tool tip. The texts of the old tool tips went into the description.
     - An empty field for the largest mesh size is accepted and means the default of the library. It was refused.
     - The dielectric oversize keeps its own field and its window for single sides, and the mesh size of single heat sources its window.
   - Held back for thermal models: the number of Elmer processes (`ELMER_MPI_THREADS`). The library has the setting, setupThermal has no field for it, and a thermal model on several processes was not tried from the GUI.
   - Not done: the start values in the Preferences window (still its own list of fields, for each kind of model; done after item 7).
6. Built and taken out again: a project file (`.simproj`, format 2.0) with one layout and several analyses.
   - Built on 18 December 2026. The review of 20 December found that a project didn't notice a new export from KLayout and kept the old ports. A link between the project and the settings files was built (branch `export-link`, not merged): it worked, but needed several rules that a designer has to know.
   - **Decision of 20 December 2026: too complicated, no project file.** A settings file is the model, as the layout tool writes it, and the script is the result. The reasons are in the [design](README.md#settings-file-and-script). Nobody outside had used a project file.
   - In its place: opening a settings file opens it and not its script, Create Model saves it, a new model name gives a new settings file, the menu Models changes between the models of a folder, and a model says when its layout was exported again. See [Settings files in the window](README.md#settings-files-in-the-window).
   - The format of the settings files stays 1.0, so nothing changes for the KLayout plug-in, setupEM and EMStudio.
7. Done: openEMS is in the list of simulators of setupSim. Decided on 18 December 2026: the designer chooses the stackup for each simulator (setupSim only says when the file name is for the other kind), and the script is a short form like the ones for Palace and Elmer.
   - New in the library: `create_openems(excite_ports, settings)` for model scripts. It builds the model through the class `OpenEMS` and writes the run plan. `create_sim_path()` of openEMS scripts takes the folder name, as the one of gds2palace.
   - What a simulator says about its scripts and its mesh moved into the library: `script_package`, `script_start` (the run command of an exported script, the run script), `mesh_kind`. The table of simulators that the script writer had since item 2 is gone.
   - The start values of the openEMS settings for a new model are in the description of the settings. They are the values that most example scripts of gds2openEMS use.
   - Settings file: `"simulator": "openems"` in a `.simcfg` file.
   - Tried with the line example of gds2openEMS (207 thousand cells, two ports), without a window on the screen: Create Mesh built the model files and the run plan, Start Simulation solved both ports in 71 s with the status line of the window, and the S-parameter file was written.

**Done when:** adding openEMS in the last point needed no change in the code of setupSim. This is the test of the whole design.

**The result of this test.** With openEMS only added to the list, the window opened, the Mesh tab had rows for all its settings, and Start Simulation worked, because these parts ask the simulator. It was not enough for a model that a designer can work with. What had to be written, and what each point says about the design:

| What | Why it was needed | Now |
|---|---|---|
| Frequencies tab | it had fixed fields for frequency step, single frequencies and field output | fields are shown when the simulator has the setting, other frequency settings get a generated row |
| Boundary conditions | the fields and the window for the box sides had the three boundaries of Palace and the setting `boundary` | they ask the simulator for its setting with one choice per box side and show its choices: one boundary for all sides, single sides in "Advanced..." |
| Script writer | package, run command and headings were a table per simulator; settings of another simulator were written into the script | asks the simulator; leaves out what the simulator doesn't have |
| Changing the simulator | values were always carried over | carried over only between simulators with the same kind of mesh |
| Script import and editing in place | lists of script functions and of settings that are read; openEMS scripts were always turned into Palace models | the lists have openEMS and are checked by a test; the settings that are read include every setting with a generated row |
| Running a script for the window | the solver of a built model was Palace unless a flag said Elmer; the run command of openEMS was not known as a solver start | the script module names its simulator; commands of the form `python -m gds2sim.simulators.<name>.run` are solver starts |
| View fields, Check Solver Installation, via correction | each assumed Palace or Elmer | ask the capability, `installed()`, and the description of the settings |

The first four are gaps that the next simulator will not meet again. The lists for scripts (`CREATE_FUNCTIONS`, `SCRIPT_PACKAGES`) still need one entry for a new simulator; a test says so. The Preferences window had its own list of fields; it is generated now (below).

After item 7, on request of the user: the openEMS engine is a list (the default of openEMS, cpu, gpu), and the mesher easyMesh is not in gds2sim (no longer supported; gds2openEMS keeps it, so a change of gds2openEMS in its lines conflicts here).

The start values in the Preferences window, the last open point of step 6 (decided on 2026-12-18: stored per simulator; all rows of the Mesh tab; the frequency range stays one for all). The tabs Mesh and Palace are gone. One tab per simulator is made from the description of the settings, and a start value is stored as `<simulator>/<setting>`. What was stored once for all simulators is moved, at the first start, to the simulators with a mesh of tetrahedra. Found on the way: a program started with `--simulator elmer` showed the start values of Palace.

After step 6, on request of the user (2026-12-18): starting a simulation outside setupSim. setupEM wrote two forms of the model script. The one of Create Model had `preview_only` in it and could not start the solver, so a designer who runs the script from the file was stuck, above all with openEMS, which had no run script. Now there is one form, openEMS models have `run_openems`, and all run scripts of EM models know `--combine`.

After step 6, from trying openEMS in setupSim (2026-12-19):

- **Start Simulation creates the openEMS model files first**, from the settings that the window has now. Making the mesh takes no time there, so an old model is never simulated by mistake. The simulator says so itself (`mesh_is_a_step`). Palace and Elmer keep Create Mesh as a step of its own.
- **No question about old results for openEMS** (`reuses_results`): unchanged ports are reused, and the run removes an S-parameter file that is no longer of the model.
- **The preview says at once that it is in progress**: the viewer AppCSXCAD can take up to a minute to open. Its button names the viewer of the simulator.
- **A second click is refused** with a message while a preview is open or the model files are created, for all simulators.
- **New openEMS scripts import `gds2sim.openems`**: they call `create_openems()`, which the package gds2openEMS from PyPI doesn't have. Scripts with the old name work as before. New Palace and Elmer scripts import `gds2sim.palace` since 2026-12-19 (decision of the user).
- **Importing an openEMS script never starts its simulation.** A script that calls `runOpenEMS()` without importing openEMS itself was not recognised.
- **gds2palace 0.17.1 and setupEM 0.27.0 are in**: sheet resistors in Elmer EM models, S-parameters of Elmer for ports of unequal size, and only the stackups for 300 µm chip height in setupSim, the earlier ones in `data/previous`.
- **The Mesh tab scrolls**, so that more settings don't make the window higher.
- **Data for other programs**: the lists of simulators and settings as JSON, with a format number ([gds2sim for other tools](../FOR_OTHER_TOOLS.md)).

### Step 7: electro-thermal simulation

1. Try it with a script first: one line with a temperature gradient, thermal and EM for the same region.
2. Find sources for the missing data: conductivity over temperature for silicon and vias. Metals and poly resistors have their temperature coefficients in the unified stackups since 21 December 2026, and `settings['temperature']` uses them for the whole model.
3. Add the link between the two models to the library, then to setupSim: the settings file of the EM model names the one of the thermal model.

**Done when:** the result agrees with an independent calculation for the simple line.

### Step 8: release

This step ends the separate development. It is decided when the other steps are done, see the [open questions](README.md#16-open-questions):

- gds2sim, setupSim and simstackup go to PyPI. Test versions are there since 22 December 2026 (0.1.0b1), and [Installation](../installation.md) describes how users install them.
- The packages gds2palace and gds2openEMS on PyPI either become stand-ins, or stay as they are next to gds2sim.
- The chiplet composer changes to gds2sim.
- The MCP server: gds2sim has its own, and `gds2palace_mcp` stays with gds2palace ([architecture, section 15](README.md#15-mcp-server)).

Some programs use names that start with an underscore, for example `_parse_schema_version` in setupEM and the chiplet composer. They get public names before the release.

## 5. Risks

**Two lines of development.** Fixes are made in gds2palace and setupEM and must come over to gds2sim. Until step 2 this was a merge. Since step 3, the end of `create_model()` is new code here, and its error messages are written differently, so a fix there is carried over by hand. The longer both exist, the more this costs. A merge after each release of gds2palace keeps it small.

**New features in the old packages.** Each one has to be built again in the new structure. Larger features should wait for gds2sim, or be made here first.

**Different meshes.** A small change in the geometry code can change the mesh and so the results slightly. The stored results show it. If a difference can't be avoided, it is explained and checked with a simulation, not just accepted.

**The names on PyPI.** Solved: gds2sim, setupsim and simstackup are ours since the first upload on 22 December 2026.
