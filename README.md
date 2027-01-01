# gds2sim

One Python library that builds and runs simulation models from chip layouts (GDSII) and stackup files (XML), for several field solvers: Palace, Elmer (EM and thermal), openEMS and, experimental, the planar solver mom25d (MoM 2.5D). Its graphical user interface is setupSim. It is in development, and there are test versions to try.

## Highlights
- One repository for workflow from GDSII to multiple simulation engines: FDTD, FEM EM, FEM thermal, and planar MoM (experimental)
- New modular architecture: openEMS, Palace and Elmer supported today, MoM 2.5D as an experimental addition, can be extended for more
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
  <img src="doc/overview/overview_now_light.svg" alt="gds2sim overview: the GUI setupSim on top of the library gds2sim, with shared code and one bridge each for Palace, Elmer EM, Elmer thermal, openEMS and MoM 2.5D (experimental, with the solver mom25d). simstackup is a separate package that reads the stackup. The solvers are installed separately.">
</picture>

- **setupSim**, the joint GUI: EM and thermal models for all solvers in one window.
- **gds2sim**, the library: the code that all solvers share, and one bridge for each of them. A bridge writes the input of its solver, starts it and reads the results.
- **[simstackup](https://github.com/VolkerMuehlhaus/simstackup)**, a separate lightweight package that reads, checks and writes the XML stackup files. It needs no other packages and knows no solver, so other tools can use it too.
- **Not included**: the solvers Palace, Elmer, openEMS and mom25d. You install them separately. The gds2sim installation script can install Palace for you, and setupSim has a button that installs mom25d. Other people wrote them: see [the solvers and who made them](doc/CREDITS.md).

**Which solver for which task**, and what each one can't do: see the [table in the FAQ](doc/FAQ.md#which-solver-should-i-use).

## State

gds2sim is a preview that you are welcome to try. Palace, Elmer EM, Elmer thermal and openEMS work, from model scripts and from setupSim. [MoM 2.5D](doc/mom25d.md) works too, but is experimental: its results were compared with Palace for a few models only. There are only test versions yet, and details can still change. Feedback is welcome.

- Included are gds2palace 0.18.0, gds2openEMS 0.12.0 and setupEM 0.28.0. Newer versions are brought over from time to time.
- Test versions are on PyPI, the release is not there yet. Also not there yet: the EM simulation at the temperatures of a thermal simulation. One temperature for the whole model works: Model temperature in the Mesh tab.
- The released packages stay available and get their fixes as before: [gds2palace](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2) for Palace and Elmer, [gds2openEMS](https://github.com/VolkerMuehlhaus/gds2openEMS) for openEMS, and [setupEM](https://github.com/VolkerMuehlhaus/setupEM) as the graphical user interface for Palace and Elmer.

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

**The solvers**: setupSim finds the Palace and Elmer that you already use. For a new Palace, and for the Python modules of openEMS on Windows, there is a button in the menu Simulator, in the entry that checks the chosen solver (Check Palace Installation). The same for mom25d, the solver of MoM 2.5D. Elmer and openEMS are separate downloads. [Installation](doc/installation.md) has the steps for each solver, and for update and removal.

**First steps:** File > Examples has models for each solver. setupSim starts with Palace. Choose another simulator in the menu Simulator, or at the start: `setupSim --simulator openems` (or `elmer`, `elmer_thermal`, `mom25d`).

**Or run a model script**, also with the solver: [Running a simulation](doc/running.md) has examples.

## Coming from gds2palace, gds2openEMS or setupEM?

gds2sim is the next generation of these three. You work with it much as before, with all simulators in one window and one library below it.

| | Compared with today |
|---|---|
| Model scripts | Scripts for gds2palace and gds2openEMS work without changes when you open them in setupSim. To start one from the command line, change its import line to `from gds2sim.palace import *` or `from gds2sim.openems import *`. Exception: the mesher easyMesh is gone, such models get the standard mesh. New scripts from setupSim need gds2sim, they don't run with gds2palace or gds2openEMS |
| Files of setupEM and setupThermal | setupSim opens them, see [Which file is which](doc/files_and_models.md) |
| User interface | Looks and works like setupEM. New: openEMS, MoM 2.5D (experimental), and thermal models in the same window |
| Stackup files | One stackup file for all simulators, for example `SG13G2_FEM_FDTD_300um.xml`. The stackup files of gds2palace and gds2openEMS still work, each for its own simulators |
| Solvers | The same solvers. setupSim uses the Palace and Elmer that you already have. For openEMS, its Python modules must also be in the environment of gds2sim: on Windows, a button in setupSim installs them |
| Installation | With a start script or with pip, into a Python environment of its own, see [Installation](doc/installation.md) |

A settings file (`.simcfg`, `.tsimcfg`) is a model, and the model script (`.py`) is what Create Model writes from it. [Which file is which](doc/files_and_models.md) says which program writes and opens which file, how a new export from KLayout arrives, and what doesn't fit together with setupEM.

## For other tools, such as EMStudio

gds2sim gives other programs what they need to know about each simulator, in the same form for all: the settings with meaning, default and limits as JSON, what a simulator can do, one way to start and follow a simulation, and the results. A tool that writes model scripts for gds2palace or gds2openEMS can go on doing so and take over these parts one by one: [gds2sim for other tools](doc/FOR_OTHER_TOOLS.md).

## For developers

To work on gds2sim itself, install it from the source. You need this repository and [simstackup](https://github.com/VolkerMuehlhaus/simstackup) in two folders next to each other, and a Python environment of its own outside of them. In the folder of this repository:

```
pip install -e ../simstackup -e . -e compat/gds2palace -e compat/gds2openEMS -e gui
```

The two `compat` packages let scripts for gds2palace or gds2openEMS run from the command line without changes: the script imports `gds2palace` or `gds2openEMS` and gets gds2sim. They have the names of the real packages, so install them from these folders, never from PyPI, and never where you use the real ones. This shows which one you have:

```
python -c "import gds2palace; print(gds2palace.__version__)"       # 0.18.0+gds2sim
```

## Documents

- [FAQ](doc/FAQ.md): short answers to common questions, and [which solver for which task](doc/FAQ.md#which-solver-should-i-use)
- [The solvers and who made them](doc/CREDITS.md): authors and licenses of Palace, Elmer, openEMS and mom25d
- [MoM 2.5D](doc/mom25d.md): an experimental fast solver for inductors and lines
- [Installation](doc/installation.md): setupSim, each solver, update, removal
- [Running a simulation](doc/running.md): in setupSim and from the command line, with examples
- [Which file is which](doc/files_and_models.md): settings files, model scripts, several models of one layout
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

Please also cite the solver that computed your results: [Palace](https://github.com/awslabs/palace), [Elmer](https://github.com/ElmerCSC/elmerfem), [openEMS](https://github.com/thliebig/openEMS-Project/blob/master/doc-src/publications.rst) or [mom25d](https://github.com/erdarnel/mom25d). CITATION.cff has the references of all four, and [doc/CREDITS.md](doc/CREDITS.md) names their authors.

## License

GPL-3.0, see [LICENSE](LICENSE).
