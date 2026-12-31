# Settings

Status, 22 December 2026: built, for all four simulators. Part of the [gds2sim architecture](README.md).

This document has three parts: how a setting is described, the rules for reading settings, and the full list of settings.

Sections 1 and 2 describe what is built, in `src/gds2sim/core/settings.py`, for all four simulators. This file is the place to look up or change a setting:

```
python -m gds2sim.core.settings palace            the list with defaults, limits and meaning (or elmer, elmer_thermal, openems)
python -m gds2sim.core.settings palace --json     the same as data, for other programs
```

The fields of the data for other programs are described in [gds2sim for other tools](../FOR_OTHER_TOOLS.md).

The openEMS settings keep the names and defaults of gds2openEMS. The simulator class fills in the defaults from the description. The functions that openEMS model scripts call, `setupSimulation()` and the others, still have their own defaults in the code, and a test compares the two.

## 1. Description of a setting

| Field | Meaning | Example |
|---|---|---|
| `key` | name in scripts and settings files | `"meshsize_max"` |
| `type` | number, whole number, yes/no, text, list, or a value per box side | `"float"` |
| `default` | value when the script doesn't set it | `70` |
| `default_text` | what happens without the setting, if that is not a fixed value | `"as margin"` |
| `gui_default` | start value in setupSim, if it is different | `100` |
| `required` | there is no default, the user must decide | `refined_cellsize` |
| `choices` | the allowed values | `("surface", "solve_inside", "solve_inside_skin")` |
| `minimum`, `maximum` | limits; with `exclusive`, the limit itself is not allowed | `10` for `cells_per_wavelength` |
| `limit_note` | the reason for a limit, part of the message | |
| `on_invalid` | stop, or use the default with a warning | `"stop"` |
| `unit`, `gui_unit` | unit in scripts and in setupSim | `"Hz"`, `"GHz"` |
| `label`, `help` | texts for the designer | |
| `group` | heading under which it is shown | `"Frequencies"` |
| `level` | `"basic"`, `"advanced"` or `"expert"` | |
| `active_if` | only used when another setting has some value | `("adaptive_mesh_iterations", ">", 0)` |
| `scope` | see below | `"model"` |
| `per_side` | a list with one value for each box side; with `one_for_all`, a single value is allowed too | `margin`: 4, `air_around`: 6 |
| `read_by` | the function that uses it | `"create_model"`, `"read_gds"` |

One more field may come with the next steps: other names for a setting, for `Boundaries` of openEMS. The fields of setupSim for the box sides need none: they take the setting with `per_side` 6 and `choices` in the group "Simulation box".

### Why two defaults

A script without a setting must give the same result as last year. So the default in the library can't change easily.

setupSim can start a new model with a better value. `fill_factor_correction` is an example: it is off in the library and on in setupSim. Both values are intended, so both are in the description.

### Scope

The scope says what a setting is for, and where it is stored.

| Scope | Meaning | In the settings file | In the script | Example |
|---|---|---|---|---|
| `model` | changes the result | yes | yes | `refined_cellsize` |
| `run` | how the solver runs on this computer | yes | yes | `numThreads` |
| `control` | what the script does | no | yes | `preview_only` |
| `preference` | the user's choice for all models | no | yes | `solver_tol` |

## 2. Rules

1. **Unknown names give a warning.** The warning suggests the closest known name. gds2palace ignores a mistyped name without a message.
2. **A setting of another simulator gives a note.** Example: "`amr_tol` is not used by Elmer". It is not an error, because a designer may switch between simulators. Where the simulator has its own name for the same thing, the note says so: "`Boundaries` (did you mean `boundary`?)". Such a setting has the default of the first simulator that has it, and the model doesn't read it.
3. **Old names work forever.** Replaced settings are translated, see the table at the end.
4. **Capitals in a name don't count**, for all simulators: `numthreads` is `numThreads`, and `No_GUI` is `no_gui`. A note says which setting is used. gds2openEMS does it this way; gds2palace ignores a name in other capitals without a message. If a script has a name in several spellings, the exact one counts, else the first one, with a warning if the values differ.
5. **The user's dictionary is never changed.** The library works with a copy.
6. **Invalid values behave as in gds2palace.** Some stop the model, others are replaced by the default with a warning. The field `on_invalid` records which.
7. **Every setting the code reads is in the description, and the other way round.** `tests/test_settings.py` checks this.

## 3. Differences between the packages today

These are the points to solve when both packages become one.

### Different names

