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
"""Harmless warnings of the 3D package (VTK), for every 3D view of setupSim: hide_harmless(render_window).

VTK asks how many bits each color of the window has. Some graphics drivers on Linux refuse that for a view that Qt
shows, and VTK prints one warning per color. The view is drawn correctly all the same.
"""

import re

from vtkmodules.util.misc import calldata_type
from vtkmodules.vtkCommonCore import VTK_STRING, vtkLogger

_HARMLESS = re.compile(r"Failed to get (red|green|blue|alpha) color buffer size")


@calldata_type(VTK_STRING)
def _pass_on(_render_window, _event, text):
    """Print a warning of a 3D view with VTK's logger, as VTK does, except the harmless ones."""
    if not _HARMLESS.search(text or ""):
        vtkLogger.Log(vtkLogger.VERBOSITY_WARNING, "vtk_warnings.py", 0, text or "")


def hide_harmless(render_window):
    """With an observer, VTK gives the warnings of this window to it and prints none itself. Errors stay as they are."""
    render_window.AddObserver("WarningEvent", _pass_on)
