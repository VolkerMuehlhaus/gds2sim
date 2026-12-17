"""A small model for the tests: a TopMetal2 line over a Metal1 plane."""
from gds2sim import simulation_setup, stackup_reader, utilities
from gds2sim.util_gds_reader import all_polygons_list

TM2, M1 = 134, 8


def create(tmp_path, creator="create_palace", **settings):
    """The line with a via port at each end, as the model folder; preview only, no meshing."""
    materials, dielectrics, metals = stackup_reader.read_substrate(utilities.get_stackup_path("SG13G2_FEM_200um.xml"))
    polygons = all_polygons_list()
    polygons.add_rectangle(0, -10, 200, 10, TM2)
    polygons.add_rectangle(-20, -40, 220, 40, M1)
    polygons.add_rectangle(0, -10, 0, 10, 201)
    polygons.add_rectangle(200, -10, 200, 10, 202)
    ports = simulation_setup.all_simulation_ports()
    for n in (1, 2):
        ports.add_port(simulation_setup.simulation_port(portnumber=n, voltage=1, port_Z0=50, source_layernum=200 + n,
                                                        from_layername="Metal1", to_layername="TopMetal2", direction="z"))
    sim_path = utilities.create_sim_path(str(tmp_path), "line", dirname="palace_model")
    settings = {**dict(unit=1e-6, margin=50, air_around=50, fpoint=[10e9], refined_cellsize=5, meshsize_max=70,
                       no_gui=True, preview_only=True), **settings}
    getattr(simulation_setup, creator)(ports.all_active_excitations(), dict(
        settings, simulation_ports=ports, materials_list=materials, dielectrics_list=dielectrics, metals_list=metals,
        allpolygons=polygons, sim_path=sim_path, model_basename="line"))
    return sim_path
