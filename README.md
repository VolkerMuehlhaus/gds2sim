# gds2sim

In development: one Python library that builds and runs simulation models from chip layouts (GDSII) and stackup files (XML), for several field solvers: Palace, Elmer (EM and thermal) and openEMS. Its graphical user interface is setupSim.

**Not released yet.** For real work, use the released packages:

- [gds2palace](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2) for Palace and Elmer
- [gds2openEMS](https://github.com/VolkerMuehlhaus/gds2openEMS) for openEMS
- [setupEM](https://github.com/VolkerMuehlhaus/setupEM) as the graphical user interface for Palace and Elmer

They stay available and get their fixes as before. gds2sim is developed next to them, in this repository only.

## In a nutshell: for users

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
| Model scripts | Scripts for gds2palace and gds2openEMS run without changes. Exception: the mesher easyMesh is gone, such models get the standard mesh. New scripts from setupSim need gds2sim, they don't run with gds2palace or gds2openEMS |
| Files of setupEM and setupThermal | setupSim opens them, see [Which file is which](#which-file-is-which) |
| User interface | Looks and works like setupEM. New: openEMS, and thermal models in the same window |
| Stackup files | The same files. openEMS still needs other ones than Palace and Elmer |
| Solvers | The same solvers, installed as before. openEMS must be in the Python environment of gds2sim |
| Installation | Today from the source folders, into a Python environment of its own, see [Try it](#try-it). After the release, a normal installation with pip is planned |

### Which file is which

One layout can have several files around it. Each has one job:

- **The settings file (`.simcfg`, `.tsimcfg`) is what the layout tool hands over**: the layout, the stackup, the ports or the heat sources. It can also be your whole model, as in setupEM.
- **The project (`.simproj`) is your model**, as soon as you have more than one analysis of the layout: for example EM and thermal, or a coarse and a fine mesh.
- **The model script (`.py`) is the result of Create Model.** It is your model only if you edit it in place.

| File | Written by | Opened by | At a new export from the layout tool |
|---|---|---|---|
| `.simcfg` | KLayout plug-in, EMStudio, setupEM, setupSim | setupEM, setupSim | gets the new ports, and keeps your other settings |
| `.tsimcfg` | KLayout plug-in, setupThermal, setupSim | setupThermal, setupSim | gets the new heat sources, and keeps powers, fixed temperatures and other settings |
| `.simproj` | setupSim | setupSim | is not changed. setupSim offers to take the new ports or heat sources |
| `.py` | Create Model, or you | setupSim, and setupEM if it is a script for gds2palace | is not changed |

**From KLayout to a project**

1. Export from KLayout, and open the `.simcfg` file in setupSim.
2. File > Save Project As. The project and the settings file now belong together.
3. For a thermal model too: export it from KLayout, then Analysis > Add from Settings File and choose the `.tsimcfg` file. The thermal analysis keeps its own layout file.
4. After a change of the layout, export again. setupSim says at the top of the window that there are other ports or heat sources, and takes them over when you click "Update from it". Frequencies, mesh and the other settings stay.

Opening the `.simcfg` or `.tsimcfg` file later opens the project.

**An older folder with a settings file, a script and a project.** When you open the settings file, setupSim looks in this order, and the log on the Create Model tab says what it didn't use:

1. The project, if the settings file is linked to it. Its settings count, not the ones of the script.
2. The model script that the settings file names: it is edited in place, with the ports of the settings file. If Create Model wrote both together, there is no question; else setupSim asks when their settings differ.
3. The settings file by itself.

A project that was made before it was linked is not opened this way and doesn't get new ports. The log names it. You can always open a project or a script directly.

Save the project before you export a thermal model again: KLayout takes the powers and fixed temperatures from the `.tsimcfg` file, and File > Save writes them there.

**What doesn't fit together**

- setupEM, EMStudio and gds2palace_mcp can't run the model scripts of setupSim: these scripts need gds2sim.
- setupEM up to version 0.27.0 opens the `.simcfg` file of an openEMS model as a Palace model, with the stackup for openEMS. Later versions refuse it.
- setupEM and setupSim write the same file names. Don't use both in one folder for the same model: the one that writes last wins.

## In a nutshell: for other tools, such as EMStudio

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

**The present way stays.** A tool that writes model scripts for gds2palace or gds2openEMS and starts them can go on doing so. It can take over the new parts one by one. The list of settings is a good first step:

```
python -m gds2sim.core.settings palace --json      # the settings of a simulator
python -m gds2sim.simulators --json                # the simulators and what each one supports
```

The output is JSON, for programs. One setting, shortened:

```json
{
  "key": "order",
  "type": "int",
  "default": 2,
  "choices": [1, 2, 3],
  "choice_labels": ["faster, less accurate (N=1)", "recommended (N=2)", "slower, most accurate (N=3)"],
  "label": "Mesh basis function",
  "help": "1: only for a quick check, 2: recommended, 3: most accurate and slowest.",
  "group": "Mesh"
}
```

That is enough to make an input field with its list, its name and its tool tip. [gds2sim for other tools](doc/FOR_OTHER_TOOLS.md) describes all fields.

**The benefit:** a new setting, or even a new simulator, can appear in the other tool with little or no extra work. setupSim uses the same interface, so a complete program has already tested it.

**Where this stands:** the interface works and can still change until the release. EMStudio has not been changed for it or tried with it, and this needs its maintainer. Details are in the [architecture document](doc/architecture/README.md#7-simulators).

## State

- Palace, Elmer EM, Elmer thermal and openEMS work, from model scripts and from setupSim.
- Included are gds2palace 0.17.1, gds2openEMS 0.10.0, and setupEM 0.27.0 with its changes since. Newer versions are brought over from time to time.
- Not there yet: the EM simulation at the temperatures of a thermal simulation, and the release.

[doc/CHANGES.md](doc/CHANGES.md) lists all differences from gds2palace, gds2openEMS and setupEM.

## Try it

gds2sim needs a Python environment of its own. Don't install it where you use gds2palace, gds2openEMS or setupEM: the two `compat` packages below take the place of gds2palace and gds2openEMS there.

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

The two `compat` packages are for running scripts for gds2palace or gds2openEMS from the command line. setupSim doesn't need them, it runs such scripts with gds2sim by itself. They have the names of the real packages, so install them from these folders, never from PyPI.

For openEMS models, also install the Python modules CSXCAD and openEMS from your openEMS installation into this environment.

**Start the user interface:**

```
setupSim
```

It starts with Palace. Choose another simulator in the menu Simulator, or at the start: `setupSim --simulator openems` (or `elmer`, `elmer_thermal`).

**Or run a model script** for gds2palace or gds2openEMS, without changes. The script imports `gds2palace` or `gds2openEMS` and gets gds2sim. This shows which one you have:

```
python -c "import gds2palace; print(gds2palace.__version__)"       # 0.17.1+gds2sim
```

**List the settings** with their defaults and limits:

```
python -m gds2sim.core.settings palace                              # or elmer, elmer_thermal, openems
```

## Documents

- [gds2sim for other tools](doc/FOR_OTHER_TOOLS.md): the lists of simulators and settings as data
- [Architecture](doc/architecture/README.md)
- [Settings](doc/architecture/settings.md): how settings are described, and the full list
- [Migration](doc/architecture/migration.md): the steps, and how fixes come over from gds2palace and gds2openEMS

## License

GPL-3.0, see [LICENSE](LICENSE).
