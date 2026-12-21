# Handover: gds2sim and setupSim

State of 2026-12-20, after the project file was taken out and the settings file became the model. For whoever continues this work.

Read first, in this order: [README.md](../README.md), [CLAUDE.md](../CLAUDE.md) (rules, folders, how fixes come over, tests), [architecture/README.md](architecture/README.md) (design), [architecture/migration.md](architecture/migration.md) (the steps and what each one found), [CHANGES.md](CHANGES.md) (what differs from gds2palace, gds2openEMS and setupEM). This page only says where the work stands and what is open.

## What it is

gds2sim is the next generation of gds2palace, gds2openEMS and setupEM: one library for all simulators (AWS Palace, Elmer EM, Elmer thermal, openEMS), and one GUI, setupSim, for EM and thermal models. The stackup code is its own package, simstackup (`../simstackup`, Apache 2.0, own private repository).

Old model scripts keep running: `compat/gds2palace` and `compat/gds2openEMS` are stand-ins with the old package names. setupSim doesn't need them: it imports gds2sim, and gives gds2sim to a script that says gds2palace or gds2openEMS.

## Rules that the user set

- **Kept separate.** Next-generation work goes into `gds2sim` and `simstackup` only. gds2palace, gds2openEMS, setupEM, gds2palace_mcp and klayout_em_export are not changed for it. They get their normal fixes and releases, and those come over with the tools in `tools/`.
- **Own Python environment**, `d:\venv\gds2sim`. The stand-ins are never installed into `d:\venv\palace` or `d:\venv\openems`, and never uploaded to PyPI.
- **Private repositories** under `volkermuehlhaus-claude`, no upstream. Ask before every push.
- A problem that is also in gds2palace is fixed there first.
- Every difference from the old packages gets an entry in `doc/CHANGES.md`.
- Names of settings ignore capitals, for all simulators.
- No easyMesh in gds2sim (no longer supported). gds2openEMS keeps it.
- The designer chooses the stackup file. setupSim never swaps it when the simulator changes, it only writes a note.
- Not wanted, don't propose again: posting to Elmer issue 1044, a setupEM command line with subcommands, a CI job that builds wheels, one GitHub account for everything.

## Where the steps stand

| Step | What | State |
|---|---|---|
| 1 | Settings described once (`core/settings.py`) | done |
| 1b | simstackup | done, not on PyPI |
| 2 | `create_model()` split into steps | done |
| 3 | Simulator classes for Palace and Elmer | done |
| 4 | Folders of the design, `run` and `results` | done |
| 5 | openEMS in the library | done |
| 6 | setupSim | done |
| 7 | Electro-thermal simulation | not started |
| 8 | Release | not started |

Step 7 and step 8 wait for the user's word. Don't start one without it.

## What was done last (2026-12-18 and 2026-12-19)

| Commit | What |
|---|---|
| `fe5d8a5` | openEMS in the window of setupSim: tabs, short script form `create_openems()`, settings file names the simulator |
| `b6d8c27` | openEMS boundaries as for Palace (one boundary for all six sides, "Advanced..." for single sides); engine as a list; easyMesh removed |
| `ad9238c` | no Python warning at the start of an openEMS run |
| `ae5b438` | Preferences: one generated tab of start values per simulator, stored per simulator |
| `7eb797d` | one form of the model script, with `start_simulation`; `run_openems` in the folder of an openEMS model; `--combine` for the run scripts of all EM simulators |
| `bf14681`, `4e595a6` | the Mesh tab scrolls; the preview button names the viewer |
| `c74a205`, `971f933`, `2762b5b` | openEMS: Start Simulation creates the model files first; the preview says that it is in progress, a second click is refused; no question about old results |
| `2cc596e` | lists of simulators and settings as JSON for other programs, such as EMStudio ([FOR_OTHER_TOOLS.md](FOR_OTHER_TOOLS.md)) |
| `a627e41` and before | setupSim imports gds2sim directly, new Palace and Elmer scripts start with `from gds2sim.palace import *` |
| `23632ad`, `1e2a5b0` | a script edited in place can be typed in the Code tab |
| the commit after them | "Edit this script in place" above a generated script; links from grey fields to the line in the script |

