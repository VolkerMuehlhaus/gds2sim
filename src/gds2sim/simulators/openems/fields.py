########################################################################
#
# Copyright 2026 Volker Muehlhaus and IHP PDK Authors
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
"""Fields of openEMS models at chosen frequencies: settings['fdump'] and settings['fdump_fields'].

openEMS writes each field over the whole simulation box as an HDF5 file in the folder of the port that was excited
(add_to_model()). After the port is solved, convert() writes them as VTK files that the field viewer reads, as Palace
does: fields/excitation_<port>/fields.pvd, one rectilinear grid (.vtr) per frequency, with the arrays E_real, E_imag,
H_real, ... in SI units, coordinates in um as in the field files of Palace. Then the HDF5 files are removed.

openEMS writes the Fourier transform of the field over time, for its excitation pulse. convert() divides it by the
incident voltage of the excited port, which the port probes measured with the same transform (checked on 2026-12-21:
E integrated across a port equals the probe voltage to 1e-4). So the fields are for an incident power of 1 W with the
phase 0 at the excited port, as in Palace (V_inc = 10 V at 50 Ohm). The excitation itself is not used: it is 1 V/m in
the port box, but the incident voltage that results was 3.7 and 4.9 times half of it times the port length in two
models.

Only numpy here at import; h5py and the port objects are needed by convert().
"""

import base64
import glob
import math
import os
import re
import struct

from ...core.messages import ModelError

FIELD_TYPES = {"E": 10, "H": 11, "J": 12, "rotH": 13}       # openEMS dump types, frequency domain
FILE_PREFIX = "fdump_"          # of the HDF5 files of openEMS: fdump_E.h5
FOLDER = "fields"               # in the folder of the model
COLLECTION = "fields.pvd"
# each field, frequency and port: 3 complex components with 4 + 4 bytes, written as base64 text into the VTK file (4/3
# of it); the HDF5 files of openEMS (24 bytes) are removed after each port
BYTES_PER_CELL = 32
INCIDENT_POWER = 1.0            # W, as in Palace
# 0: each component as openEMS calculates it, on its own edge of the Yee cell, which starts at the mesh point where the
# file puts it: a voltage or current from the field is right, the place is up to half a cell off. 1 would put the mean
# of the edges on both sides at the mesh point: smoother, but a voltage across a port gap was 13 % low (decision of the
# user, 2026-12-21: 0)
DUMP_MODE = 0
SIZE_WARNING = 2e9              # bytes of field output for one port, above which the model check warns
_VTR_NAME = re.compile(r"^fields_[\d.e+]+GHz\.vtr$")


# ---------------------------------------------------------------------------------------------------- the settings

def frequencies (settings):
    """settings['fdump'] as a list of Hz, checked: an empty list without field output."""
    value = settings.get("fdump") or []
    values = [value] if isinstance(value, (int, float)) else list(value)
    if not values:
        return []
    fstart, fstop = settings.get("fstart", 0) or 0, settings.get("fstop")
    for f in values:
        if isinstance(f, bool) or not isinstance(f, (int, float)) or not f > 0:
            raise ModelError(f"settings['fdump'] must be frequencies in Hz above 0, not {f!r}", setting="fdump")
        if fstop is not None and not fstart <= f <= fstop:
            raise ModelError(f"settings['fdump'] = {f:g} Hz is outside the frequency range of the model, "
                             f"{fstart:g} to {fstop:g} Hz: openEMS has no fields there", setting="fdump")
    return [float(f) for f in values]


def field_names (settings):
    """settings['fdump_fields'], checked. Default: E"""
    value = settings.get("fdump_fields") or ["E"]
    values = [value] if isinstance(value, str) else list(value)
    for name in values:
        if name not in FIELD_TYPES:
            raise ModelError(f"settings['fdump_fields'] can have {', '.join(FIELD_TYPES)}, not {name!r}",
                             setting="fdump_fields")
    return list(dict.fromkeys(values))


