# MoM 2.5D (experimental)

MoM 2.5D solves a model with the method of moments on flat layers. The solver is [mom25d](https://github.com/erdarnel/mom25d) by Eric Darnel ([credits](CREDITS.md)).

Only the conductors are meshed. The dielectrics are layers without an end, so there is no box, no air around the model and no boundary. An inductor that takes minutes and many GB with a volume mesh is solved in seconds.

**Experimental:** the results have been compared with Palace for a few models only, so check a result that matters against a solver that you trust. setupSim has it in the menu Simulator as "MoM 2.5D (experimental)", and model scripts call `create_mom25d()`. The MCP server doesn't offer it yet.

## What it takes

- Inductors, transformers, baluns and lines on the metal layers, with their vias.
- The stackups `SG13G2_FEM_FDTD_300um.xml` and `SG13G2_FEM_FDTD_300um_passicut.xml`, and others that are flat.
- Ports between two layers (direction Z) and ports within a layer (X, Y), one shape each.
- Dielectric loss tangent and the conductivity of the substrate.

## What it refuses

A model with one of these stops with a message. Nothing is approximated silently.

| In the model | Why |
|---|---|
| a dielectric with an outline: `MIM_DK`, `LBE`, the passivation of the `passi3D` stackup | the solver has dielectric layers without an end only. So no MIM capacitors |
| a layer with a sheet resistance: resistors, the top plate of a MIM capacitor | the solver has one conductivity for all shapes at one height. A poly resistor has a body and contact ends of different sheet resistance at the same height, joined to each other |
| port walls (calibrated ports at the box side) | there is no box |
| a port of several shapes | the solver needs one shape for a port |
| two metal layers that touch in height | the solver needs a distance between two metals |
| two metal layers less than 0.2 µm apart: a MIM capacitor drawn as two plates in plain oxide, as in `legacy/SG13G2_FEM_200um.xml` | the solver gives too little capacitance for such a thin film, and a finer mesh does not cure it |

There is no field output.

The solver gives warnings of its own, which the log and the Touchstone file pass on. Two were seen with the examples of setupSim: an estimated error above the accuracy that was asked for, with large models at 100 GHz and above, and vias that are long for the frequency.

A ground plane without a thickness at the very bottom of the stackup (`BACKSIDEGND`) becomes a ground without an end, whatever its shape is. The log says so.

## In setupSim

Choose **Simulator > MoM 2.5D (experimental)**. Layout, stackup and ports stay, the tabs show the settings of this solver.

- **Frequencies**: start, stop and the number of points. The first frequency must be above 0: a model that had 0 gets 0.1 GHz, and the log says so.
- **Mesh**: the cell sizes and the number of sheets, see [Settings](#settings). There is no simulation box, so the boundaries are gone.
- **Input Files**: no merging of via arrays. The solver joins them itself.
- **Create Model**: **Open** in the step Preview shows the mesh of the conductors, see [Mesh preview](#mesh-preview). **Start** writes the model file and solves it.

**File > Examples** has two models: an inductor with a ground frame and a microstrip line.

## Mesh preview

The solver meshes the conductors itself. The preview lets it do that without solving, and shows the result in gmsh. This takes a second or two and needs mom25d on the computer.

<img src="./png/mom25d_mesh_preview.png" alt="The mesh of the inductor example in gmsh: four sheets for each thick metal" width="600">

- A thick metal is shown as its sheets above each other (`thick_metal_sheets`).
- The cells are narrow along the conductor edges (`refined_cellsize`) and wider between them (`inner_cellsize`).
- The short vertical lines are the currents between the sheets: vias, ports between two layers, and the joints that connect the sheets of one metal.
- **Tools > Visibility** in gmsh lists every sheet, via layer and port by name, to show or hide it.

After the preview, the step shows the number of cells and unknowns of the model.

In a script, `settings['preview_only'] = True` opens the same window. `python -m gds2sim.simulators.mom25d.run --mesh <model folder>` only writes the mesh file, `<model>.msh`.

## Installation

mom25d gets a Python environment of its own. It is not installed into the environment of gds2sim: it needs other packages, and a new version of it can be tried without touching gds2sim.

**With setupSim:** choose MoM 2.5D in the menu Simulator, then **Simulator > Check MoM 2.5D Installation**. If mom25d is missing, the button **Install mom25d** installs it. This needs the internet and takes a few minutes. The check ends with a small test model and "mom25d is ready".

**Without setupSim**, with the environment of gds2sim activated:

```
python -m gds2sim.simulators.mom25d.environment --install
```

Both make the environment in `~/.gds2sim/mom25d_env`, install mom25d there with pip, and store where it is in `~/.gds2sim/mom25d.json`. Without `--install`, the command only checks.

mom25d changes fast, and its results change too. gds2sim is tested with one commit of it, and this is the one that gets installed. The log of each run names the version that solved it, and warns when it is another one.

**Your own mom25d:** to use an environment that you made yourself, write its Python into `~/.gds2sim/mom25d.json`. It needs mom25d with the extra `chip` (`pip install -e "mom25d/Engine[chip]"`):

```json
{"python": "C:/path/to/mom25d_env/Scripts/python.exe"}
```

## A model script

The script is a Palace script with other settings and `create_mom25d()` at the end:

```python
settings['fstart'] = 0.1e9            # must be above 0
settings['fstop'] = 50e9
settings['numfreq'] = 401
settings['refined_cellsize'] = 2      # the narrow cells along the conductor edges

...                                   # ports, stackup and layout as in any script

simulation_setup.create_mom25d(excite_ports, settings)
simulation_setup.run_simulation(settings)
```

The result is `<model>.sNp` in the folder `mom25d_model/<model>_data`, with all ports solved together.

## Settings

`python -m gds2sim.core.settings mom25d` lists all of them. The ones that only this solver has:

| Setting | Meaning |
|---|---|
| `refined_cellsize` | Largest width of the narrow cells along the conductor edges, where the current crowds. The solver makes them narrower where another conductor is close. |
| `inner_cellsize` | Size of the cells across a conductor, between the narrow cells at its edges. Default: three times `refined_cellsize`, at most 6 µm. Wide metal needs two or more of these cells, see below. |
| `thick_metal_sheets` | A metal of 1 µm or more is solved as this many sheets of current above each other. Default 4, which the documentation of mom25d recommends for metals of 1 to 4 µm. More sheets are not more accurate: they can make the loss worse at high frequencies. |
| `ground_plane_layers` | Names of metal layers that hold wide planes. Such a layer gets fine cells only below the other conductors. |
| `sweep_accuracy` | The solver adds frequencies until its estimate of the error of the S-parameters is below this. It says nothing about the mesh. |

**Cells across a conductor.** The field of the other turns drives currents in wide metal, and one cell between the edge cells can't follow them: the loss comes out too high. So the cells inside are at most 6 µm wide by default. A conductor has two or more of them only if it is wider than two edge cells plus `inner_cellsize`: with coarse edge cells, a conductor of medium width still has one. The [mesh preview](#mesh-preview) shows what each conductor gets.

The self-resonance of an inductor still moves with the mesh where inductance and Q have settled. Solve a second time with a smaller `refined_cellsize` before you trust it: a run takes seconds.
