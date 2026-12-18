# gds2sim

In development: one Python library that builds simulation models from chip layouts (GDSII) and stackup files (XML), for several field solvers: Palace, Elmer (EM and thermal) and openEMS.

**Not ready for use.** For real work, use the released packages:

- [gds2palace](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2) for Palace and Elmer
- [gds2openEMS](https://github.com/VolkerMuehlhaus/gds2openEMS) for openEMS
- [setupEM](https://github.com/VolkerMuehlhaus/setupEM) as the graphical user interface for Palace and Elmer

gds2sim is developed next to them, in this repository only. It will get its own graphical user interface, setupSim. The released packages are not changed for it.

## State

- The code is a copy of gds2palace 0.17.0, with its history. Palace and Elmer models work.
- The code of gds2openEMS 0.10.0 is in too, with its history. Existing openEMS model scripts run and give the same models. openEMS is not yet one of the simulators of the new interface.
- New: a [description of all settings](doc/architecture/settings.md), which also checks the settings of a script.
- New: [one interface for all simulators](doc/architecture/README.md#7-simulators), for programs that build models. Model scripts work as before.
- New: [running a model](doc/architecture/README.md#10-running) on this computer, in WSL or on a server, from the library.
- New: [reading the results](doc/architecture/README.md#11-results) from the library: S-parameters, fields, run summary, temperatures, heat flow.
- The files are in the [folders of the design](doc/architecture/README.md#4-structure). The old module names work through the stand-in.

[doc/CHANGES.md](doc/CHANGES.md) lists all differences from gds2palace and gds2openEMS.

## Try it

gds2sim needs a Python environment of its own. Don't install it where you use gds2palace: the last package below takes the place of gds2palace.

```
python -m venv gds2sim-venv
gds2sim-venv\Scripts\activate            (Linux: source gds2sim-venv/bin/activate)
pip install -e ../simstackup -e . -e compat/gds2palace
```

The stackup reader is the package [simstackup](https://github.com/volkermuehlhaus-claude/simstackup), here in the folder next to this one. It is not on PyPI yet.

Then run any existing gds2palace model script in this environment, without changes. `compat/gds2palace` is a stand-in: the script imports `gds2palace` and gets gds2sim. This command shows which one you have:

```
python -c "import gds2palace; print(gds2palace.__version__)"       # 0.17.0+gds2sim
```

For openEMS model scripts, the environment also needs the Python modules of openEMS (CSXCAD and openEMS, from your openEMS installation) and the stand-in for the name gds2openEMS:

```
pip install -e compat/gds2openEMS
python -c "import gds2openEMS; print(gds2openEMS.__version__)"     # 0.10.0+gds2sim
```

The settings with their defaults and limits are listed by:

```
python -m gds2sim.core.settings palace                              # or elmer, elmer_thermal
```

Model folders are the same as those of gds2palace. They are solved on the same machines, with the same scripts.

## Design documents

- [Architecture](doc/architecture/README.md)
- [Settings](doc/architecture/settings.md): how settings are described, and the full list
- [Migration](doc/architecture/migration.md): the steps, and how fixes come over from gds2palace and gds2openEMS

## License

GPL-3.0, see [LICENSE](LICENSE).
