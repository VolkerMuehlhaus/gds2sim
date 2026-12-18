"""A small model for the tests: a TopMetal2 line over a Metal1 plane."""
from gds2sim import util_stackup_reader as stackup_reader
from gds2sim.scripting import util_simulation_setup as simulation_setup
from gds2sim.core import utilities
from gds2sim.core.layout.gds_reader import all_polygons_list

TM2, M1 = 134, 8


def inputs(tmp_path, thermal=False, **settings):
    """The settings dictionary of the line, with layout and stackup: a via port at each end, or (thermal) a heat source
    on the line and a fixed temperature at the plane. Preview only, no meshing, unless the settings say so."""
    materials, dielectrics, metals = stackup_reader.read_substrate(utilities.get_stackup_path("SG13G2_FEM_200um.xml"))
    polygons = all_polygons_list()
    polygons.add_rectangle(0, -10, 200, 10, TM2)
    polygons.add_rectangle(-20, -40, 220, 40, M1)
    given = dict(unit=1e-6, margin=50, refined_cellsize=5, meshsize_max=70, no_gui=True, preview_only=True)
    if thermal:
        polygons.add_rectangle(90, -5, 110, 5, 201)
        polygons.add_rectangle(-20, -40, 220, 40, 202)
        objects = simulation_setup.all_thermal_objects()
        objects.add_heatsource(simulation_setup.heatsource(power=0.1, source_layernum=201, target_layername="TopMetal2"))
        objects.add_consttemp(simulation_setup.constanttemp(temp=300, source_layernum=202, target_layername="Metal1"))
        given.update(thermal_objects=objects)
    else:
        polygons.add_rectangle(0, -10, 0, 10, 201)
        polygons.add_rectangle(200, -10, 200, 10, 202)
        ports = simulation_setup.all_simulation_ports()
        for n in (1, 2):
            ports.add_port(simulation_setup.simulation_port(portnumber=n, voltage=1, port_Z0=50, source_layernum=200 + n,
                                                            from_layername="Metal1", to_layername="TopMetal2", direction="z"))
        given.update(air_around=50, fpoint=[10e9], simulation_ports=ports)
    sim_path = utilities.create_sim_path(str(tmp_path), "line", dirname="palace_model")
    return dict({**given, **settings}, materials_list=materials, dielectrics_list=dielectrics, metals_list=metals,
                allpolygons=polygons, sim_path=sim_path, model_basename="line")


def create(tmp_path, creator="create_palace", **settings):
    """The line built by a function of model scripts, as the model folder."""
    given = inputs(tmp_path, **settings)
    getattr(simulation_setup, creator)(given["simulation_ports"].all_active_excitations(), given)
    return given["sim_path"]
