# MoM 2.5D (experimental)

MoM 2.5D solves a model with the method of moments on flat layers. The solver is [mom25d](https://github.com/erdarnel/mom25d) by Eric Darnel ([credits](CREDITS.md)).

Only the conductors are meshed. The dielectrics are layers without an end, so there is no box, no air around the model and no boundary. An inductor that takes minutes and many GB with a volume mesh is solved in seconds.

**Experimental:** it works from model scripts only. setupSim and the MCP server don't offer it yet. The results have been compared with Palace for a few models only, so check a result against a solver that you trust before you use it.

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

There is no field output and no preview.

The solver gives warnings of its own, which the log and the Touchstone file pass on. Two were seen with the examples of setupSim: an estimated error above the accuracy that was asked for, with large models at 100 GHz and above, and vias that are long for the frequency.

A ground plane without a thickness at the very bottom of the stackup (`BACKSIDEGND`) becomes a ground without an end, whatever its shape is. The log says so.

## Installation

mom25d gets a Python environment of its own. It is not installed into the environment of gds2sim: it needs other packages, and a new version of it can be tried without touching gds2sim.

```
git clone https://github.com/erdarnel/mom25d
python -m venv mom25d_env
mom25d_env/Scripts/python -m pip install -e "mom25d/Engine[chip]"        (Linux: mom25d_env/bin/python)
```

Then tell gds2sim where that Python is, in the file `~/.gds2sim/mom25d.json`:

```json
{"python": "C:/path/to/mom25d_env/Scripts/python.exe"}
```

mom25d changes fast, and its results change too. gds2sim is tested with one commit of it. The log of each run names the version that solved it, and warns when it is another one.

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
| `refined_cellsize` | Width of the narrow cells along the conductor edges, where the current crowds. |
| `inner_cellsize` | Size of the cells across a conductor, between the narrow cells at its edges. Default: three times `refined_cellsize`. |
| `thick_metal_sheets` | A metal of 1 µm or more is solved as this many sheets of current above each other. More sheets follow the current in a thick metal better and take longer. Default 4. |
| `ground_plane_layers` | Names of metal layers that hold wide planes. Such a layer gets fine cells only below the other conductors. |
| `sweep_accuracy` | The solver adds frequencies until its estimate of the error of the S-parameters is below this. It says nothing about the mesh. |

The self-resonance of an inductor still moves with the mesh where inductance and Q have settled. Solve a second time with a smaller `refined_cellsize` before you trust it: a run takes seconds.
