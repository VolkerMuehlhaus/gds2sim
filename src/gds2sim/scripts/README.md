The programs in this folder come with gds2sim. How to install setupSim and the solvers: [Installation](https://github.com/VolkerMuehlhaus/gds2sim/blob/main/doc/installation.md).

## Set up Palace

**setup_palace.py** makes sure that there is a `run_palace` that works: `python -m gds2sim.scripts.setup_palace`. It installs Palace as a container, or without sudo as the pip package palace-solver (through **install_palace.py**), on Windows in WSL. A `run_palace` that is there already is only tested.

## Start Palace

**run_palace** is a small file that starts Palace. `run_sim` and setupSim call it. The set-up above writes one that fits the computer. You can also write your own, for example for a queue: it gets the name of the file `config.json`, in the current folder. The `run_palace` in this folder is a simple example for a container `~/palace.sif` and 8 processes.

**run_palace_remote** sends a Palace model to a server with ssh, and copies the results back. **Rename it to run_palace** to use it in place of the local one. Configure it once:

- Set USERNAME, SERVER and TARGETDIR for your server.
- scp and ssh must work without a password, see https://www.redhat.com/en/blog/passwordless-ssh

It gets one parameter, the file *config.json*. It copies the folder of the model to the server, runs `run_sim` there and copies the results back.

From Python, `gds2sim.run` does the same with more control, see [Running](https://github.com/VolkerMuehlhaus/gds2sim/blob/main/doc/architecture/README.md#10-running).

## S-parameter files

**combine_extend_snp.py** converts the results of Palace (port-S.csv) and Elmer (scalar_results) to Touchstone files. A run does this by itself at its end. To do it again:

```
python -m gds2sim.scripts.combine_extend_snp [folder]
```

It searches the folder, or the current one, and all folders below. Besides the raw result it writes:

- **`_dc`**: with a point at 0 Hz, calculated from the low frequencies, if the sweep starts low enough.
- **`_deembedded`**: without the inductance of the ports. Ports at a port wall are calibrated with two short lines that were solved first. For the others, the inductance is estimated from the size of the port. Tube ports stay as they are: they stand for a conductor. The first lines of the file say which method was used at each port. With port walls, `_deembedding.json` next to it has the details.

The folder of each model has its own copy of this script, so that the conversion always fits the model.

**combine_snp** is a small shell script that runs this copy. It is only needed on a computer without the Python that built the model, for example after copying the model to a server. Set the path of the Python environment in it.

## Check the Palace installation

**check_palace.py** tests the Palace installation that the models use. It solves a small thru line that ships with the package (a 0.16 MB mesh, two frequencies) through `run_palace` and converts the result, the same chain as a real model, and checks:

- the S-parameters against stored values from Palace 0.20.0; with another Palace version, a difference is reported as a version effect, not a failure;
- the physics of the line (S21 near 0 dB, S11 well below -30 dB) and the Touchstone conversion;
- 1 against 2 MPI ranks, if `run_palace` takes the number of ranks from `PALACE_NP` (a wrapper with a fixed `-np` skips this comparison and says so).

It prints the differences and the run times, and ends with `Palace <version> is ready` or names what failed. Run it before the first model on a new machine, and when a model fails: if the check passes, Palace works and the problem is in the model. It needs `run_palace` on PATH and scikit-rf.

```
python -m gds2sim.scripts.check_palace
```

Run it on the machine where `run_palace` is. The run takes seconds on a workstation and may take a minute or more on a laptop or in WSL. `--help` lists the options, e.g. `--run-palace` for another wrapper, `--testdata` for the folder of the test model when gds2sim is not installed there, and `--keep` to keep the run folder.

## Check the Elmer installation

**check_elmer.py** tests the Elmer FEM installation that the models use, with two small models that ship with the package. It finds ElmerGrid and ElmerSolver as gds2sim does (in `ELMER_HOME/bin`, else on PATH), converts each mesh with ElmerGrid and solves with ElmerSolver, the same chain as a real model, and checks:

- a thermal model (10 mW in a short TopMetal2 line, the chip backside at 300 K): the heat that leaves through the backside equals the input power, and the peak temperature matches the stored value;
- an EM model (the thru line of the Palace check): the S-parameters against stored values from Elmer 26.2, the physics of the line and the Touchstone conversion. Elmer EM models use the direct solver MUMPS; with an Elmer build without MUMPS this part fails, and the check says so;
- the EM model on 2 MPI processes against 1, when the MPI launcher that `run_elmer` uses is found (`mpiexec` on Windows, `mpirun` on Linux).

With another Elmer version, a difference from the stored values is reported as a version effect, not a failure. It prints the differences and the run times and ends with `Elmer <version> is ready for thermal and EM models`, or names what failed. Elmer runs natively on Windows and Linux, so run it where you run Elmer. It needs only the Python standard library (scikit-rf for the Touchstone step).

```
python -m gds2sim.scripts.check_elmer
```

`--thermal-only` skips the EM model, `--np 1` the MPI run; `--help` lists the other options.

## Show simulation log / report

**palace_summary.py** prints a human-readable summary of AWS Palace solver results for a completed or in-progress run. 

-  degrees of freedom
- mesh size
- simulation time
- peak RAM
- GMRES iterations per linear solve, on average
- adaptive-mesh-refinement error indicators 

Models usually need 10 to 40 GMRES iterations per solve. Above 100, palace_summary.py prints a warning: the preconditioner works poorly for that model, which costs run time, and solves that reach `settings['solver_maxits']` stop without convergence (`did NOT converge` in the Palace log). For a run without `ComplexCoarseSolve` (models from before gds2palace 0.8.0, or `settings['complex_coarse_solve'] = False`), the warning suggests turning it on, which is the usual remedy.

Run `python -m gds2sim.scripts.palace_summary` with no arguments from inside the `<model>_data` directory that contains `config.json`, or pass a path as an argument. That path is searched recursively for every `<model>_data` directory (identified by containing a `config.json`).  

The model base name for each run is auto-derived from its directory name, or you can override by `--model-basename`. 

With `--plot`, it also saves a convergence chart (max delta-S vs. AMR iteration) as `convergence.png` in the directory of each run that used adaptive mesh refinement; this needs matplotlib.

palace_summary.py exits with a nonzero status if any run has no results yet, so it can be chained after `run_palace` in a script to detect whether simulation(s) actually finished.

## Elmer thermal results

**thermal_summary.py** prints the results of Elmer thermal models: minimum and maximum temperature, input power, and the heat flow through each constant-temperature boundary with its share of the input power. Give it a `<model>_data` directory, or a folder that it searches for Elmer thermal models; without an argument, it searches the current directory. It needs only the Python standard library, and exits with a nonzero status if a model has no results yet.

```
python -m gds2sim.scripts.thermal_summary [path]
```

## For developers

**build_pypi_readme.py** is from the repository of gds2palace and is not used here. The page of gds2sim on PyPI is `doc/PYPI.md`.
