########################################################################
#
# Copyright 2025-2026 Volker Muehlhaus and IHP PDK Authors
#
# Licensed under the GNU General Public License, Version 3.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#    https://www.gnu.org/licenses/gpl-3.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
########################################################################

"""Palace's config.json, written from the groups of the gmsh model.
"""

from ...mesh.gmsh.build import (PEC_VIA_EQUIVALENT_CONDUCTIVITY, _is_pec_material, _material_from_layer_or_dielectric_name,
                                 port_number_from_group)


def palace_config (model, groups, data_dir, excite_ports, port_information=None):
    """Palace's config.json: the solver settings, and the materials and boundary conditions of the physical groups.

    Args:
        model (Model)
        groups (Groups)
        data_dir (str): folder for Palace's results
        excite_ports (list): groups of ports that are excited
        port_information (dict, optional): from add_ports(), for the direction of each element of a port

    Returns:
        dict: content of config.json
    """
    settings, unit, frequencies = model.settings, model.unit, model.frequencies
    materials_list, dielectrics_list, metals_list = model.materials_list, model.dielectrics_list, model.metals_list

    # AdaptiveTol value enables adaptive frequency sweep, 0 means regular sweep (not adaptive)
    AdaptiveTol = 2e-2 if settings['adaptive_sweep'] else 0
    adaptive_mesh_iterations = settings['adaptive_mesh_iterations']
    adaptive_mesh_conformal = settings['adaptive_mesh_conformal']  # False = Palace's default nonconformal (hanging-node) AMR
    amr_tol = settings['amr_tol']  # AMR goal: relative error tolerance
    amr_max_dof = settings['amr_max_dof']  # AMR maximum number of unknowns
    save_adaptive_mesh = settings['save_adaptive_mesh']

    # Palace linear solver. ComplexCoarseSolve=True factorizes the full complex system
    # for the coarse (sparse direct) solve instead of only its real part: the real-part-only
    # preconditioner ignores absorbing boundaries, port resistances and losses, and GMRES then
    # needs more and more iterations as radiation/leakage grows with frequency (see
    # test_data/maxits_repro/analysis). It can also fail at a single low frequency (GF180
    # inductor at 2.4 GHz, test_data/complex_coarse_solve), so it's on for every model.
    # Costs 1.0-1.6x peak RAM at order 2 and 1.5-1.9x at order 1, model dependent.
    complex_coarse_solve = bool(settings['complex_coarse_solve'])
    solver_maxits = settings['solver_maxits']  # GMRES iteration limit
    solver_tol = settings['solver_tol']        # GMRES relative residual tolerance

    # --------- config header ----------------
    config_data = {}    # data structure to hold the config file data
 
    problem =  {
            "Type": "Driven",
            "Verbose": 2,
            "Output": data_dir
        }
    config_data['Problem'] = problem

    # refinement value controls adaptive mesh refinement
    # always write this control block, even when 0 iterations specified, because user can then edit json himself
    #
    # Investigated (not implemented): an HFSS-style two-stage AMR, where a first Palace run
    # meshes cheaply at only 1-2 frequencies (SaveAdaptMesh: true) and a second run loads that
    # adapted mesh (config["Model"]["Mesh"] pointed at the .mesh file, MaxIts: 0) for one
    # full-band sweep on the fixed mesh, instead of paying for the full sweep on every AMR pass.
    # The mesh hand-off mechanism works (Palace accepts SaveAdaptMesh's MFEM-native .mesh file
    # directly as Model.Mesh input, and reproduces matching S-parameters), but on a real test
    # case (2-port inductor, ~250k unknowns after 2 AMR passes) the two-stage total was SLOWER
    # than the existing single-stage flow (152s vs 124s) - because AdaptiveTol's PROM-based
    # adaptive frequency sweep already keeps "full sweep every AMR pass" cheap (only ~15-20
    # full-order solves get interpolated across the whole band, not one solve per sample), and a
    # fresh second Palace invocation pays its own fixed overhead (mesh preprocessing, operator
    # construction, preconditioner setup, a final error-estimate pass) that ate up the savings
    # from the cheaper AMR stage. Not worth the added complexity unless a future, much larger
    # model shows the fixed per-invocation overhead becoming a small fraction of total time.
    Refinement = {
        "UniformLevels": 0,
        "Tol": amr_tol,
        "MaxIts": adaptive_mesh_iterations,
        "MaxSize": amr_max_dof,
        "Nonconformal": not adaptive_mesh_conformal,
        "UpdateFraction": 0.7,
        "SaveAdaptMesh": save_adaptive_mesh
    }

    config_data['Model'] =  {
            "Mesh": model.model_basename + '.msh',
            "L0": unit,
            "Refinement": Refinement
        }

    # user defined sweep
    sweep = []
    
    if (frequencies.start is not None) and (frequencies.stop is not None):
        linear = {
                "Type": "Linear",
                "MinFreq": frequencies.start/1e9,
                "MaxFreq": frequencies.stop/1e9,
                "FreqStep": frequencies.step/1e9,
                "SaveStep": 0                        
            }

        sweep.append(linear)    
    
    # add frequencies.points, this might have the value that replaces user input 0 GHz
    if len(frequencies.points) > 0:
        # Discrete frequencies list values for Palace must be in GHz, divide by 1e9
        f_discrete_list_GHz = [f / 1e9 for f in frequencies.points]
        discrete = {
                    "Type": "Point",
                    "Freq": f_discrete_list_GHz,
                    "SaveStep": 0,
        }

        sweep.append(discrete)


    # add frequencies.dump for frequencies where we request dump file at every sample
    if len(frequencies.dump) > 0:
        # Discrete frequencies list values for Palace must be in GHz, divide by 1e9
        f_dump_list_GHz = [f / 1e9 for f in frequencies.dump]
        dump = {
                    "Type": "Point",
                    "Freq": f_dump_list_GHz,
                    "SaveStep": 1,
        }

        sweep.append(dump)


    allsamples = {
                  "Samples":sweep,
                  "AdaptiveTol": AdaptiveTol
                  }



    solver = {
            "Linear": {
                "Type": "Default",
                "KSPType": "GMRES",
                "Tol": solver_tol,
                "MaxIts": solver_maxits,
                "ComplexCoarseSolve": complex_coarse_solve
            },
            "Order": settings['order'],
            "Device": "CPU"
            }

    # Without adaptive mesh refinement, the error estimate after each field solution is only reported
    # (error-indicators.csv); with Palace's default tolerance of 1e-6 it took 22..52 % of the run time
    # in tests. With 1e-2 it takes a tenth of that, the reported value changes by about 2 % and the
    # S-parameters not at all. With refinement the estimate steers the mesh: Palace's default is kept.
    if adaptive_mesh_iterations == 0:
        solver["Linear"]["EstimatorTol"] = 1e-2

    solver['Driven'] = allsamples
    print(f"Palace linear solver: ComplexCoarseSolve={complex_coarse_solve}, MaxIts={solver_maxits}, Tol={solver_tol:g}")


    config_data['Solver'] = solver


    # DOMAINS

    Palace_materials = []

    for group in groups.volumes:
        # groups can be from via layer, filled/solid metal volume, or dielectric stackup

        layername, groupname, grouptag = group.layername, group.name, group.tag
        metal = metals_list.getbylayername(layername)

        if metal is not None and _is_pec_material(metal.material):
            # PEC via or filled/solid metal: Palace has no ideal-conductor volume, approximate
            # with a fixed very high but finite conductivity domain instead
            print(f'Layer "{metal.name}" uses the reserved "PEC" material - approximated as a '
                  f'{PEC_VIA_EQUIVALENT_CONDUCTIVITY:.0e} S/m conductivity domain, since Palace '
                  f'has no ideal-conductor volume.')
            Palace_material = {}
            Palace_material['Attributes'] = [grouptag]
            Palace_material['Permittivity'] = 1.0
            if metal.is_via:
                # anisotropic conductivity so that merged via array don't carry (much) xy current
                xy_sigma = PEC_VIA_EQUIVALENT_CONDUCTIVITY/10
                Palace_material['Conductivity'] = [xy_sigma, xy_sigma, PEC_VIA_EQUIVALENT_CONDUCTIVITY]
            else:
                Palace_material['Conductivity'] = PEC_VIA_EQUIVALENT_CONDUCTIVITY
            Palace_materials.append(Palace_material)
            continue

        material = _material_from_layer_or_dielectric_name(layername, metals_list, materials_list, dielectrics_list)

        if material is not None:
            Palace_material = {}
            Palace_material['Attributes'] = [grouptag]
            Palace_material['Permittivity'] = material.eps

            if metal is not None and not metal.is_dielectric:
                if metal.is_via:
                    # anisotropic conductivity so that merged via array don't carry (much) xy current,
                    # scaled by the fill factor of merged via arrays (1.0 unless fill_factor_correction)
                    sigma_eff = material.sigma * group.fill_factor
                    xy_sigma = sigma_eff/10
                    Palace_material['Conductivity']=[xy_sigma, xy_sigma, sigma_eff]
                else:    
                    Palace_material['Conductivity']=material.sigma
            else:
                # dielectric of the stack or drawn layer with Type="dielectric"
                if material.tand > 0:
                    # regular dielectric: loss tangent only (was lost in the mesh redesign, 94985ac)
                    Palace_material['LossTan']=material.tand
                else:
                    # not a metal, but we also have conductivity in stackup substrate
                    Palace_material['Conductivity']=material.sigma

            Palace_materials.append(Palace_material)
        else:    
            # nothing found in XML stackup materials
            if layername == 'airbox':
                Palace_material = {}
                Palace_material['Attributes'] = [grouptag]
                Palace_material['Permittivity'] = 1.0
                Palace_materials.append(Palace_material)
            else:
                # this should not happen!
                print(f'No material found for this volume: {layername} {groupname}')



    postprocessing =  {
                "Energy": [],
                "Probe": []
            }

    domains={}
    domains['Materials']=Palace_materials
    domains['Postprocessing']=postprocessing
    config_data['Domains'] = domains


    # CONDUCTORS

    boundaries = {}
    Palace_conductors = []
    Palace_impedances = []
    Palace_PEC_layer_grouptags = []

    for group in groups.surfaces:
        # groups can be from surface of metal conductor
        layername, groupname, grouptag = group.layername, group.name, group.tag

        metal = metals_list.getbylayername(layername)

        if metal is not None and _is_pec_material(metal.material):
            if metal.is_metal or metal.is_sheet:
                # ideal conductor: goes into the Boundaries.PEC group instead of
                # Conductivity/Impedance - merged in below with the airbox PEC faces
                Palace_PEC_layer_grouptags.append(grouptag)
            # metal.is_via: no boundary needed
            continue

        material = _material_from_layer_or_dielectric_name(layername, metals_list, materials_list, dielectrics_list)

        if material is not None:

            if metal is not None:

                if metal.is_metal:
                    # regular metal
                    Palace_conductor = {}
                    Palace_conductor['Attributes'] = [grouptag]

                    # regular conductor
                    Palace_conductor['Conductivity'] = material.sigma
                    Palace_conductor['Thickness'] = metal.thickness
                    if group.one_face:
                        Palace_conductor['External'] = True
                    Palace_conductors.append(Palace_conductor)

                elif metal.is_sheet:
                    # sheet metal for resistors etc
                    Palace_impedance = {}
                    Palace_impedance['Attributes'] = [grouptag]
                    Palace_impedance['Rs'] = material.Rs
                    Palace_impedances.append(Palace_impedance) # append to global list
                else:
                    # we should never get here
                    print(f'Invalid surface found, layer {metal}, physical group {grouptag}')
        else:    
            # this should not happen!
            print(f'No material found for this conductor: {layername} {groupname}')




    # PORTS
    Palace_lumpedports = []

    # the physical groups of one port: one for a single shape, one per element for several shapes on its layer
    port_groups = {}
    element_direction = {}      # group tag: direction of its element (a port on several layers has more than one)
    directions = {(record['portnumber'], record.get('element', 1)): record['direction']
                  for record in (port_information or {}).get('ports', [])}
    for group in groups.ports:
        number = port_number_from_group(group.name)
        port_groups.setdefault(number, []).append(group.tag)
        element = int(group.name.split('_')[1]) if '_' in group.name else 1
        if (number, element) in directions:
            element_direction[group.tag] = directions[(number, element)]

    for portnum, grouptags in port_groups.items():
        Palace_lumpedport = {}
        port = model.simulation_ports.get_port_by_number(portnum)

        # find in which excitation group the port is, defaults to boolean false
        excite_group = False
        for excited_ports in excite_ports:
            if portnum in excited_ports:
                excite_group = portnum

        Palace_lumpedport['Index'] = portnum
        Palace_lumpedport['R'] = port.port_Z0
        if len(grouptags) == 1:
            Palace_lumpedport['Direction'] = port.direction.upper()
            Palace_lumpedport['Excitation'] = excite_group
            Palace_lumpedport['Attributes']=[grouptags[0]]
        else:
            # multielement lumped port: the elements add in parallel, the port impedance stays R
            # (Palace gives each of the n elements n*R)
            Palace_lumpedport['Excitation'] = excite_group
            Palace_lumpedport['Elements'] = [{'Attributes': [tag],
                                              'Direction': element_direction.get(tag, port.direction).upper()}
                                             for tag in grouptags]
        Palace_lumpedports.append(Palace_lumpedport)

    # config file entry for absorbing simulation boundary (we have no real PML yet, use 2nd order absorbing)
    Palace_absorbing_boundaries = {}
    Palace_absorbing_boundaries['Attributes']=[groups.outer_boundary['absorbing'].tag] # absorbing simulation_boundary
    Palace_absorbing_boundaries['Order']=2 

    # config file entry for PEC simulation boundary - merges the outer airbox PEC faces
    # with any conductor/sheet layer surfaces that used the reserved "PEC" material
    # (Palace's "Attributes" is just a list of mesh attribute IDs sharing this one
    # boundary type, so per-layer physical groups don't need to be merged at the gmsh level)
    Palace_PEC_boundaries = {}
    Palace_PEC_boundaries['Attributes']=[groups.outer_boundary['PEC'].tag] + Palace_PEC_layer_grouptags # PEC simulation_boundary

    # config file entry for PEC simulation boundary
    Palace_PMC_boundaries = {}
    Palace_PMC_boundaries['Attributes']=[groups.outer_boundary['PMC'].tag] # PMC simulation_boundary


    boundaries['Conductivity']= Palace_conductors
    boundaries['LumpedPort'] = Palace_lumpedports
    if len(Palace_impedances) > 0:
        boundaries['Impedance']   = Palace_impedances
    if len(groups.outer_boundary['absorbing'].entities) > 0:
        boundaries['Absorbing']   = Palace_absorbing_boundaries
    if len(groups.outer_boundary['PEC'].entities) > 0 or len(Palace_PEC_layer_grouptags) > 0:
        boundaries['PEC']   = Palace_PEC_boundaries
    if len(groups.outer_boundary['PMC'].entities) > 0:
        boundaries['PMC']   = Palace_PMC_boundaries


    config_data['Boundaries'] = boundaries

    return config_data
