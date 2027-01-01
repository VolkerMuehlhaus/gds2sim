# Running a simulation

A model can be solved from setupSim or from the command line. Both run the same solver on the same model, so the results are the same. Use setupSim to set up and check a model. The command line is useful for sweeps, long runs overnight, and your own evaluation of the results.

This page shows both ways, on Windows and Linux, with examples that come with setupSim. The output is from real runs; long lines are shortened, and `...` stands for lines that were left out.

- [Which way for what](#which-way-for-what)
- [Example 1: a microstrip line with Palace](#example-1-a-microstrip-line-with-palace)
  - [In setupSim](#in-setupsim)
  - [From the command line](#from-the-command-line): [Windows](#on-windows), [Linux](#on-linux)
- [Example 2: the same with openEMS](#example-2-the-same-with-openems)
- [Example 3: three temperatures in one script](#example-3-three-temperatures-in-one-script)
  - [The sweep from the command line](#the-sweep-from-the-command-line)
  - [The sweep in setupSim](#the-sweep-in-setupsim)
- [Your own start command, for example a queue](#your-own-start-command-for-example-a-queue)
- [Solving a model that is already there](#solving-a-model-that-is-already-there)
- [Where the results are](#where-the-results-are)
- [When it doesn't work](#when-it-doesnt-work)

## Which way for what

| You want to | Do this |
|---|---|
| set up a model, look at the geometry, solve it once | setupSim: **Simulation > Start** |
| create and solve a model without the window | `python my_model.py`, with `start_simulation = True` in the script |
| solve several models one after another | one script with a loop, see [Example 3](#example-3-three-temperatures-in-one-script) |
| solve a model that was created before | the run script in its folder, see [Solving a model that is already there](#solving-a-model-that-is-already-there) |

What happens on the way is always the same:

1. **Layout, stackup and settings** become a **model script** (`.py`). setupSim writes it for you.
2. The script creates the **model files**: the mesh and the input of the solver, in a folder of their own.
3. The **solver** reads this folder and writes the results into it.

setupSim does steps 1 and 2 with one button and step 3 with another. On the command line, the script does step 2, and with `start_simulation = True` also step 3.

**Windows and Linux differ in one place**: where the solver runs.

| | Windows | Linux |
|---|---|---|
| Palace | in WSL. setupSim and the script start it there by themselves. The model must be on a local drive | directly |
| openEMS | directly | directly |
| MoM 2.5D | directly | directly |
| Elmer, temperatures | directly | directly |
| Elmer, EM | not possible: the Windows version of Elmer lacks a solver for it. Use setupSim in WSL | directly |

## Example 1: a microstrip line with Palace

In setupSim, choose **File > Examples** and open "Microstrip line, quick start". setupSim makes a copy for you, so you can change everything.

### In setupSim

1. Go to the tab **Create Model** and press **Create** in the step **Mesh**. gmsh shows the mesh; close its window to go on.

   <img src="png/run_palace_created.png" alt="Create Model tab after the mesh was created" width="700">

   "Mesh check passed" and "exit code 0" say that the model is ready. The step **Mesh** has a green tick and says when the mesh was created, and **Start** is now the blue button.

2. Press **Start** in the step **Simulation**. The log shows the output of Palace, and the step and the status line show how far it is. At the end you see a summary:

   <img src="png/guide_linux_finished.png" alt="Create Model tab after the simulation, on Linux" width="700">

3. Press **S-parameters** in the step **Results** to see the result.

The first picture is from Windows, the second from Linux. The steps are the same.

### From the command line

Creating the model in setupSim has also written the script `palace_microstrip_line.py` into the folder of the example. Near its top are two lines about the simulation:

```python
# solve the model after creating its files? True or False
start_simulation = False

# None: gds2sim starts the solver (Palace on Windows: in WSL). Or your own command, which is run in the
# folder of the model, for example 'bash my_queue.sh'
run_command = None
```

Prepare the script:

1. Save a copy under another name, for example `line_cmd.py`. The model gets the name of the script, so this keeps the two apart, and setupSim doesn't write over your changes.
2. In the copy, set `start_simulation = True`.
3. To work without the gmsh windows, also remove the `#` in front of `settings['no_gui'] = True`.

#### On Windows

Open a Command Prompt (cmd). Activate the environment of setupSim, go to the folder of the script, and start it. This is for the default folder of the start script:

```
%USERPROFILE%\venv\gds2sim\Scripts\activate
cd /d C:\designs\palace_microstrip_line
python line_cmd.py
```

You don't have to open WSL: the script starts Palace there. This is what you see, in 34 seconds on a notebook:

```
...
Info    : 7225 nodes 56619 elements
Mesh check passed: no elements with zero volume.
Simulation started in WSL, Ctrl+C stops it. Its log is C:\designs\...\gds2sim_run\log.txt
[gds2sim] Step 1 of 2: Palace
...
[gds2sim] Palace: done after 29 s
[gds2sim] Step 2 of 2: S-parameter files
...
[gds2sim] S-parameter files: done after 0 s
[gds2sim] Run d476e145 finished.
```

#### On Linux

```
source ~/venv/gds2sim/bin/activate
cd ~/designs/palace_microstrip_line
python line_cmd.py
```

The output is the same, except for the place where Palace runs. This is from a server with 16 processes, 8 seconds in all:

```
...
Info    : 7224 nodes 56609 elements
Mesh check passed: no elements with zero volume.
Simulation started on this computer, Ctrl+C stops it. Its log is /home/me/designs/.../gds2sim_run/log.txt
[gds2sim] Step 1 of 2: Palace
...
[gds2sim] Palace: done after 6 s
[gds2sim] Step 2 of 2: S-parameter files
...
[gds2sim] S-parameter files: done after 0 s
[gds2sim] Run cfdacc9b finished.
```

**On a server without a screen** this works too, for example over ssh. To log out while it runs: `nohup python -u line_cmd.py > line_cmd.log 2>&1 &`

#### On both

- **The script waits** until the simulation has ended. Lines that you add after the start can use the results.
- **Ctrl+C** stops the simulation and the script.
- **After an error**, the script stops with a line that starts with `ERROR:` and the exit code 1.

setupSim ignores `start_simulation`: there, the button starts the solver.

## Example 2: the same with openEMS

The example "Microstrip line" for openEMS works the same way. One thing is different: openEMS has no separate mesh step. **Start** in the step **Simulation** creates the model files and then solves them, one port after another. The step shows the port, and the status line below the log the energy that is left. The run of a port ends when the energy has reached its end value, here -40 dB.

<img src="png/run_openems_running.png" alt="openEMS running in setupSim" width="700">

At the end, the log names the S-parameter files:

<img src="png/run_openems_finished.png" alt="openEMS has finished in setupSim" width="700">

**From the command line**, it is the same as in example 1: copy the script `openems_microstrip_line.py`, set `start_simulation = True`, and start it.

```
...
Simulation started on this computer, Ctrl+C stops it. Its log is C:\designs\...\gds2sim_run\log.txt
[gds2sim] Step 1 of 1: openEMS
openEMS: port 1 (1 of 2), ends at -40 dB
...
openEMS: port 2 (2 of 2), ends at -40 dB
...
[gds2sim] openEMS: done after 39 s
[gds2sim] Run b8d1ae8f finished.
```

The output is from Windows, with the engine for the graphics card. On Linux it is the same: the server above needed 54 seconds, with the engine for the processor.

**openEMS doesn't solve the same port twice.** If you start the same model again, the log says "Data for this model already exists, skipping simulation!", and only the S-parameter files are written again.

**MoM 2.5D** has no separate mesh step either: **Start** writes the model file and solves all ports together, in seconds for an inductor. See [MoM 2.5D](mom25d.md).

**Temperatures with Elmer** work the same way: the log then has one step, `[gds2sim] Step 1 of 1: Elmer`. The example "Heat source on a chip" took 8 seconds on both systems.

## Example 3: three temperatures in one script

The resistance of a metal line rises with temperature. The example "Line at three temperatures" has a script that creates the same line at −40, 25 and 125 °C: `line_three_temperatures.py`. Such a loop works for every other parameter too.

Shortened, the script looks like this:

```python
start_simulation = False

TEMPERATURES = [-40, 25, 125]
results = {}                        # temperature: S-parameter file

for temperature in TEMPERATURES:
    ...                             # ports, stackup, layout and settings of this model
    settings['temperature'] = temperature
    simulation_setup.create_palace(simulation_ports.all_active_excitations(), settings)

    if start_simulation:
        model_folder = simulation_setup.run_simulation(settings)
        if model_folder:
            results[temperature] = os.path.join(model_folder, 'output', model_basename, model_basename + '.s2p')

if results:
    ...                             # read the files, print the table
```

`run_simulation()` solves the model that was created last, waits, and returns its folder. It returns `None` when it has not solved anything. This is so for a preview, and in setupSim, which starts the solver after the script has ended. So ask `if model_folder:` before you read results.

### The sweep from the command line

Set `start_simulation = True` in the copy of the example, and start it with `python line_three_temperatures.py`, in the activated environment as in example 1. The three models are created and solved one after another. At the end, the script prints its table:

```
Temperature   |S21| at 100 GHz   R at the lowest frequency
   -40 degC        -0.49 dB             0.890 ohm
    25 degC        -0.58 dB             1.163 ohm
   125 degC        -0.71 dB             1.582 ohm
```

This took about one minute on a server with 16 processes.

### The sweep in setupSim

1. Choose **File > Edit \*.py model in place** and open `line_three_temperatures.py`.
2. Press **Create** in the step **Mesh**. The list **Models (3)** shows the models that the script has created:

   <img src="png/run_sweep_models.png" alt="List of the three models in setupSim" width="700">

3. Tick the models that you want, and press **Start** in the step **Simulation**. They are solved one after another.
4. Press **S-parameters** and tick **Include all models in directory** to compare them:

   <img src="png/run_sweep_results.png" alt="S21 at three temperatures in the Result Viewer" width="750">

The table of the script does not appear here, because setupSim runs the solver after the script.

## Your own start command, for example a queue

By default, gds2sim starts the solver as setupSim does. If your server needs another way, set `run_command` in the script:

```python
start_simulation = True
run_command = 'bash my_queue.sh'
```

The command is run in the folder of the model. The simplest script for it is a Linux script that calls the run script of the model:

```
echo "my queue starts the job"
./run_sim
```

Give the full path if your script is in another folder: `'bash /home/me/my_queue.sh'`.

**The script waits only as long as your command runs.** Many queues take the job and return at once. The results are not there then when the script goes on. Use the option of your queue that waits for the end of the job, for example `sbatch --wait` with Slurm.

In a script of your own, the command is the second argument: `simulation_setup.run_simulation(settings, 'bash my_queue.sh')`.

## Solving a model that is already there

The folder of each model has a script that starts only the solver (for MoM 2.5D it is a command). Use it to solve again, or on another computer after you have copied the folder. The folders are listed [below](#where-the-results-are).

**On Windows**, in the folder of the model:

| Simulator | Type |
|---|---|
| Palace | easiest in setupSim: open the model and press **Start** in the step **Simulation**. Or by hand in WSL, see below |
| openEMS | `.\run_openems.bat` |
| Elmer | `.\run_elmer.bat` |
| MoM 2.5D | `python -m gds2sim.simulators.mom25d.run .` with the environment activated |

**Palace by hand in WSL**: go to the folder of the model there, and start Palace. The drive `C:` is `/mnt/c` in WSL:

```
cd /mnt/c/designs/palace_microstrip_line/palace_model/line_cmd_data
run_palace config.json
```

Then write the S-parameter files on Windows, in the same folder and with the environment activated:

```
python -m gds2sim.scripts.combine_extend_snp
```

If WSL has the command `combine_snp`, for example from gds2palace, `./run_sim` does both steps.

**On Linux**, in the folder of the model:

| Simulator | Type |
|---|---|
| Palace | `./run_sim` |
| openEMS | `./run_openems` |
| Elmer | `./run_elmer` |
| MoM 2.5D | `python -m gds2sim.simulators.mom25d.run .` with the environment activated |

- **On another computer than the one where the model was made**, the last step of `./run_sim` can fail with "combine_snp: command not found". The simulation is done then. Copy the folder back, and write the S-parameter files with the `python` command above.
- **openEMS** solves only ports whose results are missing or old. `--force` solves all of them again.
- **EM models**: with `--combine`, the script only writes the S-parameter files again, from the results that are there, for example `./run_sim --combine`.

## Where the results are

The folders are next to the script. `<name>` is the name of the model, which is also the name of the script.

| Simulator | Folder of the model | Results |
|---|---|---|
| Palace | `palace_model/<name>_data` | S-parameters in `output/<name>/<name>.s2p` |
| Elmer EM | `elmer_model/<name>_data` | S-parameters in this folder |
| Elmer thermal | `elmer_model/<name>_data` | temperatures in `thermal_results_t0001.vtu` |
| openEMS | `output/<name>_data` | S-parameters in `<name>.s2p` |
| MoM 2.5D | `mom25d_model/<name>_data` | S-parameters in `<name>.s2p` |

The number in `.s2p` is the number of ports. Files with `_deembedded` or `_dc` in their name are explained in the [FAQ](FAQ.md#are-the-results-de-embedded). The log of the last run is `gds2sim_run/log.txt` in the folder of the model, also for a run from setupSim.

## When it doesn't work

| Message | What to do |
|---|---|
| `python` starts another Python, or `No module named 'gds2sim'` | The environment is not activated. See step 3 of [From the command line](#from-the-command-line) |
| `ERROR: run_palace was not found in WSL` (or `on this computer`) | Install the solver, see [Installation](installation.md#palace) |
| `ERROR: A run in ... is still going on` | The same model is running already, perhaps from setupSim. Wait, or stop it there with **Stop** |
| `ERROR: The simulation failed` | The reason is in the lines above it, or in `gds2sim_run/log.txt` |
| The script stops at a gmsh window | Close the window, or set `settings['no_gui'] = True` |
| The script creates the model but doesn't solve it | `start_simulation` is still `False`, or the script is from an older version of setupSim. Create the model again to get the new lines |
