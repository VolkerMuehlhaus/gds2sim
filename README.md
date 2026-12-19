# gds2sim

In development: one Python library that builds and runs simulation models from chip layouts (GDSII) and stackup files (XML), for several field solvers: Palace, Elmer (EM and thermal) and openEMS. Its graphical user interface is setupSim.

**Not released yet.** For real work, use the released packages:

- [gds2palace](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2) for Palace and Elmer
- [gds2openEMS](https://github.com/VolkerMuehlhaus/gds2openEMS) for openEMS
- [setupEM](https://github.com/VolkerMuehlhaus/setupEM) as the graphical user interface for Palace and Elmer

They stay available and get their fixes as before. gds2sim is developed next to them, in this repository only.

## In a nutshell

You know gds2palace, gds2openEMS or setupEM? gds2sim is the next generation of these three. You work with it much as before, but it is built differently inside.

**What has changed under the hood**

- **One library in place of two.** gds2palace and gds2openEMS each have their own code for reading layouts and stackups. gds2sim has this code once, and each simulator is a module on top of it.
- **Each setting is described in one place**, with its meaning, default and limits. The library checks your model with this description, and setupSim makes its input fields from it.
- **All simulators are run the same way**: start, progress, stop and reading the results.

**What you gain**

- **One window for everything.** Palace, Elmer EM, Elmer thermal and openEMS are entries in the same menu. One project file can hold several analyses of a layout, for example EM and thermal.
- **Fewer surprises.** A mistyped setting gives a warning. Before, gds2palace ignored it without a message.
- **Improvements arrive everywhere.** A fix in the shared code is there for all simulators at once.
- **Room to grow.** New simulators are easier to add, and so are analyses that build on each other. The first one planned is an EM simulation at the temperatures of a thermal simulation.

**What it means for you**

| | Compared with today |
|---|---|
| Model scripts | Scripts for gds2palace and gds2openEMS run without changes. Exception: the mesher easyMesh is gone, such models get the standard mesh |
| Files of setupEM and setupThermal | setupSim opens them |
| User interface | Looks and works like setupEM. New: openEMS, and thermal models in the same window |
| Stackup files | The same files. openEMS still needs other ones than Palace and Elmer |
| Solvers | The same solvers, installed as before. openEMS must be in the Python environment of gds2sim |
| Installation | Today from the source folders, into a Python environment of its own, see [Try it](#try-it). After the release, a normal installation with pip is planned |

## State

- Palace, Elmer EM, Elmer thermal and openEMS work, from model scripts and from setupSim.
- Included are gds2palace 0.17.0, gds2openEMS 0.10.0 and setupEM 0.26.0. Newer versions are brought over from time to time.
- Not there yet: the EM simulation at the temperatures of a thermal simulation, and the release.

[doc/CHANGES.md](doc/CHANGES.md) lists all differences from gds2palace, gds2openEMS and setupEM.

## Try it

gds2sim needs a Python environment of its own. Don't install it where you use gds2palace, gds2openEMS or setupEM: the two `compat` packages below take the place of gds2palace and gds2openEMS.

You need this repository and [simstackup](https://github.com/volkermuehlhaus-claude/simstackup), the stackup reader, in two folders next to each other. Create the environment `gds2sim` outside of them and activate it.

Windows:

```
python -m venv %USERPROFILE%\venv\gds2sim
%USERPROFILE%\venv\gds2sim\Scripts\activate
```

Linux:

```
python3 -m venv ~/venv/gds2sim
source ~/venv/gds2sim/bin/activate
```

Then, in the folder of this repository:

```
pip install -e ../simstackup -e . -e compat/gds2palace -e compat/gds2openEMS -e gui
```

For openEMS models, also install the Python modules CSXCAD and openEMS from your openEMS installation into this environment.

**Start the user interface:**

```
setupSim
```

It starts with Palace. Choose another simulator in the menu Simulator, or at the start: `setupSim --simulator openems` (or `elmer`, `elmer_thermal`).

**Or run a model script** for gds2palace or gds2openEMS, without changes. The script imports `gds2palace` or `gds2openEMS` and gets gds2sim. This shows which one you have:

```
python -c "import gds2palace; print(gds2palace.__version__)"       # 0.17.0+gds2sim
```

**List the settings** with their defaults and limits:

```
python -m gds2sim.core.settings palace                              # or elmer, elmer_thermal, openems
```

## Design documents

- [Architecture](doc/architecture/README.md)
- [Settings](doc/architecture/settings.md): how settings are described, and the full list
- [Migration](doc/architecture/migration.md): the steps, and how fixes come over from gds2palace and gds2openEMS

## License

GPL-3.0, see [LICENSE](LICENSE).
