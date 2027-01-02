# IHP stackup files

The stackups in this folder with `FEM_FDTD` in their name are for all simulators: Palace, Elmer EM, Elmer thermal, openEMS and MoM 2.5D. Use them for new models. MoM 2.5D can't take `passi3D`, and for layouts with MIM capacitors it has two files of its own, see [MoM 2.5D](#mom-25d). For the XML format itself, see the [XML stackup format description](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/doc/XML_stackup_format/XML_stackup_format.md).

| File | Technology | Passivation over top metal | Default total height |
|---|---|---|---:|
| `SG13G2_FEM_FDTD_300um.xml` | SG13G2 (7 metals) | planar SiO2 + Passivation block over TopMetal2 | 300 µm |
| `SG13G2_FEM_FDTD_300um_passicut.xml` | SG13G2 (7 metals) | SiO2 + Passivation 3 µm lower, TopMetal2 sticks out into the air | 300 µm |
| `SG13G2_FEM_FDTD_300um_passi3D.xml` | SG13G2 (7 metals) | conformal SiO2 around TopMetal2 (derived layers) | 300 µm |
| `SG13CMOS5L_FEM_FDTD_300um.xml` | SG13CMOS5L (5 metals) | planar SiO2 + Passivation block over TopMetal1 | 300 µm |
| `IntM4TM2_FEM_FDTD_300um.xml` | IntM4TM2 interposer (4 metals: Metal4 to TopMetal2) | planar SiO2 + Passivation block over TopMetal2 | 300 µm |
| `SG13G2_MoM_300um.xml` | SG13G2, for MoM 2.5D only | as `SG13G2_FEM_FDTD_300um.xml` | 300 µm |
| `IntM4TM2_MoM_300um.xml` | IntM4TM2 interposer, for MoM 2.5D only | as `IntM4TM2_FEM_FDTD_300um.xml` | 300 µm |

They need a stackup reader for format 4.0, such as the one of gds2sim. The released gds2palace, gds2openEMS and setupEM can't read them yet. Another chip height: set `total_thickness`, see [Which chip height?](#which-chip-height).

## MoM 2.5D

