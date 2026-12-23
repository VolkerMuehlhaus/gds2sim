# A line at three temperatures

The resistance of a metal line rises with temperature. This example shows how a Palace model gets the conductivity
of the metals at the temperature you choose, from the temperature coefficients in the stackup.

## One temperature, or all three

**The settings file is one model at one temperature**: setupSim opens it at 125 °C. **Model temperature** in the
Mesh tab is that temperature.

**All three temperatures** (−40, 25 and 125 °C) come from the script `line_three_temperatures.py` in this folder. It
builds the same model three times. In setupSim:

1. **File > Edit \*.py model in place ...**, and choose `line_three_temperatures.py` in this folder.
2. **Create mesh and simulation settings file** builds the three models. The list **Models (3)** above the log
   names them: `line_three_temperatures_m40C`, `..._25C` and `..._125C`.
3. **Start Simulation** runs the ticked models one after the other.
4. **View S-Parameters...** compares the results.

Without setupSim: set `start_simulation = True` at the top of the script, and start it with
`python line_three_temperatures.py` in the Python where gds2sim is installed. It creates and solves the three models
one after another, and then lists loss and resistance. See
[Running a simulation](https://github.com/VolkerMuehlhaus/gds2sim/blob/main/doc/running.md).

## The model

A TopMetal2 line, 880 µm long and 15 µm wide, over a Metal1 ground plane, with a via port from Metal1 to TopMetal2
at each end. The layout is `line_simple_viaport.gds` of gds2palace.

![Layout](layout.png)

The stackup `SG13G2_FEM_FDTD_300um.xml` gives each metal a temperature coefficient TC1:

```xml
<Material Name="TopMetal2" Type="Conductor" Conductivity="30300000.0" ThermalConductivity="237"
          TC1="0.0038" TNom="27" TMin="-40" TMax="125" Color="ff8000" />
```

The conductivity in the file is the one at TNom, 27 °C, the temperature of the measurements in the process
specification. At another temperature T the model uses

σ(T) = σ(TNom) / (1 + TC1 · (T − TNom))

so the resistance grows by the factor 1 + TC1 · (T − TNom). The values of TC1 are the temperature coefficients of
the sheet resistance in the IHP SG13G2 open source Process Specification Rev. 1.2, section 2.13: 3400 ppm/K for Metal1, 3500 ppm/K for Metal2 to
Metal5, 3700 ppm/K for TopMetal1 and 3800 ppm/K for TopMetal2. They hold from −40 to 125 °C. The vias have no
coefficients, so their conductivity stays the same. The poly resistors of the stackup have coefficients too
(TC1 and TC2, sections 2.7 to 2.9), but this layout has none.

## Choosing the temperature

In setupSim, **Model temperature** in the Mesh tab sets it. `palace_line_temperature.simcfg` opens at 125 °C.
Leave the field empty, and the model uses the conductivities of the stackup as they are.

In a model script it is one setting, in °C:

```python
settings['temperature'] = 125
```

The log then names the metals that changed:

```
Temperature 125 degC: conductivity and Rs from the temperature coefficients of Metal1, Metal2, Metal3, Metal4, Metal5, TopMetal1, TopMetal2, RSIL, RPPD, RHIGH
```

A temperature outside −40 to 125 °C gives a warning, and the values are extrapolated.

`line_three_temperatures.py` in this folder builds the model three times, at −40, 25 and 125 °C. The results below
come from it. At −40 °C TopMetal2 gets 40.6 MS/m, at 125 °C 22.1 MS/m.

## Results

Each model has about 320,000 unknowns and took 20 seconds with Palace 0.20 and 16 processes.

![S21 at three temperatures](S21_vs_temperature.png)

The colder the line, the lower its loss. At 100 GHz, |S21| is −0.49 dB at −40 °C, −0.58 dB at 25 °C and −0.71 dB
at 125 °C.

![Resistance against temperature](R_vs_temperature.png)

At 10 MHz the line is a series resistance between the two ports: R = 2 · Z0 · (1 − S21) / S21, with Z0 = 50 Ω.
This resistance includes the return path in the Metal1 ground plane.

| Model temperature | R from S21 at 10 MHz |
|---|---|
| −40 °C | 0.890 Ω |
| 25 °C | 1.163 Ω |
| 125 °C | 1.582 Ω |

The three values lie on a straight line. At TNom, R0 = 1.171 Ω. From −40 to 125 °C the resistance rises by
3580 ppm/K of R0. This is between the coefficient of TopMetal2 (3800 ppm/K) and that of Metal1 (3400 ppm/K): part of
the resistance is in the line, part in the ground plane. The dashed lines in the plot are R0 · (1 + TC1 · ΔT) with
each of the two coefficients.

## The conductor model

The example uses the default conductor model, `surface`. It shows well how the resistance changes with
temperature, but its absolute resistance is too high on this layout.

The surface model gives each face of a metal a surface impedance, and it assumes that both faces of a layer share
the current. The Metal1 ground plane carries the return current on its top face only. That face then gets twice the
real sheet resistance, and the loss of the plane can double. For this layout, the user's guide of gds2palace finds
the line resistance 20 to 40 % too high: "Accuracy at high frequency" in the chapter "Conductor loss modelling".

This also gives Metal1 a larger share of the resistance than it really has. So the effective coefficient of
3580 ppm/K lies somewhat closer to that of Metal1 than it would with the real loss.

For absolute values, choose **Solve inside + skin layers** as Conductor model in the Mesh tab, or
`settings['conductor_model'] = 'solve_inside_skin'` in the script. The model gets larger and takes longer.
