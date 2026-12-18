# CLAUDE.md

gds2sim is the next generation of gds2palace, gds2openEMS and setupEM: one library for all simulators, later with its own GUI, setupSim. Until 2026-12-17 its name was gds2em. Start with [README.md](README.md) and [doc/architecture/](doc/architecture/README.md).

## Rules

- **Keep this work separate** (decision of the user, 2026-12-17). Next-generation changes go into this repository only, never into `gds2palace_ihp_sg13g2`, `openems_ihp_sg13g2`, `setupEM` or `gds2palace_mcp`. Those repositories only get their normal fixes and releases.
- **Own Python environment**: `d:\venv\gds2sim`. Never install gds2sim or its stand-ins into `d:\venv\palace` or `d:\venv\openems`: the stand-ins have the names gds2palace and gds2openEMS and would replace them. The environment also has the Python modules of openEMS (wheels in `D:\openEMS\python`), PySide6 and easyMesh (`D:\github\easyMesh4openEMS`), for the tests of gds2openEMS.
- **Never upload `compat/gds2palace` or `compat/gds2openEMS` to PyPI.**
- **Own change list**: add every difference from gds2palace and gds2openEMS to [doc/CHANGES.md](doc/CHANGES.md), in short designer wording.
- Private repository `volkermuehlhaus-claude/gds2sim`, no upstream.

## Folders

