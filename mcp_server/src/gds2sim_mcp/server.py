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

"""The MCP server of gds2sim, over stdio: python -m gds2sim_mcp.server, or the command gds2sim_mcp.

It offers the functions of tools.TOOLS, each under its own name and with its docstring as description. Nothing
else is here: a new tool is a function in tools.py and an entry in that table.
"""

import functools
import sys

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from gds2sim import __version__ as library_version

from . import __version__, tools

INSTRUCTIONS = f"""\
Tools for EM and thermal simulation models of chip layouts with gds2sim: Palace, Elmer EM, Elmer thermal and
openEMS, from a GDSII layout and an XML stackup file.

A model is a settings file of setupSim (.simcfg, .tsimcfg) or a model script. The usual order:
1. The model: an existing file, or for a layout without one: inspect_layout, describe_stackup,
   new_settings_file, set_ports.
2. check_model, suggest_mesh_size, change_settings, until the model is right.
3. build_model, build_status.
4. estimate_model, check_target, submit_simulation, simulation_status.
5. Results: summarize_results and the S-parameter tools; show_model, show_fields, show_sparameters and
   show_stackup open windows for the designer.

Rules:
- The designer decides: frequency range, ports, stackup, simulator, and whether to go on with you or in
  setupSim (open_in_setupsim) once the model is checked. Ask, don't assume.
- So is accuracy against run time. Before you set the conductor model, the FEM order or the mesh size, read
  the resource {tools.CHOICES} (short), say what each choice is for and what it costs, and ask: also when
  the designer said "what you recommend".
- Use the tools for everything they do. Never write a script or a formula of your own for a mesh, a plot, a
  fit, heights of a stackup or values from S-parameters.
- Never make up a number. A value that a tool returns as None is not known.
- Start a build or a run only after the designer agreed, and stop one only when they say so. Before a run,
  tell them the target, the free memory and the estimate.
- A value that the designer agreed to goes into the settings file with change_settings. Field output stays set
  there after a run: ask whether to take it out again.
- Pass on warnings and notes of the tools. Report numbers with their frequency.
- Before you write or change a model script, read the resource {tools.GUIDE}.
- Paths are on the computer where this server runs.

Versions: gds2sim_mcp {__version__}, gds2sim {library_version}, Python {'.'.join(str(part) for part in sys.version_info[:3])}.
"""

server = MCPServer("gds2sim", version=__version__, instructions=INSTRUCTIONS)


def _for_the_assistant (function):
    """What a tool can't do reaches the assistant with its message. Other exceptions stay crashes, which the SDK
    reports without details."""
    @functools.wraps(function)
    def call (*args, **kwargs):
        try:
            return function(*args, **kwargs)
        except tools.ToolProblem as problem:
            raise ToolError(str(problem)) from problem
    return call


@server.resource(tools.CHOICES, name="choosing settings", mime_type="text/markdown",
                 description="Two short sections of the guide: what mesh size, FEM order and conductor model are "
                             "for and what they cost, and what to ask the designer.")
def choosing_settings () -> str:
    return tools.choosing_settings()


@server.resource(tools.GUIDE, name="gds2sim guide for assistants", mime_type="text/markdown",
                 description="AGENTS.md of gds2sim: workflow, the form of a model script, settings, ports, common "
                             "mistakes.")
def agents_guide () -> str:
    return tools.agents_guide()


for _tool in tools.TOOLS:
    server.tool()(_for_the_assistant(_tool))


def main ():
    server.run("stdio")


if __name__ == "__main__":
    main()