def size_per_port (cells, settings):
    """Bytes of field output for each excited port"""
    return BYTES_PER_CELL * cells * len(frequencies(settings)) * len(field_names(settings))


def size_text (bytes_):
    return f"{bytes_ / 1e9:.1f} GB" if bytes_ >= 1e9 else f"{max(bytes_ / 1e6, 0.1):.0f} MB" if bytes_ >= 1e6 else \
        f"{bytes_ / 1e3:.0f} kB"


# ------------------------------------------------------------------------------------------------------- the model

def add_to_model (CSX, settings):
    """The field output of settings['fdump'] over the whole mesh, into the CSXCAD model. Returns the messages for the
    designer (size, a warning when it is large), empty without field output."""
    found = frequencies(settings)
    if not found:
        return []
    names = field_names(settings)
    grid = CSX.GetGrid()
    lines = [sorted(grid.GetLines(axis)) for axis in "xyz"]
    for name in names:
        dump = CSX.AddDump(FILE_PREFIX + name, dump_type=FIELD_TYPES[name], file_type=1, dump_mode=DUMP_MODE,
                           frequency=found)
        dump.AddBox([line[0] for line in lines], [line[-1] for line in lines])
    cells = math.prod(len(line) for line in lines)
    size = size_per_port(cells, settings)
    texts = [f"Field output: {', '.join(names)} at {len(found)} frequenc{'y' if len(found) == 1 else 'ies'} over "
             f"{cells:,} mesh points, {size_text(size)} for each excited port"]
    if size > SIZE_WARNING:
        texts.append(f"WARNING: the field output needs {size_text(size)} for each excited port. Fewer frequencies or "
                     "fields in settings['fdump'] and settings['fdump_fields'] make it smaller.")
    return texts


# ----------------------------------------------------------------------------------------- after a port is solved

def raw_files (path):
    """The HDF5 files of the field output in the folder of a port"""
    return sorted(glob.glob(os.path.join(glob.escape(path), FILE_PREFIX + "*.h5")))


def output_folder (model_folder, excitation):
    return os.path.join(model_folder, FOLDER, "excitation_" + "_".join(str(number) for number in excitation))


def remove (model_folder, excitation):
    """The converted fields of a port, before it is solved again: only files that convert() writes."""
    folder = output_folder(model_folder, excitation)
    for name in os.listdir(folder) if os.path.isdir(folder) else []:
        if name == COLLECTION or _VTR_NAME.match(name):
            os.remove(os.path.join(folder, name))


def read_raw (path):
    """One HDF5 file of openEMS: (mesh lines x, y, z in m, {frequency in Hz: complex array (3, nx, ny, nz)})"""
    import h5py
    with h5py.File(path, "r") as f:
        lines = [f["Mesh/" + axis][()] for axis in "xyz"]
        data = {float(item.attrs["frequency"]): item[()] for item in f["FieldData/FD"].values()}
    return lines, data


def convert (model_folder, excitation, data_path, port):
    """The HDF5 files in data_path, the folder of one excitation, as VTK files for 1 W incident at the first excited
    port. port: its simulation_port, with CSXport. Returns the .pvd, None if there were no field files. The HDF5 files
    are removed when all is written."""
    import numpy as np
    files = raw_files(data_path)
    if not files:
        return None
    fields, lines = {}, None
    for path in files:
        name = os.path.basename(path)[len(FILE_PREFIX):-len(".h5")]
        lines, fields[name] = read_raw(path)
    found = sorted(next(iter(fields.values())))
    port.CSXport.CalcPort(data_path, np.array(found), port.port_Z0)
    incident = np.atleast_1d(port.CSXport.uf_inc)
    if np.any(incident == 0):
        raise ValueError(f"port {excitation[0]} has no incident wave at a field frequency")
    scale = math.sqrt(2 * port.port_Z0 * INCIDENT_POWER) / incident
    folder = output_folder(model_folder, excitation)
    os.makedirs(folder, exist_ok=True)
    remove(model_folder, excitation)
    coordinates = [np.asarray(line) * 1e6 for line in lines]     # openEMS writes the mesh in m
    written = []
    for f, factor in zip(found, scale):
        arrays = {}
        for name, data in fields.items():
            values = data[f] * factor
            arrays[name + "_real"], arrays[name + "_imag"] = values.real, values.imag
        file = f"fields_{f / 1e9:g}GHz.vtr"
        write_vtr(os.path.join(folder, file), coordinates, arrays)
        written.append((f / 1e9, file))
    collection = write_pvd(os.path.join(folder, COLLECTION), written)
    for path in files:
        os.remove(path)
    return collection


