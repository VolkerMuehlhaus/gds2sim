"""The old name gds2openEMS for the openEMS part of gds2sim: existing model scripts run with gds2sim, unchanged.

Every module is the one of gds2sim, not a copy: gds2openEMS.util_meshlines is the module that OLD_NAMES names. This
holds for "from gds2openEMS import *", "import gds2openEMS.util_..." and "python -m gds2openEMS.convert2settings".
A module that is not in OLD_NAMES is the one with the same name in gds2sim.simulators.openems.
"""

import importlib
import importlib.abc
import importlib.machinery
import importlib.util
import sys

import gds2sim

__version__ = "0.10.0+gds2sim"      # the gds2openEMS version that this stands for

_HOME = "simulators.openems"
# name in gds2openEMS: module of gds2sim, where it is not gds2sim.simulators.openems.<the same name>
OLD_NAMES = {
    "util_stackup_reader": "util_stackup_reader",       # the reader for all simulators, which forwards to simstackup
    "util_meshlines": "mesh.grid.meshlines",
}
_SHORT_NAMES = {"stackup_reader": "util_stackup_reader", "gds_reader": "util_gds_reader", "utilities": "util_utilities",
                "simulation_setup": "util_simulation_setup"}

# the names that "from gds2openEMS import *" gives
__all__ = ["stackup_reader", "gds_reader", "utilities", "simulation_setup", "util_meshlines"]


def _real_name(name):
    """gds2openEMS.x.y: the name of the same module in gds2sim"""
    first, _, rest = name[len("gds2openEMS."):].partition(".")
    first = _SHORT_NAMES.get(first, first)
    return "gds2sim." + OLD_NAMES.get(first, _HOME + "." + first) + ("." + rest if rest else "")


class _SameModule(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """Answers the import of gds2openEMS.x with the module of gds2sim."""

    def find_spec(self, name, path=None, target=None):
        if not name.startswith("gds2openEMS."):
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
        # it has run already, under its name in gds2sim; the import system has just put the spec of gds2openEMS.x into it
        module.__spec__ = sys.modules[module.__name__].__spec__.loader_state

    def get_code(self, name):      # for python -m gds2openEMS.x
        real = importlib.util.find_spec(name).loader_state
        return real.loader.get_code(real.name)


sys.meta_path.insert(0, _SameModule())


def __getattr__(name):
    if name.startswith("__"):
        raise AttributeError(name)
    try:
        module = importlib.import_module(_real_name("gds2openEMS." + name))
    except ModuleNotFoundError:
        raise AttributeError(f"module 'gds2openEMS' has no attribute {name!r}") from None
    globals()[name] = module
    return module


def __dir__():
    return sorted(set(globals()) | set(__all__))
