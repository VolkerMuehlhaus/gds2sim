# Installation

setupSim, gds2sim and simstackup go into a Python environment of their own. The solvers are separate programs: install the ones that you want to use.

- [setupSim with the start script](#setupsim-with-the-start-script), or [with pip](#setupsim-with-pip)
- Solvers: [Palace](#palace), [Elmer](#elmer), [openEMS](#openems), [MoM 2.5D](#mom-25d-experimental)
- [Update](#update), [Commands](#the-commands), [Remove](#remove), [Problems](#problems)

Other questions: [FAQ](FAQ.md).

**You already use setupEM or gds2palace?** They stay as they are: nothing here changes their environment. setupSim also uses the Palace and Elmer that you already have. It can't use the environment of setupEM.

## setupSim with the start script

It makes the environment, installs the packages, puts setupSim into the menu, and asks whether to set up Palace too.

You need only one of the two: the Windows script on Windows, or the Linux script on Linux.

**Windows**, in a Command Prompt (cmd). You need Python; 3.13 or 3.14 if you want to use openEMS:

```
curl -fsSLO https://raw.githubusercontent.com/VolkerMuehlhaus/gds2sim/main/installer/install_gds2sim.bat
install_gds2sim.bat
```

Then start setupSim from the Start menu, or open a new terminal and type `setupSim`.

**What about WSL?** setupSim itself doesn't need it. Only Palace does, because it runs in Linux, and WSL is the Linux inside Windows. If you say yes to Palace, the Windows script installs it in your WSL, and setupSim starts it there. You don't have to install anything in WSL yourself. If there is no WSL yet, the script says how to get it. You can also set up Palace later, see [Palace](#palace).

**Linux:**

```
curl -fsSLO https://raw.githubusercontent.com/VolkerMuehlhaus/gds2sim/main/installer/install_gds2sim.sh
bash install_gds2sim.sh
```

Then open a new terminal and type `setupSim`, or take it from the application menu. On Windows, use this script only if you want setupSim itself to run in WSL, for example for EM models with Elmer. Without a usable Python, the script offers to get one with [uv](https://docs.astral.sh/uv). It needs `sudo` only for missing system libraries and for Apptainer, and asks before.

| Option | |
|---|---|
| `--venv-dir FOLDER` | another place for the environment. Default: `venv/gds2sim` in your user folder |
| `--with-palace`, `--skip-palace` | set up Palace or not, without the question |
| `--yes` | no questions, all answers are yes |

## setupSim with pip

Windows:

```
python -m venv %USERPROFILE%\venv\gds2sim
%USERPROFILE%\venv\gds2sim\Scripts\activate
pip install setupsim
```

Linux and macOS:

```
python3 -m venv ~/venv/gds2sim
source ~/venv/gds2sim/bin/activate
pip install setupsim
```

Type `setupSim` to start it. To start it without activating the environment first, from the menu or by typing `setupSim`, run this once (Windows and Linux):

```
python -m setupsim.set_up
```

Only the library, for model scripts: `pip install gds2sim`.

## Palace

**In setupSim**: choose Palace in the menu Simulator, then Simulator > Check Palace Installation. If there is no Palace, a button installs it. If there is one, a small test model shows that it works.

**In a terminal**, with the environment activated: `python -m gds2sim.scripts.setup_palace`

What it does:

- **A command `run_palace` is there already**, for example from gds2palace: it is only tested. `--force` sets up a new one.
- **Linux with Apptainer, or with `sudo` to install it** (Ubuntu): the ready-made Palace container, about 370 MB.
- **Linux without both**: the pip package [palace-solver](https://github.com/benvial/palace-solver). It needs no `sudo`.
- **Windows**: the same in WSL (Linux on Windows), where Palace runs. If you don't have WSL yet, open PowerShell as administrator, run `wsl --install` and restart the computer.

`run_palace` is a small file in `~/.local/bin` (on Windows: in WSL). It has the number of processes, which you can change there. You can also write your own, for example for a server or a queue: it gets the name of the file `config.json`, in the current folder.

Other ways to get Palace: [build the container](building-palace-container.md), [build Palace with Spack](building-palace-spack.md), or the [Palace documentation](https://awslabs.github.io/palace/stable/).

## Elmer

Get it from [elmerfem.org](https://www.elmerfem.org/). setupSim finds it through the variable `ELMER_HOME` (Windows), or through `ElmerGrid` and `ElmerSolver` on the `PATH`.

- **EM models** need an Elmer with the direct solver MUMPS. The Windows download has none: run them on Linux or in WSL. Thermal models also work on Windows.
- **Several processes** need MPI: OpenMPI or MPICH on Linux, [Microsoft MPI](https://learn.microsoft.com/en-us/message-passing-interface/microsoft-mpi) on Windows.

Choose Elmer in the menu Simulator. Simulator > Check Elmer Installation then solves test models and says what is missing.

## openEMS

setupSim needs openEMS and its two Python modules, CSXCAD and openEMS. Take the modules from your openEMS, not from PyPI: the package openEMS there is only a placeholder so far.

**Windows**

1. Get openEMS from its [release page](https://github.com/thliebig/openEMS-Project/releases) and unpack it, for example to `C:\openEMS`.
2. In setupSim, choose openEMS in the menu Simulator, then Simulator > Check openEMS Installation. The button there asks for the folder of openEMS and installs the modules from it.

In a Command Prompt with the environment activated, step 2 is:

```
python -m gds2sim.simulators.openems.python_modules --folder C:\openEMS
```

setupSim and gds2sim remember the folder. The variable `CSXCAD_INSTALL_PATH`, if you have set it, comes first. A script that imports openEMS without gds2sim needs this variable.

openEMS 0.37 has modules for Python 3.13 and 3.14 only. It calculates with its default engine. The faster CPU and GPU engines need a newer openEMS.

**Linux**

1. Build openEMS from its [source](https://docs.openems.de/), the folder `openEMS-Project`.
2. In setupSim, choose openEMS in the menu Simulator, then Simulator > Check openEMS Installation. The button there asks for the source and for the folder where openEMS is installed, and builds the modules. This takes a minute or more. If the C++ compiler or the header files of Python are missing, it names the package.

Without setupSim, with its environment activated:

```
python -m gds2sim.simulators.openems.python_modules --folder ~/opt/openEMS --source ~/openEMS-Project
```

After an update of openEMS, build the modules again with this command.

Or build them by hand in the folder `openEMS-Project`. Set both paths to the folder where openEMS is installed:

```
export CSXCAD_INSTALL_PATH=~/opt/openEMS OPENEMS_INSTALL_PATH=~/opt/openEMS
pip install setuptools setuptools_scm cython
pip install --no-build-isolation ./CSXCAD/python
pip install --no-build-isolation ./openEMS/python
```

## MoM 2.5D (experimental)

The solver is [mom25d](https://github.com/erdarnel/mom25d). setupSim installs it into a Python environment of its own:

1. In setupSim, choose MoM 2.5D in the menu Simulator, then Simulator > Check MoM 2.5D Installation.
2. Press **Install mom25d**. This installs its newest release, needs the internet and takes a few minutes.

Without setupSim, with its environment activated:

```
python -m gds2sim.simulators.mom25d.environment --install
```

Help > Check for updates shows when there is a newer release, and installs it. See [MoM 2.5D](mom25d.md#installation) for more, also on a mom25d of your own.

## A solver that is already installed

If a solver is on your computer but its check in the menu Simulator doesn't find it, tell setupSim where it is. Each solver is found in its own way. The check prints the same, with the paths of your computer.

| Solver | How it is found | What to do |
|---|---|---|
| Palace | a command `run_palace` on the `PATH` (on Windows: in WSL) | write a `run_palace` for your Palace |
| Elmer | the variable `ELMER_HOME`, then the `PATH` | set `ELMER_HOME` |
| openEMS | its Python modules in the environment of setupSim, and its folder in `~/.gds2sim/openems.json` | the button of the check, or `--folder` |
| MoM 2.5D | the python of its environment in `~/.gds2sim/mom25d.json` | the button of the check, or `--use` |

**Palace.** `run_palace` is a small script that gets the name of the file `config.json`, in the current folder, and starts Palace with it. For a Palace that is on the `PATH`, put this into `~/.local/bin/run_palace` and make it executable (`chmod +x`):

```
#!/bin/bash
palace -np ${PALACE_NP:-8} "$1"
```

Write your number of processes in place of 8, at most the cores of the computer.

**Elmer.** Set `ELMER_HOME` to the folder of Elmer, the one that has the folder `bin` with `ElmerSolver` and `ElmerGrid`. Or put that folder `bin` on the `PATH`. Then start setupSim again.

**openEMS.** setupSim needs the Python modules of your openEMS in its own environment, see [openEMS](#openems): the button of Simulator > Check openEMS Installation asks for the folder of openEMS, or

```
python -m gds2sim.simulators.openems.python_modules --folder C:\openEMS
```

Both store the folder in `~/.gds2sim/openems.json`. The variable `CSXCAD_INSTALL_PATH`, if it is set, comes before the file.

```json
{
    "folder": "C:\\openEMS"
}
```

**MoM 2.5D.** In Simulator > Check MoM 2.5D Installation, the button **Use an Existing mom25d** asks for the python program of the environment that has mom25d. Or

```
python -m gds2sim.simulators.mom25d.environment --use C:\venv\mom25d\Scripts\python.exe
```

Both write `~/.gds2sim/mom25d.json`:

```json
{
    "python": "C:\\venv\\mom25d\\Scripts\\python.exe"
}
```

The environment needs mom25d with the extra `chip`, see [MoM 2.5D](mom25d.md#installation). setupSim never changes it.

**If you write one of the two files by hand on Windows:** every `\` of a path is written twice, or as `/`. A file that can't be read is named by the check.

## Update

**In setupSim** (from 0.1.0b5): Help > Check for updates (up to 0.1.0b12: Version information) shows the installed and the newest versions. If there is a newer one, **Update and restart** closes setupSim, installs the new version and starts setupSim again with the same settings file. On Windows, a window shows the progress. Close the other windows of setupSim too, such as the Stackup Editor: the update waits for them. Let running simulations finish first.

The button is missing if setupSim runs from a copy of the repository, or if you can't change the installation, for example on a shared server.

**Without the button**, run the start script again, or with the environment activated:

```
pip install --upgrade setupsim gds2sim simstackup
```

On Windows, close setupSim first. The solvers stay as they are.

## The commands

| Command | Opens |
|---|---|
| `setupSim` | setupSim, for all simulators. `setupSim model.simcfg` opens a settings file, `setupSim --simulator elmer_thermal` starts with a thermal model |
| `setupSimStackupEditor` | the Stackup Editor |
| `setupSimResultViewer` | the viewer for S-parameters |
| `setupSimFieldViewer` | the viewer for fields and temperatures |

They work in every new terminal. They are in `~/.local/bin` on Linux, and in `%LOCALAPPDATA%\Programs\setupSim\bin` on Windows. This folder is at the end of your PATH. The Python of setupSim is not on the PATH, so your own Python stays the first choice: to run a model script, activate the environment as shown in [Running a simulation](running.md).

## Remove

```
python -m setupsim.set_up --remove
```

removes the menu entry and the commands, on Windows also from your PATH. Then delete the folder of the environment, `venv/gds2sim` in your user folder. `run_palace` in `~/.local/bin` and the container `~/palace_0200.sif` stay: delete them if nothing else uses them. Your own settings are in `.gds2sim` in your user folder.

## Problems

**setupSim doesn't start on Linux, "could not load the Qt platform plugin xcb".** System libraries are missing. `python -m setupsim.set_up` finds them and offers to install them. Without `sudo`, give the command that it shows to an administrator.

**"version `GLIBCXX_3.4.26' not found" on RHEL 8, Rocky 8 or AlmaLinux 8.** gmsh 5 needs a newer Linux. Install gmsh 4 in the environment of setupSim: `~/venv/gds2sim/bin/python -m pip install "gmsh<5"`. The start script does this itself from version 0.1.0b10.

**"Bad : modifier in $" when the environment is activated.** Your shell is tcsh or csh: use `source ~/venv/gds2sim/bin/activate.csh`.

**"No matching distribution found" or "no modules for this Python" with openEMS.** Your openEMS has modules for other Python versions. Make the environment with one of these.

**"DLL load failed" when a script imports openEMS on Windows.** The folder of openEMS is not known: import gds2sim first, or set `CSXCAD_INSTALL_PATH` to the folder with `CSXCAD.dll`. If the variable is set, it must name the openEMS that the Python modules come from.

**A script in the folder `workflow` of a gds2palace clone doesn't use gds2sim.** The folder has its own copy of gds2palace, and a script there uses that copy without a message. Start the script with `python -P script.py` (Python 3.11 or newer), or open it in setupSim. Then it runs with gds2sim.

**You start setupEM with a script of your own?** Keep it as it is. Don't just change the environment in it to `gds2sim`: there is no command `setupEM` there, so the script would find itself and start itself again and again.