# ------------------------------------------------------------------------------------------------------ VTK files

def _data_array (name, values, components=1, kind="Float32"):
    import numpy as np
    raw = np.ascontiguousarray(values, dtype="<f4" if kind == "Float32" else "<f8").tobytes()
    data = base64.b64encode(struct.pack("<Q", len(raw)) + raw).decode("ascii")
    return (f'        <DataArray type="{kind}" Name="{name}" NumberOfComponents="{components}" format="binary">'
            f'{data}</DataArray>\n')


def write_vtr (path, coordinates, arrays):
    """A rectilinear grid. coordinates: x, y, z lines. arrays: {name: (3, nx, ny, nz)} vectors at the points."""
    import numpy as np
    nx, ny, nz = (len(line) for line in coordinates)
    extent = f"0 {nx - 1} 0 {ny - 1} 0 {nz - 1}"
    with open(path, "w", encoding="ascii") as f:
        f.write('<?xml version="1.0"?>\n<VTKFile type="RectilinearGrid" version="1.0" byte_order="LittleEndian" '
                'header_type="UInt64">\n'
                f'  <RectilinearGrid WholeExtent="{extent}">\n    <Piece Extent="{extent}">\n      <PointData>\n')
        for name, values in arrays.items():
            # VTK counts x fastest, then y, then z, with the components of a point together
            f.write(_data_array(name, np.transpose(values, (3, 2, 1, 0)), 3))
        f.write('      </PointData>\n      <Coordinates>\n')
        for axis, line in zip("xyz", coordinates):
            f.write(_data_array(axis, line, 1, "Float64"))
        f.write('      </Coordinates>\n    </Piece>\n  </RectilinearGrid>\n</VTKFile>\n')
    return path


def write_pvd (path, steps):
    """A collection of the files of each frequency: steps [(frequency in GHz, file name)], as Palace counts them."""
    with open(path, "w", encoding="ascii") as f:
        f.write('<?xml version="1.0"?>\n<VTKFile type="Collection" version="0.1" byte_order="LittleEndian">\n'
                '  <Collection>\n')
        for ghz, name in steps:
            f.write(f'    <DataSet timestep="{ghz:.12g}" group="" part="0" file="{name}"/>\n')
        f.write('  </Collection>\n</VTKFile>\n')
    return path


# ------------------------------------------------------------------------------------------------------ the results

def read_fields (path):
    """Fields of a fields.pvd that convert() wrote"""
    from ...results import vtk
    from ...results.data import Fields, FieldStep
    fields = Fields(os.path.abspath(path), where="volume")
    match = re.match(r"^excitation_(\d+)", os.path.basename(os.path.dirname(fields.path)))
    fields.port = int(match.group(1)) if match else None
    for number, (ghz, file) in enumerate(vtk.read_collection(path), 1):
        fields.steps.append(FieldStep(number, "fields", ghz * 1e9, file))
    return fields


def field_note (path):
    match = re.match(r"^excitation_(\d+)", os.path.basename(os.path.dirname(path)))
    return f"port {match.group(1)}" if match else ""
