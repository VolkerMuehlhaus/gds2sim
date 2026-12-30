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
openEMS, from a GDSII layout and an XML stackup file. One set of tools for all simulators: the simulator is an
argument, or the model says it.

This is a first version. It works with models as a model script or as a settings file of setupSim (.simcfg,
.tsimcfg). For a layout without a settings file: inspect_layout, describe_stackup, then new_settings_file and
set_ports write one, after the designer said which stackup, simulator and ports. If the layout has no port
shapes and the designer has no layout tool to draw them, add_ports draws them into a copy, at the places that
the designer names. check_model warns about a port that touches no conductor or is shorted: pass that on. check_model and suggest_mesh_size read a model without building it, build_model builds it,
and build_status follows that. For a settings file, the tools write its model script first, as Create Model of
setupSim does; setupSim opens the same file. change_settings writes values into a settings file. estimate_model,
check_target, submit_simulation, simulation_status, list_results and summarize_results work on the folder of a
model that was built, by build_model, by setupSim or by running its script.

How to work:
- Before you write or change a model script, read the resource {tools.GUIDE}: the guide for assistants of
  gds2sim, with the form of a script, the settings, ports and common mistakes.
- The designer decides: frequency range, ports, stackup, simulator, accuracy against run time. Ask, don't assume.
- Propose a simulator by what it supports and where it can run (list_simulators), never by a ranking of accuracy.
- Mesh size: propose the values of suggest_mesh_size, never a larger one, unless the designer asks for it. Where it
  gives no value, say that no study gives one, and pass on what it says. Never make up a number.
- A value that the designer agreed to, such as the frequency range or the mesh size, goes into the settings file
  with change_settings, so that it is their model from then on. To only try a value, pass it as settings to
  check_model or build_model. For a model script, tell the designer the lines to change.
- When a model is set up and checked, ask the designer how they want to go on: with you, or in setupSim, the
  program with a window. Don't choose for them. open_in_setupsim opens the model there. The model is the same
  file in both, so they can change over at any time, and setupSim is not needed to build or run it.
- Building: check_model first, and fix what it reports. build_model returns at once: follow the build with
  build_status, and tell the designer when it takes long. Stop a build only when the designer says so.
- Before a run: estimate_model and check_target. Tell the designer the target, the free memory and the estimate,
  and start only after they agreed. One run at a time on a target: a second one is refused.
- The folder of a model holds the results of one run. submit_simulation refuses a new run while results of an
  earlier one are there: ask the designer what to do with them.
- To wait for a build or a run, use wait_seconds of build_status and simulation_status, not a shell.
- Field output is a setting of the model (describe_settings) and stays in the settings file after the run: every
  later run writes the fields again, which takes time and disk space. When the designer wanted the fields once,
  ask whether to take the setting out again (change_settings with null).
- The version of the solver: simulation_status has it once a run has started, from the log of the solver.
- Stop a run only when the designer says so.
- Results: summarize_results gives the run and what was found, sparameter_summary and passive_values the numbers
  of S-parameter files. Report numbers with their frequency. For L, C or Q of a device with two ports, ask the
  designer how it is connected in the circuit.
- Differential and common mode, other reference impedances, ports terminated: transform_sparameters writes a
  new S-parameter file, which the other tools take. Transformer, balun, coupler, power divider and line values:
  figures_of_merit. Never calculate these with a script of your own.
- A circuit model (SPICE netlist) of a result: fit_equivalent_circuit, which runs snp2le. Never write a fit of
  your own. Pass on what it says about the fit.
- When the designer wants to see something, show it with the programs of gds2sim, never with a script of your
  own: show_model (the model and its mesh), show_fields (fields, currents, temperatures), show_sparameters
  (curves), show_stackup (the stackup). They open windows on the designer's screen, which you don't see. show_fields can also write a picture
  that you can read.
- The stackup: describe_stackup has layers, heights and materials. Never calculate heights from the XML file.
- A value that a tool returns as None is not known. Say so.
- All paths are on the computer where this server runs.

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
