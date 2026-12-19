# Handover: gds2sim and setupSim

State of 2026-12-19, after the first days of using openEMS in setupSim. For whoever continues this work.

Read first, in this order: [README.md](../README.md), [CLAUDE.md](../CLAUDE.md) (rules, folders, how fixes come over, tests), [architecture/README.md](architecture/README.md) (design), [architecture/migration.md](architecture/migration.md) (the steps and what each one found), [CHANGES.md](CHANGES.md) (what differs from gds2palace, gds2openEMS and setupEM). This page only says where the work stands and what is open.

## What it is

gds2sim is the next generation of gds2palace, gds2openEMS and setupEM: one library for all simulators (AWS Palace, Elmer EM, Elmer thermal, openEMS), and one GUI, setupSim, for EM and thermal models. The stackup code is its own package, simstackup (`../simstackup`, Apache 2.0, own private repository).

Old model scripts keep running: `compat/gds2palace` and `compat/gds2openEMS` are stand-ins with the old package names.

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
| 7 | Electro-thermal analysis | not started |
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

## How to start and test

```bash
# the GUI
/d/venv/gds2sim/Scripts/setupSim.exe                       # or: --simulator openems | elmer | elmer_thermal

# library tests, 80 s
cd /d/github-claude/gds2sim
/d/venv/gds2sim/Scripts/python.exe -m pytest

# setupSim tests, 80 s, no windows on the screen
cd gui
QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1 /d/venv/gds2sim/Scripts/python.exe -m pytest tests -q -p no:cacheprovider --continue-on-collection-errors
```

Results:

| Tests | Result |
|---|---|
| setupSim (`gui/tests`) | 646 passed, 6 skipped, 4 files don't load (see below) |
| library (`tests`) | 448 passed, 3 skipped |
| tests of gds2openEMS, run with gds2sim | 169 passed |
| tests of gds2palace, run with gds2sim | 434 passed, 33 skipped |
| tests of setupEM, run on top of gds2sim | 533 passed, 6 skipped |

The commands for the last three are in `CLAUDE.md`. They must be the tests of the version that gds2sim includes. The checkouts of the three old repositories are on topic branches at the moment, so the tests were run from exports of `upstream/main`.

Use the `python.exe` of the environment. `python` without a path hangs on this machine.

## Known gaps

- **Four test files of setupSim don't load**: `test_piece_set.py`, `test_port_walls.py`, `test_relative_paths.py`, `test_save_current_file.py`. They name stackup files that gds2palace 0.17.0 renamed. setupEM pull request 91 corrects them. With the names mapped by hand they give 45 passed, 2 failed (both from the name mapping).
- **Starter scripts on Linux: tried on 2026-12-19** on hpz2 (`~/claude/gds2sim/starter_test`, own Python environment there). `run_sim` with Palace 0.20 (port wall line: two calibration standards and the model, 107 s) and `run_openems` with openEMS (line example, two ports, 26 s, `.s2p` identical to the one from Windows). `--combine` wrote identical files again in 0.2 s, without touching the solver results. `run_elmer` on Linux was only tried with stand-in programs.
- **Not tried on screen.** The openEMS box sides, the new Preferences window and Preview with AppCSXCAD from setupSim were tried off screen or not at all. A real openEMS run from the window was done off screen (line example, two ports).
- **openEMS must be in setupSim's Python environment** (design open question 5).
- **The window of `convert2settings`** is still in the library. It was planned for setupSim.
- **No field output for openEMS** from the window. Port walls and the split of a region are for Palace only.
- **The via array correction starts as "on" for openEMS**, as for the others in the window. Not decided by the user.
- **A Palace script with `start_simulation = True` starts nothing on Windows**: its run command is for Linux (`./run_sim`), with a line for WSL next to it as a comment, as in setupEM. Start Simulation in setupSim works. Elmer and openEMS scripts start on both.
- **One port of an openEMS model alone** (`run_openems --ports 2`) was an idea, not built.
- **`ELMER_MPI_THREADS` is not offered for thermal models.**
- **simstackup is not on PyPI**, and gds2sim finds it as the sibling folder `../simstackup`.

## Waiting for others

| What | Then |
|---|---|
| gds2palace pull request 154 (0.17.1: Elmer sheet resistors, S-matrix fix) | bring over with `tools/update_from_gds2palace.py`, set the version in `doc/CHANGES.md` and `compat/gds2palace` |
| setupEM pull requests 91 (stackups at 300 µm, 0.27.0) and 92 | bring over with `tools/update_from_setupem.py`; the four test files then load |
| gds2openEMS pull request 86 | bring over with `tools/update_from_gds2openems.py` |

gds2sim includes gds2palace 0.17.0, gds2openEMS 0.10.0 and setupEM 0.26.0 today.

The branches `from-gds2palace`, `from-gds2openems` and `from-setupem` exist only in this working copy, not on GitHub. The tools write them. Never commit to them by hand.

## Open questions for the user

From section 15 of the design document:

1. Is there a candidate for the next simulator?
2. When gds2sim is ready: do the PyPI packages gds2palace and gds2openEMS become stand-ins, or stay next to it?
3. Does the MCP server get a new name when it supports all simulators?
4. Is the Stackup Editor in setupSim enough, without the copy in gds2openEMS?
5. Is a separate Python environment for openEMS acceptable?
6. Would the maintainer of EMStudio take generated keyword lists?
7. Which package name do new Palace and Elmer scripts import after the release? Proposal: `gds2sim.palace`, as `gds2sim.openems` for openEMS. Old names keep working.

Open issues: gds2sim issue 1 (cleaner concept for layer numbers: text, and layer + purpose packed into one number).

## Things that cost time before

- Working copies have mixed line endings (some files CRLF, some LF). An editor that rewrites a whole file shows every line as changed. Check `git diff --stat` before a commit, and commit with `git -c core.safecrlf=false commit`.
- setupSim replaces `create_model` in every module named `util_simulation_setup`. The script functions (`create_palace()`, `create_openems()`, ...) must call it by that global name.
- A window is replaced when the kind of model changes (EM or thermal). Code that kept the first window asks `one_window.current(window)`.
- Tests must not read or write the preferences of the user. The fixture `program` reads none, and `gui/tests/test_start_values.py` has its own store.
- A new simulator: describe its settings in `core/settings.py`, add it to `simulator_choice.OFFERED`, and add its script function to `CREATE_FUNCTIONS` and `CREATE_CALLS` and its package to `SCRIPT_PACKAGES` (a test says so). The tabs, the script writer and the Preferences ask the simulator.
- Announce size and run time before a heavy solver run. Run openEMS on this laptop with `engine='gpu'`.
