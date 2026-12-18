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

"""The heat sources and fixed temperatures of a thermal model.
"""

from ..messages import ModelError


class ThermalModelError (ModelError, ValueError):
    """A thermal-model XML/stackup configuration problem. For a model script it is the ValueError that it was before
    ModelError: create_model() doesn't catch it, and its text is the message wrapped in a "!" banner, so the root cause
    stands out in the log even when buried under gmsh "Info" lines and a multi-frame traceback (each printed as its
    own line by setupThermal's stderr handler).
    """
    def __init__ (self, message):
        ModelError.__init__(self, message)
        banner = "!" * 70
        self.args = (f"\n{banner}\nTHERMAL MODEL ERROR: {message}\n{banner}",)


def _thermal_setup_error (message):
    return ThermalModelError(message)


class heatsource:
  """
    heat source object (volume in xy plane)
  """
  
  def __init__ (self, power , source_layernum, target_layername=None):
    """create new heat source

    Args:
        power (float): source power in Watt
        source_layernum (int): layer number in layout with port shape
        target_layername (string, optional): Target layer name for in-plane port. Defaults to None.
    """
    self.type = 'source'
    self.power = power
    self.source_layernum = source_layernum        # source for port geometry is a GDSII layer, just one port per layer
    self.target_layername = target_layername        

  def __str__ (self):
    """Create string representation of heat source, useful for debugging
    Returns:
        string: string representation of heat source
    """
    mystr = f"Heatsource power = {self.power} W  GDS source layer = {self.source_layernum}  target layer = {self.target_layername}"
    return mystr


class constanttemp:
  """
    constant temperature boundary (volume in xy plane)
  """
  
  def __init__ (self, temp , source_layernum, target_layername=None):
    """create new heat source

    Args:
        temp (float): constant temperature of boundary
        source_layernum (int): layer number in layout with port shape
        target_layername (string, optional): Target layer name for in-plane port. Defaults to None.
    """
    self.type = 'constanttemp'
    self.temp = temp
    self.source_layernum = source_layernum        # source for port geometry is a GDSII layer, just one port per layer
    self.target_layername = target_layername      # target layer where we create the port, if specified we create in-plane port

  def __str__ (self):
    """Create string representation, useful for debugging
    Returns:
        string: string representation 
    """
    mystr = f"constant temperature boundary T= {self.temp} K  GDS source layer = {self.source_layernum}  target layer = {self.target_layername}"
    return mystr


  

class all_thermal_objects:
  """
  all heat sources and constant temperature boundaries
  """
  
  def __init__ (self):
      """Initialize new data structure that holds all port data
      """
      self.objects = []
      self.layers = []

  def add_heatsource (self, heatsource):
      """Add heatsource
      Args:
          heatsource instance to be added
      """

      self._check_layer_unused(heatsource)
      self.objects.append(heatsource)
      self.layers.append(heatsource.source_layernum)


  def add_consttemp (self, constanttemp):
      """Add constant temperature boundary
      Args:
          constanttemp instance to be added
      """

      self._check_layer_unused(constanttemp)
      self.objects.append(constanttemp)
      self.layers.append(constanttemp.source_layernum)



  def _check_layer_unused (self, new_object):
      """A heat source or boundary is found by its GDS source layer, also in the names of the model and the result
      files, so a second one on the same layer would be left out of the model without a message."""
      for existing in self.objects:
          if existing.source_layernum == new_object.source_layernum:
              raise _thermal_setup_error(
                  f"GDS layer {new_object.source_layernum} is used by two thermal objects:\n"
                  f"   {existing}\n   {new_object}\n"
                  "Each heat source and each constant-temperature boundary needs its own GDS layer. "
                  "Draw the second shape on another layer, also where both have the same outline.")


  def get_object_by_layernumber (self, layernum):   
      """Get thermal object from layer number. Numbers are unique, one port per layer, so we have 1:1 mapping
      Args:
          layernum (int): layer number in layout
      Returns:
          thermal object defined with that layer number
      """
      found = None
      for object in self.objects:
          if object.source_layernum == layernum:
              found = object
              break
      return found       
  
