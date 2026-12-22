# Python GUI for gds2palace 

![Intro](./doc/png/setupEM_banner.png)

## What's New

- **Stackups for IHP's default chip height of 300 µm**, other heights with a stackup override
- **Assemblies of dies**: interposer and dies from [chiplet_xml_composer](https://github.com/volkermuehlhaus-claude/chiplet_xml_composer), split at the bumps, simulated and joined
- **setupThermal: coarse device models**: a whole chip meshed coarsely, with the temperature of each transistor
- **Feed lines at port walls**: line impedance, effective permittivity and loss in the Result Viewer
- **Check Palace Installation**, **Check Elmer Installation**: solves a small test model and says whether Palace or Elmer is ready
- **Stackup Editor**: overlapping materials (Priority), thermal conductivity lateral and vertical, limits for stackup variables, datatype per layer
- **setupThermal**: powers and temperature per device from the KLayout plug-in's thermal export, heat flux and heat flow per boundary
- **Port walls**: calibrated ports at the layout edge, de-embedded results
- **Split regions** from the [KLayout plug-in](https://github.com/VolkerMuehlhaus/klayout_em_export): pieces simulated and joined
- **Edit \*.py model in place**, also with parameter sweeps
- **Conductor model** with skin layers, **boundary conditions per side**
- Layout Preview, Results viewer, Model Fit, 3D field viewer, GDSII simplification

See [CHANGES.md](doc/CHANGES.md) for details.

## Video Tutorial

https://www.youtube.com/playlist?list=PLQ6NbZzeLAVU

## SetupEM

[gds2palace](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2) enables an **RFIC FEM simulation** workflow where GDSII layout files are simulated using the [Palace FEM solver by AWS](https://awslabs.github.io/palace/stable/). setupEM provides a Python-based **graphical user interface** to configure and run gds2palace, instead of creating the simulation model code manually, and also starts the simulation in Palace.

The setupEM package also includes **setupThermal**, the equivalent of setupEM for thermal models, solved with [Elmer FEM](https://www.elmerfem.org/blog/).

setupEM is one of several tools for EM simulation of IHP SG13G2 layouts. For an overview, see [Which tool for what](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2/blob/main/doc/toolchain_overview.md).

## Installation

See [Installation](../doc/installation.md): setupSim, the solvers Palace, Elmer and openEMS, update, removal, and missing libraries on Linux.

---

# Using setupEM

Type `setupEM` in a terminal to start it. Its tabs lead you through the model: input files (GDSII layout and XML stackup), frequencies, ports, mesh and boundaries. On the **Create Model** tab you create the model and start the simulation; the results open in the built-in result viewer, model fit and 3D field viewer. The **Code** tab always shows the Python model script that setupEM writes for gds2palace.

`setupThermal` does the same for thermal models, with heat sources and constant-temperature boundaries instead of ports, solved with Elmer. The **Stackup Editor** (Tools menu) edits the XML stackup files.

All of this is described in the **[setupEM User's Guide](doc/setupEM_userguide.md)**, also the KLayout integration and a desktop shortcut on Windows. To see it in action, watch the [video tutorial](#video-tutorial).

# How to cite

If you use setupEM in a publication, please cite it. The **Cite this repository** button on the GitHub repository page gives APA and BibTeX entries, generated from [CITATION.cff](./CITATION.cff).

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.23766714.svg)](https://doi.org/10.5281/zenodo.23766714)

Each release of setupEM is archived on Zenodo with its own DOI. The DOI above, 10.5281/zenodo.23766714, always resolves to the latest version; the record lists the DOIs of all versions, so you can cite the version you used.

Please also cite [gds2palace](https://github.com/VolkerMuehlhaus/gds2palace_ihp_sg13g2), which builds the model, and the [Palace](https://github.com/awslabs/palace) solver that computed your results.

# License

This project is licensed under the GNU General Public License v3.0 or later (GPL-3.0-or-later) - see [LICENSE](./LICENSE) for the full text.
