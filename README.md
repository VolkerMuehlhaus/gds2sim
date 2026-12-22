# gds2sim

In development: one Python library that builds and runs simulation models from chip layouts (GDSII) and stackup files (XML), for several field solvers: Palace, Elmer (EM and thermal) and openEMS. Its graphical user interface is setupSim.

## What is included

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="doc/overview/overview_now_dark.svg">
  <img src="doc/overview/overview_now_light.svg" alt="gds2sim overview: the GUI setupSim on top of the library gds2sim, with shared code and one bridge each for Palace, Elmer EM, Elmer thermal and openEMS. simstackup is a separate package that reads the stackup. The solvers are installed separately.">
</picture>

- **setupSim**, the joint GUI: EM and thermal models for all solvers in one window.
- **gds2sim**, the library: the code that all solvers share, and one bridge for each of them. A bridge writes the input of its solver, starts it and reads the results.
- **[simstackup](https://github.com/VolkerMuehlhaus/simstackup)**, a separate lightweight package that reads, checks and writes the XML stackup files. It needs no other packages and knows no solver, so other tools can use it too.
- **Not included**: the solvers Palace, Elmer and openEMS. You install them separately.

**Until now**, there were separate packages for GUI, FEM and FDTD flows. This is now unified into the gds2sim package, plus the lightweight simstackup package for handling XML technology files.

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
| Solvers | The same solvers, installed as before. openEMS must be in the Python environment of gds2sim |
| Installation | Today from the source folders, into a Python environment of its own, see [Try it](#try-it). After the release, a normal installation with pip is planned |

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

**If you changed a script by hand**: the settings file doesn't know what you changed. When you open it, a bar says that the script was changed, with a button that opens the script in its place. Create Model asks before it writes the script again, and keeps a copy of yours.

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
- Included are gds2palace 0.18.0 and gds2openEMS 0.12.0 (both not released yet), and setupEM 0.27.0 with its changes since. Newer versions are brought over from time to time.
- Not there yet: the EM simulation at the temperatures of a thermal simulation, and the release.

[doc/CHANGES.md](doc/CHANGES.md) lists all differences from gds2palace, gds2openEMS and setupEM.

## Try it

Install gds2sim into a Python environment of its own, not where you use gds2palace, gds2openEMS or setupEM.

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

Then:

```
pip install setupsim
```

This installs setupSim, gds2sim and simstackup. To update later: `pip install --upgrade setupsim gds2sim simstackup`.

**The solvers** are installed separately. setupSim finds the Palace and Elmer that you already use with setupEM. If you have none yet:

- Palace: the install script of gds2palace, for [Linux](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/tree/main/scripts/install_linux) or [Windows](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/tree/main/scripts/install_windows). It also installs setupEM, in an environment of its own.
- Elmer: from [elmerfem.org](https://www.elmerfem.org/)
- openEMS: from [openems.de](https://www.openems.de/), and its Python modules as described next

Simulator > Check Solver Installation in setupSim says whether the chosen solver is ready.

**For openEMS models**, also install the Python modules CSXCAD and openEMS into this environment. Take them from your openEMS installation, not from PyPI (the package openEMS there is only a placeholder so far):

- Windows: here for openEMS in `C:\openEMS`, the folder with `openEMS.exe`. Change the path if yours is another one:

  ```
  pip install numpy h5py matplotlib
  pip install --no-index --find-links C:\openEMS\python openEMS
  setx CSXCAD_INSTALL_PATH C:\openEMS
  ```

  Then open a new Command Prompt and activate the environment again: only new windows know the variable. "DLL load failed" means that it is missing or names the wrong folder. "No matching distribution found" means that this openEMS has no modules for your Python version; openEMS 0.37.0 has them for Python 3.13 and 3.14.
- Linux: build them from the source folder of openEMS (`openEMS-Project`). Set both paths to the folder where openEMS is installed:

  ```
  export CSXCAD_INSTALL_PATH=~/opt/openEMS OPENEMS_INSTALL_PATH=~/opt/openEMS
  pip install setuptools setuptools_scm cython
  pip install --no-build-isolation ./CSXCAD/python
  pip install --no-build-isolation ./openEMS/python
  ```

**Start the user interface:**

```
setupSim
```

It starts with Palace. Choose another simulator in the menu Simulator, or at the start: `setupSim --simulator openems` (or `elmer`, `elmer_thermal`).

**Start it without activating the environment first:** on Windows, make a shortcut to `%USERPROFILE%\venv\gds2sim\Scripts\setupSim.exe`. On Linux, save this as `setupSim` in a folder of your PATH and make it executable with `chmod +x`:

```
#!/bin/bash
source ~/venv/gds2sim/bin/activate
exec ~/venv/gds2sim/bin/setupSim "$@"
```

**You already start setupEM or setupThermal with such a script?** Keep it as it is: it still starts the released program. Don't just change the environment in it to `gds2sim`. There is no command `setupEM` or `setupThermal` in that environment, so the script would find itself and start itself again and again. Use the script above, with the full path in the last line. For thermal models, start `setupSim --simulator elmer_thermal`.

**Or run a model script.** Scripts for gds2palace or gds2openEMS work without changes when you open them in setupSim. To start one from the command line, change the name of the package in its import line:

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

- [gds2sim for other tools](doc/FOR_OTHER_TOOLS.md): the lists of simulators and settings as data
- [Architecture](doc/architecture/README.md)
- [Settings](doc/architecture/settings.md): how settings are described, and the full list
- [Migration](doc/architecture/migration.md): the steps, and how fixes come over from gds2palace and gds2openEMS

## License

GPL-3.0, see [LICENSE](LICENSE).
