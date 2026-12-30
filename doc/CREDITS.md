# The solvers and who made them

gds2sim and setupSim prepare models and read results. The physics is solved by programs that other people wrote and share freely. None of them is part of gds2sim: each is installed separately, under its own license.

If a result of one of them goes into a publication, please cite it as its authors ask. [CITATION.cff](../CITATION.cff) has the references.

| Solver | Used here for | Made by | License |
|---|---|---|---|
| [Palace](https://github.com/awslabs/palace) | EM, finite elements | Amazon Web Services (copyright Amazon.com, Inc. or its affiliates) | Apache-2.0 |
| [Elmer](https://github.com/ElmerCSC/elmerfem) | EM and thermal, finite elements | CSC – IT Center for Science, Finland, and the authors named in its [CITATION.cff](https://github.com/ElmerCSC/elmerfem/blob/devel/CITATION.cff) | see its repository |
| [openEMS](https://github.com/thliebig/openEMS-Project) | EM, FDTD | Thorsten Liebig | GPL-3.0, its geometry library CSXCAD LGPL-3.0 |
| [mom25d](https://github.com/erdarnel/mom25d) | EM, method of moments on flat layers ([MoM 2.5D](mom25d.md), experimental) | Eric Darnel | BSD-3-Clause |

The meshes for Palace and Elmer are made with [Gmsh](https://gmsh.info) by Christophe Geuzaine and Jean-François Remacle (GPL-2.0 or later).

A new solver in gds2sim gets its line here and its reference in CITATION.cff.