| Meaning | gds2palace | gds2openEMS | Proposal |
|---|---|---|---|
| Type of the six box sides | `boundary` | `Boundaries` | `boundary`, other name accepted |
| Largest mesh cell | `meshsize_max` | `max_cellsize` | keep both, the meaning is different, see below |
| Frequency points | `fstep` | `numfreq` | keep both, setupSim shows the one that fits |
| Parallel processes | `ELMER_MPI_THREADS` | `numThreads` | keep both |
| Field output | `fdump` | `field_dumps` | done: `fdump` for all, `field_dumps` still works in scripts |

### Same name, different meaning

- **`air_around`**: without the setting, gds2palace uses the same value as `margin`. gds2openEMS uses 0.
- **`cells_per_wavelength`**: gds2palace uses the wavelength in each dielectric. gds2openEMS uses the shortest wavelength of the stackup for the whole model.
- **`iterative`**: without the setting, Elmer EM uses the direct solver and Elmer thermal the iterative one.
- **`fdump`**: Palace writes fields at these frequencies. Elmer writes fields at all solved frequencies as soon as the list is not empty.

The different defaults stay, because old scripts depend on them. The description is per simulator, so each simulator can have its own default for the same name.

### Largest mesh cell

`meshsize_max` in gds2palace is a second limit, in addition to `cells_per_wavelength`. The smaller one counts.

`max_cellsize` in gds2openEMS is a replacement. It is only used when the value can't be calculated from `fstop`, `unit` and `cells_per_wavelength`.

### Different box sides

| | Palace | Elmer EM | openEMS |
|---|---|---|---|
| Metal wall | `PEC` | `PEC` | `PEC` |
| Symmetry | `PMC` | `PMC` | `PMC` |
| Open | `ABC`, `PML` (the same) | `ABC`, `PML` (the same) | `MUR`, `PML_8` |
| Calibrated ports | `PORTWALL` | | `PORTWALL` |

When the designer changes the simulator, `PEC` and `PMC` stay. An open side becomes the open side of the new simulator. A port wall stays a port wall; Elmer has none, and the model says so.

### Different start values

The first two columns are the defaults in the library, the others the start values of setupSim.

| Setting | Palace, Elmer | openEMS | setupSim: Palace, Elmer EM | setupSim: Elmer thermal | setupSim: openEMS |
|---|---|---|---|---|---|
| `purpose` | `[0]` | `[0]` | `0` | `0, 20` | `0` |
| `preprocess_gds` | off | off | on | on | on |
| `merge_polygon_size` | 0 | 0 | 2 | 2 | 2 |
| `fill_factor_correction` | off | off | on | on | on |
| `refined_cellsize` | required | required | 5 | 5 | 1 |
| `cells_per_wavelength` | 10 | `max_cellsize` is used | 10 | | 20 |
| `meshsize_max` | 70 | | 100 | 100 | |
| `margin` | required | required | 200 | 100 | 50 |
| `air_around` | as `margin` | 0 | as `margin` | | 0 |
| `boundary`, `Boundaries` | `ABC` | required | `ABC` | | `PEC` |
| `fstart`, `fstop` | required, or `fpoint` | required | 0 and 50 GHz | | 0 and 50 GHz |
| `energy_limit` | | required | | | -40 dB |
| `iterative` | EM: off, thermal: on | | off | off | |
| `ELMER_MPI_THREADS` | 1 | | 4 (Elmer EM) | | |

## 4. Full list

Columns: **P** Palace, **E** Elmer EM, **T** Elmer thermal, **O** openEMS. An **x** means that the simulator uses the setting. The default is the one in the library. Lengths are in drawing units, normally µm. Frequencies are in Hz.

A star (*) after the name: an expert setting. setupSim has no field for it. To use it, write it into the script: "Edit this script in place" on the Code tab.

The experimental simulator MoM 2.5D is not in these tables: `python -m gds2sim.core.settings mom25d` lists its settings, and [MoM 2.5D](../mom25d.md) explains them.

### Layout and stackup

These are used when the files are read, before a simulator is involved.

