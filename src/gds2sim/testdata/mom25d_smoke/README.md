# MoM 2.5D test model

The model that `python -m gds2sim.simulators.mom25d.environment` solves to check mom25d on a computer (in setupSim:
Simulator > Check MoM 2.5D Installation).

- `mom25d_model.json`: a model file as `create_mom25d()` writes it. A TopMetal2 line of 200 µm over a Metal1 plane,
  IHP SG13G2 stackup, a port between the two at each end, three frequencies from 1 to 20 GHz. It solves in a
  second.
- `expected.s2p`: its S-parameters, from the release of mom25d that this version of gds2sim was tested with
  (`this_computer.TESTED`, named in the first line of the file).

Both are written by `tests/test_mom25d.py` with `UPDATE_GOLDEN=1`: the model file always, the S-parameters where
`GDS2SIM_TEST_MOM25D_PYTHON` names the python of a mom25d environment. The tests fail when the model file is no
longer what gds2sim writes for this model.
