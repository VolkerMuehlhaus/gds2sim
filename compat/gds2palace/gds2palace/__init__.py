"""The old name gds2palace for gds2sim: existing model scripts and programs run with gds2sim, unchanged.

Every module is the one of gds2sim, not a copy: gds2palace.util_gds_reader is gds2sim.util_gds_reader. This holds for
"from gds2palace import *", "import gds2palace.util_..." and "python -m gds2palace.scripts.check_palace".
"""

import importlib
import importlib.abc
import importlib.machinery
import importlib.util
import sys

import gds2sim

__version__ = "0.17.0+gds2sim"      # the gds2palace version that this stands for
__all__ = gds2sim.__all__
__path__ = gds2sim.__path__         # programs that look at the files of gds2palace find those of gds2sim
__file__ = gds2sim.__file__
__spec__.submodule_search_locations = list(gds2sim.__path__)


class _SameModule(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """Answers the import of gds2palace.x with the module gds2sim.x."""

    def find_spec(self, name, path=None, target=None):
        if not name.startswith("gds2palace."):
            return None
        real = importlib.util.find_spec("gds2sim" + name[len("gds2palace"):])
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
    return getattr(gds2sim, name)


def __dir__():
    return dir(gds2sim)
