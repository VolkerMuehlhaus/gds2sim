# setupSim

The graphical user interface of [gds2sim](https://pypi.org/project/gds2sim/): EM and thermal simulation models from chip layouts (GDSII), for the field solvers Palace, Elmer (EM and thermal), openEMS and, experimental, the planar solver mom25d (MoM 2.5D), all in one window.

**This is a test version.** Details can still change until the release. The released program setupEM stays available, and both can be installed on one computer, in separate Python environments.

![Overview: the GUI setupSim on top of the library gds2sim, with one bridge each for Palace, Elmer EM, Elmer thermal, openEMS and MoM 2.5D (experimental)](https://raw.githubusercontent.com/VolkerMuehlhaus/gds2sim/main/doc/overview/overview_now_light.svg)

## Install

In a new Python environment:

    pip install setupsim

Then start it with `setupSim`. `python -m setupsim.set_up` puts it into the menu, and makes the command work without activating the environment. File > Examples has models for each solver.

The solvers are not included. How to add them, and a start script that does all of this: [Installation](https://github.com/VolkerMuehlhaus/gds2sim/blob/main/doc/installation.md).

## More

- [README](https://github.com/VolkerMuehlhaus/gds2sim/blob/main/README.md): what is included and what is new
- [Which solver for which task](https://github.com/VolkerMuehlhaus/gds2sim/blob/main/doc/FAQ.md#which-solver-should-i-use), and what each one can't do
- [FAQ](https://github.com/VolkerMuehlhaus/gds2sim/blob/main/doc/FAQ.md): short answers to common questions
- [User's guide](https://github.com/VolkerMuehlhaus/gds2sim/blob/main/doc/users_guide.md): step by step, from the first example to your own layout
- [Changes](https://github.com/VolkerMuehlhaus/gds2sim/blob/main/doc/CHANGES.md): what differs from setupEM, gds2palace and gds2openEMS
- [Problems and questions](https://github.com/VolkerMuehlhaus/gds2sim/issues)

License: GPL-3.0-or-later
