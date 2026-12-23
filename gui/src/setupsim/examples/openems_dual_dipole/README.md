# Dual dipole antenna, 245 GHz

An antenna on the chip, a design by Klaus Schmalz, IHP. The chip is 200 µm thick, with a ground on its back side. The
silicon is etched away under the two dipoles.

## Two ways to run it

**For the matching only**: the settings file, which setupSim has just opened. Create Model and Start Simulation give
S11 from 200 to 300 GHz.

**For the antenna pattern**: the script `run_dual_dipole.py` in this folder. It is the same model with a box around the
antenna that records the fields at 245 GHz. From these fields, openEMS calculates the pattern far away. The script then
shows directivity and gain, and prints the radiated power and the efficiency.

setupSim can't record this box yet, so it can't run or edit the script. Start it in a terminal, in the Python where
gds2sim is installed, and in the folder of this copy:

```
python run_dual_dipole.py
```

How to activate this Python is in
[Running a simulation](https://github.com/VolkerMuehlhaus/gds2sim/blob/main/doc/running.md#from-the-command-line).

1. The viewer AppCSXCAD shows the model. **Close it, and the simulation starts.**
2. The simulation takes about 11 minutes on an RTX 3060 notebook GPU, and more than an hour on a notebook processor. For
   the GPU, remove the `#` in front of `settings['engine'] = 'gpu'`. This needs an openEMS with the GPU engine.
3. Three plots open: return loss, directivity and gain. The antenna values are in the terminal.

Start the script again to see the plots again: the simulation is skipped as long as the model is the same.

For another frequency of the pattern, change `ftarget`. This needs a new simulation, because the fields are recorded at
this frequency only.

## Results

| At 245 GHz | |
|---|---|
| Directivity | 8.5 dBi |
| Radiation efficiency | 77 % |
| Mismatch loss | 0.13 dB |

![Gain at 245 GHz](gain.png)

Theta = 0 points straight up from the chip. The gain is the directivity minus the loss in the antenna; the mismatch at
the port is not included.

![S11](S11.png)

The results are in the folder `output/run_dual_dipole_data`: the S-parameters in `run_dual_dipole.s1p`, the pattern in
`sub-1/nf2ff.h5`.

## The model

![Layout](layout.png)

The box has absorbing boundaries (MUR) and half a wavelength of air around the chip. PML boundaries absorb better and
take longer, see the
[comparison in gds2openEMS](https://github.com/VolkerMuehlhaus/gds2openEMS/blob/main/more_examples/gpu_test/dual_dipole/README.md).
