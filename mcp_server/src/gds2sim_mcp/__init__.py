########################################################################
#
# Copyright 2025-2026 Volker Muehlhaus and IHP PDK Authors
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

"""gds2sim_mcp: the MCP server of gds2sim. An AI assistant works with the library through its tools: check a
model, get a mesh size, estimate what a model needs, look at a target, run the model and read what came out.

The server is thin: tools.py only calls the library, as setupSim does. See doc/architecture/README.md, section 15.
"""

__version__ = "0.1.0b12"    # the version of gds2sim: server and library change together
