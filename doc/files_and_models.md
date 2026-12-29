# Which file is which

For users of setupSim: what a settings file and a model script are, which program writes and opens them, how a new export from the layout tool arrives, and what doesn't fit together with setupEM.

- **A settings file (`.simcfg`, `.tsimcfg`) is a model.** You open it, change it and save it. The KLayout plug-in writes one next to the layout. For a model without one, setupSim makes it when you create the model.
- **The model script (`.py`) is the result.** Create Model writes it from the settings file. It is the model only if you open the script itself, to edit it.

| File | Written by | Opened by | At a new export from the layout tool |
|---|---|---|---|
| `.simcfg` (EM) | KLayout plug-in, EMStudio, setupEM, setupSim | setupEM, setupSim | gets the new ports, and keeps your other settings |
| `.tsimcfg` (thermal) | KLayout plug-in, setupThermal, setupSim | setupThermal, setupSim | gets the new heat sources, and keeps powers, fixed temperatures and other settings |
| `.py` | Create Model, or you | setupSim, and setupEM if it is a script for gds2palace | is not changed. Create Model writes it again |

## From KLayout to a model

1. Export from KLayout, and open the `.simcfg` file in setupSim. For a thermal model it is the `.tsimcfg` file.
2. Set frequencies, mesh and so on. Create Model saves the settings file and writes the script.
3. After a change of the layout, export again. KLayout writes the new ports into the same settings file and keeps your other settings. If the file is open in setupSim, a bar at the top offers the new ports.

## Several models of one layout

For example a coarse and a fine mesh, or Palace and openEMS: give the model another name on the Create Model tab, or use File > Save Config under a new name. This makes a new settings file, with its own script and results. The first model stays as it is. You can also copy the settings file in the file manager: setupSim gives the copy a model name of its own.

- The menu **Models** lists the models in the folder with their simulators, and changes between them.
- A new export from KLayout changes only the settings file that has the name of the layout file. When you open another model of the same layout, a bar at the top says that the ports differ, and takes them over with a click. Its stackup, simulator and all other settings stay.

## If you changed a script by hand

The settings file doesn't know what you changed. When you open it, a bar says that the script was changed, with a button that opens the script in its place. Create Model asks before it writes the script again, and keeps a copy of yours. While you edit the script in setupSim, Save writes your settings and ports into both files.

## What doesn't fit together

- setupEM, EMStudio and gds2palace_mcp can't run the model scripts of setupSim: these scripts need gds2sim.
- setupEM up to version 0.27.0 opens the `.simcfg` file of an openEMS model as a Palace model, with the stackup for openEMS. Later versions refuse it.
- **setupEM can't open a model with a port on two layers** (the same port number twice, for example a GSG pad): it keeps only one part of each port, without a message. Open such a `.simcfg` file only in setupSim.
- setupEM and setupSim write the same file names. Don't use both in one folder for the same model: the one that writes last wins.

## More

- The steps for a second model, with the results side by side: [Several models of one layout](users_guide.md#several-models-of-one-layout) in the user's guide
- Every entry of the menus: [File menu](setupsim_reference.md#file-menu) and [Models menu](setupsim_reference.md#models-menu) in the reference
- For programs that write or read these files: [Settings files and model scripts](FOR_OTHER_TOOLS.md#settings-files-and-model-scripts)
