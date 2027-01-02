# FAQ

Short answers for users of setupSim and gds2sim. The [user's guide](users_guide.md) shows step by step how to work with them, the [setupSim reference](setupsim_reference.md) describes every tab and window, and [Installation](installation.md) all steps of the installation.

## Contents

- **[Getting started](#getting-started)**
  - [What is what: gds2sim, setupSim, simstackup?](#what-is-what-gds2sim-setupsim-simstackup)
  - [Is it ready for real work?](#is-it-ready-for-real-work)
  - [What do I need for a first model?](#what-do-i-need-for-a-first-model)
  - [What does it cost?](#what-does-it-cost)
  - [I know HFSS, ADS Momentum or Sonnet. What is different here?](#i-know-hfss-ads-momentum-or-sonnet-what-is-different-here)
- **[Coming from setupEM, gds2palace or gds2openEMS](#coming-from-setupem-gds2palace-or-gds2openems)**
  - [Can I install setupSim next to setupEM?](#can-i-install-setupsim-next-to-setupem)
  - [Can I open my settings files and scripts?](#can-i-open-my-settings-files-and-scripts)
  - [And back: can setupEM open a model of setupSim?](#and-back-can-setupem-open-a-model-of-setupsim)
  - [Where is setupThermal?](#where-is-setupthermal)
  - [My script says `from gds2palace import *`. Must I change it?](#my-script-says-from-gds2palace-import--must-i-change-it)
  - [Why do I get slightly different results than before?](#why-do-i-get-slightly-different-results-than-before)
  - [I open a file of setupEM and get a note about a legacy stackup. What should I do?](#i-open-a-file-of-setupem-and-get-a-note-about-a-legacy-stackup-what-should-i-do)
- **[Solvers](#solvers)**
  - [Which solver should I use?](#which-solver-should-i-use)
  - [How do I install a solver?](#how-do-i-install-a-solver)
  - [I already have Palace. Is it used?](#i-already-have-palace-is-it-used)
  - [Does Palace run on Windows?](#does-palace-run-on-windows)
  - [Elmer works for thermal models but not for EM models on Windows. Why?](#elmer-works-for-thermal-models-but-not-for-em-models-on-windows-why)
  - [The openEMS modules can't be installed. Why?](#the-openems-modules-cant-be-installed-why)
  - [Can openEMS use my graphics card?](#can-openems-use-my-graphics-card)
  - [Can I solve on a server?](#can-i-solve-on-a-server)
- **[Layout and stackup](#layout-and-stackup)**
  - [Which stackup file should I take?](#which-stackup-file-should-i-take)
  - [My chip is 200 µm high, not 300 µm.](#my-chip-is-200-µm-high-not-300-µm)
  - [Can I use one stackup for Palace and for openEMS?](#can-i-use-one-stackup-for-palace-and-for-openems)
  - [How do I make a stackup for another technology?](#how-do-i-make-a-stackup-for-another-technology)
  - [Can I simulate a PCB?](#can-i-simulate-a-pcb)
  - [My layout has density fill and huge via arrays. What now?](#my-layout-has-density-fill-and-huge-via-arrays-what-now)
  - [Can I simulate at another temperature?](#can-i-simulate-at-another-temperature)
- **[Ports](#ports)**
  - [How do I place a port?](#how-do-i-place-a-port)
  - [How do I make a port for a GSG pad?](#how-do-i-make-a-port-for-a-gsg-pad)
  - [How do I check where a port is in the model?](#how-do-i-check-where-a-port-is-in-the-model)
  - [Are there wave ports?](#are-there-wave-ports)
  - [Are the results de-embedded?](#are-the-results-de-embedded)
  - [Why does a port have a voltage?](#why-does-a-port-have-a-voltage)
  - [Can I define a differential port?](#can-i-define-a-differential-port)
- **[Settings and mesh](#settings-and-mesh)**
  - [Where do I find all settings?](#where-do-i-find-all-settings)
  - [A setting has no field in setupSim. How do I set it?](#a-setting-has-no-field-in-setupsim-how-do-i-set-it)
  - [Which mesh size is right?](#which-mesh-size-is-right)
  - [My inductor has a higher Q than expected.](#my-inductor-has-a-higher-q-than-expected)
  - [Why does the sweep not start at 0 Hz?](#why-does-the-sweep-not-start-at-0-hz)
  - [Can I use symmetry to save time?](#can-i-use-symmetry-to-save-time)
- **[Running a simulation](#running-a-simulation)**
  - [Can I close setupSim while a simulation runs?](#can-i-close-setupsim-while-a-simulation-runs)
  - [Can I start the simulation without setupSim?](#can-i-start-the-simulation-without-setupsim)
  - [The check of the solver passes, but my model fails.](#the-check-of-the-solver-passes-but-my-model-fails)
  - [A line in the log is longer than the window.](#a-line-in-the-log-is-longer-than-the-window)
  - [The log says "ill-shaped tets are still in the mesh".](#the-log-says-ill-shaped-tets-are-still-in-the-mesh)
  - [The log says "did NOT converge".](#the-log-says-did-not-converge)
  - [An openEMS simulation is not stable.](#an-openems-simulation-is-not-stable)
  - [How many processes does Palace use?](#how-many-processes-does-palace-use)
- **[Results](#results)**
  - [Where are my results?](#where-are-my-results)
  - [I opened a model that I simulated before. Where is its log?](#i-opened-a-model-that-i-simulated-before-where-is-its-log)
  - [Can I see fields?](#can-i-see-fields)
  - [Can I get a circuit model?](#can-i-get-a-circuit-model)
- **[Scripts and automation](#scripts-and-automation)**
  - [Is setupSim needed, or are scripts enough?](#is-setupsim-needed-or-are-scripts-enough)
  - [Can I run a model or an example from the command line?](#can-i-run-a-model-or-an-example-from-the-command-line)
  - [Can I run a parameter sweep?](#can-i-run-a-parameter-sweep)
  - [I changed a script by hand. Will setupSim write over it?](#i-changed-a-script-by-hand-will-setupsim-write-over-it)
  - [Can an AI agent write the models?](#can-an-ai-agent-write-the-models)
  - [How do I report a problem?](#how-do-i-report-a-problem)
  - [How do I cite it?](#how-do-i-cite-it)

## Getting started

### What is what: gds2sim, setupSim, simstackup?

**gds2sim** is the library. It turns a chip layout (GDSII) and a stackup file (XML) into a simulation model, runs the solver and reads the results. **setupSim** is the program with the windows. **simstackup** reads and writes the stackup files. `pip install setupsim` installs all three. The solvers are not included.

### Is it ready for real work?

It is a test version. Palace, Elmer EM, Elmer thermal and openEMS work, MoM 2.5D is experimental, and details can still change until the release. The released packages gds2palace, gds2openEMS and setupEM stay available. Keep them for work that can't wait, and [tell us](https://github.com/VolkerMuehlhaus/gds2sim/issues) what doesn't work here.

### What do I need for a first model?

setupSim and one solver. Open File > Examples, choose a small example for your solver, and press Start in the step Simulation of the Create Model tab. For Palace and Elmer, create the mesh first (Create, one step above).

### What does it cost?

Nothing. setupSim, gds2sim, Palace, Elmer, openEMS and mom25d are open source, without a license server.

### I know HFSS, ADS Momentum or Sonnet. What is different here?

- **There is no project database.** The geometry is a GDSII file, the technology is an XML stackup file, and a settings file has the ports, frequencies and mesh.
- **Ports are shapes in the layout**, drawn on layers of their own. See [How do I place a port?](#how-do-i-place-a-port)
- **There is no schematic.** The result is an S-parameter file (Touchstone) for your circuit simulator.
- **There is no optimizer.** Parameter sweeps are made with a script, see [Can I run a parameter sweep?](#can-i-run-a-parameter-sweep)

## Coming from setupEM, gds2palace or gds2openEMS

### Can I install setupSim next to setupEM?

Yes. Each one gets its own Python environment, and nothing in the other one changes. Don't install both in the same environment.

### Can I open my settings files and scripts?

Yes. setupSim opens the `.simcfg` and `.tsimcfg` files of setupEM, setupThermal and the KLayout plug-in, and model scripts for gds2palace and gds2openEMS. One exception: an openEMS script that sets up and runs the simulation itself (`setupSimulation()`, `runSimulation()`) is only read. Its settings give a new model, and the script stays as it is.

### And back: can setupEM open a model of setupSim?

Settings files of Palace and Elmer models: yes. Three things don't work there: a model script of setupSim, an openEMS model, and a port with the same number on two layers. See [Which file is which](files_and_models.md).

### Where is setupThermal?

In setupSim. Choose Elmer thermal in the menu Simulator, and the tabs change to a thermal model. `setupSim --simulator elmer_thermal` starts setupSim that way.

### My script says `from gds2palace import *`. Must I change it?

Not if you open it in setupSim. To start it from the command line, change this line to `from gds2sim.palace import *`. For openEMS it is `from gds2sim.openems import *`.

### Why do I get slightly different results than before?

Most often because of the stackup. The new stackups for all simulators model the MIM capacitor, the heights and the oxide near resistors differently from the older files. Use the stackup file of the old model to compare. The [stackup page](../src/gds2sim/XML_stackups/README.md#how-the-unified-stackups-were-made) lists what changed.

### I open a file of setupEM and get a note about a legacy stackup. What should I do?

Nothing, if you only want to repeat the old model. For a new design, choose the stackup that the note names. If your chip is not 300 µm high, also set `total_thickness`.

## Solvers

### Which solver should I use?

| You want | Use |
|---|---|
| S-parameters of a passive component or an interconnect | Palace. It has the most features here: conductor models for accurate loss, adaptive frequency sweep, adaptive mesh |
| Inductors, transformers, baluns and lines in seconds, for example to try many variants | MoM 2.5D (experimental). Check the final version with Palace |
| MIM capacitors, resistors, GSG pads, calibrated ports (port walls) | Palace or openEMS |
| Finger capacitors (MOM) | Palace |
| A second opinion with a completely different method | openEMS. It works in the time domain, on a rectangular grid |
| A second opinion with finite elements | Elmer EM. It solves every frequency point, so use few of them |
| Antennas | openEMS, see the example "Dual dipole antenna" |
| Pictures of fields and currents | Palace, openEMS or Elmer EM |
| Temperatures | Elmer thermal |

What each one can't do, or does badly:

| Solver | Limits |
|---|---|
| Palace | No temperatures. On Windows it needs WSL. It meshes the whole volume, so large models need a lot of memory |
| openEMS | One very small cell makes the whole simulation slow. A component with a high Q takes long. It runs only on the computer where the model was made |
| Elmer EM | No GSG pads (ports of several shapes), no port walls, no adaptive frequency sweep, no adaptive mesh. The Windows version of Elmer can't solve EM models |
| Elmer thermal | Only the steady state |
| MoM 2.5D | Only conductors between flat dielectric layers without an end. So no etched silicon (LBE), and MIM capacitors only with the stackups made for it. Also no poly resistors, no GSG pads, no port walls, no field output. Too little capacitance for finger capacitors. See [What it refuses](mom25d.md#what-it-refuses) |

### How do I install a solver?

- **Palace**: choose Palace in the menu Simulator, then Check Palace Installation. If there is no Palace, a button installs it.
- **openEMS**: download and unpack it. On Windows, Check openEMS Installation then installs its Python modules. On Linux, build openEMS from source. Check openEMS Installation then builds its Python modules.
- **Elmer**: download and install it. Check Elmer Installation says whether it works.
- **MoM 2.5D**: Check MoM 2.5D Installation has a button that installs its solver mom25d.

[Installation](installation.md) has the steps.

### I already have Palace. Is it used?

Yes, if the command `run_palace` starts it. setupSim never replaces this file without asking.

### Does Palace run on Windows?

Only in WSL, the Linux inside Windows. setupSim starts it there by itself and shows its log. The model must be on a local drive, because WSL can't reach a network drive.

### Elmer works for thermal models but not for EM models on Windows. Why?

EM models need the direct solver MUMPS, and the Elmer download for Windows has none. Use an Elmer with MUMPS, for example on Linux or in WSL. setupSim itself starts Elmer on Windows, so for Elmer EM in WSL use setupSim there too.

### The openEMS modules can't be installed. Why?

Most often it is the Python version: openEMS 0.37 for Windows has modules for Python 3.13 and 3.14 only. Make the environment of setupSim with one of these. The package openEMS on PyPI doesn't help, it is only a placeholder so far.

On Linux the modules are built from the source of openEMS. It must be the source that your openEMS was built from.

### Can openEMS use my graphics card?

Yes, with a newer openEMS than 0.37 that has the GPU engine. setupSim finds out which engines work. Compare them with Simulator > Check openEMS Installation.

### Can I solve on a server?

- **From the library**: `gds2sim.run` copies a Palace or Elmer model to a server, runs it there and brings the results back. The servers are listed in `~/.gds2sim/targets.toml`, see [Running](architecture/README.md#10-running).
- **setupSim** has no choice of the server yet. Create the model there, copy its folder to the server and start `run_sim` in it. Or write your own `run_palace` that sends the model to a queue.
- **openEMS and MoM 2.5D** run on the computer where the model was made.

## Layout and stackup

### Which stackup file should I take?

One with `FEM_FDTD` in its name, such as `SG13G2_FEM_FDTD_300um.xml`. These are for all simulators, with two exceptions for MoM 2.5D: it can't take `passi3D`, where the passivation follows the metal, and a layout with MIM capacitors needs `SG13G2_MoM_300um.xml` or `IntM4TM2_MoM_300um.xml`. The [stackup page](../src/gds2sim/XML_stackups/README.md) lists the technologies and passivations.

### My chip is 200 µm high, not 300 µm.

Take the same file and enter 200 for `total_thickness` in the table "Override stackup Variables" on the Input Files tab. In a script it is `variable_overrides={'total_thickness': 200}`.

### Can I use one stackup for Palace and for openEMS?

Yes, the ones with `FEM_FDTD` in the name. The older files are for one kind only: a file for openEMS can cause meshing errors in Palace, and a file for Palace makes openEMS slow.

### How do I make a stackup for another technology?

With the Stackup Editor (Tools > Edit Stackup XML). It can also import a stackup from ADS Momentum. You need the thickness and permittivity of each dielectric, and for each metal and via its GDSII layer number, height, thickness and conductivity. Check a new stackup with a structure whose result you know, for example a 50 Ω line.

### Can I simulate a PCB?

Yes, with a stackup for the board and the layout as GDSII. The start values in setupSim are for chips, so change the mesh sizes.

### My layout has density fill and huge via arrays. What now?

They make the mesh large. Tools > Simplify GDS removes the fill and simplifies the shapes. **Merge via arrays with spacing** on the Input Files tab makes one block of each via array.

### Can I simulate at another temperature?

Yes. Enter **Model temperature** in the Mesh tab (Palace, Elmer EM, openEMS, MoM 2.5D). Metals and resistors that have temperature coefficients in the stackup get their conductivity at this temperature. It is one temperature for the whole model. The example "Line at three temperatures" shows it.

## Ports

### How do I place a port?

Draw a shape in the layout, on a layer that the technology doesn't use, by convention 201 and up. Each port has its own layer. A port in the plane of a metal is a rectangle. A port between two metals is a line without width. On the Ports tab, say which layer is which port. The [KLayout plug-in](https://github.com/VolkerMuehlhaus/klayout_em_export) draws the ports for you.

### How do I make a port for a GSG pad?

Draw one rectangle from the signal to each ground, on two layers. Give both the same port number on the Ports tab, with the directions Y and −Y. This is one port of 50 Ω. See File > Examples > "GSG line with pads". It works with Palace and openEMS.

### How do I check where a port is in the model?

Click **Show layout** on the Input Files tab, then **3D** in the switch above the picture. Each port is drawn where the model has it: a via port between its two layers, with an arrow from its start to its end, a port in the plane at the bottom of its layer. A port at a port wall is drawn with the gap that the model cuts into the line at the wall, and the row **Reference plane** below the wall shows where its results start. See [Input Files tab](setupsim_reference.md#input-files-tab).

When a model is read, each port is also checked against the layout. A warning says that one end of a port touches no conductor, or that a conductor lies between its two ends and shorts it. The model is still built: look at the port in the 3D view, and at its shape and its layers.

### Are there wave ports?

No, only lumped ports. For a line at the edge of the layout there is the port wall: the port is measured with two short lines and taken out of the result, so the reference plane is exact. It works with Palace and openEMS.

### Are the results de-embedded?

There are two files. The raw one has the inductance of the ports in it. In the one with `_deembedded` in its name it is taken out: calibrated at a port wall, estimated from the size of the port everywhere else. MoM 2.5D writes only the raw one.

### Why does a port have a voltage?

It only says whether the port is excited. With 0 the port is not excited. This saves time with Palace and openEMS, but the S-parameters from this port are missing. Elmer and MoM 2.5D always solve all ports.

### Can I define a differential port?

Not directly. Simulate single-ended ports and convert the result to mixed-mode, for example with scikit-rf.

## Settings and mesh

### Where do I find all settings?

In the [list of settings](architecture/settings.md), or with `python -m gds2sim.core.settings palace` (or `elmer`, `elmer_thermal`, `openems`, `mom25d`). In setupSim, every field has a tool tip, and "Show advanced settings" shows more fields.

### A setting has no field in setupSim. How do I set it?

Some settings are for special cases, so they are only in the script. Press "Edit this script in place" on the Code tab, and type the setting there. From then on, the script is your model.

### Which mesh size is right?

For Palace, 2 to 5 µm at the metal edges is a good start for SG13G2. Small gaps and high frequencies need less. Halve the value once: if the result stays the same, the mesh was fine enough. A good value for Palace is no good value for openEMS, so setupSim keeps them apart. For MoM 2.5D, 1 µm is a good start, see [Edge cells and inner cells](mom25d.md#edge-cells-and-inner-cells).

### My inductor has a higher Q than expected.

The default conductor model of Palace, Surface impedance, is fast, but its loss is less accurate. Choose **Hybrid** as conductor model for Q and loss while you design, and **Solve inside + skin layers** for the final numbers. See [Conductor model](setupsim_reference.md#mesh-and-boundaries-tab).

### Why does the sweep not start at 0 Hz?

The Palace and Elmer models can't be solved at 0 Hz. If you enter 0, two low frequencies are solved instead, and the file with `_dc` in its name has a point at 0 Hz calculated from them. Check this point before you use it.

### Can I use symmetry to save time?

Yes, but you must cut the layout yourself. Draw one half, and set the side of the cut to PEC or PMC with **Advanced...** next to Boundary conditions.

## Running a simulation

### Can I close setupSim while a simulation runs?

Yes. It asks whether the simulation goes on. Open the model again later: the step Simulation on the Create Model tab says that it is running, and Start shows its log again.

### Can I start the simulation without setupSim?

Yes. The model folder has a script for it: `run_sim` (Palace), `run_elmer` (Elmer) or `run_openems` (openEMS). For MoM 2.5D it is a command. See [Running a simulation](running.md).

### The check of the solver passes, but my model fails.

Then the problem is in the model. The log on the Create Model tab marks errors in red, and F8 goes to the next one. Frequent reasons:

- a legacy stackup for the other kind of simulator
- a port on the wrong layer, or drawn as a box in place of a line
- a mesh that needs more memory than there is

### A line in the log is longer than the window.

Lines of the solver are not broken, so that its tables keep their columns. Use the scroll bar below the log, or fold the steps with **<<** to give the log more width.

### The log says "ill-shaped tets are still in the mesh".

You can ignore this line. gmsh writes it for almost every model, because the layers of a chip are very thin compared with their width. gds2sim checks the finished mesh itself: "Mesh check passed" in the log means that the solver can use it. If not, gds2sim meshes again, and stops with an error if that doesn't help.

### The log says "did NOT converge".

The S-parameters at this frequency are not reliable. Keep **Complex coarse solve** switched on, and look for a problem in the model. The [FAQ of gds2palace](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/doc/FAQ.md#palaces-log-says-gmres-solver-did-not-converge-what-does-that-mean) says more.

### An openEMS simulation is not stable.

An absorbing boundary `PML_8` can cause this: it absorbs in the 8 outermost mesh cells of its side, and these must be outside of the layout. If they are not, the log of Create has a warning that names the sides and how much air is enough. Next to silicon or metal, use `MUR`.

### How many processes does Palace use?

One for each real core of the computer, at most 16, if setupSim installed Palace. The number is in the file `~/.local/bin/run_palace` (on Windows: in WSL). A larger number than real cores doesn't work: Palace then stops with "not enough slots available". Hyper-threading, which Windows shows as twice the number of cores, doesn't count. For one run, set it in front: `PALACE_NP=8 ./run_sim`.

## Results

### Where are my results?

In the folder of the model, next to the script. The S-parameters are Touchstone files (`.s2p` and so on). **S-parameters** on the Create Model tab finds them.

### I opened a model that I simulated before. Where is its log?

The steps on the Create Model tab show when it was created and simulated, and the results can be opened at once. **Log of the last run** shows the log of that simulation again. For a thermal model, **Temperatures** writes the results summary and the temperature of each heat source into the log again, from the result files; this also works for a model that was simulated with setupThermal.

### Can I see fields?

Yes. Enter the frequencies in "Field output" on the Frequencies tab before you simulate. After the run, setupSim opens its 3D field viewer, or ParaView if you choose it in the Preferences. Elmer thermal always writes the temperatures. MoM 2.5D has no field output.

### Can I get a circuit model?

**Model fit** on the Create Model tab starts [snp2le](https://github.com/iic-jku/snp2le), which makes a SPICE or Spectre netlist from the S-parameters. If it is missing, setupSim offers to install it.

## Scripts and automation

### Is setupSim needed, or are scripts enough?

Scripts are enough: `pip install gds2sim`. setupSim writes such scripts too. You see yours on the Code tab, and File > Export saves it.

### Can I run a model or an example from the command line?

Yes. Create the model in setupSim once. This writes the script, with the name of the model, into the folder that you chose. Start it with the Python of the environment where setupSim is installed:

```
python my_model.py
```

This creates the model files. To solve too, set `start_simulation = True` at the top of the script. On Windows, it starts Palace in WSL. With `settings['no_gui'] = True` there are no gmsh windows on the way.

[Running a simulation](running.md) shows it step by step with examples, next to the same steps in setupSim.

### Can I run a parameter sweep?

Yes, with a script that builds several models in a loop. Open it with File > Edit \*.py model in place: setupSim lists the models and runs the ticked ones one after another. The example "Line at three temperatures" has such a script. It can also solve the models without setupSim and use their results, see [Three temperatures in one script](running.md#example-3-three-temperatures-in-one-script).

### I changed a script by hand. Will setupSim write over it?

Not without asking. It notices the change, asks before it writes the script again, and keeps a copy of yours.

### Can an AI agent write the models?

Yes. gds2sim comes with a [guide for AI agents](../src/gds2sim/guide/AGENTS.md). `utilities.get_agents_guide_path()` returns its place on your computer.

### How do I report a problem?

Open an [issue](https://github.com/VolkerMuehlhaus/gds2sim/issues). Add the versions from Help > Check for updates, the log of the Create Model tab, and if possible the settings file with layout and stackup. An issue is public, so don't attach a confidential layout.

### How do I cite it?

With its DOI, [10.5281/zenodo.25632114](https://doi.org/10.5281/zenodo.25632114), and the solver that you used. See [How to cite](../README.md#how-to-cite).
