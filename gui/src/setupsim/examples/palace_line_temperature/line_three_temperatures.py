# A TopMetal2 line over a Metal1 ground plane, at -40, 25 and 125 degC: one Palace model per temperature.
#
# The stackup gives the metals temperature coefficients (TC1, TNom, TMin, TMax). settings['temperature'] is the
# temperature of the model in degC: each metal gets its conductivity at that temperature,
#     sigma(T) = sigma(TNom) / (1 + TC1 * (T - TNom))
# Without settings['temperature'], the conductivities of the stackup are used as they are.
#
# The same model as palace_line_temperature.simcfg in this folder, which setupSim opens for one temperature.
#
#     python line_three_temperatures.py           (needs gds2sim)
#
# With start_simulation = True, the script also solves the models one after another, and then lists loss and
# resistance.
#
# The models are written to palace_model/line_three_temperatures_m40C, ..._25C and ..._125C next to this script.

import os

from gds2sim.palace import *

# solve the models after creating them? True or False
start_simulation = False

TEMPERATURES = [-40, 25, 125]       # degC, within -40 to 125 degC, the range of the coefficients
results = {}                        # temperature: S-parameter file

script_path = utilities.get_script_path(__file__)
os.chdir(script_path)

for temperature in TEMPERATURES:
    simulation_ports = simulation_setup.all_simulation_ports()
    simulation_ports.add_port(simulation_setup.simulation_port(
        portnumber=1, voltage=1.0, port_Z0=50.0, source_layernum=201, from_layername='Metal1',
        to_layername='TopMetal2', direction='Z'))
    simulation_ports.add_port(simulation_setup.simulation_port(
        portnumber=2, voltage=1.0, port_Z0=50.0, source_layernum=202, from_layername='Metal1',
        to_layername='TopMetal2', direction='Z'))

    # model setup changes these lists: read them again for each model
    materials_list, dielectrics_list, metals_list = stackup_reader.read_substrate('SG13G2_FEM_FDTD_300um.xml')
    layernumbers = metals_list.getlayernumbers() + simulation_ports.portlayers
    allpolygons = gds_reader.read_gds('line_simple_viaport.gds', layernumbers, purposelist=[0], metals_list=metals_list,
                                      gds_boundary_layers=dielectrics_list.get_boundary_layers())

    model_basename = utilities.get_basename(__file__) + f"_{temperature}C".replace("-", "m")
    settings = {}
    settings['no_gui'] = True               # no gmsh window: three models in a row
    settings['temperature'] = temperature   # degC

    settings['fstart'] = 0.0e9              # 0 is replaced by a low frequency: the DC resistance in the README
    settings['fstop'] = 100.0e9
    settings['fstep'] = 2.5e9

    settings['unit'] = 1e-6
    settings['refined_cellsize'] = 5.0
    settings['cells_per_wavelength'] = 10.0
    settings['meshsize_max'] = 70.0
    settings['order'] = 2
    settings['conductor_model'] = 'surface'
    settings['boundary'] = ['ABC'] * 6
    settings['margin'] = 50.0
    settings['air_around'] = 50.0

    settings['simulation_ports'] = simulation_ports
    settings['materials_list'] = materials_list
    settings['dielectrics_list'] = dielectrics_list
    settings['metals_list'] = metals_list
    settings['layernumbers'] = layernumbers
    settings['allpolygons'] = allpolygons
    settings['model_basename'] = model_basename
    settings['sim_path'] = utilities.create_sim_path(script_path, model_basename)

    simulation_setup.create_palace(simulation_ports.all_active_excitations(), settings)
    utilities.create_run_script(settings['sim_path'])

    if start_simulation:
        # waits until this model is solved. None when setupSim runs the script: it starts the solver itself, later
        model_folder = simulation_setup.run_simulation(settings)
        if model_folder:
            results[temperature] = os.path.join(model_folder, 'output', model_basename, model_basename + '.s2p')

if results:
    import numpy as np
    import skrf

    print('\nTemperature   |S21| at 100 GHz   R at the lowest frequency')
    for temperature, filename in results.items():
        s21 = skrf.Network(filename).s[:, 1, 0]
        resistance = (100 * (1 - s21[0]) / s21[0]).real
        print(f'{temperature:6d} degC {20 * np.log10(abs(s21[-1])):12.2f} dB {resistance:17.3f} ohm')
