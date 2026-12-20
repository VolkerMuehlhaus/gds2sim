# Microstrip line with field output: the surface current on the line at 30 GHz, and the E field over time
#
# The areas of the field output are drawn in the layout, on the layers 301 and 302. Open the *.vtr files in the folder
# of the model with ParaView.
import os, sys, subprocess

from gds2sim.openems import *

# get path for this simulation file
script_path = utilities.get_script_path(__file__)
# use script filename as model basename
model_basename = utilities.get_basename(__file__)
# set and create directory for simulation output
sim_path = utilities.create_sim_path (script_path,model_basename,dirname='output')

# ========================= workflow settings ==========================
# preview model/mesh only, without running solver?
start_simulation = False

# Command to start simulation
run_command = f'"{sys.executable}" -u -m gds2sim.simulators.openems.run .'

# ===================== input files and settings =======================
os.chdir(script_path)     # the layout and the stackup are next to this file
settings={}
# settings['no_gui'] = True   # no viewer window, for unattended runs

# ---- Input files ----
settings['GdsFile'] = 'line_simple_viaport_fielddump.gds'
settings['SubstrateFile'] = 'SG13G2_nosub.xml'
settings['variable_overrides'] = {}
settings['cellname'] = ''
settings['purpose'] = [0]
settings['preprocess_gds'] = False
settings['merge_polygon_size'] = 0.0
settings['fill_factor_correction'] = False

# ---- Frequencies ----
settings['fstart'] = 0.0e9
settings['fstop'] = 110.0e9
settings['numfreq'] = 401

# ---- Mesh ----
settings['unit'] = 1e-06
settings['refined_cellsize'] = 1.0
settings['cells_per_wavelength'] = 20.0

# ---- Simulation boundary ----
settings['margin'] = 50.0
settings['air_around'] = 0.0
settings['Boundaries'] = ['PEC', 'PEC', 'PEC', 'PEC', 'PEC', 'PEC']

# ---- Solver ----
settings['energy_limit'] = -40.0
settings['resonance_estimation'] = False
settings['numThreads'] = 0

# ===================== port definitions =======================
simulation_ports = simulation_setup.all_simulation_ports()
simulation_ports.add_port(simulation_setup.simulation_port(portnumber=1, voltage=1.0, port_Z0=50.0, source_layernum=201, from_layername='Metal1', to_layername='TopMetal2', direction='Z'))
simulation_ports.add_port(simulation_setup.simulation_port(portnumber=2, voltage=1.0, port_Z0=50.0, source_layernum=202, from_layername='Metal1', to_layername='TopMetal2', direction='Z'))

# ======================== field output =========================
# The area is the bounding box of a layer of the layout, the height goes from one layer of the stackup to another one.
# dump_type: 'E', 'H', 'J' (current density) or 'rotH'
field_dumps = simulation_setup.all_field_dumps()
field_dumps.add_frequency_dump(name='Jf', file_type='vtk', dump_type='J', frequency=30e9, source_layernum=301, from_layername='TopMetal2', to_layername='TopMetal2', offset_top=0, offset_bottom=0)
field_dumps.add_time_dump(name='Et', file_type='vtk', dump_type='E', source_layernum=302, from_layername='Metal1', to_layername='TopMetal2', offset_top=10, offset_bottom=0)
settings['field_dumps'] = field_dumps

# ================= read stackup and geometries =================
materials_list, dielectrics_list, metals_list = stackup_reader.read_substrate (settings['SubstrateFile'], variable_overrides=settings['variable_overrides'])
layernumbers = metals_list.getlayernumbers()
layernumbers.extend(simulation_ports.portlayers)
layernumbers.extend(field_dumps.dumplayers)

# read geometries from GDSII
allpolygons = gds_reader.read_gds(settings['GdsFile'], 
	layernumbers,
	cellname=settings['cellname'], 
	purposelist=settings['purpose'], 
	metals_list=metals_list, 
	preprocess=settings['preprocess_gds'], 
	merge_polygon_size=settings['merge_polygon_size'],
	gds_boundary_layers=dielectrics_list.get_boundary_layers(),
	mirror=False, 
	offset_x=0, offset_y=0,
	layernumber_offset=0)


settings['simulation_ports'] = simulation_ports
settings['materials_list'] = materials_list
settings['dielectrics_list'] = dielectrics_list
settings['metals_list'] = metals_list
settings['layernumbers'] = layernumbers
settings['allpolygons'] = allpolygons
settings['sim_path'] = sim_path
settings['model_basename'] = model_basename

# list of ports that are excited (set voltage to zero in port excitation to skip an excitation!)
excite_ports = simulation_ports.all_active_excitations()
config_name, data_dir = simulation_setup.create_openems (excite_ports, settings)

# run after creating mesh and openEMS model files 
if start_simulation:
  try:
      os.chdir(sim_path)
      subprocess.run(run_command, shell=True)
  except:
      print(f'Unable to run openEMS using command ',run_command)
