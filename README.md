# gds2sim

One Python library that builds and runs simulation models from chip layouts (GDSII) and stackup files (XML), for several field solvers: Palace, Elmer (EM and thermal) and openEMS. Its graphical user interface is setupSim. It is in development, and there are test versions to try.

## Highlights
- One repository for workflow from GDSII to multiple simulation engines: FDTD, FEM EM, FEM thermal
- New modular architecture: openEMS, Palace and Elmer supported today, can be extended for more
- Create, run and evaluate models in Python or from intuitive user interface (GUI)
- Supports models created from GUI or model code with in-place editing
- Built-in example browser
- Built-in result viewer (S-Params, fields, thermal) and SPICE model output
- Built-in layout preprocessor to remove dummy fill, ground holes etc.
- Built-in substrate stackup editor
- Installer included for Linux and Windows (Palace solver inside WSL)
- Replaces gds2palace, gds2openEMS and setupEM/setupThermal


## What is included

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="doc/overview/overview_now_dark.svg">
  <img src="doc/overview/overview_now_light.svg" alt="gds2sim overview: the GUI setupSim on top of the library gds2sim, with shared code and one bridge each for Palace, Elmer EM, Elmer thermal and openEMS. simstackup is a separate package that reads the stackup. The solvers are installed separately.">
</picture>

