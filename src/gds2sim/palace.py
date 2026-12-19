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

"""What a Palace or Elmer model script imports:

    from gds2sim.palace import *

It gives simulation_setup, utilities, gds_reader, stackup_reader and calibration, with the names that gds2palace has,
also as util_simulation_setup, util_gds_reader, ... Older scripts import the same modules by the name gds2palace
(scripting/old_names.py).

Loading this module doesn't load gmsh: a module is loaded when a script asks for it.
"""

from .scripting import old_names as _old_names

_package = _old_names.PACKAGES["gds2palace"]
# the names that "from gds2sim.palace import *" gives, in the order that loads gmsh last
__all__ = list(_package.star)


def __getattr__ (name):
    if name not in _package.modules:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    return _package.load(name)


def __dir__ ():
    return sorted(set(globals()) | set(__all__))
