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
"""A model as flat layers, for solvers of planar structures (2.5D method of moments).

Such a solver has no mesh of the volume: dielectrics are flat layers without an end, and only the conductors are
meshed, by the solver itself. So this part makes no mesh. layers.py describes a model in the terms that these
solvers share (dielectric layers, metals with a thickness, vias between two metals, ports at conductor ends) and
says what of a model can't be described that way. It names no solver.
"""
