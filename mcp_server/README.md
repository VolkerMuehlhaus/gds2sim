# gds2sim_mcp

The MCP server of [gds2sim](https://github.com/VolkerMuehlhaus/gds2sim). With it, an AI assistant works with EM and thermal models of chip layouts: it checks a model, proposes a mesh size, says what a model will need, looks at the computer or server it should run on, starts the run and follows it.

**State: in development, a first version.** It is not released, and it is not meant to be added to an assistant yet. The design is in the [architecture document, section 15](https://github.com/VolkerMuehlhaus/gds2sim/blob/main/doc/architecture/README.md#15-mcp-server). The server for today's tools is [gds2palace_mcp](https://github.com/VolkerMuehlhaus/gds2palace_mcp).

## What it does

One set of tools for Palace, Elmer EM, Elmer thermal and openEMS. No tool has a simulator in its name: the simulator is an argument, or the model says it.

| Tool | What it does |
|---|---|
| `list_simulators` | the simulators, what each one supports, and what is missing on this computer |
| `describe_settings` | all settings of a model for one simulator, with defaults, units and limits |
| `inspect_layout` | what a GDSII layout holds, per layer and against a stackup, with the shapes that ports are made from |
| `new_settings_file` | starts a model from a layout: a new settings file with layout, stackup and simulator |
| `add_ports` | draws port shapes into a copy of a layout that has none, at the places that the designer names |
| `set_ports` | writes the ports of an EM model into its settings file, checked |
| `check_model` | reads a model without building it: errors, warnings and notes |
| `suggest_mesh_size` | a mesh size for a model, with what was measured and the study behind the values |
| `change_settings` | writes values into a settings file, checked, or chooses another simulator for its model |
| `open_in_setupsim` | opens the model in setupSim, when the designer asks for it |
| `build_model` | builds a model: mesh, input files of the solver, run plan. Returns at once |
| `build_status` | state and the end of the log of a build, and what the model will need when it is built. Can wait for the end |
| `stop_build` | ends a build |
| `estimate_model` | size, peak memory and what can be said about the run time of a model that was built |
| `list_targets` | where models can be solved: this computer, its Linux (WSL), servers |
| `check_target` | free memory, real cores, a solver that runs there already, and whether the model fits |
| `submit_simulation` | solves a model on a target. One run at a time on a target. Asks first when the folder has results of an earlier run |
| `simulation_status` | state, steps, progress, the version of the solver and the end of the log of a run. Can wait for the end |
| `stop_simulation` | ends a run |
| `list_runs` | the runs that have not ended, also those that setupSim started |
| `list_results` | the result files of a model |
| `summarize_results` | the results of a model in numbers: the run, S-parameter files, temperatures, heat flow |
| `sparameter_summary` | numbers from S-parameter files: range, passivity, dB and phase at frequencies |
| `passive_values` | L or C, R, Q and self-resonance of an inductor or capacitor |
| `transform_sparameters` | writes S-parameters in another form: mixed mode (differential and common mode, CMRR), other reference impedances, ports terminated, two files in a row |
| `figures_of_merit` | transformer, balun, coupler, power divider and line values from an S-parameter file |
| `fit_equivalent_circuit` | a SPICE netlist of an S-parameter file, with [snp2le](https://github.com/iic-jku/snp2le): inductor, MIM capacitor, line and other structures, or a universal passive model |
| `show_model` | opens a model that was built in the viewer of its simulator: the mesh in gmsh, an openEMS model in AppCSXCAD |
| `show_fields` | opens fields, currents and temperatures in the field viewer of setupSim, or writes a picture of them that the assistant can read. Can cut the model open at a layer |
| `list_stackups` | the stackup files that ship with gds2sim |
| `describe_stackup` | the layers of a stackup file with GDS layer, material and heights, the dielectrics, materials and variables |
| `show_stackup` | opens a stackup file in the Stackup Editor of setupSim |
| `show_sparameters` | opens the S-parameter files of a model as plots in the result viewer of setupSim |

The guide for assistants of gds2sim (`AGENTS.md`) is the resource `gds2sim://agents-guide`. Its two sections on choosing settings and on what to ask the designer are also the short resource `gds2sim://choosing-settings`, which an assistant reads before it sets conductor model, FEM order or mesh size.

A model is a model script, or a settings file of setupSim (`.simcfg`, `.tsimcfg`). For a settings file, the tools write its model script first, as Create Model of setupSim does. A script that was changed by hand since then is kept, and is the model.

Runs and targets are those of setupSim: a run that the assistant started shows up there, and the other way round. A run goes on when the server ends, and so does a build.

## What it doesn't do yet

- Make a new settings file from a layout.
- Propose ports, check a layout, simplify it.
- Plots of S-parameters, pictures of the model and the fields.

## A thin server

`tools.py` has one function per tool. Each one only calls the library, as setupSim does, and returns plain data; its docstring is what the assistant reads. `server.py` offers the functions of the table `TOOLS`. A new tool is a function and an entry in that table. The server has no knowledge of models: a new simulator in the library needs no change here.

## Try it

In the environment of gds2sim:

```
pip install -e mcp_server
python -m pytest mcp_server/tests
gds2sim_mcp          # the server, over stdio
```