| Setting | Default | P | E | T | O | Meaning |
|---|---|---|---|---|---|---|
| `GdsFile` | required | x | x | x | x | Layout file. Hand-written scripts use the variable `gds_filename` |
| `SubstrateFile` | required | x | x | x | x | Stackup file. Hand-written scripts use the variable `XML_filename` |
| `cellname` | top cell | x | x | x | x | Cell to simulate |
| `purpose` | `[0]` | x | x | x | x | GDSII datatypes to read |
| `variable_overrides` | none | x | x | x | x | Other values for Variables in the stackup |
| `preprocess_gds` | off | x | x | x | x | Safe handling of holes in polygons |
| `merge_polygon_size` | 0 | x | x | x | x | Merge vias closer than this. 0: no merging |
| `unit` * | 1e-6 | x | x | x | x | Drawing unit in m. Required by `setupSimulation()` of gds2openEMS |
| `fill_factor_correction` | off | x | x | x | x | Scale the conductivity of merged vias by their metal share |
| `via_rectangles` * | on for coarse models | | | x | | Draw via arrays as rectangles |

### Frequencies

| Setting | Default | P | E | T | O | Meaning |
|---|---|---|---|---|---|---|
| `fstart` | see note | x | x | | x | First frequency |
| `fstop` | see note | x | x | | x | Last frequency |
| `fstep` | a hundredth of the range | x | x | | | Frequency step |
| `numfreq` | 401 | | | | x | Number of points. Doesn't change the run time |
| `fpoint` | none | x | x | | | Single frequencies, in addition to the sweep or instead |
| `adaptive_sweep` * | on | x | | | | Solve a few frequencies and interpolate |
| `fdump` | none | x | x | | x | Frequencies for field output |
| `fdump_fields` | `['E']` | | | | x | Which fields: `E`, `H`, `J`, `rotH` |
| `field_dumps` | none | | | | x | Object that defines the field output |

Note: Palace and Elmer need `fstart` and `fstop`, or `fpoint`, or `fdump`. openEMS needs `fstart` and `fstop`.

### Simulation box

| Setting | Default | P | E | T | O | Meaning |
|---|---|---|---|---|---|---|
| `margin` | required | x | x | x | x | Dielectric around the layout. One value or 4 |
| `air_around` | as `margin`; openEMS: 0 | x | x | | x | Air around the dielectric. One value or 6 |
| `boundary` | `ABC` on all sides | x | x | | | Type of the 6 box sides |
| `Boundaries` | required | | | | x | The same for openEMS |
| `wall_extension` | none | x | x | | | Continue the layout outward at a side, for pieces of a split region. setupSim sets it itself |

### Port walls and de-embedding

| Setting | Default | P | E | T | O | Meaning |
|---|---|---|---|---|---|---|
| `reference_plane_shift` | none | x | | | x | Move the reference plane into the layout, per port wall |
| `port_wall_extension` | none | x | | | x | Move the port wall outward, per port wall |
| `deembedding_length` * | calculated | x | | | x | Length of the shorter calibration line |
| `deembedding` * | on | x | x | | x | `'none'`: no de-embedded file |

### Mesh

| Setting | Default | P | E | T | O | Meaning |
|---|---|---|---|---|---|---|
| `refined_cellsize` | required | x | x | x | x | Mesh size at conductor edges. Thermal: at heat sources |
| `refined_cellsize_override` | none | x | x | x | | Other mesh size for single layers. Thermal: also for single heat sources |
| `cells_per_wavelength` | 10; openEMS: none, then `max_cellsize` is needed | x | x | | x | Palace and Elmer: at least 10 |
| `meshsize_max` | 70 | x | x | x | | Largest mesh cell, additional limit |
| `max_cellsize` * | calculated | | | | x | Largest mesh cell, only if it can't be calculated |
| `order` | 2 | x | x | | | Order of the FEM basis functions. Elmer: 1 or 2 |
| `conductor_model` | `'surface'` | x | x | | | Conductors as surfaces, surfaces with an impedance by trace width (`'hybrid'`, Palace only), volumes, or volumes with skin layers. In setupSim for Palace only |
| `substrate_refinement` * | off | x | x | x | | Finer mesh at the top of the substrate |
| `stacked_edge_refinement` * | on | | | x | | Finer mesh where edges of several layers are on one line |
| `mesh_random_seed` * | gmsh's own | x | x | x | | Start value for the mesher, after a failed mesh |
| `xy_mesh_function` * | from the polygons | | | | x | Function that makes the mesh lines in x and y |
| `z_mesh_function` * | from the stackup | | | | x | Function that makes the mesh lines in z |

Not in gds2sim: the mesher easyMesh4openEMS of gds2openEMS (`easyMesh`, `mesh_resolution`, `use_circle_detection`, `boundary_distance`, `handle_closely_placed_edges`). It is no longer supported. A script that sets `easyMesh` gets a warning, and its model is built with the standard mesh lines.

### Adaptive mesh refinement

