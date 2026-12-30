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

"""A stackup file as plain data, for a program that tells someone what is in it: the layers with their heights as
simstackup resolves them, the materials, the variables. Nothing is calculated here.

    from gds2sim.core import stackup_summary
    data = stackup_summary.describe("SG13G2_FEM_FDTD_300um.xml", {"total_thickness": 200})
    files = stackup_summary.shipped()

Heights and thicknesses are in the unit of the stackup (um for the stackups that ship with gds2sim).
"""

import os
import warnings
import xml.etree.ElementTree

from simstackup import StackupError, reader

from . import utilities
from .messages import ModelError

PORT_LAYERS = range(201, 250)      # where port layers are by convention


def _number (value, digits=4):
    return None if value is None else round(float(value), digits)


def _gds (layer):
    number, datatype = reader.split_layer_id(layer)
    return {"gds_layer": number, **({"gds_datatype": datatype} if datatype is not None else {})}


def _operand (layer):
    found = _gds(layer)
    return found["gds_layer"] if "gds_datatype" not in found else f'{found["gds_layer"]}/{found["gds_datatype"]}'


def _variables (path, overrides):
    """the values of the variables, and what is allowed for those that say so"""
    root = xml.etree.ElementTree.parse(path).getroot()
    variables = reader.variables_list()
    for data in root.iter("Variable"):
        variables.append(reader.variable(data))
    variables.apply_overrides(overrides)
    variables.resolve_all()
    variables.check_allowed_values()
    values = {name: (_number(value) if isinstance(value, (int, float)) else value)
              for name, value in variables.as_dict().items()}
    limits = {}
    for var in variables.variables:
        entry = {key: value for key, value in (("allowed", var.allowed_values_text()), ("description", var.description))
                 if value}
        if entry:
            limits[var.name] = entry
    return values, limits


def _material (material):
    entry = {"name": material.name, "type": material.type.lower()}
    if material.type == "DIELECTRIC":
        entry.update(permittivity=material.eps, loss_tangent=material.tand)
    if material.sigma:
        entry["conductivity_s_per_m"] = material.sigma
    if getattr(material, "Rs", 0):
        entry["sheet_resistance_ohm"] = material.Rs
    if material.thermalcond:
        entry["thermal_conductivity_w_per_m_k"] = material.thermalcond
    if material.thermal_is_directional():
        entry["thermal_conductivity_by_direction"] = material.thermal_description()
    return entry


def describe (path, variable_overrides=None):
    """What a stackup file holds, with the heights that simstackup resolves for the given values of its variables.

    Args:
        path: the stackup file
        variable_overrides (dict): {name of a variable: value}, as settings['variable_overrides'] of a model

    Returns:
        dict: path, description, simulators, variables, variable_limits, materials, dielectrics,
        layers_bottom_to_top (conductors, vias and sheets, with GDS layer, material, zmin, zmax, thickness),
        derived_layers, free_port_layers, warnings

    Raises ModelError for a file that can't be used.
    """
    path = os.path.abspath(path)
    try:
        with warnings.catch_warnings(record=True) as warned:
            warnings.simplefilter("always")
            materials, dielectrics, metals = reader.read_substrate(path, variable_overrides)
            values, limits = _variables(path, variable_overrides)
            root = xml.etree.ElementTree.parse(path).getroot()
            simulators = sorted(reader.read_simulators(root, warn=False) or [])
    except (StackupError, reader.ExpressionError, reader.UndefinedVariableError) as error:
        raise ModelError(str(error)) from None

    def priority (layer):
        return {"priority": layer.priority} if getattr(layer, "priority", 0) else {}

    def boundary (layer):
        if layer.gdsboundary is None:
            return {}
        found = _gds(layer.gdsboundary)
        return {"gds_boundary_layer": found["gds_layer"],
                **({"gds_boundary_datatype": found["gds_datatype"]} if "gds_datatype" in found else {})}

    layers = [{"name": layer.name, **_gds(layer.layernum), "type": layer.type.lower(), "material": layer.material,
               "zmin": _number(layer.zmin), "zmax": _number(layer.zmax), "thickness": _number(layer.thickness),
               **priority(layer)}
              for layer in sorted(metals.metals, key=lambda layer: (layer.zmin, layer.zmax))]
    derived = metals.derived_layers.derived_layers
    used = {_gds(number)["gds_layer"] for number in list(metals.getlayernumbers())
            + list(dielectrics.get_boundary_layers()) + [operand for layer in derived for operand in layer.operands]}
    return {
        "path": path,
        "description": reader.read_file_description(path),
        "simulators": simulators,
        "variables": values,
        "variable_limits": limits,
        "materials": [_material(material) for material in materials.materials],
        "dielectrics": [{"name": layer.name, "material": layer.material, "zmin": _number(layer.zmin),
                         "zmax": _number(layer.zmax), "thickness": _number(layer.thickness), **boundary(layer),
                         **priority(layer)} for layer in dielectrics.dielectrics],
        "layers_bottom_to_top": layers,
        "derived_layers": [{"name": layer.name, "gds_layer": int(layer.layernum), "operation": layer.operation,
                            "operands": [_operand(operand) for operand in layer.operands],
                            "oversize": layer.oversize} for layer in derived],
        "free_port_layers": [number for number in PORT_LAYERS if number not in used][:10],
        "warnings": [str(warning.message) for warning in warned],
    }


def shipped ():
    """The stackup files that ship with gds2sim, for all simulators: [{name, path, description}]."""
    folder = utilities.get_stackup_dir()
    if folder is None:
        return []
    return [{"name": name, "path": os.path.join(folder, name),
             "description": reader.read_file_description(os.path.join(folder, name))}
            for name in sorted(os.listdir(folder)) if name.endswith(".xml")]
