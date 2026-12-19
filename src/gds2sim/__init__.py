# gds2sim: one library for all simulators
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

__version__ = "0.1.0.dev0"   # version of gds2sim. The code is from gds2palace, see tools/update_from_gds2palace.py

# Importing the package loads nothing else. Its parts are imported where they are needed:
#
#   gds2sim.core          layout, ports, heat sources, settings description, messages
#   gds2sim.mesh.gmsh     a 3D model in gmsh
#   gds2sim.simulators    the simulators, with one interface
#   gds2sim.palace        what Palace and Elmer model scripts import
#   gds2sim.openems       what openEMS model scripts import
#
# Only building a model needs gmsh, and gmsh's library needs X11 and OpenGL libraries from the host even without a
# window. So the result and check tools (python -m gds2sim.scripts.check_system_libs, check_palace, palace_summary,
# combine_extend_snp) start on a machine without them, and check_system_libs can name what is missing.
#
# The module names of gds2palace (util_gds_reader, simulation_setup, ...) are in gds2sim.scripting.old_names.
