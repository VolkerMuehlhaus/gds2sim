# CLAUDE.md

gds2sim is the next generation of gds2palace, gds2openEMS and setupEM: one library for all simulators, later with its own GUI, setupSim. Until 2026-12-17 its name was gds2em. Start with [README.md](README.md) and [doc/architecture/](doc/architecture/README.md).

## Rules

- **Keep this work separate** (decision of the user, 2026-12-17). Next-generation changes go into this repository only, never into `gds2palace_ihp_sg13g2`, `openems_ihp_sg13g2`, `setupEM` or `gds2palace_mcp`. Those repositories only get their normal fixes and releases.
- **Own Python environment**: `d:\venv\gds2sim`. Never install gds2sim or its stand-in into `d:\venv\palace` or `d:\venv\openems`: the stand-in has the name gds2palace and would replace it.
- **Never upload `compat/gds2palace` to PyPI.**
- **Own change list**: add every difference from gds2palace to [doc/CHANGES.md](doc/CHANGES.md), in short designer wording.
- Private repository `volkermuehlhaus-claude/gds2sim`, no upstream.

## Folders

| Folder | Content |
|---|---|
| `src/gds2sim/` | the package. File names are still those of gds2palace, so that fixes can be merged |
| `src/gds2sim/util_settings.py` | the description of all settings; `create_model()` gets its settings through `resolve()` |
| `src/gds2sim/util_simulation_setup.py` | one function for each step of a model, and `create_model()`, which only calls the simulator. The functions for geometry, groups and mesh must not ask for the simulator, and the writers of the solver files must not call gmsh (`tests/test_create_model.py`) |
| `src/gds2sim/simulators/` | the interface `Simulator` (`base.py`) and one class each for Palace, Elmer EM and Elmer thermal, listed in `__init__.py`. Must load without gmsh, and no simulator imports another (`tests/test_simulators.py`) |
| `src/gds2sim/model.py` | the data that the steps pass on: `Model`, `Geometry`, `Groups`, `MeshRequest` |
| `src/gds2sim/messages.py` | `Message` and `ModelError`. Reading and building a model raise `ModelError` and never end the program; `create_model()` prints the message and stops. The port classes and the GDSII reader still call `exit()`, see step 3 in `doc/architecture/migration.md` |
| `src/gds2sim/util_stackup_reader.py` | only forwards to the package simstackup (`../simstackup`, own repository, Apache 2.0), and stops a script with a message on a bad file |
| `compat/gds2palace/` | stand-in for the name gds2palace: the same modules under the old name |
| `tools/update_from_gds2palace.py` | brings over new commits of gds2palace |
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

A change inside `create_model()` of gds2palace can conflict, because the text now belongs to several functions, partly with less indentation. `git merge -Xignore-space-change from-gds2palace` avoids part of it. Its end (solver files, viewer, mesh conversion, calibration standards) is now in `build_gmsh_model()` and `simulators/`, and an error is `raise ModelError(text)` in place of `print()` and `exit()`: carry such changes over by hand.

A change of the stackup reader conflicts in `src/gds2sim/util_stackup_reader.py`: keep the file of gds2sim, carry the change over to `../simstackup/src/simstackup/reader.py` by hand, and set `__version__` in the file of gds2sim to the one of gds2palace's reader.

## Tests

```bash
# what is new here, a few seconds
/d/venv/gds2sim/Scripts/python.exe -m pytest

# old scripts: the tests of gds2palace, run with gds2sim (2 min, examples 5 min)
cd ../gds2palace_ihp_sg13g2
PYTHONDONTWRITEBYTECODE=1 /d/venv/gds2sim/Scripts/python.exe -m pytest tests -q -p no:cacheprovider
PYTHONDONTWRITEBYTECODE=1 /d/venv/gds2sim/Scripts/python.exe -m pytest tests -m examples -q -p no:cacheprovider

# today's setupEM on top of gds2sim (1 min); python -m setupEM starts the GUI the same way
cd ../setupEM
export PYTHONPATH='D:\github-claude\simstackup\src;D:\github-claude\gds2sim\src;D:\github-claude\gds2sim\compat\gds2palace'
/d/venv/palace/Scripts/python.exe -m pytest -q -p no:cacheprovider
```

PYTHONPATH changes only that one shell, the palace environment stays as it is.

A change that should not change models is compared with the code before it: record the calls to gmsh and the other files of the model, for several settings and simulators. The 3D mesh itself differs from run to run.

Use the `python.exe` of the environment. `python` and `python3` without a path are Microsoft Store placeholders on this machine and hang.