| Folder | Content |
|---|---|
| `src/gds2sim/` | the package, in the folders of the architecture document (section 4). From top to bottom: `scripting`, `simulators`, `mesh`, `run`, `results`, `core`. A part imports only the parts below it, `core` never imports gmsh, no simulator imports another (`tests/test_import_rules.py`; what doesn't follow the rules yet is listed there) |
| `src/gds2sim/scripting/util_simulation_setup.py` | what a model script calls: `create_palace()`, `create_elmer()`, `create_elmer_thermal()`, `create_model()`. `create_model()` only calls the simulator, prints an error and stops. The module also has every name that gds2palace's `util_simulation_setup` had. setupEM and the MCP server replace `create_model` in it, so the other three and the calibration standards must call it by this global name |
| `src/gds2sim/simulators/` | the interface `Simulator` (`base.py`) and one folder each for Palace, Elmer EM and Elmer thermal, listed in `__init__.py`. The files for the solver are written in `palace/config.py`, `elmer_em/files.py`, `elmer_thermal/files.py`, without calls to gmsh. `elmer_files.py`: the file formats of Elmer, for both. Must load without gmsh (`tests/test_simulators.py`) |
| `src/gds2sim/simulators/openems/` | the simulator `OpenEMS` (`__init__.py`: `read()`, `check()`, `build()`, `preview()`, `run_plan()`, `results()`), its run command `run.py` (the one step of the run plan: `python -m gds2sim.simulators.openems.run <folder>` solves all ports and writes the Touchstone file; also reads the progress from its lines) and the package of gds2openEMS without its two readers: own stackups, `convert2settings`. The class builds a model with `setupSimulation()` of `util_simulation_setup.py`, as model scripts do, inside `with setup.raising():`. At the end of that file, not in gds2openEMS: `create_openems()` for scripts in the short form (what setupSim writes), which calls `create_model()` by this global name, because setupSim replaces `create_model` in every module named `util_simulation_setup`; and `SIMULATOR`, which tells such a program whose models the module builds. `__init__.py` must load without the Python modules of openEMS (`tests/test_simulators.py`): the short names of gds2openEMS (`simulation_setup`, `utilities`, ...) are loaded when asked for. `util_gds_reader.py` is a small module: the reader of `core/layout` with `repair_for_gmsh` off (the repair changes openEMS meshes). The stackup reader is `gds2sim/util_stackup_reader.py`. One check leaves `convert2settings_gui.py` out (no Qt), until it moves to setupSim |
| `src/gds2sim/run/` | runs the steps of a run plan on a target (`local`, `wsl`, `ssh`): `targets.py`, `job.py` (start, status, log, stop), `worker.py` (a process of its own per run), `shell.py`, `plan.py` (`Step`, and the plan file). Knows no simulator. The record and the log of a run are files in the folder `gds2sim_run` of the model folder (`status.json`, `log.txt`; all names come from `RUN_FOLDER` and `step_file()` in `plan.py`, and a server gets the same folder). So is the plan: `Simulator.build()` writes `gds2sim_run/plan.json` for every model that can be solved (not for a preview, not for a calibration standard), and `run.read_plan(folder)` returns it, because setupSim builds a model in another process than the one that starts its run. `run.target_here(plan)`: this computer, or its WSL for a program that Windows can't run. Programs of this computer are started by full path (`shell.program()`): after `gmsh.initialize()` Windows doesn't find them by name |
| `src/gds2sim/results/` | what reading a result returns (`data.py`: `Result`, `SParameters`, `Fields`, `RunSummary`, `Temperatures`, `DeviceTemperatures`, `HeatFlow`, `ResultError`), and readers for Touchstone and VTK files. Only numpy, loaded when needed. Knows no simulator: the files of one simulator are read in `simulators/palace/results.py`, `simulators/elmer_thermal/results.py` and `simulators/elmer_results.py`, and `results()` gives each `Result` its reader. `scripts/palace_summary.py` and `scripts/thermal_summary.py` have their own readers and stay as in gds2palace |
| `src/gds2sim/mesh/gmsh/build.py` | one function for each step of a gmsh model: read, geometry, groups, mesh sizes, mesh. It is gds2palace's `util_simulation_setup.py` without the parts that moved out, so fixes from there merge into it. Its functions must not ask for the simulator (`tests/test_create_model.py`) |
| `src/gds2sim/mesh/grid/` | `meshlines.py`: the mesh lines of openEMS models, `util_meshlines.py` of gds2openEMS (only numpy; a wrong `margin` or `air_around` raises `ModelError`). `model.py`: `Model`, what `OpenEMS.read()` returns |
| `src/gds2sim/mesh/gmsh/` | also `model.py` (the data that the steps pass on: `Model`, `Geometry`, `Groups`, `MeshRequest`), `repair.py` (was `util_mesh_repair.py`), `port_walls.py` (was `util_calibration.py`) |
| `src/gds2sim/core/` | `settings.py` (the description of all settings; a model gets its settings through `resolve()`), `messages.py`, `ports.py`, `layout/gds_reader.py`, `thermal/objects.py` (heat sources, fixed temperatures), `thermal/map.py`, `thermal/devices.py`, `utilities.py`, `project.py` (the project file `.simproj`, format 2.0: `Project`, `Analysis`, `read()`, `write()`; an analysis is stored with the names of a settings file in format 1.0 and goes into one and back with `settings_file()` / `take_settings_file()`; unknown keys are kept, paths inside the project folder are relative; only the standard library) |
| `src/gds2sim/core/messages.py` | `Message` and `ModelError`. Reading and building a model raise `ModelError` and never end the program; `create_model()` prints the message and stops. So do the port classes in `core` and `read_layout()` of the GDSII reader. Warnings and notes are printed with `tell()`, never with `print()`: a line that starts with `WARNING:` or `Note:` is then also collected (`collect()`) into `model.messages` and `built.messages` |
| `src/gds2sim/core/layout/gds_reader.py` | `read_layout()` raises `ModelError`; `read_gds()` is the same for model scripts and ends the script with the message, the only place in `core` that does. The module must stay one module under the old name `util_gds_reader`: setupEM and the tests of gds2palace replace functions in it. The port classes for scripts, which stop too, are in `scripting/util_simulation_setup.py` |
| `Simulator.read(settings)` | changes nothing in the settings; at port walls it cuts the port gaps into copies of layout and ports. `create_model()` reads with `in_place=True`, which changes the script's layout as gds2palace did (the tests of gds2palace compare the model with it) |
| `src/gds2sim/util_stackup_reader.py` | only forwards to the package simstackup (`../simstackup`, own repository, Apache 2.0), and stops a script with a message on a bad file |
| `gui/` | setupSim: the package setupsim (`gui/src/setupsim`), a copy of setupEM and setupThermal with their history (step 6). Own `pyproject.toml`, tests in `gui/tests`, installed in `d:\venv\gds2sim` with `pip install --no-deps -e gui`. Commands `setupSim`, `setupSimThermal`, `setupSimStackupEditor`, `setupSimResultViewer`, `setupSimFieldViewer`. `APP_NAME` in `setupEM.py` and `setupThermal.py` stays "setupEM" / "setupThermal": it is what a settings file (`.simcfg`, `.tsimcfg`) says it is for, also in files of the KLayout plug-in. What the user sees is `PROGRAM_NAME`. Preferences are stored under `muehlhaus.com-setupSim` (`RECENT_FILES_ORG`), apart from setupEM's. It imports the library as gds2palace (the stand-in). The window has one simulator of gds2sim (`window.simulator`, `set_simulator(name)`), and the tabs and the script writer ask it (capabilities, settings, `model_folder`, `script_function`), never "Palace or Elmer?": `gui/src/setupsim/simulator_choice.py`, checked by `gui/tests/test_simulator_choice.py`. Start Simulation is one function for all simulators and both programs (`CreateModelTabBase.run_model()` in `setup_common.py`): it runs the plan of the model folder with `gds2sim.run`, `run_follower.py` follows log and state with a timer, the status line is `simulator.progress()`, and field files, run summary and the results of an earlier run come from `simulator.results()` and the plan. The tabs have no solver command, no log format and no process names of their own (`gui/tests/test_start_simulation.py`). A run goes on when the window is closed. The mesh and solver rows of the Mesh tab are not written out: `gui/src/setupsim/settings_form.py` makes them from the description of the settings (`core/settings.py`: label, unit, `help`, `choices` with `choice_labels`, limits, `level`, `active_if`), for the simulator of the window (`MeshTab.build_form()`); the box sides and the mesh size of single layers keep their own fields and windows. A new field for a setting: describe it in `core/settings.py`, not in the tab (`gui/tests/test_settings_form.py`). One program for EM and thermal models: `gui/src/setupsim/one_window.py`. The window classes of `setupEM.py` and `setupThermal.py` both stay; `change_window()` puts the window of the other kind in place of the open one when a simulator or a file of the other kind is chosen (`MainWindowBase.choose_simulator()`, `open_in_window_of()`), takes layout and stackup along and remembers what each kind had. A caller that still has the first window asks `one_window.current(window)`. The Simulator menu of both windows is `MainWindowBase.create_simulator_menu()`. Recent files and window size are stored once (`PROGRAM_SETTINGS`), the Preferences per kind (`APP_NAME`). Tests: `gui/tests/test_one_window.py`. The project file in the window: `gui/src/setupsim/project_file.py`. The open project is kept in that module, not in a window (a window is replaced when the kind changes). The tabs show one analysis as the content of a settings file (`_put()`), and `store()` takes them back, so no tab knows the project. `.simcfg` and `.tsimcfg` files stay format 1.0 and are never turned into a project without File > Save Project As. Tests: `gui/tests/test_project_file.py`. openEMS in the window (`gui/tests/test_openems_window.py`): it is one entry in `simulator_choice.OFFERED`, and what the tabs and the script writer need they ask the simulator (`script_package`, `script_start`, `mesh_kind`, its settings). The Frequencies tab shows its own fields only for settings that the simulator has and makes rows for other settings of the group "Frequencies"; the form makes one list per box side for a setting with `per_side` and `choices`; values of the Mesh tab are carried over only between simulators with the same `mesh_kind`. setupSim never changes the stackup file for the designer: `simulator_choice.stackup_note()` only looks at the file name. A new simulator also needs its script function in `CREATE_FUNCTIONS` (`script_probe.py`) and `CREATE_CALLS` (`script_model.py`), and its package in `SCRIPT_PACKAGES` (a test says so) |
| `compat/gds2palace/` | stand-in for the name gds2palace: the same modules under the old names. The table `OLD_NAMES` in its `__init__.py` says where each old module is now |
| `compat/gds2openEMS/` | stand-in for the name gds2openEMS, the same way. A module that moves out of `simulators/openems` gets an entry in its `OLD_NAMES` (so far the stackup reader and the mesh lines) |
| `tools/update_from_gds2palace.py` | brings over new commits of gds2palace |
| `tools/update_from_gds2openems.py` | the same for gds2openEMS, with the functions of the first one |
| `tools/update_from_setupem.py` | the same for setupEM, into `gui/` |
| `tests/` | tests of what is new here |
| `doc/architecture/` | design: structure, settings, steps |

## Fixes from gds2palace

A problem that is also in gds2palace is fixed there first, and then comes over:

```bash
git -C ../gds2palace_ihp_sg13g2 fetch upstream
/d/venv/gds2sim/Scripts/python.exe tools/update_from_gds2palace.py    # updates the branch from-gds2palace
git merge from-gds2palace
```

Never commit to `from-gds2palace` by hand. Each release of gds2palace conflicts in the version line of `src/gds2sim/__init__.py`: keep the one of gds2sim. After the merge, set the gds2palace version in `doc/CHANGES.md` and in `compat/gds2palace` (`pyproject.toml` and `__init__.py`), then reinstall the stand-in: `pip install --no-deps -e compat/gds2palace`.

The files have other names and folders here (table in step 4 of `doc/architecture/migration.md`). The tool still writes them with the gds2palace names, and git follows the moves: a change of `util_gds_reader.py` arrives in `core/layout/gds_reader.py` by itself. Tried on 2026-12-18.

`util_simulation_setup.py` arrives in `mesh/gmsh/build.py`, which has most of its text:

- A change in a function that is still there merges by itself.
- A change in a part that moved out (ports, heat sources, `palace_config()`, the Elmer writers, `create_palace()` and the other script functions) gives a conflict in `build.py` that shows the whole old part, against nothing. Keep the side of gds2sim there, and carry the change over by hand to the file that has the part now. `git diff main...from-gds2palace -- src/gds2sim/util_simulation_setup.py`, before the merge, shows what changed in gds2palace.
- A change inside `create_model()` can conflict, because the text now belongs to several functions, partly with less indentation. `git merge -Xignore-space-change from-gds2palace` avoids part of it. Its end (solver files, viewer, mesh conversion, calibration standards) is now in `build_gmsh_model()` and `simulators/`, and an error is `raise ModelError(text)` in place of `print()` and `exit()`: carry such changes over by hand.

A new setting in gds2palace: add it to `core/settings.py`, then run `tools/update_stand_in.py` (the tests say so).

`read_gds()` of gds2palace is `read_layout()` here (`core/layout/gds_reader.py`), and `read_gds()` only calls it. A new parameter in gds2palace conflicts in that one line: keep the name `read_layout` and its last parameter `repair_for_gmsh`, take the parameters. The polygon class and `add_rectangle()` / `add_polygon()` also have `is_via` here, for openEMS scripts.

A new warning or note in gds2palace: it comes over as `print(...)`. Change it to `messages.tell(...)`, with the setting or layer it belongs to (`tests/test_messages.py` says so). A new `exit()` in `core` or `mesh` becomes `raise ModelError(text)`.

A change of the stackup reader conflicts in `src/gds2sim/util_stackup_reader.py`: keep the file of gds2sim, carry the change over to `../simstackup/src/simstackup/reader.py` by hand, and set `__version__` in the file of gds2sim to the one of gds2palace's reader.

## Fixes from gds2openEMS

The same way, on the branch `from-gds2openems`:

```bash
git -C ../openems_ihp_sg13g2 fetch upstream
/d/venv/gds2sim/Scripts/python.exe tools/update_from_gds2openems.py
git merge from-gds2openems
```

`workflow/modules/` arrives in `src/gds2sim/simulators/openems/` (`util_meshlines.py` in `mesh/grid/meshlines.py`: git follows the move), the stackups of `XML_stackup/latest/IHP` in its folder `stackups`. The two readers of gds2openEMS are hand copies of the ones of gds2palace and are not used here: a change of `util_stackup_reader.py` there conflicts with the deleted file (keep it deleted), a change of `util_gds_reader.py` conflicts with the small module (keep the one of gds2sim). In both cases check that the change is in gds2sim already, from gds2palace: `core/layout/gds_reader.py` and simstackup. If it is only in gds2openEMS, carry it over by hand. They stay apart from `src/gds2sim/stackups/` until there is one stackup for all simulators: setupEM, the MCP server and `get_stackup_path()` list a folder, and a stackup of the other kind gives wrong models. After the merge, set the gds2openEMS version in `doc/CHANGES.md` and in `compat/gds2openEMS` (`pyproject.toml` and `__init__.py`; a test compares them with `simulators/openems/__init__.py`), then `pip install --no-deps -e compat/gds2openEMS`. What differs from gds2openEMS in the code, besides the two readers:

- A warning or note is printed with `messages.tell(...)`, also inside `_print_once()`. A new one comes over as `print(...)`: change it (`tests/test_messages.py` says so).
- In the functions that build a model (`setupSimulation()` and below, the mesh lines), `print()` and `exit()` are `raise ModelError(text)`. The functions that scripts call have `@_for_scripts`, which prints the message and ends the script. `runSimulation()` has no mark: it reads the script that called it, for the hash of the model. A new function for scripts that builds a part of the model gets the mark.
- `simulators/openems/__init__.py` is the simulator class here: a change of `__init__.py` in gds2openEMS conflicts. Keep the file of gds2sim, and take over a new version number.
- `simulators/openems/run.py` does what the run part of `runSimulation()` and the end of `runOpenEMS()` do, for a model that was built by the class: a change there (how openEMS is started, resonance estimation, the files in the folder of a port, how the S-parameters are written) merges into `util_simulation_setup.py` by itself, but must be carried over to `run.py` by hand. `tests/test_openems_run.py` runs openEMS for half a minute.
- A new setting in gds2openEMS: add it to `core/settings.py` with the default that the code has (two tests in `tests/test_settings.py` say so). Its start value in setupSim (`gui_default`) is the value that most example scripts use.
- `util_utilities.create_sim_path()` has the parameter `dirname` here, and `util_simulation_setup.py` ends with `SIMULATOR`, `create_model()` and `create_openems()`, which gds2openEMS doesn't have. A change of gds2openEMS at the end of that file can conflict: keep both.

## Fixes from setupEM

The same way, on the branch `from-setupem`:

```bash
git -C ../setupEM fetch upstream
/d/venv/gds2sim/Scripts/python.exe tools/update_from_setupem.py
git merge from-setupem
```

The repository of setupEM arrives in `gui/`, its package `src/setupEM` in `gui/src/setupsim`. What differs from setupEM, and conflicts when setupEM changes the same line:

- The package name where it is imported or started: `from setupsim import ...`, `python -m setupsim.join_pieces`. A new test of setupEM comes over with `setupEM` in these places: change it, and a path to a sibling repository needs one `..` more (`gui/tests` is one folder deeper).
- `gui/pyproject.toml`, the version line in `__init__.py` (keep the one of setupsim, and set `SETUPEM_VERSION` there and the setupEM version in `doc/CHANGES.md`), `PROGRAM_NAME`, the command names in the argument parsers, `RECENT_FILES_ORG`, and `show_version()` in `setupEM.py` and `setupThermal.py`: no look-up on PyPI, and never the advice `pip install gds2palace --upgrade`, which would replace the stand-in in this environment.
- Never rename `APP_NAME` or the `application` value of settings files.
- The simulator: setupEM's `setPalaceMode()` / `setElmerMode()` and `PalaceMode` / `ElmerMode` are one line each here, on top of `set_simulator()`, so new code of setupEM that uses them works. But a new `if self.MainWindow.ElmerMode:` outside the Create Model tab fails `gui/tests/test_simulator_choice.py`: change it to a question to `window.simulator`. A change in the bodies of `setPalaceMode()` / `setElmerMode()` conflicts: carry it over to `simulator_changed()` of the tab. The script writer's third parameter is the simulator; `True` / `False` as in setupEM still work.
- One program for both kinds (`one_window.py`): in `load_configuration_from_file()` a file of the other kind is not refused but opened by the window of that kind (`open_in_window_of()`), so a change of setupEM in the "Wrong application" message or in the question "Import anyway?" conflicts: keep the side of setupsim. The Simulator menu of setupEM (`create_additional_menus()`) is `create_simulator_menu()` of the base class here, and setupThermal's Tools > Check Elmer Installation is the entry of that menu. `open_main_window()` of both modules ends with `one_window.current(win)`. A new test of setupEM that expects one of the two messages is changed to expect the other window.
- The project file (`project_file.py`): `setup_common.py` has a few lines that ask `_project_file()`: in `create_menu_bar()` (Save Project As, the menu Analysis), `load_configuration_from_file()` (a `.simproj` file; `leave_current_script()` closes the project), `new_configuration()`, `_open_piece_set()`, `save_current_file()`, `config_has_unsaved_changes()`, `confirm_unsaved_config()`, `save_user_inputs_to_file()`, `setWindowTitle()`, `_update_in_place_menu()`, `choose_simulator()`, and the first entry of `RECENT_SECTIONS`. A change of setupEM next to one of them can conflict: keep both. New code of setupEM that gives the window another model (as New and Open do) must call `_project_file().close(self)`.
- The Create Model tab: a change of setupEM in how the solver is started or followed (`run_model()` of setupEM and setupThermal, the status line with `_parse_palace_status_line()` and its patterns, `_poll_palace_memory()`, the memory limit and `palace_pkill_commands()`, `_resolve_palace_field_files()` / `_resolve_elmer_field_files()`, `_previous_result_targets()`, the checks `_check_run_script_ready()`, `_check_command_on_path()`, `_check_wsl_commands_ready()`, `elmer_environment()`) conflicts with code that is gone here. Keep the side of setupsim, and carry the change over to the library: a new line of a solver's log to `simulators/palace/progress.py` or `simulators/elmer_progress.py`, how a solver is started to `run/targets.py`, how it is measured or ended to `run/worker.py` and `run/shell.py`, which files are results to `results()` of the simulator. `tests/test_status_line.py` of setupEM is deleted here: its log lines are in `tests/test_progress.py` of the library. `on_finished()` still tells by `_process_purpose` what has ended; the end of a run arrives there with "run_simulation" (`_on_run_finished()`), so new code of setupEM at the end of a simulation works.
- openEMS in the window: `FrequenciesTab` (`simulator_changed()`, `save_values()`, `load_values()`) asks `self.has(key)` before it uses the fields of fstep, fpoint and fdump, and has `more_form` for generated rows. `_update_viewer_button()` asks the kind of field output. In `load_configuration_from_file()`, the settings that a script import reads (`import_mapping`) get every setting with a generated row, and an openEMS script in the long form gives an openEMS model (`simulator_choice.of_script()`; `_in_place_problem()` asks `model.sets_up_openems_itself`). `script_probe.py`: `_child()` is split into `_replace_slow_steps()` (for each package of `SCRIPT_PACKAGES` that the script names) and `_run_child()`, so a change of setupEM in `_child()` conflicts: carry it over. `run_with_overrides.py`: `_record_model()` takes the simulator from `SIMULATOR` of the script's module, `_starts_solver()` knows `python -m gds2sim.simulators.<name>.run`. Check Solver Installation is `check_selected_solver()`. A change of setupEM next to one of these can conflict: keep the side of setupsim and carry the change over.
- The Mesh tab: a change of setupEM in the rows for mesh, AMR, solver or Elmer (`MeshTab.__init__`, the first half of `save_values()` and `load_values()`, `on_meshorder_changed()`), or in the rows of setupThermal's Mesh tab (mesh sizes, device heat sources, solver, heat flux output), conflicts with code that is gone here. Keep the side of setupsim, and carry the change over to the description of the setting in `src/gds2sim/core/settings.py` (a text, a limit, a start value, a new choice) or, for a new setting, add it there. The fields still have setupEM's names (`refinement_edit`, `mesh_order_box`, ...: `MeshTab.SETUPEM_FIELD_NAMES`; in the thermal tab `SETUPTHERMAL_FIELD_NAMES`, where `solver_box` and `heat_flux_checkbox` are No / Yes lists), None when the simulator doesn't have the setting. The thermal tab saves its settings in setupThermal's order (`SAVE_ORDER`), because the thermal script has them in the order of saving. The boundary group and its windows are unchanged and merge by themselves. The golden records of `gui/tests/test_script_writer.py` stay setupEM's: the test leaves out the settings of the other simulator, which setupsim doesn't save.

## Tests

```bash
# what is new here, 80 s (half a minute of it are two openEMS runs)
/d/venv/gds2sim/Scripts/python.exe -m pytest

# also the runs on a server (leaves small folders in ~/claude/gds2sim/test_runs there)
GDS2SIM_TEST_SSH=hpz2 /d/venv/gds2sim/Scripts/python.exe -m pytest tests/test_run.py

# old scripts: the tests of gds2palace, run with gds2sim (2 min, examples 5 min)
cd ../gds2palace_ihp_sg13g2
PYTHONDONTWRITEBYTECODE=1 /d/venv/gds2sim/Scripts/python.exe -m pytest tests -q -p no:cacheprovider
PYTHONDONTWRITEBYTECODE=1 /d/venv/gds2sim/Scripts/python.exe -m pytest tests -m examples -q -p no:cacheprovider

# old openEMS scripts: the tests of gds2openEMS, run with gds2sim (30 s). They must be the tests of the version that
# gds2sim includes: when the checkout there is on another branch, export upstream/main with git archive and run that
cd ../openems_ihp_sg13g2
PYTHONDONTWRITEBYTECODE=1 QT_QPA_PLATFORM=offscreen /d/venv/gds2sim/Scripts/python.exe -m pytest tests -q -p no:cacheprovider

# today's setupEM on top of gds2sim (1 min); python -m setupEM starts the GUI the same way
cd ../setupEM
export PYTHONPATH='D:\github-claude\simstackup\src;D:\github-claude\gds2sim\src;D:\github-claude\gds2sim\compat\gds2palace'
/d/venv/palace/Scripts/python.exe -m pytest -q -p no:cacheprovider
```

PYTHONPATH changes only that one shell, the palace environment stays as it is.

```bash
# setupSim (80 s), without windows on the screen
cd gui
QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1 /d/venv/gds2sim/Scripts/python.exe -m pytest tests -q -p no:cacheprovider --continue-on-collection-errors
```

Until setupEM's pull request 91 (stackup names of gds2palace 0.17.0) is merged there and brought over, four test files don't load: `test_piece_set.py`, `test_port_walls.py`, `test_relative_paths.py`, `test_save_current_file.py`. The others pass (615). The tests write preferences to `muehlhaus.com-setupSim` in the registry, not to those of setupEM.

A change that should not change models is compared with the code before it: record the calls to gmsh and the other files of the model, for several settings and simulators. The 3D mesh itself differs from run to run. For openEMS, run the example scripts of gds2openEMS with `preview_only`, without the viewer, in both environments, and compare the model files: they are the same byte for byte, except for folder names in them.

Use the `python.exe` of the environment. `python` and `python3` without a path are Microsoft Store placeholders on this machine and hang.
