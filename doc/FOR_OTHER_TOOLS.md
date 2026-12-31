# gds2sim for other tools

For developers of programs that use gds2sim, such as EMStudio.

## What it gives your program

[EMStudio](https://github.com/IHP-GmbH/EMStudio) and other programs build on gds2palace and gds2openEMS too. Today they need their own copy of much that these packages know: the list of settings, how each solver is started, where its results are. A copy gets out of date with every new version. gds2sim gives this information to other programs, in the same form for every simulator.

| What another tool needs | Today | With gds2sim |
|---|---|---|
| The settings of a simulator | Keeps its own list | Asks gds2sim: name, meaning, default, limits and choices, as JSON |
| Errors and warnings | Has only the printed text | Gets each one with the setting or layer it belongs to (*) |
| What a simulator can do, for example port walls | Has it built in | Asks gds2sim, as JSON |
| Starting and stopping a simulation | Own code for each solver | One way for all, on this computer, in WSL or on a server (*) |
| State, memory and log of a simulation | Has only the printed text of each solver | Two files in the model folder, the same for all, for a simulation that gds2sim started |
| S-parameters, fields, temperatures | Looks in the folders of each solver | Gets a list of the results and can read them (*) |

(*) For programs in Python, or through a few lines of Python. The rest works from any programming language: it is a command or a file.

**The present way stays.** A tool that writes model scripts for gds2palace or gds2openEMS and starts them can go on doing so. It can take over the new parts one by one. The list of settings is a good first step: it is enough to make an input field with its list, its name and its tool tip.

**The benefit:** a new setting, or even a new simulator, can appear in the other tool with little or no extra work. setupSim uses the same interface, so a complete program has already tested it.

**Where this stands:** the interface works and can still change until the release. EMStudio has not been changed for it or tried with it, and this needs its maintainer. Details are in the [architecture document](architecture/README.md#7-simulators).

## The two commands

Two commands say which simulators there are and which settings each one has. They print JSON, so the program can be written in any language.

```
python -m gds2sim.simulators --json               the simulators and what each one supports
python -m gds2sim.core.settings palace --json     the settings of one simulator
```

Start them with the `python` of the environment that gds2sim is installed in. Both take a moment only: they load no solver and no gmsh. The output is plain ASCII (`µ` is written as `\u00b5`), and the exit code is 0. A C++ program with Qt reads it with `QJsonDocument::fromJson()`. Without `--json`, both print a list for people. Don't parse that one, its form can change at any time.

In Python, the same data is `gds2sim.simulators.as_data()` and `gds2sim.core.settings.for_programs("palace")`.

A simulator that is experimental is not in this list: its results were compared with another solver for a few models only. Today that is `mom25d` ([MoM 2.5D](mom25d.md)). Its scripts call `create_mom25d()`, and a settings file names it with `"simulator": "mom25d"`.

## Both outputs

| Field | Meaning |
|---|---|
| `format` | the format of the data, now 1 |
| `gds2sim` | the version of gds2sim, for an "About" window or an error report |

**The format number** goes up when a field is removed, renamed or gets another meaning. Check it, and tell the user when it is higher than the one that your program knows. New fields, settings and simulators can come without a new number: ignore fields that you don't know. Until the first release of gds2sim, the format can still change.

## The simulators

`simulators` is a list with one entry for each simulator:

| Field | Meaning | Example |
|---|---|---|
| `name` | its name in commands and files | `"elmer_thermal"` |
| `label` | its name for the user | `"Elmer thermal"` |
| `physics` | `"em"` or `"thermal"` | |
| `script_package` | the package that its model scripts import | `"gds2sim.palace"`, `"gds2sim.openems"` |
| `script_function` | the function that a model script calls to build the model | `"create_palace"` |
| `model_folder` | the folder next to the script where the model folders are | `"palace_model"` |
| `capabilities` | what it supports, see below | |

`capabilities`: offer in your program only what the simulator has.

| Field | Meaning |
|---|---|
| `ports` | ports in the plane of a layer, and via ports |
| `multielement_ports` | several shapes on one port layer |
| `port_walls` | calibrated ports at the side of the simulation box |
| `port_selection` | it can solve only some of the ports |
| `heat_sources` | heat sources and fixed temperatures |
| `sheet_resistors` | `"yes"`, `"no"`, or `"left out"`: such layers are not in the model |
| `loss_tangent` | dielectric loss tangent |
| `fem_orders` | possible values of the setting `order`; empty: no such setting |
| `conductor_models` | possible values of the setting `conductor_model`; empty: conductors are always volumes |
| `adaptive_frequency_sweep` | it solves a few frequencies and calculates the others |
| `adaptive_mesh_refinement` | it can refine the mesh by itself |
| `open_boundaries` | the names of its absorbing boundaries |
| `wall_boundaries` | the names of its metal and symmetry walls |
| `field_output` | when it writes fields, as a text for the user |

## The settings

`simulator` is the name that was asked for, and `settings` is a list. The order is the one in which a program can show them. One entry, shortened:

```json
{
  "key": "order",
  "type": "int",
  "default": 2,
  "required": false,
  "choices": [1, 2, 3],
  "choice_labels": ["faster, less accurate (N=1)", "recommended (N=2)", "slower, most accurate (N=3)"],
  "minimum": null,
  "maximum": null,
  "unit": "",
  "label": "Mesh basis function",
  "help": "1: only for a quick check, 2: recommended, 3: most accurate and slowest.",
  "group": "Mesh",
  "level": "basic"
}
```

What an input field needs:

| Field | Meaning |
|---|---|
| `key` | the name in a model script: `settings['order']` |
| `label`, `help` | the name of the field, and its tool tip |
| `group` | the heading that it belongs to |
| `level` | `"basic"`, `"advanced"` or `"expert"`. setupSim shows the basic ones, and the advanced ones on request |
| `type` | `"float"`, `"int"`, `"bool"`, `"text"`, `"list"` or `"dict"` |
| `choices`, `choice_labels` | the allowed values, and a text for each. Empty: no fixed list. `choices` without texts: show the values |
| `minimum`, `maximum` | limits, `null`: none |
| `exclusive` | true: the limits themselves are not allowed |
| `limit_note` | the reason for a limit, for your error message |
| `unit` | the unit in a model script. `"drawing units"`: lengths as drawn in the layout, normally µm. `"°C"`: a temperature |
| `gui_unit` | the unit that setupSim shows. Only `"GHz"` differs in size from the script's unit (`"Hz"`) |

Values and defaults:

| Field | Meaning |
|---|---|
| `required` | true: there is no default, the script must have this setting |
| `default` | the value when the script doesn't set it. `null`: no fixed value |
| `default_text` | what happens without the setting, as a text for the user, e.g. `"the top cell"`. Empty: `default` says it |
| `gui_default` | the start value that setupSim offers for a new model, `null`: the default. In the unit of the script |
| `per_side` | 4 or 6: the setting is a list with one value for each side of the box, in the order xmin, xmax, ymin, ymax, zmin, zmax. `choices` and limits hold for each value. 0: not such a setting |
| `one_for_all` | with `per_side`: one value in place of the list is allowed too |
| `active_if` | the setting is only used when another one has some value: `["order", ">", 1]`, with `"=="`, `">"`, `"contains"` or `"set"` (the other one has a value that is not empty; the third entry is null). Empty: always used |
| `on_invalid` | what gds2sim does with a wrong value: `"stop"`, `"default"` (a warning, and the default is used) or `""` (not checked) |

Where it belongs:

| Field | Meaning |
|---|---|
| `scope` | `"model"`: changes the result. `"run"`: how the solver runs on this computer. `"control"`: what the script does. `"preference"`: the user's choice for all models |
| `read_by` | the function of the script that gets the value: `"create_model"` (all that is in the dictionary `settings`), or `"read_gds"` and `"read_substrate"`, where it is a parameter |

## Settings files and model scripts

Programs that write or read settings files (`.simcfg`, `.tsimcfg`) find these keys at the top level of files that setupSim wrote. The first two are new, the last one is also in files of setupEM:

| Key | Meaning |
|---|---|
| `simulator` | the simulator by its name, only if it is not Palace or Elmer, for example `"openems"`. Without it, `elmer_mode` says Palace or Elmer as before. A program that doesn't have this simulator should say so and not open the file as a Palace model |
| `script_state` | checksum of the model script, so that setupSim knows whether it was changed by hand |
| `written_with` | the file name of the model script that was made from this file |

**A port number can appear twice** in the list `ports`, with different `source_layernum`: that is one port with the shapes of both layers in parallel, for example the two halves of a GSG pad. Each entry has its own `direction`, and `port_Z0` and `voltage` are the same in all of them: they are for the whole port. Read the list entry by entry, not into a table by port number, which would lose a part. A program that can't have such ports should say so and not open the file. The same holds for the `simulation_port()` calls of a model script.

**The settings file is the model**: setupSim opens, changes and saves it, and the script is made from it.

**Name the settings file like the layout file** (`coil.gds`, `coil.simcfg` or `coil.tsimcfg`). setupSim then finds it for every other model of the same layout, and offers the new ports there.

**When you write a file again** that exists already, for example at a new export: keep all keys that you don't know, and change only what comes from the layout. The stackup must fit the simulator that the file names.

**Which simulator a model script is for** can be told by the function that it calls: `create_palace()`, `create_elmer()`, `create_elmer_thermal()` or `create_openems()`. The name of the file or a setting doesn't say it. The list is in the field `script_function` of `python -m gds2sim.simulators --json`. Scripts of setupSim import `gds2sim.palace` or `gds2sim.openems`: they need gds2sim and don't run with gds2palace or gds2openEMS.

## For EMStudio

EMStudio keeps these lists in its files `keywords/<solver>.csv`. Its columns are here: name = `key`, description = `help`, topic = `group`, default = `default` (or `default_text`), required = `required`. Entries that only EMStudio has, such as `start_simulation`, stay in its own list.

## More

- Starting a simulation, its state and its log: [Running](architecture/README.md#10-running)
- Building models and reading results in Python: [Simulators](architecture/README.md#7-simulators), [Results](architecture/README.md#11-results)
