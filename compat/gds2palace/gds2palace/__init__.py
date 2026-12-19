"""The old name gds2palace for gds2sim: existing model scripts and programs run with gds2sim, unchanged.

Every module is the one of gds2sim, not a copy: gds2palace.util_gds_reader is gds2sim.core.layout.gds_reader. This
holds for "from gds2palace import *", "import gds2palace.util_..." and "python -m gds2palace.scripts.check_palace".
OLD_NAMES has the names that gds2palace had for the modules of gds2sim.
"""

import importlib
import importlib.abc
import importlib.machinery
import importlib.util
import sys

import gds2sim

__version__ = "0.17.1+gds2sim"      # the gds2palace version that this stands for

# name in gds2palace: module of gds2sim
OLD_NAMES = {
    "util_stackup_reader": "util_stackup_reader",
    "util_gds_reader": "core.layout.gds_reader",
    "util_utilities": "core.utilities",
    "util_calibration": "mesh.gmsh.port_walls",
    "util_simulation_setup": "scripting.util_simulation_setup",
    "util_elmer": "simulators.elmer_files",
    "util_mesh_repair": "mesh.gmsh.repair",
    "util_thermal_map": "core.thermal.map",
    "util_thermal_devices": "core.thermal.devices",
}
_SHORT_NAMES = {"stackup_reader": "util_stackup_reader", "gds_reader": "util_gds_reader", "utilities": "util_utilities",
                "calibration": "util_calibration", "simulation_setup": "util_simulation_setup"}
OLD_NAMES.update({short: OLD_NAMES[name] for short, name in _SHORT_NAMES.items()})

# the names that "from gds2palace import *" gives, in the order that loads gmsh last
__all__ = ["stackup_reader", "gds_reader", "utilities", "calibration", "simulation_setup", "util_calibration", "util_elmer",
           "util_gds_reader", "util_simulation_setup", "util_stackup_reader", "util_utilities"]
__path__ = gds2sim.__path__         # programs that look at the folders of gds2palace find those of gds2sim
__spec__.submodule_search_locations = list(gds2sim.__path__)
# __file__ stays this file. Programs look for settings['name'] in the files next to it: settings_read.py has them


def _real_name(name):
    """gds2palace.x.y: the name of the same module in gds2sim"""
    first, _, rest = name[len("gds2palace."):].partition(".")
    return "gds2sim." + OLD_NAMES.get(first, first) + ("." + rest if rest else "")


class _SameModule(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """Answers the import of gds2palace.x with the module gds2sim.x."""

    def find_spec(self, name, path=None, target=None):
        if not name.startswith("gds2palace."):
            return None
        try:
            real = importlib.util.find_spec(_real_name(name))
        except ModuleNotFoundError:     # a module in a folder that doesn't exist
            real = None
        if real is None:
            return None
        spec = importlib.machinery.ModuleSpec(name, self, origin=real.origin, loader_state=real,
                                              is_package=real.submodule_search_locations is not None)
        if real.submodule_search_locations is not None:
            spec.submodule_search_locations = real.submodule_search_locations
        return spec

    def create_module(self, spec):
        module = importlib.import_module(spec.loader_state.name)
        spec.loader_state = module.__spec__
        return module

    def exec_module(self, module):
        # it has run already, as gds2sim.x; the import system has just put the spec of gds2palace.x into it
        module.__spec__ = sys.modules[module.__name__].__spec__.loader_state

    def get_code(self, name):      # for python -m gds2palace.x
        real = importlib.util.find_spec(name).loader_state
        return real.loader.get_code(real.name)


sys.meta_path.insert(0, _SameModule())


def __getattr__(name):
    if name in OLD_NAMES:
        module = importlib.import_module("gds2sim." + OLD_NAMES[name])
        globals()[name] = module
        return module
    return getattr(gds2sim, name)


def __dir__():
    return sorted(set(dir(gds2sim)) | set(__all__))