| Setting | Default | P | E | T | O | Meaning |
|---|---|---|---|---|---|---|
| `adaptive_mesh_iterations` | 0 | x | | | | Number of refinement steps. 0: off |
| `amr_tol` | 0.01 | x | | | | Refinement stops at this error |
| `amr_max_dof` | 2,000,000 | x | | | | Refinement stops at this number of unknowns |
| `adaptive_mesh_conformal` | off | x | | | | Mesh without hanging nodes |
| `save_adaptive_mesh` * | off | x | | | | Keep the refined mesh |

### Solver

| Setting | Default | P | E | T | O | Meaning |
|---|---|---|---|---|---|---|
| `complex_coarse_solve` | on | x | | | | More robust solver, needs more memory |
| `solver_maxits` | 400 | x | | | | Iteration limit. In setupSim: File > Preferences |
| `solver_tol` | 1e-6 | x | | | | Solver tolerance. In setupSim: File > Preferences |
| `iterative` | EM: off, thermal: on | | x | x | | Iterative instead of direct solver |
| `energy_limit` | required | | | | x | End of the run: remaining energy in dB |
| `resonance_estimation` | off | | | | x | End the run when the extrapolated result has converged |

### Temperature

| Setting | Default | P | E | T | O | Meaning |
|---|---|---|---|---|---|---|
| `temperature` | values of the stackup | x | x | | x | Model temperature in °C, for metals and resistors with temperature coefficients |

### Thermal

| Setting | Default | P | E | T | O | Meaning |
|---|---|---|---|---|---|---|
| `device_heat_sources` | `'detailed'` | | | x | | `'coarse'`: one heat source for each device |
| `thermal_map` * | file next to the layout | | | x | | List of the devices, from the KLayout plug-in |
| `heat_flux_output` | off | | | x | | Also write the heat flux |

### Running

| Setting | Default | P | E | T | O | Meaning |
|---|---|---|---|---|---|---|
| `ELMER_MPI_THREADS` | 1 | | x | x | | Number of processes. Also divides the mesh, so it is needed when the model is built. In setupSim for EM only |
| `numThreads` | 0 (automatic) | | | | x | Number of threads |
| `engine` | the one chosen for this computer | | | | x | `'gpu'` for the GPU engine |
| `gpu_device` * | best GPU | | | | x | Which GPU |

The number of processes for Palace is not a setting. It is in the user's `run_palace` script.

### Script control

setupSim sets these itself.

| Setting | Default | P | E | T | O | Meaning |
|---|---|---|---|---|---|---|
| `preview_only` | off | x | x | x | x | Show the geometry, then stop |
| `no_preview` | off | x | x | x | x | Don't show the geometry before meshing |
| `no_gui` | off | x | x | x | x | No window at all. gds2openEMS then also ignores `preview_only` |
| `save_gmsh_unrolled` | off | x | x | x | | Also save the geometry without mesh |
| `config_suffix` | none | x | x | | | Added to the names of the written files |
| `postprocess_only` | off | | | | x | Only show results that are there |
| `force_simulation` | off | | | | x | Solve again, also if the model has not changed |

### Replaced settings

| Setting | Today |
|---|---|
| `filled_metals` | still accepted, means `conductor_model` `'solve_inside'` or `'surface'` |
| `skin_layers` | stops with a message that names `conductor_model` |
| `z_thickness_factor` | ignored with a warning |

### Not settings

Scripts put these into the same dictionary. They are inputs of the model or internal, and don't get a description. They are accepted as before.

| Name | What it is |
|---|---|
| `materials_list`, `dielectrics_list`, `metals_list` | the stackup as read |
| `allpolygons`, `layernumbers` | the layout as read |
| `simulation_ports`, `thermal_objects` | ports, heat sources |
| `excite_portnumbers` | gds2openEMS: the port of this run |
| `sim_path`, `model_basename` | folder and name of the model |
| `elmer`, `elmer_thermal` | the simulator, set by `create_elmer()` and `create_elmer_thermal()` |
| `_calibration_standard` | internal, for port walls |

## 5. Lists for EMStudio

EMStudio reads one file per solver, `keywords/<solver>.csv`. Each line has five columns with tabs between them: name, description, topic, default, and `yes` for a required setting.

All of this is in the description. EMStudio could read it directly as JSON, see [gds2sim for other tools](../FOR_OTHER_TOOLS.md), or the files could be generated from it. The settings with the levels basic and advanced would be exported. A few entries are EMStudio's own, for example `start_simulation`, and stay with EMStudio.

Today's files lack some settings that the packages have, for example those for port walls, coarse thermal models and resonance estimation.
