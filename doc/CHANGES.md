# Differences from gds2palace and gds2openEMS

gds2sim started as a copy of [gds2palace](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2), and the code of [gds2openEMS](https://github.com/VolkerMuehlhaus/gds2openEMS) was added. This list has what is different. Changes that came over from the two packages are in their own lists: [gds2palace](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/doc/CHANGES.md), [gds2openEMS](https://github.com/VolkerMuehlhaus/gds2openEMS/blob/main/doc/CHANGES.md). What setupSim got from setupEM is in the list of [setupEM](https://github.com/VolkerMuehlhaus/setupEM/blob/main/doc/CHANGES.md).

Includes gds2palace up to: **0.18.1** (2027-01-01)

Includes gds2openEMS up to: **0.13.0** (2027-01-01), and its changes of 2027-01-02

setupSim (`gui/`) includes setupEM up to: **0.28.1** (2027-01-01), and its changes of 2027-01-02

## 0.1.0 (in development)

Test versions: 0.1.0b1 to 0.1.0b17. An entry that came with a later test version names it at its end, for example (0.1.0b9).

### Highlights

- setupSim: one program for Palace, Elmer EM, Elmer thermal and openEMS models.
- One stackup file for all simulators.
- openEMS from a settings file, with port walls, field output and faster engines.
- A start script installs everything, and one click updates it.
- Layout Preview in 3D, and the Create Model tab as steps that keep the results of earlier runs.
- The Code tab edits a script, with checks and suggestions.
- MoM 2.5D: a fast solver for inductors, transformers and lines (experimental).

### New

**setupSim**

- **Layout Preview in 3D**: the switch **2D / 3D** shows each layer as a solid at its height, with ports and port walls where the model has them. See [Input Files tab](setupsim_reference.md#input-files-tab). (0.1.0b11)
- **Create Model tab as steps**: Preview, Mesh, Simulation and Results, each with its button and its state. The blue button is the next thing to do. See [Create Model tab](setupsim_reference.md#create-model-tab). (0.1.0b11)
- **A model that was simulated before shows its results at once**, with the log of that run. The steps also say when settings changed since the model was created. (0.1.0b11)
- **The log**: errors and warnings stand out and are counted, and F8 goes to the next one. A long line of the solver stays one line.
- **One program for EM and thermal models**: the menu Simulator lists AWS Palace, Elmer EM, Elmer thermal and openEMS. `setupSimThermal` is gone, and a `.tsimcfg` file opens as a thermal model by itself.
- **Start Simulation is the same for all simulators**: progress, measured memory, Stop and the memory limit. A simulation goes on when the window is closed. A model folder that setupEM built must be built again first.
- **Mesh tab**: every field has a tool tip and its limits, and settings that are not used are grey.
- **Menu Models** lists the models in the folder of the open one, EM and thermal, and changes between them.
- **File > Examples**: 28 examples with picture, keywords and model size. "Copy and Open" makes your own copy. See [Examples](setupsim_reference.md#examples).
- **Preferences: start values for each simulator.** A mesh size for Palace is no longer the start value of an openEMS model. See [Preferences](setupsim_reference.md#preferences).
- **Field viewer**: the fields have names in words with their units. A right-click on the Z slider jumps to a layer, now also in EM results. (0.1.0b7)
- **Field viewer: "Hide values below range"** draws only where the field reaches the color range, so that what lies behind becomes visible. The legend text has a thin edge and can be read on any model. See [3D Field Viewer](setupsim_reference.md#3d-field-viewer). (0.1.0b12)
- **Field viewer, Palace results**: the surface current density has its name, unit and magnitude, and a clip no longer mixes the values of two materials at their boundary. (0.1.0b12)
- **Update with one click**: Help > Check for updates shows the newest versions and installs them. See [Update](installation.md#update). (0.1.0b5)
- **Stackup Editor: check box MoM** under "Made for simulators", for a stackup that fits planar method of moments solvers. See [File Description tab](setupsim_reference.md#file-description-tab).

**Settings files and scripts**

- **A settings file is a model, the script is the result.** Opening a `.simcfg` or `.tsimcfg` file always opens this file, and Create Model saves it. See [Which file is which](files_and_models.md).
- **Another model name is another model**, with its own settings file, script and results.
- **A script that was changed by hand is not lost**: a bar says so, and Create Model asks first and keeps a copy.
- **Other models of an exported layout get the new ports with a click**, after a new export from KLayout. See [After a new export](setupsim_reference.md#after-a-new-export-from-the-layout-tool).
- **Code tab**: a script that is edited in place can be changed by typing. It marks mistyped settings and wrong values, suggests settings, values and layers, and Ctrl+click on a setting goes to its field. See [Code tab](setupsim_reference.md#code-tab).
- **A stackup for the other kind of simulator is named at the top of the window**, not only in the log.

**Models**

- **One stackup for all simulators**: `SG13G2_FEM_FDTD_300um.xml` with its variants `_passicut` and `_passi3D`, `SG13CMOS5L_FEM_FDTD_300um.xml` and `IntM4TM2_FEM_FDTD_300um.xml`. See the [stackups README](../src/gds2sim/XML_stackups/README.md).
- **Model temperature**: `settings['temperature']` in °C, a field in the Mesh tab. Metals and resistors get their values at this temperature. Example: "Line at three temperatures". With a stackup without temperature coefficients the field is grey, and a script gets a warning.
- **A port on two layers, for example a GSG pad**: the same port number on two layers is one port, so a GSG pad is one 50 ohm port. Open such settings files only in setupSim: setupEM keeps one part of the port.
- **MoM 2.5D: the mesh size at the metal edges starts with 1 µm** in setupSim (was 2 µm), also in the two examples. A settings file keeps its value. See [Edge cells and inner cells](mom25d.md#edge-cells-and-inner-cells). (0.1.0b13)
- **MoM 2.5D: cells inside conductors at most 6 µm wide** by default, so that wide metal keeps two or more cells between its edge cells also with coarse edge cells. See [Edge cells and inner cells](mom25d.md#edge-cells-and-inner-cells). (0.1.0b13)
- **Conductor model "Hybrid"** for Palace, experimental. See [Conductor model](setupsim_reference.md#mesh-and-boundaries-tab). (0.1.0b8)
- **Dielectric loss in Elmer EM models**, and the loss tangent of drawn dielectric layers in Palace and Elmer EM models. Before, both were left out. (0.1.0b9)
- **`start_simulation = True` works everywhere**: a model script starts its solver itself, Palace on Windows in WSL. `run_command` sets your own command, for example for a queue. See [Running a simulation](running.md). (0.1.0b3)
- **S-parameter files without a new simulation**: `run_sim --combine`, `run_elmer --combine` and `run_openems --combine`.
- **A mistyped setting gives a warning** with the closest known name. A setting that the simulator doesn't use gives a note.
- **Mesh check in the log**: after meshing, gds2sim says that no element has zero volume. gmsh's line about "ill-shaped tets" no longer counts as a warning. (0.1.0b2)

- **Stackups for the open PDKs sky130A and gf180mcuD** in setupSim, for all EM simulators. See [Stackups for sky130A and gf180mcuD](stackups_sky130A_gf180mcuD.md). (0.1.0b17)

**openEMS**

- **openEMS in setupSim**: Preview in AppCSXCAD, Start Simulation with progress and Stop, boundaries as for Palace. Stackup and ports stay when the simulator changes; each simulator keeps its own mesh and solver settings. See [openEMS models](setupsim_reference.md#openems-models).
- **Faster engines**: setupSim finds out whether the GPU engine or the new CPU engine works on this computer, and can compare their speed. The choice is for the computer, not for the model.
- **Port walls**: calibrated ports at the side of the box, as for Palace. Choose **Port wall** for a side, or `'PORTWALL'` in `Boundaries`. See [Port walls](setupsim_reference.md#port-walls-calibrated-ports-at-the-layout-edge).
- **Field output as for Palace**: `settings['fdump']` and `settings['fdump_fields']` (`'E'`, `'H'`, `'J'`, `'rotH'`), for the whole box. The field viewer shows it.
- **Results without the inductance of the ports**: a run also writes `<model>_deembedded.sNp`, as Palace does. `settings['deembedding'] = 'none'` switches it off.
- **A run script**: `run_openems` in the model folder solves all ports and writes the S-parameter file. `--force` also solves the ports that have results.
- **Scripts in a short form**: `simulation_setup.create_openems(excite_ports, settings)`, as `create_palace()` for Palace. Scripts in the form of gds2openEMS work as before. See [Simulate with openEMS](users_guide.md#simulate-with-openems).
- **Antenna pattern in the dual dipole example**: its script shows directivity, gain and efficiency at 245 GHz. (0.1.0b8)
- **Loss tangent of dielectrics in openEMS models.** It was left out before, with a note. Results change only for a stackup with a loss tangent above 0: the unified stackups have none. Such a model takes longer. See [openEMS models](setupsim_reference.md#openems-models). (0.1.0b17)
- openEMS models leave out the thermal-only layers of a stackup, as Palace and Elmer EM models do.

**Installation and documents**

- **A start script installs setupSim** on Windows and Linux, with Palace if you want it. Run it again to update. Or `pip install setupsim`. See [Installation](installation.md). (0.1.0b2)
- **`setupSim` works in every terminal on Windows**, without activating the environment. See [The commands](installation.md#the-commands). (0.1.0b3)
- **MoM 2.5D, a new fast solver (experimental)**: Simulator > MoM 2.5D solves inductors, transformers and lines in seconds, with [mom25d](https://github.com/erdarnel/mom25d). setupSim installs the solver. What it can't model is refused with a message. See [MoM 2.5D](mom25d.md). (0.1.0b12)
- **MoM 2.5D: MIM capacitors that are two plates in plain oxide**, as in the legacy stackup `SG13G2_FEM_200um.xml`, are solved. The capacitance no longer depends on the mesh size. The MIM capacitors of the unified stackups stay refused. See [Thin films](mom25d.md#thin-films). (0.1.0b13)
- **MoM 2.5D: stackups for layouts with MIM capacitors**, `SG13G2_MoM_300um.xml` and `IntM4TM2_MoM_300um.xml` (also with its thin film resistor). The stackups for all simulators now say if they are for MoM, and setupSim shows a note for one that is not. See [Which stackup](mom25d.md#which-stackup). (0.1.0b14)
- **Which solver for which task**: the [FAQ](FAQ.md#which-solver-should-i-use) has a table, also of what each solver can't do, now with MoM 2.5D. (0.1.0b14)
- **MoM 2.5D: always the newest mom25d.** setupSim installs the newest release from its author, and Help > Check for updates offers each later one. This version was tested with 0.3.1. See [Installation](mom25d.md#installation). (0.1.0b14)
- **MoM 2.5D: two more warnings**, for finger capacitors and for plates 0.2 to 0.5 µm apart: this solver can give too little capacitance there. See [Narrow gaps](mom25d.md#narrow-gaps) and [Thin films](mom25d.md#thin-films). (0.1.0b14)
- **MoM 2.5D: a newer solver** (mom25d 0.3.0 with the fix for thin films). After an update, setupSim offers once to replace the solver of the earlier version: at the first Start or Preview of a MoM 2.5D model, and in Help > Check for updates. See [Installation](mom25d.md#installation). (0.1.0b13)
- **A solver that is already installed**: a check that finds no solver says how setupSim looks for it and what to set. For mom25d, the button "Use an Existing mom25d" takes one of your own. See [A solver that is already installed](installation.md#a-solver-that-is-already-installed). (0.1.0b13)
- **MoM 2.5D: warning for narrow gaps**: the log says where two conductors of a layer are too close for this solver, as the fingers of a MOM capacitor or lines at minimum spacing on thin metal. See [Narrow gaps](mom25d.md#narrow-gaps). (0.1.0b13)
- **MoM 2.5D: note for conductors with a single cell across**: the log says where the mesh size at the edges is too large for edge cells, and which size gives them. See [Edge cells and inner cells](mom25d.md#edge-cells-and-inner-cells). (0.1.0b13)
- **MoM 2.5D: one colour for each conductor in the mesh preview**, so that conductors that lie against each other don't look like one. (0.1.0b13)
- **MoM 2.5D: mesh preview**: Preview shows the mesh that the solver makes of the conductors in gmsh, and the step then has the number of cells and unknowns. See [Mesh preview](mom25d.md#mesh-preview). (0.1.0b13)
- **setupSim installs Palace** (on Windows in WSL) **and the Python modules of openEMS**: Simulator > Check Palace Installation, Check openEMS Installation. See [Palace](installation.md#palace) and [openEMS](installation.md#openems).
- **Palace starts on computers with hyper-threading**: the set-up takes the real cores. If Palace stops with "not enough slots available", run the start script again. (0.1.0b4)
- **RHEL 8, Rocky 8 and AlmaLinux 8**: the set-up installs gmsh 4 there. If setupSim doesn't start ("GLIBCXX_3.4.26 not found"), run the start script again. (0.1.0b10)
- **Documents**: a new [user's guide](users_guide.md), [Running a simulation](running.md) with examples, an [FAQ](FAQ.md) and the [setupSim reference](setupsim_reference.md). The Help menu opens them.
- **How to cite**: a section in the README, and `CITATION.cff`. The DOI for all versions is 10.5281/zenodo.25632114. (0.1.0b8)

**For scripts and other programs**

- **MoM 2.5D in scripts**: `create_mom25d()`. See [MoM 2.5D](mom25d.md#a-model-script). (0.1.0b12)
- **Who made the solvers**: [credits](CREDITS.md) for Palace, Elmer, openEMS, mom25d and Gmsh, with their references in `CITATION.cff`. (0.1.0b12)
- **One interface for all simulators**: `gds2sim.simulators` checks the settings, builds a model, and lists its run commands and results. Errors, warnings and notes come as data. See [Simulators](architecture/README.md#7-simulators).
- **Simulators and settings as data**: `python -m gds2sim.simulators --json` and `python -m gds2sim.core.settings palace --json`. See [gds2sim for other tools](FOR_OTHER_TOOLS.md) and [Settings](architecture/settings.md).
- **Running a model from the library**: `gds2sim.run` starts a model on this computer, in WSL or on a server over ssh, with log, memory and Stop. See [Running](architecture/README.md#10-running).
- **A look at the target before a run**: free memory, cores, and whether a solver runs there already. A second run on a busy target can be refused. (0.1.0b12)
- **What a model will need, before the run**: `simulator.estimate(folder)` gives size, memory and what can be said about the run time, for all four simulators. See [Estimates](architecture/README.md#estimates). (0.1.0b12)
- **A mesh size with its reasons**: `simulator.suggest_mesh_size(model)`. See [Mesh size advice](architecture/README.md#mesh-size-advice). (0.1.0b12)
- **A server for AI assistants, first version** (`mcp_server/`): one set of tools for all simulators, from checking and building a model to running it. Not released; today's server is gds2palace_mcp. See [MCP server](architecture/README.md#15-mcp-server). (0.1.0b12)
- **Building the model of a script without a window**: `python -m gds2sim.scripting.build_script model.py`. Nothing is solved. (0.1.0b12)
- **A settings file as the model, without a window**: `python -m gds2sim.scripting.settings_file coil.simcfg` writes the model script that Create Model writes. The server for AI assistants takes a settings file this way, and writes values that the designer agreed to into it. It opens a model in setupSim when the designer asks for it. See [MCP server](architecture/README.md#what-is-built). (0.1.0b12)
- **Reading results from the library**: S-parameters, fields, the run summary and temperatures, in the same form for all simulators. See [Results](architecture/README.md#11-results).
- **Mixed mode and figures of merit** (`gds2sim.results.networks`, `gds2sim.results.figures`): differential and common mode, other reference impedances, terminated ports, and the values of transformers, baluns, couplers, dividers and lines. Touchstone files of version 2 are read. See [the tools of the server](../mcp_server/README.md). (0.1.0b12)
- **Numbers from S-parameters** (`gds2sim.results.numbers`): range, passivity, values at frequencies, and L, C, Q and self-resonance. The server for AI assistants reports results with them. (0.1.0b12)
- **The server for AI assistants asks before it chooses accuracy**: conductor model, FEM order and mesh size are the designer's choice, with what each one costs. The help of the conductor model says that meshed conductors make a much larger model. See [its tools](../mcp_server/README.md). (0.1.0b12)
- **The server for AI assistants asks before a run replaces results**, as setupSim does, can wait for a build or a run, and reports the version of Palace. See [its tools](../mcp_server/README.md). (0.1.0b12)
- **The server for AI assistants starts a model from a layout**: it describes the layout, writes a new settings file and its ports, and can draw port shapes into a copy of the layout. See [its tools](../mcp_server/README.md). (0.1.0b12)
- **Ports are checked against the layout**: a warning for a port that touches no conductor at one end, or that a conductor shorts. For all simulators; it never stops a model. See the [FAQ](FAQ.md#how-do-i-check-where-a-port-is-in-the-model). (0.1.0b12)
- **The server for AI assistants knows the stackup**: layers, heights and materials of a stackup file as numbers, and the Stackup Editor as a window. Its pictures of fields can be cut at a layer by name. See [its tools](../mcp_server/README.md). (0.1.0b12)
- **The server for AI assistants shows results**: the model in gmsh or AppCSXCAD, fields in the field viewer (as a window, or as a picture for the assistant), S-parameters in the result viewer. See [its tools](../mcp_server/README.md). (0.1.0b12)
- **Equivalent circuits without a window** (`gds2sim.results.circuit`): fits a circuit to an S-parameter file with snp2le and returns netlist and element values. The server for AI assistants uses it. (0.1.0b12)
- **The code of gds2openEMS is part of gds2sim**, with one GDSII reader and one stackup reader for all simulators. Scripts that import `gds2openEMS` work with the stand-in, and build the same models.

### Changed

- **New scripts of setupSim start with `from gds2sim.palace import *`** or `from gds2sim.openems import *`. They don't run with gds2palace, and setupEM can't open them: use the settings file there. Scripts with `from gds2palace import *` or `from gds2openEMS import *` work as before.
- **setupSim needs only gds2sim.** A gds2palace that is installed next to it is not used.
- **Help > Check for updates** is the new name of Help > Version information. (0.1.0b13)
- **Only the stackups for all simulators are in the stackup folders.** The FEM and FDTD files are in the subfolder `legacy` and are still found by their names. The examples use the new stackups, so their results differ a little.
- **The layer number of a stackup layer is a number**, not a text. Scripts need no change, except where a dictionary has the text `"134"` as a key. See [layer_key](https://github.com/VolkerMuehlhaus/simstackup/blob/main/doc/python_api.md#which-layer-layer_key). (0.1.0b9)
- **Save of a script edited in place also writes its settings file**, so the next export from KLayout knows a port that you changed. See [File menu](setupsim_reference.md#file-menu). (0.1.0b9)
- **Create Model of a script in another folder writes the settings file that the script was made from**, not a second one next to the script. (0.1.0b9)
- **A bar says when a script is older than its settings file.** (0.1.0b9)
- **`setupSim model.simcfg` opens a settings file.** The option `-simcfg` still works. (0.1.0b9)
- **The script of Create Model is the same as the one of File > Export**, with `start_simulation = False` at the top. It can be run outside setupSim.
- **No easyMesh**: a script with `settings['easyMesh'] = True` gets a warning and the standard mesh.
- **"Start frequency changed from DC" is a note**, not a warning.
- **Errors**: every error message of a model script starts with `ERROR:`. A wrong material, a missing `margin` or `refined_cellsize` and a missing GDSII file stop the model before any file is written.
- The stackups for MoM 2.5D no longer have the data for thermal models, and the variable `k_SiO2` is gone there. The models are the same. See [MoM 2.5D](../src/gds2sim/XML_stackups/README.md#mom-25d). (0.1.0b16)
- Capitals in the name of a setting don't count: `settings['No_GUI']` is `settings['no_gui']`.
- A setting of another simulator gives a note with the own name for it, for example `Boundaries (did you mean boundary?)`.
- Thermal models ignore frequencies and other EM settings in a script. Before, a high frequency made the thermal mesh finer.
- `run_sim` and `run_elmer` write the S-parameter files also where the command `combine_snp` is missing. Elmer scripts of setupSim also start Elmer on Windows.
- A solver that gds2sim starts on Linux runs with `HWLOC_COMPONENTS=-gl`. Without it, a solver can wait forever on a desktop whose display doesn't answer.
- Elmer models no longer print messages about Palace.
- The stackup reader is the package [simstackup](https://github.com/VolkerMuehlhaus/simstackup). Scripts use it as before.
- The modules are in folders: `core`, `mesh`, `simulators`, `scripting`. Scripts that import `gds2palace` work with the stand-in. See the [migration plan](architecture/migration.md#step-4-new-folders-run-and-results).
- `create_model()` is one function for each step, and the models are the same. See [Building a gmsh model](architecture/README.md#8-building-a-gmsh-model).

### Fixes

- **openEMS: a warning for PML sides too close to the layout.** `PML_8` absorbs in the 8 outermost mesh cells of its side. If they reach into the layout, the simulation can become unstable. The log names the sides and how much air is enough. gds2openEMS has the same check. See [openEMS models](setupsim_reference.md#openems-models). (0.1.0b16)
- The log of the Create Model tab marks and counts the openEMS lines that start with `[WARNING]` or `[ERROR]`. They looked like normal lines. (0.1.0b16)
- A problem during a run counts once below the log. Before, the line of the solver, setupSim's own line about it and the summary at the end each counted. (0.1.0b16)
- Closing setupSim while it still asks openEMS for its engines: no Python error on the terminal any more. (0.1.0b16)
- Older openEMS scripts that call `runOpenEMS()`: `settings['air_around']` was ignored. gds2openEMS has the same fix. (0.1.0b16)
- **The note that a stackup is made for other simulators** follows the choice in the menu Simulator. Before, it changed only when the stackup was read again.
- MoM 2.5D: a layout with device ports (REF_FOR_TRANSISTOR) and Activ was refused because the two layers touch in height. They are refused only where their shapes lie on each other, and each via ends on the metal under it. See [What it refuses](mom25d.md#what-it-refuses). (0.1.0b14)
- MoM 2.5D: the log named gaps of about 1e-15 µm where two shapes of a layer only touch. (0.1.0b14)
- **Help > Check for updates: a model that was in no file yet was lost** when the update started setupSim again. Now it offers to save the model first. The update also waits for meshing and Model Fit, not only for a simulation. (0.1.0b17)
- Help > Check for updates wrote a harmless Qt warning about the window size to the terminal on Windows. (0.1.0b15)
- The note about a legacy stackup no longer says that the new one is for all simulators: MoM 2.5D has its own for layouts with MIM capacitors. See [Which stackup](mom25d.md#which-stackup). (0.1.0b15)
- Create Model tab: the column with the steps is as wide as its texts need. On some Linux screens, "Simulation" and "Create" were cut off. (0.1.0b15)
- MoM 2.5D: the warning about the solver of an earlier setupSim names the menu entry that replaces it later, Help > Check for updates. (0.1.0b15)
- **Via arrays on derived layers** are merged like drawn ones, with the correction for their resistance, and never across two plates. This concerns vias that a stackup splits by what they end on: Via4 and VTFR of the interposer stackup IntM4TM2. gds2palace has the same fix. See [Derived layers](https://github.com/VolkerMuehlhaus/simstackup/blob/main/doc/derived_layers.md). (0.1.0b14)
- MoM 2.5D: no wrong warning "no conductor at its upper end" for a port between two layers that is drawn with an area. See [Vertical currents are wires](mom25d.md#vertical-currents-are-wires). (0.1.0b13)
- **Port inductance of wide ports**: the `_deembedded` files (Palace and openEMS) were wrong for ports much wider than long. For ports up to 3 times wider than long, the value changes by 8 % or less. gds2palace has the same fix. (0.1.0b11)
- An assembly split at the bumps (chiplet_xml_composer): layout and stackup of a piece are found. Before, **Show layout** and **Show Stackup** said that the files were missing. (0.1.0b12)
- Conformal passivation (`_passi3D`): a layout with holes and slanted edges on TopMetal2, such as the Butler matrix, no longer stops with "touches another conductor layer". (0.1.0b6)
- openEMS: a simulation that is not stable ends with an error, and writes no S-parameter file. It can happen with `PML_8` sides next to silicon or metal: use `MUR` there.
- openEMS: the estimated port inductance had the wrong sign for a port with the direction `-x` or `-y`.
- A sweep from 0 Hz no longer changes the `fpoint` list of the script. With port walls, the low frequencies were solved twice.
- An Elmer preview no longer runs ElmerGrid, which emptied the mesh folder.
- A script edited in place shows the default of the simulator for a setting that it doesn't set. Before, the Mesh tab showed the start value of the Preferences, which the script never used.
- Import from a model script: the start values of the Preferences for engine, threads and processes are used when the script doesn't set them.
- A run that was interrupted, by a restart of the computer or a server that doesn't answer, shows as interrupted and can be stopped or resumed. Stopping it can no longer end another program.
- Results of a run on a server are copied again when copying failed once.
- Two programs that start a run in the same model folder at the same moment: only one run begins.
- Reading a layout: no more warning "could not auto-repair" for a shape that only touches itself.
- **Start** shows "Starting ..." at once. Before, the window showed nothing for a second or two. (0.1.0b12)
- The error about the surrounding airbox has the message of gmsh.
- If the folder of a model can't be created, the message says why.
- setupSim: a port number 0 is no longer left out without a message.
- setupSim: an openEMS settings file that was saved again for Palace or Elmer opened as an openEMS model. (0.1.0b9)
- setupSim: the log no longer names the safety copies of a script as other scripts that read the layout. (0.1.0b9)
- setupSim: no more lines "Unknown number option 'General...'" in the log when setupEM is installed too.
- setupSim on Linux: no "busy" mouse pointer after the start (0.1.0b7), and no lines "Failed to get red color buffer size" from the field viewer (0.1.0b8).
- Simplify GDS: the note on merged via arrays said that their fill factor is lost. It is kept.
- Importing a model script with a special character in a comment works on Windows.
- Palace without `sudo`: the set-up works after the package `python3-venv` was installed.
- scikit-rf and, for Python 3.9 and 3.10, tomli are installed with gds2sim.
