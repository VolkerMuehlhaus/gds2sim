########################################################################
#
# Copyright 2025 Volker Muehlhaus and IHP PDK Authors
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

"""The old package names gds2palace and gds2openEMS, for model scripts and programs made for these packages.

Every module is the one of gds2sim, not a copy: gds2palace.util_gds_reader is gds2sim.core.layout.gds_reader. This
holds for "from gds2palace import *", "import gds2palace.util_..." and "python -m gds2palace.scripts.check_palace".

PACKAGES says where the modules of each package are now. Two ways to use it:

  - redirect(): from now on, this Python process takes gds2sim for both names, whatever is installed under them.
    setupSim does this in the processes that run a model script.
  - The packages in compat/ have the old names and call fill(). They are for an environment that should run old
    scripts outside setupSim, or today's setupEM and MCP server.
"""

import importlib
import importlib.abc
import importlib.machinery
import importlib.util
import os
import sys
import types

import gds2sim


class OldPackage:
    """One old package.

    version: the version of it that gds2sim includes
    home: the folder of gds2sim with the modules that kept their name, "" for gds2sim itself
    modules: name in the old package -> module of gds2sim, where it is another one
    short: short name -> name of the module in the old package (gds_reader: util_gds_reader)
    star: the names that "from <package> import *" gives
    """

    def __init__(self, name, version, home, modules, short, star):
        self.name, self.version, self.home, self.star = name, version, home, star
        prefix = home + "." if home else ""
        self.modules = dict(modules)
        self.modules.update({key: self.modules.get(module, prefix + module) for key, module in short.items()})
        self.folder = os.path.join(os.path.dirname(os.path.abspath(gds2sim.__file__)), *filter(None, home.split(".")))

    def real_name(self, name):
        """<package>.x.y: the name of the same module in gds2sim"""
        first, _, rest = name[len(self.name) + 1:].partition(".")
        first = self.modules.get(first, (self.home + "." if self.home else "") + first)
        return "gds2sim." + first + ("." + rest if rest else "")

    def load(self, name):
        return importlib.import_module(self.real_name(self.name + "." + name))


PACKAGES = {package.name: package for package in (
    OldPackage(
        "gds2palace", version="0.18.0", home="",
        modules={
            "util_stackup_reader": "util_stackup_reader",
            "util_gds_reader": "core.layout.gds_reader",
            "util_utilities": "core.utilities",
            "util_calibration": "core.port_walls",
            "util_simulation_setup": "scripting.util_simulation_setup",
            "util_elmer": "simulators.elmer_files",
            "util_mesh_repair": "mesh.gmsh.repair",
            "util_surface_impedance": "mesh.gmsh.surface_impedance",
            "util_thermal_map": "core.thermal.map",
            "util_thermal_devices": "core.thermal.devices",
        },
        short={"stackup_reader": "util_stackup_reader", "gds_reader": "util_gds_reader", "utilities": "util_utilities",
               "calibration": "util_calibration", "simulation_setup": "util_simulation_setup"},
        # in the order that loads gmsh last
        star=["stackup_reader", "gds_reader", "utilities", "calibration", "simulation_setup", "util_calibration",
              "util_elmer", "util_gds_reader", "util_simulation_setup", "util_stackup_reader", "util_utilities"]),
    OldPackage(
        "gds2openEMS", version="0.12.0", home="simulators.openems",
        modules={
            "util_stackup_reader": "util_stackup_reader",   # the reader for all simulators, which forwards to simstackup
            "util_meshlines": "mesh.grid.meshlines",
        },
        short={"stackup_reader": "util_stackup_reader", "gds_reader": "util_gds_reader", "utilities": "util_utilities",
               "simulation_setup": "util_simulation_setup"},
        star=["stackup_reader", "gds_reader", "utilities", "simulation_setup", "util_meshlines"]),
)}


class _SameModule(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """Answers the import of <old package>.x with the module of gds2sim."""

    def find_spec(self, name, path=None, target=None):
        package, _, rest = name.partition(".")
        if package not in PACKAGES or not rest:
            return None
        try:
            real = importlib.util.find_spec(PACKAGES[package].real_name(name))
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
        # it has run already, under its name in gds2sim; the import system has just put the spec of the old name into it
        module.__spec__ = sys.modules[module.__name__].__spec__.loader_state

    def get_code(self, name):      # for python -m gds2palace.x
        real = importlib.util.find_spec(name).loader_state
        return real.loader.get_code(real.name)


class _Package(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """Answers the import of an old package itself, also when a package with this name is installed."""

    def find_spec(self, name, path=None, target=None):
        if name not in PACKAGES:
            return None
        return importlib.machinery.ModuleSpec(name, self, origin=__file__, is_package=True)

    def create_module(self, spec):
        return types.ModuleType(spec.name)

    def exec_module(self, module):
        module.__file__ = __file__
        fill(vars(module))


_same_module = _SameModule()
_package = _Package()


def fill(namespace):
    """Make the module with this namespace (its globals()) one of the old packages."""
    package = PACKAGES[namespace["__name__"]]
    if _same_module not in sys.meta_path:
        sys.meta_path.insert(0, _same_module)

    def __getattr__(name):
        if name.startswith("__"):
            raise AttributeError(f"module {package.name!r} has no attribute {name!r}")
        real = package.real_name(package.name + "." + name)
        try:
            module = importlib.import_module(real)
        except ModuleNotFoundError as error:
            if error.name and not real.startswith(error.name):
                raise       # the module is there, but not a package that it needs
            raise AttributeError(f"module {package.name!r} has no attribute {name!r}") from None
        namespace[name] = module
        return module

    def __dir__():
        return sorted(set(namespace) | set(package.star))

    namespace.update(__version__=package.version + "+gds2sim", __all__=list(package.star),
                     # programs that look at the folder of the package find the one of gds2sim
                     __path__=[package.folder], __getattr__=__getattr__, __dir__=__dir__)
    namespace["__spec__"].submodule_search_locations = [package.folder]


def redirect():
    """In this Python process, both old names mean gds2sim from now on, also when the real gds2palace or gds2openEMS is
    installed. For a process that runs a model script."""
    for name in PACKAGES:
        loaded = sys.modules.get(name)
        if loaded is not None and not getattr(loaded, "__version__", "").endswith("+gds2sim"):
            raise RuntimeError(f"{name} is loaded already, from {getattr(loaded, '__file__', '?')}")
    for finder in (_package, _same_module):
        if finder in sys.meta_path:
            sys.meta_path.remove(finder)
        sys.meta_path.insert(0, finder)
