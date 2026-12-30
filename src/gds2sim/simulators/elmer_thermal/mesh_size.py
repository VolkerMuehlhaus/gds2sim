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

"""The mesh size of a thermal model. It starts from the heat sources, not from the lines: the mesh is fine at them.

Two values have a study behind them, both in the device data of a technology (thermal_data/<technology>.json, with
the source of each): the mesh size at a resistor from its width ('detailed_mesh'), and the largest mesh size at the
footprint of a coarse transistor model ('mesh_factor'). Other heat sources get no value.
"""

from ...core.layout import measure
from ...core.thermal import devices
from .. import mesh_size


def _device_data (plan, record):
    technology = record.get("technology") or (plan.get("map") or {}).get("technology")
    try:
        return technology, devices.read_device_data(technology)
    except ValueError:
        return technology, None


def suggest (model):
    """MeshSizeAdvice: for each heat source its smallest side and, where the device data have a rule, its mesh
    size, as an entry of refined_cellsize_override. No value for refined_cellsize itself."""
    um = model.unit / 1e-6
    plan = model.thermal_plan or {}
    records = {record["layer"]: record for record in plan.get("sources", [])}
    layers = [obj.source_layernum for obj in model.thermal_objects.objects if obj.type == "source"]
    sides = measure.smallest_sides(model.allpolygons, set(layers))

    advice = mesh_size.MeshSizeAdvice(
        means="the mesh size at the heat sources. A heat source can have its own in refined_cellsize_override "
              "(source_<layer>).")
    sources, override, sourced, without = [], [], {}, []
    for layer in layers:
        record = records.get(layer, {})
        side = sides.get(layer)
        entry = {"layer": layer, "name": f"source_{layer}", "device": record.get("device"), "pcell": record.get("pcell"),
                 "model": record.get("method", "detailed"), "smallest_side": side, "mesh_size": None, "rule": ""}
        technology, data = _device_data(plan, record)
        if entry["model"] == "coarse" and data and isinstance(data.get("mesh_factor"), dict):
            # the footprint of a coarse device: the data hold up to this mesh size
            rule = data["mesh_factor"]
            entry["mesh_size"] = rule["max_h_um"] / um
            entry["rule"] = "at most"
            sourced[f"{technology}: mesh_factor"] = (
                f"Coarse device models of {technology}: the correction of the device temperature holds up to a mesh "
                f"size of {rule['max_h_um']:g} um at the footprint. Source: {rule.get('source', 'not named')}.")
        elif (entry["model"] == "detailed" and data and isinstance(data.get("detailed_mesh"), dict)
              and record.get("pcell") in data["detailed_mesh"].get("pcells", ()) and side):
            rule = data["detailed_mesh"]
            entry["mesh_size"] = float(f"{side * rule['width_fraction']:.3g}")
            entry["rule"] = "from its width"
            sourced[f"{technology}: detailed_mesh"] = (
                f"Resistors of {technology} ({', '.join(rule['pcells'])}): the mesh size is the narrowest side of "
                f"the heat shape times {rule['width_fraction']:g}. Source: {rule.get('source', 'not named')}.")
        else:
            without.append(entry)
        if entry["mesh_size"] is not None:
            override.append([entry["name"], entry["mesh_size"]])
        sources.append(entry)

    advice.measured = {"heat_sources": sources}
    if override:
        advice.by_layer = {"accurate": {"refined_cellsize_override": override}}
    advice.basis.extend(sourced.values())
    if without:
        known = [entry["smallest_side"] for entry in without if entry["smallest_side"]]
        advice.basis.append(
            f"For {len(without)} of {len(sources)} heat sources there is no value: no mesh study was made for "
            "them" + (" (no device data for them, or they are not in a thermal map)." if plan.get("map") else
                      " (the model has no thermal map, which says what device a heat source is)."))
        if known:
            advice.notes.append(
                f"The smallest side of these heat sources is {min(known) * um:g} um. The mesh at a heat source must "
                "be finer than the source itself: how much finer has only been measured for resistors.")
    if not sources:
        advice.notes.append("The model has no heat sources.")
    advice.notes.append("To see if a mesh size is fine enough: solve the model with two mesh sizes and compare the "
                        "temperatures.")
    return advice
