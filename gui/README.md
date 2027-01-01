# setupSim

The graphical user interface of [gds2sim](../README.md): EM and thermal simulation models from chip layouts (GDSII), for the field solvers Palace, Elmer (EM and thermal), openEMS and, experimental, the planar solver mom25d (MoM 2.5D), all in one window.

It sets up the model in tabs, starts the solver and shows the results: S-parameters, fields and temperatures. It also has a Stackup Editor, a layout preview and a tool that simplifies layouts. The Code tab shows the Python model script behind the model.

- [Installation](../doc/installation.md): setupSim, the solvers Palace, Elmer, openEMS and mom25d, update, removal
- [User's guide](../doc/users_guide.md): step by step, from the first example to your own layout
- [setupSim reference](../doc/setupsim_reference.md): every tab and window
- [FAQ](../doc/FAQ.md)
- [Changes](../doc/CHANGES.md): what is new, and what differs from setupEM

Type `setupSim` to start it. File > Examples has models for each solver.

## Where it comes from

setupSim was made from [setupEM](https://github.com/VolkerMuehlhaus/setupEM) and its thermal program setupThermal, and gets their fixes. That is why some files here have the old name: `setupEM.py` and `setupThermal.py`. What came over from setupEM is in the [change log of setupEM](https://github.com/VolkerMuehlhaus/setupEM/blob/main/doc/CHANGES.md). The [video tutorial](https://www.youtube.com/playlist?list=PLQ6NbZzeLAVU) shows setupEM. Most of it is the same in setupSim.

## License

GPL-3.0-or-later, see [LICENSE](LICENSE).