**2026-12-20, on the branch `one-file-per-model`**: the project file (`.simproj`) is gone. The review found that a project kept the old ports after a new export. A link between project and settings files solved it (branch `export-link`, not merged, not pushed), but the user found it too complicated and decided: **a settings file is the model, the script is the result, no project file**. Don't propose a project file again. The reasons are in the [design](architecture/README.md#settings-file-and-script), the behaviour in [Settings files in the window](architecture/README.md#settings-files-in-the-window).

**2026-12-20, on the branch `openems-port-walls`** (merged into `main`): calibrated port walls for openEMS, in the library and in setupSim. Plan: `C:\Users\volker\.claude\plans\openems_port_walls.md`. The accuracy check against Palace is done, results in the plan. One run was also done through the window (two coupled lines: calibration lines, model, Model Fit and Feed lines). Two fixes from this work are also in gds2openEMS, pull request #88: S-parameters from the waves of all ports, and the resonance estimation that could stop too early.

**2026-12-20, later**: the Code tab has colours, tooltips, suggestions while typing, and Ctrl+click on a setting goes to its field. **File > Examples** has 25 examples with model sizes for a notebook with 4 cores (how they were made and rated: the row `gui/src/setupsim/examples/` in [CLAUDE.md](../CLAUDE.md)). The run of all examples found that an openEMS model with one port wrote no `.s1p` file; fixed, also in gds2openEMS (pull request #89).

**2026-12-21**: the speed test of the openEMS engines has a small and a large model (a rough guide only, user). **Field output for openEMS** (plan: `C:\Users\volker\.claude\plans\openems-field-dump.md`): `fdump` and `fdump_fields` as settings, check boxes in setupSim, VTK files for 1 W incident per excited port, shown by the field viewer (`--source openems`). The scaling uses the incident voltage that openEMS measures at the port (`CalcPort`), not 1/port length: the pulse spectrum and the port feed make the voltage at the port several times what 1 V/m times the length gives.

Also decided: openEMS models stay in the `.simcfg` file, and there will be one stackup for FDTD and FEM in the end (so the KLayout plug-in is not changed for openEMS stackups).

In the KLayout plug-in (pull request #26 there, merged 2026-12-20, not released yet): a new export also updates the other settings files in the folder that read the same layout file and still have the ports of the export before. For thermal models it moves the heat sources to their new layers, each model with its own powers. Plan: `C:\Users\volker\.claude\plans\one-file-per-model.md`. Without it, setupSim says when a model has other ports than the export.

Left for the time of the release, because it needs changes in other programs: KLayout's Create Circuit finds only results of Palace, its button says setupEM, and EMStudio takes a short openEMS script for a Palace script.

A folder that was copied: the target folder in a settings file (`sim_path`) is an absolute path, so a copied model is still written into the old folder. As in setupEM, not solved.

## How to start and test

```bash
# the GUI
/d/venv/gds2sim/Scripts/setupSim.exe                       # or: --simulator openems | elmer | elmer_thermal

# library tests, 100 s
cd /d/github-claude/gds2sim
/d/venv/gds2sim/Scripts/python.exe -m pytest

# setupSim tests, 2 min, no windows on the screen
cd gui
QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1 /d/venv/gds2sim/Scripts/python.exe -m pytest tests -q -p no:cacheprovider --continue-on-collection-errors
```

Results:

| Tests | Result |
|---|---|
| setupSim (`gui/tests`) | 801 passed, 7 skipped |
| library (`tests`) | 460 passed, 3 skipped |
| tests of gds2openEMS, run with gds2sim | 169 passed |
| tests of gds2palace, run with gds2sim | 492 passed, and 26 examples (see `CLAUDE.md`) |
| tests of setupEM, run on top of gds2sim | 536 passed, 6 skipped |

The commands for the last three are in `CLAUDE.md`. They must be the tests of the version that gds2sim includes. The checkouts of the three old repositories are on topic branches at the moment, so the tests were run from exports of `upstream/main`.

Use the `python.exe` of the environment. `python` without a path hangs on this machine.

## Known gaps

- **Starter scripts on Linux: tried on 2026-12-19** on hpz2 (`~/claude/gds2sim/starter_test`, own Python environment there). `run_sim` with Palace 0.20 (port wall line: two calibration standards and the model, 107 s) and `run_openems` with openEMS (line example, two ports, 26 s, `.s2p` identical to the one from Windows). `--combine` wrote identical files again in 0.2 s, without touching the solver results. `run_elmer` on Linux was only tried with stand-in programs.
- **Not tried on screen.** The openEMS box sides, the new Preferences window and Preview with AppCSXCAD from setupSim were tried off screen or not at all. A real openEMS run from the window was done off screen (line example, two ports).
- **openEMS must be in setupSim's Python environment** (design open question 5).
- **The window of `convert2settings`** is still in the library. It was planned for setupSim.
- **openEMS field values at metal edges.** The field output has the values on the mesh points (`DUMP_MODE` 1 in `simulators/openems/fields.py`): across a port gap, a voltage from the field was 13 % low in the line example, because the points at the metal surfaces are averages. The values on the cell edges (mode 0) gave the voltage within 1.4 %, but half a cell off. Not decided by the user.
- **`runOpenEMS()` opens AppCSXCAD also with `settings['no_gui']`**, as in gds2openEMS: to be fixed there first. The split of a region is for Palace only.
- **`PML_8` sides can make openEMS unstable** next to silicon, with and without port walls. Such a run now ends with an error. Not looked into further.
- **The via array correction starts as "on" for openEMS**, as for the others in the window. Not decided by the user.
- **A Palace script with `start_simulation = True` starts nothing on Windows**: its run command is for Linux (`./run_sim`), with a line for WSL next to it as a comment, as in setupEM. Start Simulation in setupSim works. Elmer and openEMS scripts start on both.
- **One port of an openEMS model alone** (`run_openems --ports 2`) was an idea, not built.
- **`ELMER_MPI_THREADS` is not offered for thermal models.**
- **simstackup is not on PyPI**, and gds2sim finds it as the sibling folder `../simstackup`.

## Waiting for others

| What | Then |
|---|---|
| the release of klayout_em_export after 0.9.1 (pull request #26) | adapt the texts about what a new export writes: `README.md`, `doc/CHANGES.md` |

gds2sim includes gds2palace 0.17.1, gds2openEMS 0.10.0 with its changes up to 2026-12-20 (pull request #89, not released yet) and setupEM 0.27.0 with its changes up to 2026-12-20 (commit 74655c9 of its branch `settings-file-on-disk`, not released yet).

The branches `from-gds2palace`, `from-gds2openems` and `from-setupem` exist only in this working copy, not on GitHub. The tools write them. Never commit to them by hand.

## Open questions for the user

From section 15 of the design document:

1. Is there a candidate for the next simulator?
2. When gds2sim is ready: do the PyPI packages gds2palace and gds2openEMS become stand-ins, or stay next to it?
3. Does the MCP server get a new name when it supports all simulators?
4. Is the Stackup Editor in setupSim enough, without the copy in gds2openEMS?
5. Is a separate Python environment for openEMS acceptable?
6. Would the maintainer of EMStudio take generated keyword lists?

Open issues: gds2sim issue 1 (cleaner concept for layer numbers: text, and layer + purpose packed into one number).

## Things that cost time before

- Working copies have mixed line endings (some files CRLF, some LF). An editor that rewrites a whole file shows every line as changed. Check `git diff --stat` before a commit, and commit with `git -c core.safecrlf=false commit`.
- setupSim replaces `create_model` in every module named `util_simulation_setup`. The script functions (`create_palace()`, `create_openems()`, ...) must call it by that global name.
- A window is replaced when the kind of model changes (EM or thermal). Code that kept the first window asks `one_window.current(window)`.
- Tests must not read or write the preferences of the user. The fixture `program` reads none, and `gui/tests/test_start_values.py` has its own store.
- A new simulator: describe its settings in `core/settings.py`, add it to `simulator_choice.OFFERED`, and add its script function to `CREATE_FUNCTIONS` and `CREATE_CALLS` and its package to `SCRIPT_PACKAGES` (a test says so). The tabs, the script writer and the Preferences ask the simulator.
- Announce size and run time before a heavy solver run. Run openEMS on this laptop with `engine='gpu'`.
