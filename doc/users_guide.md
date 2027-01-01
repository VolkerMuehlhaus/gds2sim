# User's Guide

This guide shows how to simulate a chip layout with setupSim and gds2sim: first a finished example, then your own layout. Each step is shown in setupSim, the graphical program. The same model can also be a Python script, see [Working with scripts](#working-with-scripts). Everything works on Windows and Linux; where the two differ, both are shown.

- [How it works](#how-it-works)
- [Start setupSim](#start-setupsim)
- [Your first simulation](#your-first-simulation)
- [Your own layout](#your-own-layout)
  - [1. Prepare the layout](#1-prepare-the-layout)
  - [2. Choose the stackup](#2-choose-the-stackup)
  - [3. Place the ports](#3-place-the-ports)
  - [4. Set the frequencies](#4-set-the-frequencies)
  - [5. Set the mesh](#5-set-the-mesh)
  - [6. Set the simulation box](#6-set-the-simulation-box)
  - [7. Check and solve](#7-check-and-solve)
- [Look at the results](#look-at-the-results)
- [Can you trust the result?](#can-you-trust-the-result)
- [Simulate with openEMS](#simulate-with-openems)
- [Simulate temperatures](#simulate-temperatures)
- [Several models of one layout](#several-models-of-one-layout)
- [Working with scripts](#working-with-scripts)
- [Solve on another computer](#solve-on-another-computer)
- [Where to find more](#where-to-find-more)

## How it works

A layout is flat: it says where the metal is, but not how thick it is or what is around it. The **stackup file** adds this, with the height, thickness and material of each layer. Together they give a three-dimensional model. **Ports** say where the signal goes in and out.

A field solver can't calculate the fields at every point. So the model is divided into small cells, the **mesh**. The solver calculates the fields in each cell, for each frequency, and from them the S-parameters at the ports. Small cells give an accurate result, but need time and memory. Choosing the mesh is therefore the most important decision after the ports.

| You give | setupSim makes | The solver gives |
|---|---|---|
| layout (GDSII), stackup (XML), ports, frequencies, mesh size | a model script and a folder with the mesh and the input of the solver | S-parameters, fields or temperatures |

You choose between five simulators, in the menu **Simulator**:

- **AWS Palace** for S-parameters. Start with this one.
- **openEMS** for S-parameters with a very different method. Good for a second opinion.
- **Elmer EM** for S-parameters with another finite element solver.
- **MoM 2.5D (experimental)** for inductors, transformers and lines in seconds. See [MoM 2.5D](mom25d.md).
- **Elmer thermal** for temperatures.

[Which solver should I use?](FAQ.md#which-solver-should-i-use) has a table with more tasks, and what each solver can't do.

## Start setupSim

[Installation](installation.md) has the steps for setupSim and the solvers. After that:

| | Windows | Linux |
|---|---|---|
| Start | from the Start menu, or type `setupSim` in a terminal | from the application menu, or type `setupSim` in a terminal |
| Palace runs | in WSL, the Linux inside Windows. setupSim starts it there by itself | directly |
| openEMS runs | directly | directly |
| MoM 2.5D runs | directly | directly |
| Elmer runs | directly. Temperatures only: the Windows version of Elmer can't solve EM models | directly |

**Check the solver once** before you start: choose the simulator in the menu **Simulator**, then **Check Palace Installation** (or Elmer, openEMS, MoM 2.5D) in the same menu. It says "is ready", or what is missing.

## Your first simulation

This is a short line on TopMetal2 over a ground plane on Metal1, with a port at each end. It takes less than a minute.

1. Choose **File > Examples**, then "Microstrip line, quick start". Choose a folder at the bottom, on Windows on a local drive, and press **Copy and Open**.

   <img src="png/guide_examples.png" alt="The window with the examples" width="750">

2. Look through the tabs from left to right. **Input Files** has the layout and the stackup. **Show layout** shows where the ports are, and the simulation box around the layout:

   <img src="png/guide_layout.png" alt="Layout preview with two ports" width="700">

3. Go to **Create Model**. Its steps are on the left, from top to bottom: Preview, Mesh, Simulation, Results. The blue button is the next thing to do. Press **Create** in the step **Mesh**. The program gmsh shows the model. Close its window to go on. "Mesh check passed" in the log says that the mesh is good.

4. Press **Start** in the step **Simulation**. The log shows what the solver does, the step and the line below the log how far it is. At the end there is a summary:

   <img src="png/guide_linux_finished.png" alt="Finished simulation, here on Linux" width="700">

5. Press **S-parameters** in the step **Results** and choose the curves:

   <img src="png/guide_results.png" alt="S11 of the line" width="750">

In this example, only port 1 is active, to save time. So S11 and S21 have values, S12 and S22 don't. To get them too, set the voltage of port 2 to 1 on the **Ports** tab.

**The same without setupSim**, on Windows and Linux: [Running a simulation](running.md).

## Your own layout

Choose **File > New**. The yellow fields always need your input. The white ones have values that suit most models.

Do you use KLayout? The plug-in [klayout_em_export](https://github.com/VolkerMuehlhaus/klayout_em_export) does the first three steps there: it draws the ports, exports the part that you need, and writes a settings file. Open this `.simcfg` file in setupSim and go on with [the frequencies](#4-set-the-frequencies).

### 1. Prepare the layout

**Cut out only what you need.** A whole chip is too large. Take the component and the metal near it, above all the ground that carries the return current.

**Remove what costs time and changes little:**

- **Dummy fill** is hundreds of small metal pieces, each with its own mesh. **Tools > Simplify GDS** removes them.
- **Holes in ground planes** can create large models. **Tools > Simplify GDS** can fill these holes.
- **Via arrays**: set **Merge via arrays with spacing** on the Input Files tab to a value a little larger than the gap between the vias, for example 2 µm. Each array becomes one block. Keep the **Correction for via array cross section** on: the block then conducts like the single vias.


<img src="png/guide_files.png" alt="Input Files tab" width="700">

### 2. Choose the stackup

**Browse...** next to the stackup file opens the folder with the IHP stackups. For SG13G2, take `SG13G2_FEM_FDTD_300um.xml`. The files with `FEM_FDTD` in their name are for all simulators. Those with `MoM` are only for MoM 2.5D models with MIM capacitors.

- **Is your chip not 300 µm high?** Enter the height as override value of `total_thickness` in the table below the file.
- **Show Stackup** draws all layers, with their GDSII numbers. Click a layer for its values.
- **Another technology?** Make a file with **Tools > Edit Stackup XML**.

<img src="png/guide_stackup.png" alt="The layers of SG13G2" width="650">

### 3. Place the ports

A port is a small gap between two pieces of metal, where the signal goes in. **Draw it in your layout tool**, on a layer that the technology doesn't use. The usual numbers are 201 for port 1, 202 for port 2 and so on.

| Port | What to draw | Use it for |
|---|---|---|
| **Between two metals of different height** (via port) | a line, that is a box without width | a line over a ground plane |
| **Between two shapes on one metal** (in-plane port) | a rectangle that fills the gap from one shape to the other | the two ends of an inductor, a pad and the ground next to it |

Then tell setupSim about each port, on the **Ports** tab:

1. **Port geometry on layer number**: the layer that you have drawn on.
2. **Port direction**: Z for a via port, X or Y for an in-plane port. A minus sign swaps plus and minus.
3. The **layers** that the port connects: two for a via port, one for an in-plane port.
4. **Apply** puts the port into the list.

<img src="png/guide_ports.png" alt="Ports tab" width="700">

**Every port needs a ground close to it.** The current that goes in on one side must come back on the other. A port to a far or missing ground gives a result, but not a useful one.

**The voltage is a switch**: 1 means that the port is active. For all S-parameters, all ports must be active.

**A port is not free of parasitics.** The gap has a small inductance. setupSim writes a second result, `_deembedded`, with this inductance taken out. It is an estimate from the size of the port. For lines at the edge of the layout there is a more exact way, the [port wall](setupsim_reference.md#port-walls-calibrated-ports-at-the-layout-edge).

**A GSG pad** is one port made of two rectangles, see the example "GSG line with pads".

### 4. Set the frequencies

Enter start and stop frequency. Palace calculates only some frequencies exactly and finds the others from them. So a small step costs little.

- **Start at 0?** Palace and Elmer can't calculate DC. They solve two low frequencies, and the result with `_dc` in its name has a point at 0 Hz calculated from them.
- **Fields for a picture**: enter the frequencies in the field for field dumps. Take few, the files are large.

### 5. Set the mesh

The current flows mostly at the edges of the metal, and there the fields change fastest. So the mesh must be fine at the edges, and can be coarse elsewhere.

<img src="png/guide_mesh.png" alt="Mesh and Boundaries tab" width="700">

For Palace:

- **Mesh refinement at metal edges** is the important value. 2 to 5 µm is a good start for SG13G2. Narrow gaps need less: two coupled lines with a gap of 2 µm are not described well by cells of 5 µm.
- **Conductor model**: "Surface impedance" is fast, and good for matching and coupling. For the Q of a coil or the loss of a line, take "Hybrid" while you design, and "Solve inside + skin layers" for the final numbers. They need more time.
- Leave the other values at first.

### 6. Set the simulation box

The model must end somewhere. **Absorbing** boundaries let the waves out, as if there were open space. They need some distance to the metal: 50 µm for the two values below them is a good start for a chip. **PEC** is a metal wall.

**Advanced...** sets each side on its own, for example PEC at the bottom for a chip on a metal plate.

### 7. Check and solve

Most mistakes are easy to see before you solve:

1. **Show layout** on the Input Files tab: is each port in its place? Are all metals there?
2. **Create Model > Preview > Open**: does it look like your component? Do the ports touch metal on both sides?
3. **Mesh > Create**: read the log. Errors are red, warnings are amber. **F8** goes to the next one.
4. **Simulation > Start.**

Try a new model first with a coarse mesh. When ports and results look right, make the mesh finer.

You can close setupSim while a simulation runs. Open the model again later: the step **Simulation** says that it is running, and **Start** shows its log again.

When you open a model that was simulated before, the steps show when it was created and simulated, and its results can be opened at once. **Log of the last run** shows the log of that simulation again.

## Look at the results

- **S-parameters**: **S-parameters** in the step **Results** shows magnitude and phase, or a Smith chart. Tick several files to compare them. The files are in the usual Touchstone format, so every circuit simulator reads them.
- **Circuit model**: **Model fit** makes a SPICE or Spectre netlist from the result.
- **Fields**: **Fields** opens the 3D viewer, if you have entered frequencies for fields.

| File | What is in it |
|---|---|
| `my_model.s2p` | the result as calculated, with the ports |
| `my_model_deembedded.s2p` | the inductance of the ports taken out. Normally the one to use |
| `my_model_dc.s2p`, `my_model_dc_deembedded.s2p` | the same with a point at 0 Hz, for circuit simulation. Only when the sweep starts at 0 |

[Where the results are](running.md#where-the-results-are) lists the folders.

## Can you trust the result?

A simulation always gives a curve, also for a wrong model. These checks find most problems:

- **Finer mesh**: make the mesh size half as large and solve again. If the curves stay the same, the mesh was fine enough. This is the most important check.
- **Low frequency**: compare the resistance of a line with a calculation by hand, from sheet resistance, length and width.
- **Known component**: simulate something whose result you know, in the same stackup, for example a 50 Ω line.
- **Passive**: a passive component never gives back more power than it gets. |S11|² + |S21|² must not be larger than 1.
- **Second solver**: calculate the same model with openEMS. The two methods have hardly anything in common, so the same result is a strong sign. For inductors and lines, [MoM 2.5D](mom25d.md) is a third method, and takes only seconds.
- **"did NOT converge" in the log**: don't use the result at this frequency.

## Simulate with openEMS

Choose **Simulator > openEMS**. Layout, stackup and ports stay. The mesh has its own values, because openEMS works differently: it follows a pulse through the model in small time steps, on a grid of rectangular cells.

- **The smallest cell sets the time step** for the whole model. One very small cell makes everything slow. So don't take over the mesh size from Palace.
- **The simulation ends when the energy has gone.** In a component with a high Q this takes long.
- **There is no separate mesh step.** Press **Start** in the step **Simulation**.
- **Faster engine**: **Check openEMS Installation** compares the engines on your computer. A graphics card can be much faster.

[Example 2](running.md#example-2-the-same-with-openems) of the page on running shows a whole run.

## Simulate temperatures

A thermal model has heat sources and places with a fixed temperature in place of ports. The heat flows from one to the other, and the temperature rises on the way. Both are needed.

1. Choose **Simulator > Elmer thermal**, or open the example "Heat source on a chip".
2. Draw each heat source and each fixed temperature as a rectangle on a layer of its own, like a port.
3. Enter them on the tab **Thermal Sources + Boundaries**: the power in watts for a heat source, the temperature for a fixed one. The back of the chip is `BACKSIDEGND`.

   <img src="png/guide_thermal.png" alt="Heat source and fixed temperature" width="700">

4. Create the mesh and start the simulation, as for an EM model. The log lists the temperature of each heat source:

   <img src="png/guide_thermal_run.png" alt="Temperatures in the log" width="700">

5. **Fields** in the step **Results** shows where it is hot. In this picture the model is cut through the heat source:

   <img src="png/guide_thermal_field.png" alt="Temperature in a cut through the heat source" width="650">

**For transistors and resistors**, use the target layers `HEAT_TRANSISTOR` and `HEAT_RESISTOR`, where the heat is really made. The KLayout plug-in exports the devices of a circuit with these layers. See [Thermal models](setupsim_reference.md#thermal-models).

## Several models of one layout

A settings file (`.simcfg`, for thermal models `.tsimcfg`) is one model. To compare, for example, two mesh sizes, or Palace and openEMS:

1. Enter another **Model name** on the Create Model tab. This makes a new settings file. The first model and its results stay.
2. The menu **Models** changes between the models in the folder.
3. In the S-parameter window, tick **Include all models in directory** to see all results together.

**After a change of the layout**, setupSim reads the new GDSII file at the next **Create mesh**. After a new export with the KLayout plug-in, a bar at the top offers the new ports.

**More** on settings files, scripts and exports: [Which file is which](files_and_models.md).

**Many variants**, for example ten temperatures or widths, are easier with a script: see [Three temperatures in one script](running.md#example-3-three-temperatures-in-one-script).

## Working with scripts

Behind each model of setupSim is a Python script. The **Code** tab shows it. You can take this script as a start, or write your own.

<img src="png/guide_code.png" alt="Code tab" width="700">

This is a complete script for the line of the first example. It creates the model, solves it and prints a value from the result. The layout `line_short_viaport.gds` is in the folder of the example.

```python
from gds2sim.palace import *

# ---- what to simulate ----
gds_file = 'line_short_viaport.gds'
stackup_file = utilities.get_stackup_path('SG13G2_FEM_FDTD_300um.xml')

settings = {}
settings['fstart'] = 0
settings['fstop'] = 50e9            # Hz
settings['fstep'] = 2.5e9
settings['refined_cellsize'] = 5    # um, mesh at the metal edges
settings['margin'] = 50             # um, dielectric around the layout
settings['air_around'] = 50         # um, air around that
settings['no_gui'] = True           # no gmsh windows

# ---- ports: which layer is which port ----
ports = simulation_setup.all_simulation_ports()
ports.add_port(simulation_setup.simulation_port(portnumber=1, voltage=1, port_Z0=50, source_layernum=201,
                                                from_layername='Metal1', to_layername='TopMetal2', direction='z'))
ports.add_port(simulation_setup.simulation_port(portnumber=2, voltage=1, port_Z0=50, source_layernum=202,
                                                from_layername='Metal1', to_layername='TopMetal2', direction='z'))

# ---- read stackup and layout ----
materials, dielectrics, metals = stackup_reader.read_substrate(stackup_file)
layers = metals.getlayernumbers() + ports.portlayers
polygons = gds_reader.read_gds(gds_file, layers, purposelist=[0], metals_list=metals,
                               gds_boundary_layers=dielectrics.get_boundary_layers())

# ---- create the model and solve it ----
name = utilities.get_basename(__file__)
settings['simulation_ports'] = ports
settings['materials_list'] = materials
settings['dielectrics_list'] = dielectrics
settings['metals_list'] = metals
settings['layernumbers'] = layers
settings['allpolygons'] = polygons
settings['model_basename'] = name
settings['sim_path'] = utilities.create_sim_path(utilities.get_script_path(__file__), name)

simulation_setup.create_palace(ports.all_active_excitations(), settings)
utilities.create_run_script(settings['sim_path'])
folder = simulation_setup.run_simulation(settings)

# ---- use the result ----
if folder:
    import os
    import skrf
    line = skrf.Network(os.path.join(folder, 'output', name, name + '_deembedded.s2p'))
    print(f'S21 at {line.f[-1] / 1e9:.0f} GHz: {line.s_db[-1, 1, 0]:.2f} dB')
```

Save it as `my_line.py` next to the layout, and start it in the environment of setupSim:

| Windows, in a Command Prompt | Linux |
|---|---|
| `%USERPROFILE%\venv\gds2sim\Scripts\activate` | `source ~/venv/gds2sim/bin/activate` |
| `python my_line.py` | `python my_line.py` |

After the messages of mesh and solver, the last line is:

```
S21 at 50 GHz: -0.32 dB
```

- **openEMS**: the import line is `from gds2sim.openems import *`, and the model is made with `create_openems()`. It has a few other settings. Take a script from setupSim as a start.
- **All settings**, with their meaning and limits: `python -m gds2sim.core.settings palace` (or `openems`, `elmer`, `elmer_thermal`), or the [list of settings](architecture/settings.md).
- **Scripts of gds2palace and gds2openEMS** work too. Only the import line changes, to `from gds2sim.palace import *` or `from gds2sim.openems import *`.
- **Back into setupSim**: **File > Edit \*.py model in place** opens a script. You change it in the tabs or in the Code tab, and your own lines stay.
- **An AI assistant** can write scripts with the [guide for AI agents](../src/gds2sim/guide/AGENTS.md).

[Running a simulation](running.md) has more examples, with the output that you see on Windows and Linux.

## Solve on another computer

A large model may need a server. For **Palace** and **Elmer**:

1. Create the mesh in setupSim, but don't start the simulation.
2. Copy the folder of the model, for example `palace_model/my_model_data`, to the server.
3. Start `./run_sim` there (Elmer: `./run_elmer`).
4. Copy the folder back. **View S-Parameters...** then shows the result.

The server needs the solver, for Palace with the command `run_palace`, see [Installation](installation.md#palace). If `./run_sim` ends with "combine_snp: command not found", the simulation is done and only the S-parameter files are missing: [Solving a model that is already there](running.md#solving-a-model-that-is-already-there) says how to write them.

You can also install gds2sim on the server and start your script there. That works without a screen, and is the only way for openEMS and MoM 2.5D.

## Where to find more

| Question | Page |
|---|---|
| What does this field do? | [setupSim reference](setupsim_reference.md), or the tool tip of the field |
| How do I run it from the command line, or in a queue? | [Running a simulation](running.md) |
| Short questions and typical problems | [FAQ](FAQ.md) |
| Install, update, remove | [Installation](installation.md) |
| What is new, what differs from setupEM? | [Changes](CHANGES.md) |
| How accurate is which mesh? | [mesh study of gds2palace](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/more_examples/mesh_convergence/README.md) |

Did you find an error, or is something not clear? Open an [issue](https://github.com/VolkerMuehlhaus/gds2sim/issues).
