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

"""What a model script calls to build a model: create_palace(), create_elmer(), create_elmer_thermal() and
create_model(). They take the simulator from the settings, open the gmsh window, print an error and stop the script.

This module has the name and all the names of gds2palace's util_simulation_setup, which scripts use as
simulation_setup: the ports, the heat sources, and the functions that are now in mesh/gmsh/build.py and in the folders
of the simulators. setupEM and the MCP server find it by its name and replace create_model() in it.
"""

import functools

from .. import simulators
from ..core import ports as _ports
from ..core import settings as util_settings
from ..core.layout import gds_entries as _gds_entries
from ..core.messages import ModelError, stop
from ..core.thermal import objects as _objects
from ..core.thermal.objects import ThermalModelError
from ..mesh.gmsh import build as _build
from ..mesh.gmsh.build import gmsh_window
from ..run.script import run_simulation
from ..simulators.elmer_em import files as _elmer_em_files
from ..simulators.elmer_thermal import files as _elmer_thermal_files
from ..simulators.palace import config as _palace_config

# every name that util_simulation_setup had, also those that start with one underscore
for _module in (_build, _ports, _objects, _palace_config, _elmer_em_files, _elmer_thermal_files):
    globals().update({_name: _value for _name, _value in vars(_module).items()
                      if not _name.startswith('__') and _name not in globals()})
__version__ = _build.__version__


# The port classes for model scripts: a wrong port prints its message and ends the script, as before. The classes in
# core/ports.py raise ModelError.
class simulation_port (_ports.simulation_port):
    __doc__ = _ports.simulation_port.__doc__

    # wraps: the function shows the parameter names of a port. setupEM reads them when it imports a model script
    @functools.wraps(_ports.simulation_port.__init__)
    def __init__ (self, *args, **kwargs):
        try:
            super().__init__(*args, **kwargs)
        except ModelError as error:
            stop(error)


class all_simulation_ports (_ports.all_simulation_ports):
    __doc__ = _ports.all_simulation_ports.__doc__

    def add_port (self, port):
        try:
            super().add_port(port)
        except ModelError as error:
            stop(error)


def ports_from_gds (filename, settings=None, cellname=''):
    """The ports that an export of the KLayout plug-in klayout_em_export has stored in its GDSII file, in place of one
    add_port() for each. It prints the ports. A layout that doesn't say what its ports are ends the script with a
    message.

    Args:
        filename (string): the GDSII file
        settings (dict, optional): simulation settings. Boundaries, GDS datatypes and stackup that are in there are
            compared with those of the export: a message says where they don't fit.
        cellname (string, optional): the cell, default is the setting cellname, else the design cell

    Returns:
        all_simulation_ports: the ports
    """
    try:
        return _gds_entries.add_ports(filename, settings, cellname, all_simulation_ports(), simulation_port)
    except ModelError as error:
        stop(error)


def create_elmer (excite_ports, settings):
    """Create output file for Elmer FEM. 

    Args:
        excite_ports (list of int): list of ports that are excited (active)
        settings (dict): simulation settings

    Returns:
        config_name(string), data_dir (string): create model files here
    """
    # configure for Elmer output
    settings['elmer']=True
    # now we can run main function
    config_name, data_dir = create_model (excite_ports, settings)
    return config_name, data_dir


def create_elmer_thermal (settings):
    """Create output file for Elmer FEM thermal solver

    Args:
        settings (dict): simulation settings

    Returns:
        config_name(string), data_dir (string): create model files here
    """
    # configure for Elmer output
    settings['elmer']=True
    settings['elmer_thermal']=True

    # now we can run main function
    config_name, data_dir = create_model ([], settings)
    return config_name, data_dir


def create_palace (excite_ports, settings):
    """Create output file for Palace

    Args:
        excite_ports (list of int): list of ports that are excited (active)
        settings (dict): simulation settings

    Returns:
        config_name(string), data_dir (string): create config.json and Palace result dir specified there
    """
    # the default is to create Palace output, but we can override this by settings['elmer']=True
    config_name, data_dir = create_model (excite_ports, settings)
    return config_name, data_dir
    


def _create_standard (excite_ports, settings):
    # by its name in this module: setupEM and the MCP server replace create_model() to change the settings of each model
    create_model(excite_ports, settings)


def create_model (excite_ports, settings):
    """Create output file for Palace or Elmer

    Args:
        excite_ports (list of int): list of ports that are excited (active)
        settings (dict): simulation settings

    Returns:
        config_name(string), data_dir (string): create config.json and Palace result dir specified there
    """
    simulator = simulators.get(util_settings.simulator_of(settings))
    try:
        model = simulator.read(settings, in_place=True)     # a script sees its layout changed at port walls, as before
        simulator.build(model, excite_ports, viewer=gmsh_window, standard_builder=_create_standard)
    except ThermalModelError:
        raise       # as before: a ValueError with its banner
    except ModelError as error:
        stop(error)

    config_name = model.file('config' + model.settings['config_suffix'] + '.json')
    data_dir = 'output/' + model.model_basename
    return config_name, data_dir
