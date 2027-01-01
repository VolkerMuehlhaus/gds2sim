# gds2sim

One Python library that builds and runs simulation models from chip layouts (GDSII) and stackup files (XML), for several field solvers: Palace, Elmer (EM and thermal), openEMS and, experimental, the planar solver mom25d (MoM 2.5D).

**This is a test version.** Details can still change until the release. The released packages gds2palace, gds2openEMS and setupEM stay available.

![Overview: the GUI setupSim on top of the library gds2sim, with one bridge each for Palace, Elmer EM, Elmer thermal, openEMS and MoM 2.5D (experimental)](https://raw.githubusercontent.com/VolkerMuehlhaus/gds2sim/main/doc/overview/overview_now_light.svg)

## Install

With the graphical user interface setupSim:

    pip install setupsim

Only the library, for model scripts:

    pip install gds2sim

Use a Python environment of its own. [Installation](https://github.com/VolkerMuehlhaus/gds2sim/blob/main/doc/installation.md) has a start script that makes one, and says how to add the solvers, which are not included.

## More

- [README](https://github.com/VolkerMuehlhaus/gds2sim/blob/main/README.md): what is included and what is new
- [User's guide](https://github.com/VolkerMuehlhaus/gds2sim/blob/main/doc/users_guide.md): step by step, in setupSim and with scripts
- [Which solver for which task](https://github.com/VolkerMuehlhaus/gds2sim/blob/main/doc/FAQ.md#which-solver-should-i-use), and what each one can't do
- [FAQ](https://github.com/VolkerMuehlhaus/gds2sim/blob/main/doc/FAQ.md): short answers to common questions
- [Changes](https://github.com/VolkerMuehlhaus/gds2sim/blob/main/doc/CHANGES.md): what differs from gds2palace, gds2openEMS and setupEM
- [Settings](https://github.com/VolkerMuehlhaus/gds2sim/blob/main/doc/architecture/settings.md): the full list
- [Problems and questions](https://github.com/VolkerMuehlhaus/gds2sim/issues)

License: GPL-3.0-or-later