- **setupSim**, the joint GUI: EM and thermal models for all solvers in one window.
- **gds2sim**, the library: the code that all solvers share, and one bridge for each of them. A bridge writes the input of its solver, starts it and reads the results.
- **[simstackup](https://github.com/VolkerMuehlhaus/simstackup)**, a separate lightweight package that reads, checks and writes the XML stackup files. It needs no other packages and knows no solver, so other tools can use it too.
- **Not included**: the solvers Palace, Elmer and openEMS. You install them separately. Palace solver can be installed from gds2sim installation script.

## Ready to try

gds2sim works for all four simulators, and you are welcome to try it: [Try it](#try-it) shows how to install it. It gets a Python environment of its own, so your present installation stays as it is. Feedback is welcome.

It is a preview: there are only test versions yet, and details can still change. The released packages stay available and get their fixes as before:

- [gds2palace](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2) for Palace and Elmer
- [gds2openEMS](https://github.com/VolkerMuehlhaus/gds2openEMS) for openEMS
- [setupEM](https://github.com/VolkerMuehlhaus/setupEM) as the graphical user interface for Palace and Elmer

## In a nutshell: for users

You know gds2palace, gds2openEMS or setupEM? gds2sim is the next generation of these three. You work with it much as before, but it is built differently inside.

**What has changed under the hood**

- **One library in place of two.** gds2palace and gds2openEMS each have their own code for reading layouts and stackups. gds2sim has this code once, and each simulator is a module on top of it.
- **Each setting is described in one place**, with its meaning, default and limits. The library checks your model with this description, and setupSim makes its input fields from it.
- **All simulators are run the same way**: start, progress, stop and reading the results.

**What you gain**

- **One window for everything.** Palace, Elmer EM, Elmer thermal and openEMS are entries in the same menu. The EM and thermal models of a layout are in one list, and you change between them in the menu Models.
- **Fewer surprises.** A mistyped setting gives a warning. Before, gds2palace ignored it without a message.
- **Improvements arrive everywhere.** A fix in the shared code is there for all simulators at once.
- **Room to grow.** New simulators are easier to add, and so are simulations that build on each other. The first one planned is an EM simulation at the temperatures of a thermal simulation.

**What it means for you**

| | Compared with today |
|---|---|
| Model scripts | Scripts for gds2palace and gds2openEMS run without changes. Exception: the mesher easyMesh is gone, such models get the standard mesh. New scripts from setupSim need gds2sim, they don't run with gds2palace or gds2openEMS |
| Files of setupEM and setupThermal | setupSim opens them, see [Which file is which](#which-file-is-which) |
| User interface | Looks and works like setupEM. New: openEMS, and thermal models in the same window |
| Stackup files | One stackup file for all simulators, for example `SG13G2_FEM_FDTD_300um.xml`. The stackup files of gds2palace and gds2openEMS still work, each for its own simulators |
| Solvers | The same solvers. setupSim uses the Palace and Elmer that you already have. For openEMS, its Python modules must also be in the environment of gds2sim: on Windows, a button in setupSim installs them |
| Installation | With a start script or with pip, into a Python environment of its own, see [Installation](doc/installation.md) |

### Which file is which

- **A settings file (`.simcfg`, `.tsimcfg`) is a model.** You open it, change it and save it. The KLayout plug-in writes one next to the layout. For a model without one, setupSim makes it when you create the model.
- **The model script (`.py`) is the result.** Create Model writes it from the settings file. It is the model only if you open the script itself, to edit it.

| File | Written by | Opened by | At a new export from the layout tool |
|---|---|---|---|
| `.simcfg` (EM) | KLayout plug-in, EMStudio, setupEM, setupSim | setupEM, setupSim | gets the new ports, and keeps your other settings |
| `.tsimcfg` (thermal) | KLayout plug-in, setupThermal, setupSim | setupThermal, setupSim | gets the new heat sources, and keeps powers, fixed temperatures and other settings |
| `.py` | Create Model, or you | setupSim, and setupEM if it is a script for gds2palace | is not changed. Create Model writes it again |

**From KLayout to a model**

1. Export from KLayout, and open the `.simcfg` file in setupSim. For a thermal model it is the `.tsimcfg` file.
2. Set frequencies, mesh and so on. Create Model saves the settings file and writes the script.
3. After a change of the layout, export again. KLayout writes the new ports into the same settings file and keeps your other settings. If the file is open in setupSim, a bar at the top offers the new ports.

**Several models of one layout**, for example a coarse and a fine mesh, or Palace and openEMS: give the model another name on the Create Model tab, or use File > Save Config under a new name. This makes a new settings file, with its own script and results. The first model stays as it is. You can also copy the settings file in the file manager: setupSim gives the copy a model name of its own.

- The menu **Models** lists the models in the folder with their simulators, and changes between them.
- A new export from KLayout changes only the settings file that has the name of the layout file. When you open another model of the same layout, a bar at the top says that the ports differ, and takes them over with a click. Its stackup, simulator and all other settings stay.

**If you changed a script by hand**: the settings file doesn't know what you changed. When you open it, a bar says that the script was changed, with a button that opens the script in its place. Create Model asks before it writes the script again, and keeps a copy of yours. While you edit the script in setupSim, Save writes your settings and ports into both files.

**What doesn't fit together**

- setupEM, EMStudio and gds2palace_mcp can't run the model scripts of setupSim: these scripts need gds2sim.
- setupEM up to version 0.27.0 opens the `.simcfg` file of an openEMS model as a Palace model, with the stackup for openEMS. Later versions refuse it.
- **setupEM can't open a model with a port on two layers** (the same port number twice, for example a GSG pad): it keeps only one part of each port, without a message. Open such a `.simcfg` file only in setupSim.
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
- Included are gds2palace 0.18.0, gds2openEMS 0.12.0 and setupEM 0.28.0. Newer versions are brought over from time to time.
- Test versions are on PyPI, the release is not there yet. Also not there yet: the EM simulation at the temperatures of a thermal simulation. One temperature for the whole model works: Model temperature in the Mesh tab.

[doc/CHANGES.md](doc/CHANGES.md) lists all differences from gds2palace, gds2openEMS and setupEM.

## Try it

setupSim, gds2sim and simstackup get a Python environment of their own. An installation of setupEM or gds2palace stays as it is.

**Windows**, in a Command Prompt (cmd), with Python installed:

```
curl -fsSLO https://raw.githubusercontent.com/VolkerMuehlhaus/gds2sim/main/installer/install_gds2sim.bat
install_gds2sim.bat
```

**Linux:**

```
curl -fsSLO https://raw.githubusercontent.com/VolkerMuehlhaus/gds2sim/main/installer/install_gds2sim.sh
bash install_gds2sim.sh
```

The script puts setupSim into the menu and asks whether to set up the solver Palace too. You need only one of the two scripts: on Windows, it installs Palace in WSL (the Linux inside Windows) by itself. `setupSim` in a new terminal also starts setupSim. Run the script again to update.

**Or with pip**, into a new environment: `pip install setupsim`

**The solvers**: setupSim finds the Palace and Elmer that you already use. For a new Palace, and for the Python modules of openEMS on Windows, there is a button in the menu Simulator, in the entry that checks the chosen solver (Check Palace Installation). Elmer and openEMS are separate downloads. [Installation](doc/installation.md) has the steps for each solver, and for update and removal.

**First steps:** File > Examples has models for each solver. setupSim starts with Palace. Choose another simulator in the menu Simulator, or at the start: `setupSim --simulator openems` (or `elmer`, `elmer_thermal`).

**Or run a model script**, also with the solver: [Running a simulation](doc/running.md) has examples. Scripts for gds2palace or gds2openEMS work without changes when you open them in setupSim. To start one from the command line, change the name of the package in its import line:

```
from gds2sim.palace import *       # was: from gds2palace import *
from gds2sim.openems import *      # was: from gds2openEMS import *
```

**List the settings** with their defaults and limits:

```
python -m gds2sim.core.settings palace                              # or elmer, elmer_thermal, openems
```

## For developers

To work on gds2sim itself, install it from the source. You need this repository and [simstackup](https://github.com/VolkerMuehlhaus/simstackup) in two folders next to each other, and a Python environment of its own outside of them. In the folder of this repository:

```
pip install -e ../simstackup -e . -e compat/gds2palace -e compat/gds2openEMS -e gui
```

The two `compat` packages let scripts for gds2palace or gds2openEMS run from the command line without changes: the script imports `gds2palace` or `gds2openEMS` and gets gds2sim. They have the names of the real packages, so install them from these folders, never from PyPI, and never where you use the real ones. This shows which one you have:

```
python -c "import gds2palace; print(gds2palace.__version__)"       # 0.18.0+gds2sim
```

**Not in the folder `workflow` of a gds2palace clone:** it has its own copy of gds2palace, and a script there uses that copy without a message. Start the script with `python -P script.py` (Python 3.11 or newer), or open it in setupSim. Then it runs with gds2sim.

## Documents

- [FAQ](doc/FAQ.md): short answers to common questions
- [Installation](doc/installation.md): setupSim, each solver, update, removal
- [Running a simulation](doc/running.md): in setupSim and from the command line, with examples
- [User's guide](doc/users_guide.md): from the first example to your own layout, in setupSim and with scripts, on Windows and Linux
- [setupSim reference](doc/setupsim_reference.md): every tab and window
- [Stackup files](src/gds2sim/XML_stackups/README.md): which one to use, and what is in them
- [Changes](doc/CHANGES.md): what differs from gds2palace, gds2openEMS and setupEM
- [Guide for AI agents](src/gds2sim/guide/AGENTS.md) that write model scripts
- [gds2sim for other tools](doc/FOR_OTHER_TOOLS.md): the lists of simulators and settings as data
- [Architecture](doc/architecture/README.md)
- [Settings](doc/architecture/settings.md): how settings are described, and the full list
- [Migration](doc/architecture/migration.md): the steps, and how fixes come over from gds2palace and gds2openEMS

## How to cite

If you use gds2sim or setupSim in a publication, please cite it. The **Cite this repository** button on the GitHub repository page gives APA and BibTeX entries, generated from [CITATION.cff](CITATION.cff).

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25632114.svg)](https://doi.org/10.5281/zenodo.25632114)

Releases from 0.1.0b8 on are archived on Zenodo, each with its own DOI. The DOI above, 10.5281/zenodo.25632114, always resolves to the latest version; the record lists the DOIs of all versions, so you can cite the version you used.

Please also cite the solver that computed your results: [Palace](https://github.com/awslabs/palace), [Elmer](https://github.com/ElmerCSC/elmerfem) or [openEMS](https://github.com/thliebig/openEMS-Project/blob/master/doc-src/publications.rst). CITATION.cff has the references of all three.

## License

GPL-3.0, see [LICENSE](LICENSE).
