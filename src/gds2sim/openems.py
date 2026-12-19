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

"""What an openEMS model script imports:

    from gds2sim.openems import *

It gives simulation_setup, utilities, gds_reader, stackup_reader and util_meshlines. Scripts in the short form, which
setupSim writes, end with simulation_setup.create_openems(). Older scripts import the same modules by the name
gds2openEMS (compat/gds2openEMS), but the package gds2openEMS from PyPI has no create_openems().

Loading this module doesn't load openEMS: a module is loaded when a script asks for it.
"""

from .simulators import openems as _package

__all__ = list(_package.__all__)


def __getattr__ (name):
    if name not in __all__:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    return getattr(_package, name)


def __dir__ ():
    return sorted(set(globals()) | set(__all__))