[MoM 2.5D](https://github.com/VolkerMuehlhaus/gds2sim/blob/main/doc/mom25d.md) has flat dielectric layers without an end, and no layers with a sheet resistance. Which file to take depends on the layout:

| In the layout | SG13G2 | SG13CMOS5L | IntM4TM2 |
|---|---|---|---|
| metals and vias only | `SG13G2_FEM_FDTD_300um.xml` or `_passicut` | `SG13CMOS5L_FEM_FDTD_300um.xml` | `IntM4TM2_FEM_FDTD_300um.xml` |
| MIM capacitors | `SG13G2_MoM_300um.xml` | (none in this technology) | `IntM4TM2_MoM_300um.xml` |
| thin film resistors (`TFR`) | | | `IntM4TM2_MoM_300um.xml` |
| poly resistors (`RHIGH`, `RPPD`, `RSIL`), etched silicon (`LBE`) | not possible | not possible | |

The files with `MoM` in their name are the unified files with other thin films. All other EM data are the same, so a layout without these films gives the same model with both. What only thermal models need is not in them.

- **The MIM capacitor** is two plates in plain SiO2, as in the legacy FEM files: the plate `MIM` is a conductor of 0.1497 µm with 5e5 S/m, 24.3 nm above Metal5. This gives the same 1.5 fF/µm² and the same 13.36 Ω per square as the film and the sheet of the unified file. `Vmim` goes from the plate to TopMetal1.
- **The thin film resistor** of IntM4TM2 is a conductor of 80 nm with 5e5 S/m, 25 Ω per square as the sheet of the unified file, and `VTFR` goes down to its top.
- **Poly resistors and `LBE`** have their layers in `SG13G2_MoM_300um.xml` only so that MoM 2.5D refuses a layout with them. Don't remove these layers: the shapes would then be missing in the model, without a message.

`Simulators` in each file says what it is for: `MOM` is in the flat unified files and the two MoM files, not in `passi3D`. The MoM files are not for the other simulators: the plate 24.3 nm above Metal5 makes an openEMS model very slow.

## Legacy stackups (folder `legacy`)

The stackups for one kind of simulator, FEM (Palace, Elmer) or FDTD (openEMS), are in the subfolder [`legacy`](legacy), for models that use them:

| Legacy file | Use instead |
|---|---|
| `SG13G2_FEM_300um.xml`, `SG13G2_FDTD_300um.xml` | `SG13G2_FEM_FDTD_300um.xml` |
| `SG13G2_FEM_200um.xml` | `SG13G2_FEM_FDTD_300um.xml` with `total_thickness = 200` (and `air_thickness = 200` for the same air) |
| `SG13G2_FEM_300um_passi3D.xml`, `SG13G2_FEM_200um_passi3D.xml` | `SG13G2_FEM_FDTD_300um_passi3D.xml` (200 µm: `total_thickness`, as above) |
| `SG13G2_FDTD_300um_passicut.xml` | `SG13G2_FEM_FDTD_300um_passicut.xml` |
| `SG13CMOS5L_300um.xml`, `SG13CMOS5L_FDTD_300um.xml` | `SG13CMOS5L_FEM_FDTD_300um.xml` |
| `IntM4TM2_FEM_300um.xml` | `IntM4TM2_FEM_FDTD_300um.xml`; a heat source in the thin film resistor targets `HEAT_TFR` there, not `TFR` |

`utilities.get_stackup_path()` still finds them by name, and prints a note that names the stackup to use instead: Palace and Elmer the FEM files, openEMS the FDTD files. The list of available files that it prints names them after the others. The models get other results with the unified stackup than with a legacy one, mainly from the MIM capacitor, the heights of the ITF files and the thin film resistor, see below. setupSim keeps its own copies in `data/legacy`, together with the stackups of earlier setupEM versions.

The update tools (`tools/update_from_gds2palace.py`, `tools/update_from_gds2openems.py`) take new versions of the FEM and FDTD files from gds2palace and gds2openEMS. Git puts them into `legacy`, where the earlier versions are (directory rename). A new file there goes into `legacy` too; look at the result before merging.

## How the unified stackups were made

| File | Made from | Heights checked against |
|---|---|---|
| `SG13G2_FEM_FDTD_300um.xml`, `_passicut`, `_passi3D` | `SG13G2_FEM_300um.xml` (`_passi3D`: `SG13G2_FEM_300um_passi3D.xml`) | `ihp-sg13g2/libs.tech/parasitics/itf/sg13g2_typ.itf` of the IHP Open PDK |
| `SG13CMOS5L_FEM_FDTD_300um.xml` | `SG13CMOS5L_300um.xml` | `ihp-sg13cmos5l/libs.tech/parasitics/itf/sg13cmos5l_typ.itf` of the IHP Open PDK |
| `IntM4TM2_FEM_FDTD_300um.xml` | `IntM4TM2_FEM_300um.xml` | `libs.tech/parasitics/itf/intm4tm2_typ.itf` of [OpenIntM4TM2](https://github.com/IHP-GmbH/OpenIntM4TM2) |

What differs from the FEM files:

- **The MIM capacitor** (SG13G2, IntM4TM2): a dielectric layer `MIM_DK` of 100 nm with permittivity 16.87 on Metal5, the same 1.5 fF/µm² as the real 40 nm dielectric, the plate `MIM` as a resistive sheet of 13.36 Ω per square on it, and `Vmim` from the sheet to TopMetal1. The thicker dielectric spares openEMS tiny cells, and the sheet gives the right series resistance with the surface model too. Tested in [`accurate_MIM_modelling`](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/tree/main/more_examples/accurate_MIM_modelling) of gds2palace (`SG13G2_FDTD_modified.xml` there).
- **Heights as in the ITF files** (table above): TopVia1 0.85 µm, and SiO2 15.73 µm in SG13G2, without the 0.0003 µm that made room for the MIM plate. The chip ends at 300.0 µm. SG13CMOS5L and IntM4TM2 had the heights of their ITF files already, except TopVia1 of IntM4TM2.
- **SiO2 thermal conductivity** as the variable `k_SiO2`, 1.1 W/(m K): inter-metal oxide measured by Kleiner, Kühn and Weber 1996 (doi:10.1109/16.535354). The FEM files of SG13G2 and SG13CMOS5L have 1.0, the one of IntM4TM2 has the variable already.
- **`MIM_equiv` thermal conductivity** `=k_SiO2*100/24.3`, 4.527 W/(m K): the same thermal resistance as the 24.3 nm of SiO2 between Metal5 and the plate in the FEM file. The sheet plate has no volume in a thermal model, a very small heat path.
- **Field oxide under the resistors** (SG13G2, SG13CMOS5L): a dielectric `FOX_below_RES`, 0.4 µm on the EPI at the height of Activ, only where the derived layer `FOX` (GDS 315: RHIGH, RPPD and RSIL grown by 2 µm) has shapes. Permittivity 3.95 as `fox` in the PDK's ITF file, thermal conductivity 1.4 W/(m K) (Goodson et al. 1993: oxide below the poly is like bulk fused silica). For the Rth of the resistors this gives the same as field oxide everywhere, within 0.5 % ([thermal_simulation_IHP](https://github.com/VolkerMuehlhaus/thermal_simulation_IHP), `testcases/resistors/Rth_vs_PDK_localFOX`). A layout without resistors gets no field oxide, so its model stays as it was. Don't draw on GDS 315.
- **Stackup format 4.0**: `Simulators="FDTD FEM_EM MOM FEM_thermal"` on `<Stackup>` (without `MOM` in `passi3D`), the heat layers `HEAT_TRANSISTOR` and `HEAT_RESISTOR` as thermal-only layers (`Type="thermal"`, see below), and the temperatures of the thermal conductivity tables in °C (`TemperatureUnit="C"`).
- **Temperature coefficients of metals and poly resistors**, from the IHP SG13G2 open source Process Specification Rev. 1.2. Metals (section 2.13), `TC1`: Metal1 3400 ppm/K, Metal2 to Metal5 3500 ppm/K, TopMetal1 3700 ppm/K, TopMetal2 3800 ppm/K. Resistors (sections 2.7 to 2.9), `TC1` and `TC2`: RSIL 3100 ppm/K and 0.3 ppm/K², RPPD 170 ppm/K and 0.4 ppm/K², RHIGH −2300 ppm/K and 2.1 ppm/K². `TNom` is 27 °C, the temperature of the measurements there (T0 = 27 °C, 300 K), valid from −40 to 125 °C. SG13CMOS5L uses the SG13G2 values for its metals and resistors, IntM4TM2 for its metals, as there are no data of their own. The vias have none, and neither have the MIM plate and the thin film resistor of IntM4TM2. The temperature coefficient of the Rppd contact resistance (TC3NRPPD) has no place in the stackup: the sheet is the resistor body. A model uses them when it sets a temperature: `settings['temperature']` in °C, **Model temperature** in setupSim. See the example [`palace_line_temperature`](../../../gui/src/setupsim/examples/palace_line_temperature/README.md).
- **The thin film resistor of IntM4TM2** (`TFR`, GDS 146) is a resistive sheet of 25 Ω per square: the 80 nm with 5e5 S/m of the FEM file (IHP internal data), 1/(5e5 S/m × 80 nm). It lies at the bottom of the former volume, 0.1 µm above Metal4, and `VTFR` comes down to it from Metal5 (0.44 µm, was 0.36). A sheet spares openEMS 80 nm cells. Thermal models get the 80 nm as a volume, the thermal-only layer `HEAT_TFR` on the same GDS layer.

## Which chip height?

The number in the file name is the total chip height: substrate, EPI and BEOL together, up to the top of the passivation.

- **300 µm** is IHP's default when you order chips. Use these files unless you know better.
- **200 µm** is an option that you choose when you order: set `total_thickness = 200` in your model, see [Overriding stackup variables](#overriding-stackup-variables-in-the-model-code). In setupSim: the "Override stackup Variables" table.
- **Any other height:** set `total_thickness` the same way.

Only the substrate thickness changes with the chip height, the layers above it stay the same. For SG13G2, 300 µm is 280.12 µm of substrate below 19.88 µm of EPI + BEOL. The air above the chip is `air_thickness`, 300 µm; the legacy 200 µm files of SG13G2 had 200 µm. In the conformal passivation files (`_passi3D`), the height is at the top of the passivation over TopMetal2; between the traces, the chip ends 3 µm lower.

### Legacy names, changed in gds2palace 0.17.0

| Before | Now |
|---|---|
| `SG13CMOS5L_200um.xml` | `SG13CMOS5L_300um.xml` |
| `IntM4TM2_FEM_250um.xml` | `IntM4TM2_FEM_300um.xml` |
| `SG13G2_FEM_200um.xml`, `SG13G2_FEM_200um_passi3D.xml` | unchanged, and new: `SG13G2_FEM_300um.xml`, `SG13G2_FEM_300um_passi3D.xml` |

A script that asks for one of the two old names stops with an error that lists the available files. Use the unified file. To keep the old height, also set `total_thickness`:

```python
XML_filename = utilities.get_stackup_path('SG13CMOS5L_FEM_FDTD_300um.xml')     # IntM4TM2_FEM_FDTD_300um.xml
materials_list, dielectrics_list, metals_list = stackup_reader.read_substrate(
    XML_filename, variable_overrides={'total_thickness': 200})     # 250 for IntM4TM2
```

## IntM4TM2 interposer

`IntM4TM2_FEM_FDTD_300um.xml` is for IHP's interposer technology [IntM4TM2](https://github.com/IHP-GmbH/OpenIntM4TM2): the metals Metal4 to TopMetal2 and the MIM capacitor, without transistors.

- **Height:** 300 µm in total, 287.29 µm of it substrate. Change it with `total_thickness`. The BEOL above the substrate is 12.71 µm.
- **Substrate:** high-resistivity silicon, 0.025 S/m.
- **Thin film resistor (`TFR`, GDS 146):** 80 nm thick, 0.1 µm above Metal4, 5e5 S/m (IHP internal data), as a sheet of 25 Ω per square in EM models and as the volume `HEAT_TFR` in thermal models (the legacy FEM file has the volume in both). The stackup splits the drawn Via4 (GDS 66) by derived layers: `VTFR` from the resistor to Metal5 where Via4 is over the resistor, and `Via4` down to Metal4 everywhere else.
- **Derived layers:** GDS 900 and 901 are taken by these two. Don't draw on them.
- **SiO2 thermal conductivity:** variable `k_SiO2`, default 1.1 W/m·K.

## Changes from the older stackups (`SG13G2_200um.xml` and others)

These stackups came before the FEM and FDTD files above. setupSim has some of them in `data/legacy`.

**Parameterized heights (`<Variables>`)**
- `total_thickness`: final chip height. The substrate thickness (`bulk_thickness`) is calculated from it, so the BEOL stays the same and only the substrate changes.
- `air_thickness`: thickness of the air layer above the passivation.
- Layers and dielectrics are positioned relative to each other (`Reference`/`ReferenceEdge`) instead of absolute z values, and `LBE` follows the substrate height automatically.

Using parameters for final chip height and air height replaces several older files, see the next section. The `_nosub` stackups are no longer required: for the same use case, reduce the bulk silicon height with a variable override `total_thickness = 25`, see the next section.

**Resistors**
- New sheet resistor layers `RHIGH` (Rs = 1360 Ω), `RPPD` (Rs = 260 Ω) and `RSIL` (Rs = 7 Ω) on top of Activ.
- They are created by derived layers from the drawn PDK layers (GatPoly, resistor marker layers), so no extra drawing is needed in the layout.
- New `REF_FOR_TRANSISTOR` PEC sheet (layer 300) at the same height, as a reference plane for transistor ports (see the [transistor example](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/more_examples/core_transistor_3port_bce/README.md)).

**Ground layers**
- `SUBGND` is now an ideal conductor sheet (`PEC`) on top of the EPI layer. In the legacy files it was a 3.75 µm thick volume of `LOWLOSS` material filling the EPI layer.
- `BACKSIDEGND` (layer 251) is now a `PEC` sheet at the bottom of the substrate. In legacy `SG13G2_200um.xml` it was a 6.25 µm `LOWLOSS` volume below the substrate; legacy `SG13CMOS5L_200um.xml` had no backside ground at all.
- The `LOWLOSS` material is no longer needed and has been removed.
- In SG13CMOS5L, `SUBGND` moved from GDS layer 210 to 250, the same as SG13G2. Layer 210 was inside the range 201–249 used for port polygons. Layouts that drew SUBGND on layer 210 for the legacy CMOS5L stackup need to move those shapes to layer 250.

**Conformal passivation (`_passi3D` files only)**
- The planar SiO2 dielectric ends 1.5 µm above the bottom of TopMetal2 (the "valleys" between TopMetal2 traces), followed by the Passive and AIR layers.
- `SiO2_above_TM2` (layer 900): 1.9 µm of SiO2 on top of TopMetal2 (1.5 µm SiO2 + 0.4 µm passivation, both modelled as SiO2).
- `SiO2_sides_TM2` (layer 901): SiO2 on the TopMetal2 side walls, 0.6 µm wide.
- Both are derived from TopMetal2 automatically (`TM2_oversize` / `TM2_SiO2_sides` derived layers).
- See the [L6n2 inductor study](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/more_examples/measured_vs_simulated/more_accurate_models_L6n2_v2/README.md) for results and simulation cost compared to the planar stackup.

## Older files and their replacement

| Older file | Use instead |
|---|---|
| `SG13G2_200um.xml` | `SG13G2_FEM_FDTD_300um.xml` with `total_thickness = 200` and `air_thickness = 200` (substrate 0.12 µm thicker, total height now exactly 200 µm) |
| `SG13G2_100um.xml` | `SG13G2_FEM_FDTD_300um.xml` with `total_thickness = 100` (substrate 0.12 µm thicker, total height now exactly 100 µm) |
| `SG13G2.xml`, `openEMS_SG13G2_200um.xml` (openEMS) | `SG13G2_FEM_FDTD_300um.xml` (200 µm: `total_thickness`). Some of these files had SUBGND on GDS layer 210: move those shapes to 250. |
| `SG13G2_200um_backsideGND.xml` (openEMS) | `SG13G2_FEM_FDTD_300um.xml` with `total_thickness = 200` and the backside ground drawn on layer 251. The older file had a 1 µm metal slab below the substrate, everywhere. |
| `SG13CMOS5L_200um.xml` | `SG13CMOS5L_FEM_FDTD_300um.xml` with `total_thickness = 200` (identical dielectric heights, SUBGND on layer 250 instead of 210) |
| `SG13CMOS5L_200um_backsideGND.xml` | `SG13CMOS5L_FEM_FDTD_300um.xml` with `total_thickness = 200` and backside ground drawn on layer 251. The older file modelled a 1 µm backside metal slab below the substrate, so all heights differ by 1 µm. SUBGND on layer 250 instead of 210. |
| `SG13G2_nosub.xml`, `SG13CMOS5L_nosub.xml` | `SG13G2_FEM_FDTD_300um.xml` / `SG13CMOS5L_FEM_FDTD_300um.xml`, the whole chip. Or, for a similar model, `total_thickness = 25`: the older files had no silicon at all (BEOL on a 2 µm spacer), while this keeps the 3.75 µm EPI layer on a thin substrate. Do not go below `total_thickness` = 19.88 (SG13G2) or 13.05 (SG13CMOS5L): the substrate thickness would become zero or negative, and the stackup reader does not check this. |
| `IntM4TM2_FEM_250um.xml` | `IntM4TM2_FEM_FDTD_300um.xml` with `total_thickness = 250` |
| `pcb_ro4003.xml` | not an IHP stackup, keep using it |

## SG13CMOS5L and its process specification

`SG13CMOS5L_300um.xml` was checked against the published SG13CMOS5L Process Specification Rev. 0.2 (IHP-Open-PDK, `ihp-sg13cmos5l/libs.doc/doc`). The layer thicknesses and z positions, the metal and via conductivities (Metal1–Metal4, TopMetal1, Via1–Via3), the substrate and EPI, the passivation and the sheet resistances of RSIL, RPPD and RHIGH agree with it. A few values follow other conventions; the SG13G2 files use the same values for these layers:

- The dielectric under Metal1 (the `Cont` layer) is 0.64 µm of εr 4.1. The specification gives 590 nm oxide plus 50 nm nitride and an equivalent of 620 nm at εr 4.1 (page 4). The capacitance from Metal1 to Activ and poly comes out a few % lower than the specification's equivalent.
- The field oxide at the Activ level has εr 4.1; the specification's cross section shows 3.95 (page 5).
- `Cont` gives 10.5 Ω per 0.16 µm contact. The specification's typical contact resistance is 17 Ω to silicided Activ and 15 Ω to poly, 8 to 22 Ω (page 17).
- TopVia1's resistance is "tbd" in the specification (page 17). The stackup uses the SG13G2 value, 2.2 Ω per 0.42 µm via.
- The specification gives no thermal conductivities; see "Thermal properties" below for their sources.

## Overriding stackup variables in the model code

A model can change any `<Variable>` of the stackup file without editing the XML file. The Python model code passes a dictionary of overrides to the stackup reader:

```python
settings['SubstrateFile'] = 'SG13G2_FEM_FDTD_300um.xml'
settings['variable_overrides'] = {'total_thickness': 100, 'air_thickness': 300}

...

# ================= read stackup and geometries =================
materials_list, dielectrics_list, metals_list = stackup_reader.read_substrate (settings['SubstrateFile'], variable_overrides=settings['variable_overrides'])
```

Without overrides, the dictionary is empty and the values from the XML file are used:

```python
settings['variable_overrides'] = {}
```

How overrides work:
- Each key must be the name of a `<Variable>` defined in the stackup file. An unknown name stops the model with an error, so a typo is not silently ignored.
- The values are plain numbers, not `=` expressions.
- Variables calculated from an overridden variable follow it automatically. For example, overriding `total_thickness` also changes `bulk_thickness` (substrate) and the height of `LBE`.
- Override the base variables (`total_thickness`, `air_thickness`), not the calculated ones like `bulk_thickness`. An override replaces a calculated variable's formula completely.

In setupSim, you don't need to write this code by hand. When you select a stackup file that has variables, setupSim shows an "Override stackup Variables" table with the XML value of each plain variable. Values entered in the "Override value" column are written to `settings['variable_overrides']` in the generated model code.

For parameter sweeps in a script, call `read_substrate()` once per value, for example to compare chip heights:

```python
for total in (100, 200, 300):
    materials_list, dielectrics_list, metals_list = stackup_reader.read_substrate(
        'SG13G2_FEM_FDTD_300um.xml', variable_overrides={'total_thickness': total})
    # ... create and run one model per chip height
```

## Thermal properties (for Elmer thermal simulation)

### Materials

Every material has a thermal conductivity; the legacy files had none.

| Material | Thermal conductivity (W/m·K) |
|---|---:|
| Metals (Metal1–5, TopMetal1/2, MIM) | 237 |
| Vias and contacts (Cont, Via1–4, TopVia1/2, Vmim) | 174 |
| SiO2 | 1.1 (variable `k_SiO2`) |
| Field oxide under the resistors | 1.4 |
| Passive | 0.5 |
| AIR | 0.026 |
| Silicon: Substrate, EPI, Activ | temperature table `Si_vs_T_IHP` |
| IntM4TM2: silicon substrate | temperature table `SiliconThermalCond` (148 at 300 K) |
| IntM4TM2: `TFR_thermal` | 100 |

- **Silicon:** IHP fitted the table to measured thermal resistances of SiGe HBTs: 83 W/m·K at 300 K, lower than undoped silicon (130 to 156 W/m·K) because of the doping. The devices were SG13S HBTs with one emitter heated at a time (drawn emitter 0.12 × 0.48 µm and 0.12 × 0.84 µm, five emitters in a row, measured Rth 9000 to 12000 K/W). The table over temperature is from Datsuk, Kaynak, Krupkina, "Automation of electro-thermal simulations based on thermal conductivity optimization", EuroSimE 2018, DOI 10.1109/EuroSimE.2018.8369872. The same measurements and the 83 W/m·K at 300 K are also in Korndörfer, Datsuk, Kaynak, "Layout based electro-thermal simulation setup", IEEE SiRF 2018, pp. 68–70.
- **npn cells:** the silicon around each emitter is drawn on Activ.mask (1/20), not Activ. A thermal model of these cells reads datatype 20 too (the start value for thermal models in setupSim).
- **Sheets** (`RHIGH`, `RPPD`, `RSIL`, and the `PEC` sheets `SUBGND`, `BACKSIDEGND`, `REF_FOR_TRANSISTOR`) have no thickness and add no thermal volume. A `PEC` sheet can be the target of a constant temperature boundary, which uses only its z position, e.g. a heat sink at the backside under the area drawn on layer 202:

  ```python
  thermal_objects.add_consttemp(simulation_setup.constanttemp(temp=298, source_layernum=202, target_layername='BACKSIDEGND'))
  ```

- **`PEC` volumes** (none in these stackups) conduct heat like copper, 401 W/m·K at 300 K (CRC Handbook). A heat source needs a target with a thickness, so a `PEC` sheet can't be one.

### Thermal-only layers

These layers have `Type="thermal"` and are drawn only in thermal models, so EM models are unchanged. The KLayout EM Export plug-in's thermal export draws them. Don't draw anything else on GDS layers 320 and 321. `HEAT_TFR` uses the drawn thin film resistor itself.

| Layer | GDS | z range | Material | Holds |
|---|---|---|---|---|
| `HEAT_TRANSISTOR` | 320 | top 40 nm of Activ | silicon | heat sources of transistors |
| `HEAT_RESISTOR` | 321 | 0.16 µm above the Activ level | polysilicon, 20 W/m·K | heat sources of resistors (the body); the unheated poly heads |
| `HEAT_TFR` (IntM4TM2) | 146, the drawn TFR | 80 nm, from 0.1 µm above Metal4 | `TFR_thermal`, 100 W/m·K | the thin film resistor as a volume, and the heat sources in it |

A heat source takes the z range and the material of its target layer, not its shapes.

### Transistors

- **Heat source:** a transistor dissipates its heat in a thin layer at the top of the silicon. With `Activ` as the target, the heat source is ten times thicker and the device comes out about a quarter too cool.
- **Emitter contact:** an npn13G2's emitter is connected to Metal1 directly over its emitter window, without `Cont` (IHP's LVS deck connects EmWind to Metal1). The thermal export therefore draws the emitter windows on `Cont` (KLayout EM Export 0.7.0 and newer). Without them, the heat reaches the emitter's Metal1 only through 0.64 µm of oxide. npn13G2L and npn13G2V connect their emitters through `Cont`, which their layouts draw.

The numbers in this chapter and the next are from the legacy FEM stackups, with 1 W/m·K for all oxide.

Thermal resistance of an npn13G2 with 8 emitters (750 µm substrate, vias merged at 2 µm with `fill_factor_correction`), against the 1747 K/W of the PDK's transistor model:

| Emitter connection | Thermal resistance, fine mesh | vs. PDK |
|---|---:|---:|
| none | 1901 K/W | +9 % |
| polysilicon, 20 W/m·K | 1872 K/W | +7 % |
| tungsten, as `Cont` | 1748 K/W | ±0 % |

The material of the real connection is not public; the stackups use tungsten.

The stackups of gds2palace 0.13.2 and 0.13.3 had a separate layer for the emitter windows, `EMITTER_CONTACT` (GDS 322), a copy of `Cont`. A thermal export from then has its emitter windows on GDS 322: use it with the stackup of that time, or export again.

**Mesh size at the heat source.** The heat bars are only 0.17 µm wide. A coarser mesh spreads their heat, and the transistor comes out too cool: about a third at 2 µm, 20 to 25 % at 0.5 µm, 6 to 8 % at 0.125 µm, 3 % at 0.0625 µm. Use 0.125 µm or finer to compare with the PDK. In a thermal model, `refined_cellsize` is the mesh size at the heat sources; `refined_cellsize_override` sets it for one heat source, e.g. `[['source_205', 0.0625]]`.

![Mesh convergence of the npn13G2's thermal resistance, three emitter cases, against the PDK value](png/npn13G2_rth_mesh_convergence.png)

### Resistors

- **Heat source:** the resistor body only, as the PDK's HeatRes shape: polysilicon on the 0.4 µm of field oxide at the Activ level (thickness from the SG13G2 process specification, 20 W/m·K from Datsuk, Kaynak, Krupkina, EuroSimE 2018). With `Activ` as the target, the heat source would touch the substrate and come out far too cool.
- **Heads:** the polysilicon under the contacts carries heat from the body into the contacts and Metal1 but is not heated. Draw it on `HEAT_RESISTOR` as plain shapes without the contacts' footprints (`Cont` passes through it). For an rhigh of 0.5 × 0.5 µm the heads lower the thermal resistance by about 40 %, for 4 × 4 µm by about 8 %.
- **Mesh size:** 0.0625 µm is 3 to 6 % below the converged value for narrow resistors (0.5 µm wide); for 2 µm or wider, 0.125 µm is within 3 %.

Resistor results are not validated yet. Thermal resistance of rhigh, rppd and rsil with heads (750 µm substrate) as a multiple of the PDK's resistor model:

| Size | Alone | With 50 µm × 8 µm Metal1 lines at both ends |
|---|---:|---:|
| 0.5 × 0.5 µm | 0.75 | 0.52 |
| 1 × 1 µm | 1.1 | 0.72 |
| 1 × 4 µm | 1.7 | 1.48 |
| 4 × 4 µm | 1.9 | 1.58 |

IHP's measurements likely include the heat that leaves through the wiring. For the larger resistors, most of the temperature rise is across the oxide below the body, so the result follows from the oxide (0.4 µm, here 1 W/m·K, 1.4 in the unified stackups); the PDK's area term corresponds to 2.4 W/m·K. No measurement decides between the two.
