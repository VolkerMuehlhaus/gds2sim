# MoM 2.5D (experimental)

MoM 2.5D solves a model with the method of moments on flat layers. The solver is [mom25d](https://github.com/erdarnel/mom25d) by Eric Darnel ([credits](CREDITS.md)).

Only the conductors are meshed. The dielectrics are layers without an end, so there is no box, no air around the model and no boundary. An inductor that takes minutes and many GB with a volume mesh is solved in seconds.

**Experimental:** the results have been compared with Palace for a few models only, so check a result that matters against a solver that you trust. setupSim has it in the menu Simulator as "MoM 2.5D (experimental)", and model scripts call `create_mom25d()`. The MCP server doesn't offer it yet.

## What it takes

- Inductors, transformers, baluns and lines on the metal layers, with their vias.
- The flat stackups, see [Which stackup](#which-stackup).
- Ports between two layers (direction Z) and ports within a layer (X, Y), one shape each.
- MIM capacitors, and the thin film resistor of IntM4TM2, with the stackups made for this solver (`MoM` in the file name). See [Thin films](#thin-films).
- Dielectric loss tangent and the conductivity of the substrate.

## Which stackup

| Layout | Stackup |
|---|---|
| metals and vias | the one for all simulators: `SG13G2_FEM_FDTD_300um.xml`, `SG13CMOS5L_FEM_FDTD_300um.xml` or `IntM4TM2_FEM_FDTD_300um.xml` |
| with MIM capacitors, or with the thin film resistor of IntM4TM2 | `SG13G2_MoM_300um.xml` or `IntM4TM2_MoM_300um.xml` |

The two files for MoM have the thin films as plain conductors, all other EM data are the same. So a layout without these films gives the same model with both. If you choose the wrong file for a MIM capacitor, the model stops with a message that names the right one. More in the [stackup page](../src/gds2sim/XML_stackups/README.md#mom-25d).

A stackup says in its header which simulators it is made for. setupSim shows a note under the stackup file if MoM is not among them, for example with `passi3D`, where the passivation follows the metal.

**`SG13G2_FEM_FDTD_300um_passicut.xml` can end with a larger error.** TopMetal2 stands out into the air there, and one of its sheets comes to lie 0.1 µm above the passivation. In the example "Inductor 2 nH", the log then says "ended by: noise" with an estimated error of 1.7e-2, where 1e-3 was asked for. Inductance and resonance were still plausible. If you see this, check the result with another solver.

## What it refuses

A model with one of these stops with a message. Nothing is approximated silently. One exception: port walls in setupSim, see the table.

| In the model | Why |
|---|---|
| a dielectric with an outline: `MIM_DK`, `LBE`, the passivation of the `passi3D` stackup | the solver has dielectric layers without an end only. For MIM capacitors, take a stackup for MoM, see [Which stackup](#which-stackup) |
| a layer with a sheet resistance: resistors, the top plate of a MIM capacitor | the solver has one conductivity for all shapes at one height. A poly resistor has a body and contact ends of different sheet resistance at the same height, joined to each other |
| port walls (calibrated ports at the box side) | there is no box. A script stops with a message. setupSim leaves the port walls out without a message when you change the simulator: the ports then need another form ([issue 92](https://github.com/VolkerMuehlhaus/gds2sim/issues/92)) |
| a port of several shapes | the solver needs one shape for a port |
| two metal layers that touch in height, with shapes that lie on each other | the solver needs a distance between two metals. Layers that touch in height but whose shapes stay apart in the layout are taken: the reference sheet for device ports (REF_FOR_TRANSISTOR) next to substrate contacts on Activ, for example |

Not refused, but with a warning in the log:

- conductors of one layer that are too close for this solver, as the fingers of a MOM capacitor, see [Narrow gaps](#narrow-gaps)
- two metal layers 0.2 to 0.5 µm apart that lie on top of each other, see [Thin films](#thin-films)

There is no field output.

The solver gives warnings of its own, which the log and the Touchstone file pass on. Two were seen with the examples of setupSim: an estimated error above the accuracy that was asked for, with large models at 100 GHz and above, and vias that are long for the frequency.

A ground plane without a thickness at the very bottom of the stackup (`BACKSIDEGND`) becomes a ground without an end, whatever its shape is. The log says so.

## In setupSim

Choose **Simulator > MoM 2.5D (experimental)**. Layout, stackup and ports stay, the tabs show the settings of this solver.

- **Frequencies**: start, stop and the number of points. The first frequency must be above 0: a model that had 0 gets 0.1 GHz, and the log says so.
- **Mesh**: the cell sizes and the number of sheets, see [The mesh of this solver](#the-mesh-of-this-solver). There is no simulation box, so the boundaries are gone.
- **Input Files**: no merging of via arrays. The solver joins them itself.
- **Create Model**: **Open** in the step Preview shows the mesh of the conductors, see [Mesh preview](#mesh-preview). **Start** writes the model file and solves it.

**File > Examples** has two models: an inductor with a ground frame and a microstrip line.

## The mesh of this solver

The mesh is not like the one of Palace, Elmer or openEMS, and its two sizes mean something else.

### Only the metal is meshed

The other solvers fill a box with cells: metal, oxide, silicon and air. This solver calculates the currents on the conductors and nothing else, so its cells lie on the metal only. There is no box, and no mesh that grows away from the metal.

### Edge cells and inner cells

The current crowds at the edges of a conductor. So the solver puts one row of narrow cells along each edge, and wider cells between the two rows:

<img src="./png/mom25d_cells_across.png" alt="Three conductors seen from above: the wide one has an edge cell at each side and five inner cells, the medium one a single inner cell, the narrow one a single cell" width="640">

The picture is the mesh of three conductors with edge cells of 2 µm and inner cells of at most 6 µm.

| | In setupSim | In a script | Means |
|---|---|---|---|
| Edge cells | Mesh refinement at metal edges | `refined_cellsize` | Width of the row of cells along each edge. The solver makes it narrower where another conductor is close, and in a narrow conductor. |
| Inner cells | Mesh size between metal edges | `inner_cellsize` | Largest width of the cells between the two rows. Left empty: three times the edge cells, at most 6 µm. |

- "Inner" means between the two edges, seen from above. It does not mean into the depth of the metal: that is what the sheets are for, see below.
- A conductor that is narrower than two edge cells has a single cell across: the current is spread evenly over its width in the model. The log names such conductors (`Note: conductors with a single cell across: ...`), with their layer, their width, a place, and the mesh size at the edges that gives them edge cells.
- Below 1.3 µm a conductor has a single cell with every mesh size. The log says nothing about those.
- Both sizes are widths across the conductor. Along a straight conductor the cells are much longer than wide: the solver chooses their length itself.

**When the inner cells matter.** The field of the other turns drives currents in wide metal, and one cell between the edge cells can't follow them: the loss comes out too high. So the inner cells are at most 6 µm wide by default. A conductor has two or more of them only if it is wider than two edge cells plus the inner size: with coarse edge cells, a conductor of medium width still has one. The [mesh preview](#mesh-preview) shows what each conductor gets.

**Which size for the edge cells.** setupSim starts with 1 µm. For four examples of setupSim (the microstrip line, two inductors and the transformer), the S-parameters with 1 µm were as close to a Palace model as with 2 µm or closer, for up to twice the unknowns and a few seconds more. Much smaller cells cost more than they give: with 0.3 µm the runs took minutes, and the line did not fit into the memory of a notebook.

### Sheets for thick metal

A cell has no thickness. A thick metal is therefore solved as several sheets of cells above each other, the outer ones on its top and bottom face (`thick_metal_sheets`, an advanced setting). All sheets of a metal have the same cells. They are a little wider than the drawn metal: this stands for the field that gets in between them at the side walls.

### Narrow gaps

Across a narrow gap, most of the coupling goes from side wall to side wall. This solver has no side walls, only sheets above each other, so it gives too little capacitance there. Smaller cells don't help.

**Don't use it for finger capacitors.** An example with four metal layers, gaps of 0.18 to 0.21 µm in metal of 0.42 to 0.49 µm: 17 fF, where Palace has 26 fF.

The log names the narrowest gap of each layer that is affected, with its place:

| Gap | Line in the log | What it means |
|---|---|---|
| below 0.1 µm | `WARNING: ... is closed by the solver` | The solver joins metal that is this close: the two sides are connected in the model. |
| below half the metal thickness | `WARNING: ... is less than half as wide as the metal is thick` | The capacitance across the gap comes out too small. |
| narrower than the metal is thick | `Note: ... is narrower than the metal is thick` | The documentation of mom25d names a lower accuracy for the coupling across such a gap. This is the case for the turns of many inductors. |

The gap that a port within a layer bridges does not count. The model is solved in every case.

mom25d before 0.3.1 has a third warning, `... is too narrow for the mom25d of this computer`: the sheets of the two sides overlap there.

### Thin films

Two metal layers with a thin film between them are the plates of a capacitor. The charge on one plate is the mirror image of the charge on the other, and cells that don't match can't hold it. So the solver draws the outline of each plate into the mesh of the other one.

For the RF MIM capacitor of SG13G2 (30 × 15 µm, with the plates as in `SG13G2_MoM_300um.xml`), the capacitance is 677 to 688 fF with mesh sizes from 2 µm down to 0.3 µm. The PDK model has 682 fF.

- **It needs mom25d 0.3.1 or newer.** An earlier one gives too little capacitance, so a model with a film below 0.2 µm stops there with a message. See [Installation](#installation) for the update.
- **Only where the film is plain oxide between two metal layers**, as in `SG13G2_MoM_300um.xml` and `IntM4TM2_MoM_300um.xml`. In the stackups for all simulators, the upper plate has a sheet resistance and the film is a dielectric with an outline: both are refused.
- The loss of the plates was not compared with another solver.

**Plates that are further apart.** The solver treats two metals as a thin film only if they are closer than 1/16 of the mesh size between metal edges: 0.19 µm with setupSim's start values. Above that, the capacitance between the plates can come out too small (example: plates 0.4 µm apart, up to 11 %). The log warns for distances up to 0.5 µm:

`WARNING: ... lie on top of each other, 0.4 um apart. The capacitance between them can come out too small: ...`

The warning also has the cure: a larger **Mesh size between metal edges** (`inner_cellsize`), which makes the solver take the two metals for a thin film again. In the same example, with 9 µm in place of 3 µm, the error was 1 %. The mesh size at the metal edges stays as it is. The wider cells are for all metals, so the loss of wide conductors gets less accurate, see [Edge cells and inner cells](#edge-cells-and-inner-cells).

### Wide ground planes

A plane is meshed like every other conductor, with cells all over it. Named in `ground_plane_layers` (in setupSim: "Layers with ground planes", an advanced setting of the Mesh tab), a layer gets fine cells only below the other conductors. In the D-band balun example of setupSim that halves the number of unknowns.

The log does not point to this setting by itself, except in one case: where the solver warns that a layer of very wide metal has too few points, a note after its warning names the layer for the setting.

### Vertical currents are wires

Everything vertical is a thin wire, not a sheet or a volume: a via, a port between two layers, and the short joints that connect the sheets of one metal every few µm. A wire has a diameter and a resistance. An array of vias becomes one wire, or a few for a wide array, with the resistance of all its vias.

A port between two layers that is drawn with an area sits at one edge of its shape: the lower edge if the shape is wider than high, else the left edge. A Palace model has a tube port there, the four side walls of the shape. The [mesh preview](#mesh-preview) shows where the port is.

### Quadrilaterals, not triangles

A cell is a quadrilateral wherever the shape allows it, and a triangle in the remaining places, mostly at corners and crossings. mom25d stores a quadrilateral as two triangles, and its own plot (`mesh.plot()`) draws both. The line between the two is not part of the solution, so the preview of gds2sim leaves it out.

## Mesh preview

The solver meshes the conductors itself. The preview lets it do that without solving, and shows the result in gmsh. This takes a second or two and needs mom25d on the computer. It is the mesh that a run solves.

<img src="./png/mom25d_mesh_preview.png" alt="The mesh of the inductor example in gmsh: four sheets for each thick metal" width="600">

- A thick metal is shown as its sheets above each other.
- The cells are narrow along the conductor edges and wider between them.
- The vertical lines are the wires: vias, ports between two layers, and the joints that connect the sheets of one metal. A line is drawn on the axis of its wire, without the diameter.
- A port within one layer is shown as the two lines it was drawn with.
- Each conductor of a metal has its own colour, the same on all sheets of the metal. Two conductors of different colour are separate.
- The dielectric layers are not shown.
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

**Which version:** the newest release of its author, [Eric Darnel](https://github.com/erdarnel/mom25d/releases). mom25d changes fast, and its results can change too. So each version of gds2sim also names the release that it was tested with, 0.3.1 for this one:

- The log of each run and the Touchstone file name the release that solved the model. A note in the log says if it is newer than the tested one, a warning if it is older.
- If gds2sim can't use the newest release, because its interface changed, the installation says so and takes the tested one.
- To install a certain release, for example to repeat a result: `python -m gds2sim.simulators.mom25d.environment --install --release 0.3.1`

**Update:** **Help > Check for updates** shows the installed and the newest release. If there is a newer one, the button **Update mom25d** installs it. The command with `--install` does the same.

After an update of setupSim, the mom25d on the computer can be older than the tested one. Then the first **Start** or **Preview** of a MoM 2.5D model opens the check window with the button **Install mom25d**. This happens once. If you close the window, the next Start uses the earlier solver, and the log of each run says so.

This is only for a mom25d that setupSim installed. One that you installed yourself stays as it is: the log and the check window only say so if it is older than the tested release.

**Your own mom25d:** to use an environment that you made yourself, press **Use an Existing mom25d** in the check window and choose the python program of that environment. It needs mom25d with the extra `chip` (`pip install -e "mom25d/Engine[chip]"`). Without setupSim:

```
python -m gds2sim.simulators.mom25d.environment --use C:/path/to/mom25d_env/Scripts/python.exe
```

Both write `~/.gds2sim/mom25d.json`:

```json
{"python": "C:/path/to/mom25d_env/Scripts/python.exe"}
```

## A model script

The script is a Palace script with other settings and `create_mom25d()` at the end:

```python
settings['fstart'] = 0.1e9            # must be above 0
settings['fstop'] = 50e9
settings['numfreq'] = 401
settings['refined_cellsize'] = 1      # the narrow cells along the conductor edges

...                                   # ports, stackup and layout as in any script

simulation_setup.create_mom25d(excite_ports, settings)
simulation_setup.run_simulation(settings)
```

The result is `<model>.sNp` in the folder `mom25d_model/<model>_data`, with all ports solved together.

## Settings

`python -m gds2sim.core.settings mom25d` lists all of them. The ones that only this solver has:

| Setting | Meaning |
|---|---|
| `refined_cellsize` | Width of the row of narrow cells along each conductor edge, see [Edge cells and inner cells](#edge-cells-and-inner-cells). |
| `inner_cellsize` | Largest width of the cells between the two rows of edge cells. Default: three times `refined_cellsize`, at most 6 µm. |
| `thick_metal_sheets` | A metal of 1 µm or more is solved as this many sheets of current above each other. Default 4, which the documentation of mom25d recommends for metals of 1 to 4 µm. More sheets are not more accurate: they can make the loss worse at high frequencies. |
| `ground_plane_layers` | Names of metal layers that hold wide planes. Such a layer gets fine cells only below the other conductors. |
| `sweep_accuracy` | The solver adds frequencies until its estimate of the error of the S-parameters is below this. It says nothing about the mesh. |

The self-resonance of an inductor still moves with the mesh where inductance and Q have settled. Solve a second time with a smaller `refined_cellsize` before you trust it: a run takes seconds.
