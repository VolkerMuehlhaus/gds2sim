# Differences from gds2palace

gds2sim started as a copy of [gds2palace](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2). This list has what is different. Changes that came over from gds2palace are in [its own list](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/doc/CHANGES.md).

Includes gds2palace up to: **0.17.0**

## 0.1.0 (in development)

**New**

- **Description of all settings**, with default, limits, unit and meaning, for Palace, Elmer EM and Elmer thermal. `python -m gds2sim.util_settings palace` prints it, `--json` gives it as data for other programs. See [Settings](architecture/settings.md).
- **A mistyped setting gives a warning** with the closest known name. Before, it was ignored without a message.
- **A note for settings that the simulator doesn't use**, for example `amr_tol` in an Elmer model.

**Changed**

- The modules are in the package `gds2sim`. Scripts that import `gds2palace` work with the stand-in in `compat/gds2palace`.
- The stackup reader is now the package [simstackup](https://github.com/volkermuehlhaus-claude/simstackup). Model scripts use it as before through `stackup_reader`, and a bad stackup file still stops them with a message.
- `create_model()` is split into one function for each step, see [Building a gmsh model](architecture/README.md#8-building-a-gmsh-model). The models are the same.
- Elmer models no longer print messages about Palace.
- A wrong material on a sheet or metal layer stops the model before any file is written.
- A missing `margin` or `refined_cellsize` stops with a message that names the setting.
- Thermal models ignore frequencies and other EM settings that are left in a script. Before, a high frequency in `fpoint` or `fdump` made the thermal mesh finer.

**Fixes**

- The `fpoint` list of the script is no longer changed for a sweep that starts at 0 Hz. With port walls, the low frequencies were also solved twice in the calibration standards.
