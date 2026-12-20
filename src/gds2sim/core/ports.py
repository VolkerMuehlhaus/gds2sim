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

"""The ports of an EM model: in-plane ports and via ports.

A wrong port raises ModelError. Model scripts use the classes of scripting/util_simulation_setup.py, which print the
message and end the script.
"""

from .messages import ModelError

VIA_PORT_TUBE_RATIO = 0.1   # short side / long side of a via port shape above which the port is a tube


def via_port_is_tube (size_x, size_y):
    """A via port shape drawn as a line gives one vertical port sheet. A shape with area, whose short
    side is more than VIA_PORT_TUBE_RATIO of its long side, gives a tube: the four side walls of its
    bounding box as one multielement port.

    Args:
        size_x (float): size of the shape's bounding box in x
        size_y (float): size of the shape's bounding box in y

    Returns:
        bool: True for a tube port
    """
    long_side = max(size_x, size_y)
    return long_side > 0 and min(size_x, size_y) > VIA_PORT_TUBE_RATIO * long_side


class simulation_port:
  """
    port object
    for in-plane port, parameter target_layername is specified
    for via port, parameters from_layername and to_layername are specified for the metals above and below   
  """
  
  def __init__ (self, portnumber, voltage, port_Z0, source_layernum, target_layername=None, from_layername=None, to_layername=None, direction='x'):
    """create new simulation port

    Args:
        portnumber (int): port number
        voltage (float): port voltage, 0 if not excited
        port_Z0 (float): port impedance
        source_layernum (int): layer number in layout with port shape
        target_layername (string, optional): Target layer name for in-plane port. Defaults to None.
        from_layername (string, optional): Start layer name for via port. Defaults to None.
        to_layername (string, optional): End layer name for via port. Defaults to None.
        direction (str, optional): port direction. Defaults to 'x'.
    """
    self.portnumber = portnumber
    self.source_layernum = source_layernum        # source for port geometry is a GDSII layer, just one port per layer
    self.target_layername = target_layername      # target layer where we create the port, if specified we create in-plane port
    self.from_layername  = from_layername         # layer on one end of via port, used if target_layername is None
    self.to_layername    = to_layername           # layer on other  end of via port
    self.direction  = direction

    # check if layer assignment matches specified direction
    via_port = ("Z" in direction.upper()) and (from_layername is not None) and (to_layername is not None)
    in_plane_port = ("X" in direction.upper() or "Y" in direction.upper()) and (target_layername is not None)
    if not (via_port or in_plane_port):
        raise ModelError(f'Port {portnumber} definition is invalid, port direction does not match from/to/target layer!\n'
                         '        Valid port configurations:\n'
                         '        direction x, -x- y, -y with target_layername\n'
                         '        direction z, -z with from_layername and to_layername', setting='simulation_ports')
        
    
    self.port_Z0 = port_Z0
    self.voltage = voltage
    self.CSXport = None

  def set_CSXport (self, CSXport):
    """Not used for Palace
    """
    self.CSXport = CSXport  

  def __str__ (self):
    """Create string representation of port, useful for debugging
    Returns:
        string: string representation of polygon data
    """
    mystr = 'Port ' + str(self.portnumber) + ' voltage = ' + str(self.voltage) + ' GDS source layer = ' + str(self.source_layernum) + ' target layer = ' + str(self.target_layername) + ' direction = ' + str(self.direction)
    return mystr
  

class all_simulation_ports:
  """
  all simulation ports object, provides .ports (list), .portcount (int) and portlayers (list)
  """
  
  def __init__ (self):
      """Initialize new data structure that holds all port data
      """
      self.ports = []
      self.portcount = 0
      self.portlayers = []


  def add_port (self, port):
      """Add ports
      Args:
          port (simulation_port): simulation_port instance to be added
      """
      # check if we already have that port number in list
      existing = self.get_port_by_number(port.portnumber)
      if existing is not None:
        raise ModelError(f'Port {port.portnumber} already exists, check for duplicate port definitions!',
                         setting='simulation_ports')

      self.ports.append(port)
      self.portcount = len(self.ports)
      self.portlayers.append(port.source_layernum)


  def get_port_by_layernumber (self, layernum):   
      """Get port from layer number. Numbers are unique, one port per layer, so we have 1:1 mapping
      Args:
          layernum (int): layer number in layout
      Returns:
          simulation_port: port defined with that layer number
      """
      found = None
      for port in self.ports:
          if port.source_layernum == layernum:
              found = port
              break
      return found       
  

  def get_port_by_number (self, portnum):
      """Get simulation_port instance by port number
      Args:
          portnum (integer): port number used when creating port definition
      Returns:
          simulation_port: port to be found
      """
      found = None
      for port in self.ports:
          if port.portnumber == portnum:
              found = port
              break
      return found       


  def apply_layernumber_offset (self, offset):
      """Apply layer number offset to all ports
      Args:
          offset (int): offset
      """
      newportlayers = []    
      for port in self.ports:
          port.source_layernum = port.source_layernum + offset
          newportlayers.append(port.source_layernum)
      self.portlayers = newportlayers      


  def all_active_excitations (self):
    """Get all active port excitations, i.e. ports with voltage other than zero
    Returns:
        list of simulation_port: active port instances
    """

    numbers = []
    for port in self.ports:
        if abs(port.voltage) > 1E-6:
            # skip zero voltage ports for excitation
            # append as list, we need that for create_palace() function
            numbers.append([port.portnumber])
    return numbers
