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

"""The GDSII reader for openEMS model scripts. The reader itself is the one for all simulators,
gds2sim.core.layout.gds_reader: everything in it is also available here.

One thing is different: read_gds() takes the polygons as they are drawn. The reader cuts polygons that touch or cross
themselves (a hole drawn as a "keyhole") into valid pieces, because gmsh needs that. openEMS doesn't, and the cuts
add edges and with them mesh lines: 8 of the 36 example scripts of gds2openEMS 0.10.0 gave another mesh with them.

The reader of gds2openEMS was a hand copy of the one of gds2palace, without that repair. A change of it in
gds2openEMS is carried over to gds2sim.core.layout.gds_reader by hand, if it is not there already from gds2palace.
"""

import functools

from ...core.layout import gds_reader as _reader
from ...core.layout.gds_reader import *  # noqa: F401,F403

__version__ = _reader.__version__


def __getattr__(name):
    # the names that "import *" leaves out
    try:
        return getattr(_reader, name)
    except AttributeError:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}") from None


def __dir__():
    return sorted(set(globals()) | set(dir(_reader)))


@functools.wraps(_reader.read_gds)
def read_gds(*args, **kwargs):
    kwargs.setdefault("repair_for_gmsh", False)
    return _reader.read_gds(*args, **kwargs)
