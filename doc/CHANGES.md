# Differences from gds2palace and gds2openEMS

gds2sim started as a copy of [gds2palace](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2), and the code of [gds2openEMS](https://github.com/VolkerMuehlhaus/gds2openEMS) was added. This list has what is different. Changes that came over from the two packages are in their own lists: [gds2palace](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/doc/CHANGES.md), [gds2openEMS](https://github.com/VolkerMuehlhaus/gds2openEMS/blob/main/doc/CHANGES.md).

Includes gds2palace up to: **0.17.0**

Includes gds2openEMS up to: **0.10.0**

setupSim (`gui/`) includes setupEM up to: **0.26.0**

## 0.1.0 (in development)

**New**

- **Description of all settings**, with default, limits, unit and meaning, for Palace, Elmer EM and Elmer thermal. `python -m gds2sim.core.settings palace` prints it, `--json` gives it as data for other programs. See [Settings](architecture/settings.md).
- **A mistyped setting gives a warning** with the closest known name. Before, it was ignored without a message.
- **A note for settings that the simulator doesn't use**, for example `amr_tol` in an Elmer model.
- **One interface for all simulators**, for programs that build models: `gds2sim.simulators`. It gives the settings and limits of each simulator, builds a model, and lists the commands that solve it and the result files. An error is returned as a message with the setting or layer it belongs to, and no longer ends the program. See [Simulators](architecture/README.md#7-simulators).

- **Running a model from the library**: `gds2sim.run` starts the run plan of a model on this computer, in WSL or on a server over ssh, and the run goes on when the program is closed. It gives the log of all steps as one file, measures the memory, can stop the run, and stops it at a memory limit. What the run keeps in the model folder is in one folder there, `gds2sim_run`: the plan, the state (`status.json`) and the log (`log.txt`). Targets are listed in `~/.gds2sim/targets.toml`. See [Running](architecture/README.md#10-running). Model scripts and `run_sim` work as before.
- **A built model keeps its run plan**: building a model writes `gds2sim_run/plan.json` into its folder, and `run.start(run.read_plan(folder))` runs it later, also from another program and after the folder was moved. A preview writes none. `run.target_here(plan)` gives the target on this computer that can run a plan: the computer itself, or its WSL for Palace on Windows.
- **Progress of a run in one form for all simulators**: port, frequency, mesh refinement, unknowns, and a warning for each solve that did not converge.
- **Warnings and notes as data**, for programs that build models: `model.messages` after reading a model and `built.messages` after building it, each with the setting or layer it belongs to. Model scripts print them as before.
- **For programs: errors of ports and of the GDSII reader as exceptions**, and a model with port walls can be read without changing the layout: `read_layout()`, the port classes in `gds2sim.core.ports`, `read()` of a simulator. Model scripts work as before.
- **openEMS models**: the code of gds2openEMS is part of gds2sim, in `gds2sim.simulators.openems`. Scripts that import `gds2openEMS` work with the stand-in in `compat/gds2openEMS`, and build the same models. The stackups for openEMS are in a folder of their own, and each old name lists only its own stackups. openEMS is not yet one of the simulators of the new interface.
- **One GDSII reader and one stackup reader for all simulators**: openEMS scripts read the layout and the stackup with the same code as Palace and Elmer scripts. gds2openEMS had hand copies of both. The models are the same as with gds2openEMS. What an openEMS script can see of it: a stackup file that is not right is reported in the words of the gds2palace reader, and `metals_list.xml_filename` has the name of the stackup file.
- **openEMS as a simulator for programs**: `simulators.get("openems")` checks the settings of a model and writes its model files, one for each port, through the same interface as Palace and Elmer. Checking needs no openEMS on the computer. The settings of openEMS are in the list of settings, with defaults, limits and meaning: `python -m gds2sim.core.settings openems`. Running the model from the library comes next.
- **setupSim**: the copy of setupEM and setupThermal that becomes the GUI of gds2sim, in the folder `gui/`. So far it is setupEM under another name: commands `setupSim`, `setupSimThermal`, `setupSimStackupEditor`, `setupSimResultViewer`, `setupSimFieldViewer`, and its own stored preferences. It opens the settings files of setupEM and of the KLayout plug-in. The version window doesn't look for newer versions on PyPI. The Simulator menu shows the names that gds2sim has ("AWS Palace", "Elmer EM"), and `--simulator palace` or `--simulator elmer` chooses the start value (`--elmer` still works). Model scripts are written as before. The mesh and solver settings in the Mesh tab are made from the description of the settings: every field has a tool tip, a value outside its limits is refused with the limit, settings that are not used are grey, the number of Elmer processes is a free number, and "Show advanced settings" is a tick box on top of the tab. A settings file gets the mesh and solver settings of its own simulator only. **Start Simulation runs the model through the library**, for Palace, Elmer EM and thermal models in the same way: the status line shows step, port, frequency, mesh refinement, unknowns, processes and the measured memory for every simulator; a simulation can go on when the window is closed, and Start Simulation for the same model shows it again; Preview and Create Mesh are refused while a simulation runs; the memory limit of the preferences ("Stop the solver if memory exceeds") holds for every simulator; a thermal model that was divided for several processes runs with them; in WSL only `run_palace` is needed, not `combine_snp`. A model folder that setupEM or an older version built must be built again before it can be run.
- **Running openEMS models from the library**: the run plan of an openEMS model solves all its ports and writes the S-parameter file, on this computer, with log, progress (port, energy, cells), memory and stop like a Palace run. `resonance_estimation`, `numThreads`, `engine` and `gpu_device` work as in a script. Results that are there for the same model are used again; results of a script run are solved once more, and the other way round. Small differences from a script run are possible, because the model file is run, which has coordinates with 7 digits.
- **Reading results from the library**: each entry of `results()` has `read()`. It returns S-parameters, the saved field states with their frequencies, the run summary of Palace (unknowns, time, memory, mesh refinement passes), temperatures with the place of the highest one, device temperatures and heat flow, in the same form for all simulators. See [Results](architecture/README.md#11-results). The scripts `palace_summary.py` and `thermal_summary.py` work as before.

**Changed**

- The modules are in the package `gds2sim`, in folders: `core`, `mesh`, `simulators` and `scripting`. Scripts that import `gds2palace` work with the stand-in in `compat/gds2palace`, with the module names of gds2palace. The [migration plan](architecture/migration.md#step-4-new-folders-run-and-results) has a table of where each module is now.
- The mesh lines of openEMS models are in `gds2sim.mesh.grid.meshlines`, next to the gmsh meshes. Scripts that import `gds2openEMS.util_meshlines` work as before, and the models are the same.
- Capitals in the name of a setting don't count, for all simulators: `settings['No_GUI']` is `settings['no_gui']`, with a note. gds2openEMS did this already. gds2palace ignores such a name without a message.
- openEMS scripts: a model that can't be built ends with one line that starts with `ERROR:`. This is for a wrong `margin` or `air_around`, too many `Priority` values in the stackup, a material that is not in the stackup, a port on a layer that is not in the stackup, and `setupSimulation()` without `FDTD` or settings.
- A setting of another simulator gives a note that names the own setting for the same thing, for example `Boundaries (did you mean boundary?)` in a Palace model. Before, an openEMS name in a Palace script was an unknown name.
- The stackup reader is now the package [simstackup](https://github.com/volkermuehlhaus-claude/simstackup). Model scripts use it as before through `stackup_reader`, and a bad stackup file still stops them with a message.
- `create_model()` is split into one function for each step, see [Building a gmsh model](architecture/README.md#8-building-a-gmsh-model). The models are the same.
- Elmer models no longer print messages about Palace.
- A solver that the library starts on Linux, in WSL or on a server runs with hwloc's OpenGL plug-in off (`HWLOC_COMPONENTS=-gl`), unless that variable is set already. With it, a solver can wait forever on a Linux desktop with a display that doesn't answer. setupThermal did this for Elmer.
- A wrong material on a sheet or metal layer stops the model before any file is written.
- An Elmer model with a sheet resistor, or with a port of several shapes, stops before the geometry is built. Before, it stopped after it.
- Every error message of a model script starts with `ERROR:`. Some had `Error:`, `[ERROR]` or nothing in front.
- A missing `margin` or `refined_cellsize` stops with a message that names the setting.
- A missing GDSII file gives `ERROR: GDSII input file not found: ...`, with `ERROR:` in front like all other errors.
- Thermal models ignore frequencies and other EM settings that are left in a script. Before, a high frequency in `fpoint` or `fdump` made the thermal mesh finer.

**Fixes**

- An Elmer preview (`preview_only`) no longer runs ElmerGrid. It emptied the Elmer mesh folder and converted the mesh file of an earlier build again. The same fix is on the way in gds2palace.
- The `fpoint` list of the script is no longer changed for a sweep that starts at 0 Hz. With port walls, the low frequencies were also solved twice in the calibration standards.
