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
"""Reads what is needed of the VTK files that the solvers write for ParaView: the steps of a collection (.pvd), the
names of the arrays, and the points with their values. numpy only, no VTK library."""

import os
import re
import struct
import xml.etree.ElementTree as ET

from .data import ResultError

_DTYPES = {"Float32": "<f4", "Float64": "<f8", "Int32": "<i4", "Int64": "<i8", "UInt32": "<u4", "UInt64": "<u8",
           "UInt8": "<u1", "Int8": "<i1"}
_HEADERS = {"UInt32": ("<I", 4), "UInt64": ("<Q", 8)}
_HEAD_BYTES = 65536


def read_collection (path):
    """[(timestep, file)] of a .pvd file, in the order of the timesteps. What a timestep means depends on the solver."""
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError) as e:
        raise ResultError(f"{path} is not readable: {e}")
    folder = os.path.dirname(os.path.abspath(path))
    steps = []
    for dataset in root.iter("DataSet"):
        try:
            timestep = float(dataset.get("timestep"))
        except (TypeError, ValueError):
            continue
        steps.append((timestep, os.path.normpath(os.path.join(folder, dataset.get("file", "")))))
    return sorted(steps, key=lambda step: step[0])


def pieces (path):
    """The .vtu files of a .pvtu file (the results of a run with several processes), or the file itself."""
    if not path.lower().endswith(".pvtu"):
        return [path]
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError) as e:
        raise ResultError(f"{path} is not readable: {e}")
    folder = os.path.dirname(os.path.abspath(path))
    return [os.path.normpath(os.path.join(folder, piece.get("Source"))) for piece in root.iter("Piece")
            if piece.get("Source")]


def point_arrays (path):
    """The names of the values per point in a .vtu or .pvtu file, as a set (empty: none), or None if that can't be
    told from the start of the file. Never reads the values."""
    try:
        if path.lower().endswith(".pvtu"):
            arrays = ET.parse(path).getroot().find(".//PPointData")
            return set() if arrays is None else {array.get("Name", "") for array in arrays}
        with open(path, "rb") as f:
            head = f.read(_HEAD_BYTES).decode("latin-1")
    except (OSError, ET.ParseError):
        return None
    match = re.search(r"<PointData\b[^>]*?(/?)>", head)
    if match is None:
        # in a file that was read to its end there is none; in the start of a larger file we don't know
        return set() if len(head) < _HEAD_BYTES else None
    if match.group(1) == "/":
        return set()
    end = head.find("</PointData>", match.end())
    if end < 0:
        return None
    return set(re.findall(r'<DataArray\b[^>]*?\bName="([^"]*)"', head[match.end():end]))


def _read_vtu (path):
    import numpy as np
    with open(path, "rb") as f:
        raw = f.read()
    marker = raw.find(b"<AppendedData")
    if marker < 0:
        header, blob = ET.fromstring(raw), b""
    else:
        if b'encoding="raw"' not in raw[marker:raw.index(b">", marker)]:
            raise ResultError(f"{path}: only raw appended data and text are read here")
        start = raw.index(b"_", raw.index(b">", marker))
        # close what is still open, so that the text before the binary part can be read by itself
        header, blob = ET.fromstring(raw[:start] + b"</AppendedData></VTKFile>"), raw[start + 1:]
    if header.attrib.get("compressor"):
        raise ResultError(f"{path}: compressed files are not read here")
    size_format, size_bytes = _HEADERS[header.attrib.get("header_type", "UInt32")]

    def array (element):
        dtype = _DTYPES[element.attrib["type"]]
        kind = element.attrib.get("format", "ascii")
        if kind == "appended":
            offset = int(element.attrib["offset"])
            count = struct.unpack_from(size_format, blob, offset)[0] // np.dtype(dtype).itemsize
            values = np.frombuffer(blob, dtype=dtype, count=count, offset=offset + size_bytes)
        elif kind == "ascii":
            values = np.array((element.text or "").split(), dtype=dtype)
        else:
            raise ResultError(f"{path}: data in the format '{kind}' are not read here")
        components = int(element.attrib.get("NumberOfComponents", "1"))
        return values.reshape(-1, components) if components > 1 else values

    points = header.find(".//Points/DataArray")
    if points is None:
        raise ResultError(f"{path} has no points")
    return array(points).reshape(-1, 3), {element.attrib["Name"]: array(element)
                                          for element in header.findall(".//PointData/DataArray")}


def read_points (path):
    """(points, {name: values per point}) of a .vtu file, or of all parts of a .pvtu file one after the other.
    points: numpy array [point, 3], in the unit of the file. Reads text and raw appended data, as Elmer writes them."""
    import numpy as np
    parts = []
    for piece in pieces(path):
        try:
            parts.append(_read_vtu(piece))
        except ResultError:
            raise
        except Exception as e:      # a file that is being written, or a form of the format that is not known here
            raise ResultError(f"{piece} is not readable: {e}")
    if not parts:
        raise ResultError(f"{path} names no files")
    if len(parts) == 1:
        return parts[0]
    names = set(parts[0][1]).intersection(*(set(values) for _, values in parts[1:]))
    return (np.concatenate([points for points, _ in parts]),
            {name: np.concatenate([values[name] for _, values in parts]) for name in names})
