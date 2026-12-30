"""Reading result files: Touchstone, the VTK files for ParaView, and the files of each simulator. The files are
made up here, in the forms that Palace 0.20 and Elmer 26.2 write."""
import json
import os
import struct

import numpy as np
import pytest

from gds2sim import results, simulators
from gds2sim.results import vtk
from gds2sim.simulators import elmer_results
from gds2sim.simulators.elmer_thermal import results as thermal_results
from gds2sim.simulators.palace import results as palace_results


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return str(path)


# ------------------------------------------------------------------------------------------------------ Touchstone

def test_touchstone_with_two_ports_has_s21_before_s12(tmp_path):
    path = write(tmp_path / "line.s2p", "! made by a test\n#  GHZ S RI R 75\n"
                                        "1 0.11 0.0 0.21 0.1 0.12 0.2 0.22 0.3  ! a comment\n"
                                        "2.5 0.5 0 0.6 0 0.7 0 0.8 0\n")
    data = results.read_touchstone(path)
    assert (data.ports, data.z0, list(data.frequencies)) == (2, 75.0, [1e9, 2.5e9])
    assert data.value(1, 1)[0] == 0.11 and data.value(2, 1)[0] == 0.21 + 0.1j and data.value(1, 2)[0] == 0.12 + 0.2j
    assert data.value(2, 2)[1] == 0.8


def test_touchstone_in_db_and_in_magnitude_and_over_several_lines(tmp_path):
    # three ports: one row of the matrix per line, S11 S12 S13 first
    db = write(tmp_path / "a.s3p", "# MHz S DB R 50\n"
                                   "100 -20 0   -6.0206 90  -40 180\n"
                                   "    0 0     -20 0       -20 0\n"
                                   "    0 0     0 0         0 -90\n")
    data = results.read_touchstone(db)
    assert data.frequencies[0] == 100e6 and data.s.shape == (1, 3, 3)
    assert data.value(1, 1)[0] == pytest.approx(0.1) and data.value(1, 2)[0] == pytest.approx(0.5j, abs=1e-6)
    assert data.value(1, 3)[0] == pytest.approx(-0.01) and data.value(3, 3)[0] == pytest.approx(-1j)
    assert data.db(1, 2)[0] == pytest.approx(-6.0206)
    magnitude = write(tmp_path / "b.s1p", "# HZ S MA\n5 0.5 180\n")
    assert results.read_touchstone(magnitude).value(1, 1)[0] == pytest.approx(-0.5)
    # without an option line: GHz, magnitude and angle, 50 ohm
    plain = results.read_touchstone(write(tmp_path / "c.s1p", "5 0.5 0\n"))
    assert (plain.frequencies[0], plain.z0, plain.value(1, 1)[0]) == (5e9, 50.0, 0.5)


@pytest.mark.parametrize("name, text, words", [
    ("y.s1p", "# GHZ Y RI R 50\n1 0 0\n", "Y-parameters"),
    ("lower.s2p", "[Version] 2.0\n# GHZ S RI R 50\n[Number of Ports] 2\n[Matrix Format] Lower\n"
                  "[Network Data]\n1 0 0 0 0 0 0\n", "matrix format 'Lower'"),
    ("mixed.s2p", "[Version] 2.0\n# GHZ S RI R 50\n[Number of Ports] 2\n[Mixed-Mode Order] D1,2 C1,2\n"
                  "[Network Data]\n1 0 0 0 0 0 0 0 0\n", "mixed-mode data"),
    ("few.s2p", "[Version] 2.0\n# GHZ S RI R 50\n[Number of Ports] 2\n[Reference] 50\n"
                "[Network Data]\n1 0 0 0 0 0 0 0 0\n", "1 values for 2 ports"),
    ("short.s2p", "# GHZ S RI R 50\n1 0 0 0 0\n", "don't fit 2 ports"),
    ("empty.s2p", "# GHZ S RI R 50\n", "don't fit 2 ports"),
    ("text.s1p", "# GHZ S RI R 50\n1 0 nothing\n", "not a number"),
    ("line.txt", "1 0 0\n", "number of ports"),
])
def test_a_touchstone_file_that_is_not_read_says_why(tmp_path, name, text, words):
    with pytest.raises(results.ResultError, match=words):
        results.read_touchstone(write(tmp_path / name, text))


def test_a_result_reads_its_file_and_passes_its_note_on(tmp_path):
    path = write(tmp_path / "line_deembedded.s1p", "# GHZ S RI R 50\n1 0.5 0\n")
    data = results.Result("S-parameters", path, "de-embedded").read()
    assert (data.note, data.path, data.value(1, 1)[0]) == ("de-embedded", path, 0.5)
    with pytest.raises(results.ResultError, match="not readable"):
        results.Result("S-parameters", str(tmp_path / "missing.s1p")).read()
    with pytest.raises(results.ResultError, match="Don't know how to read"):
        results.Result("something new", path).read()


# ------------------------------------------------------------------------------------------------------- VTK files

def write_vtu(path, points, arrays, header="UInt32"):
    """A .vtu file with raw appended data, as Elmer writes it."""
    blob, lines = b"", []

    def add(values, dtype):
        nonlocal blob
        offset = len(blob)
        data = np.asarray(values, dtype=dtype).tobytes()
        blob += struct.pack("<I" if header == "UInt32" else "<Q", len(data)) + data
        return offset

    for name, values in arrays.items():
        lines.append(f'<DataArray type="Float64" Name="{name}" NumberOfComponents="1" format="appended" '
                     f'offset="{add(values, "<f8")}"/>')
    offset = add(points, "<f8")
    text = ('<?xml version="1.0"?>\n<VTKFile type="UnstructuredGrid" version="0.1" byte_order="LittleEndian"'
            + (' header_type="UInt64"' if header == "UInt64" else '') + '>\n<!-- Elmer version: 26.2 -->\n'
            f'<UnstructuredGrid><Piece NumberOfPoints="{len(points)}" NumberOfCells="0">\n<PointData>\n'
            + "\n".join(lines) + '\n</PointData>\n<Points>\n'
            f'<DataArray type="Float64" NumberOfComponents="3" format="appended" offset="{offset}"/>\n</Points>\n'
            '</Piece></UnstructuredGrid>\n<AppendedData encoding="raw">\n_')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(text.encode() + blob + b"\n</AppendedData>\n</VTKFile>\n")
    return str(path)


def write_pvtu(path, sources, arrays=("temperature",)):
    return write(path, '<?xml version="1.0"?>\n<VTKFile type="PUnstructuredGrid" version="0.1">\n<PUnstructuredGrid>\n'
                 + ('<PPointData>\n' + "".join(f'<PDataArray type="Float64" Name="{name}"/>\n' for name in arrays)
                    + '</PPointData>\n' if arrays else '')
                 + "".join(f'<Piece Source="{source}"/>\n' for source in sources)
                 + '</PUnstructuredGrid>\n</VTKFile>\n')


@pytest.mark.parametrize("header", ["UInt32", "UInt64"])
def test_points_and_values_of_a_vtu_file(tmp_path, header):
    path = write_vtu(tmp_path / "a.vtu", [[0, 0, 0], [1e-6, 2e-6, 3e-6]],
                     {"temperature": [300, 350.5], "temperature loads": [0, 1]}, header)
    points, values = vtk.read_points(path)
    assert points.tolist() == [[0, 0, 0], [1e-6, 2e-6, 3e-6]] and values["temperature"].tolist() == [300, 350.5]
    assert vtk.point_arrays(path) == {"temperature", "temperature loads"}


def test_a_vtu_file_as_text(tmp_path):
    path = write(tmp_path / "a.vtu", '<VTKFile type="UnstructuredGrid"><UnstructuredGrid><Piece>'
                 '<PointData><DataArray type="Float64" Name="temperature" format="ascii">300 310</DataArray></PointData>'
                 '<Points><DataArray type="Float32" NumberOfComponents="3" format="ascii">0 0 0  1 2 3</DataArray>'
                 '</Points></Piece></UnstructuredGrid></VTKFile>')
    points, values = vtk.read_points(path)
    assert points.tolist() == [[0, 0, 0], [1, 2, 3]] and values["temperature"].tolist() == [300, 310]


def test_the_parts_of_a_run_with_several_processes_are_read_as_one(tmp_path):
    write_vtu(tmp_path / "t_1.vtu", [[0, 0, 0]], {"temperature": [300]})
    write_vtu(tmp_path / "t_2.vtu", [[1, 1, 1], [2, 2, 2]], {"temperature": [400, 320]})
    path = write_pvtu(tmp_path / "t.pvtu", ["t_1.vtu", "t_2.vtu"])
    points, values = vtk.read_points(path)
    assert len(points) == 3 and values["temperature"].tolist() == [300, 400, 320]
    assert vtk.point_arrays(path) == {"temperature"}
    assert vtk.point_arrays(write_pvtu(tmp_path / "mesh.pvtu", [], arrays=())) == set()


def test_a_vtu_file_that_is_not_readable_says_so(tmp_path):
    cut = write_vtu(tmp_path / "cut.vtu", [[0, 0, 0]], {"temperature": [300]})
    with open(cut, "rb") as f:
        content = f.read()
    with open(cut, "wb") as f:
        f.write(content[:content.index(b"_") + 6])      # a file that is still being written
    with pytest.raises(results.ResultError, match="not readable"):
        vtk.read_points(cut)
    with pytest.raises(results.ResultError, match="not readable"):
        vtk.read_points(str(tmp_path / "missing.vtu"))
    assert vtk.point_arrays(str(tmp_path / "missing.vtu")) is None


# ---------------------------------------------------------------------------------------------------------- Palace

PORT_S_HEADER = ("        f (GHz),             |S[1][1]| (dB),        arg(S[1][1]) (deg.),"
                 "             |S[2][1]| (dB),        arg(S[2][1]) (deg.)\n")


def palace_pass(folder, unknowns, s21_db, seconds=10.0, iterations=40, solves=2, indicator=True):
    write(folder / "palace.json", json.dumps({
        "ElapsedTime": {"Durations": {"Total": seconds}}, "PeakMemoryMegabytes": {"Total": 2048.0},
        "Problem": {"DegreesOfFreedom": unknowns, "MeshElements": unknowns // 7},
        "LinearSolver": {"TotalSolves": solves, "TotalIts": iterations}}))
    if indicator:
        write(folder / "error-indicators.csv", "                       Norm,                    Minimum,"
              "                    Maximum,                       Mean\n"
              "        +1.5e-01,        +1.2e-05,        +9.3e-03,        +7.8e-04\n")
    write(folder / "port-S.csv", PORT_S_HEADER + f" 1.0e+01, -20.0, 0.0, {s21_db}, 0.0\n 2.0e+01, -20.0, 0.0, {s21_db}, 0.0\n")


def test_summary_of_a_palace_run(tmp_path):
    output = tmp_path / "line_data" / "output" / "line"
    palace_pass(output, 70000, -0.5)
    write(tmp_path / "line_data" / "config.json", json.dumps({
        "Problem": {"Output": "output/line"}, "Solver": {"Linear": {"MaxIts": 400, "ComplexCoarseSolve": True}}}))
    found = [r for r in simulators.get("palace").results(str(tmp_path)) if r.kind == "run summary"]
    assert [os.path.relpath(r.path, tmp_path).replace("\\", "/") for r in found] == ["line_data/output/line/palace.json"]
    summary = found[0].read()
    assert not summary.refined and summary.final is summary.passes[0]
    one = summary.final
    assert (one.label, one.unknowns, one.mesh_elements, one.seconds, one.peak_ram_gb) == ("Final", 70000, 10000, 10.0, 2.0)
    assert (one.solves, one.iterations_per_solve, one.error_norm, one.error_max, one.max_delta_s) == (2, 20.0, 0.15, 0.0093, None)
    assert (summary.max_iterations, summary.complex_coarse_solve, summary.warnings()) == (400, True, [])


def test_summary_of_a_palace_run_with_mesh_refinement(tmp_path):
    output = tmp_path / "output" / "line"
    palace_pass(output / "iteration1", 1000, -6.0206)       # |S21| = 0.5
    palace_pass(output / "iteration2", 2000, -1.9382)       # 0.8
    palace_pass(output / "iteration10", 3000, -1.9382, indicator=False)
    palace_pass(output, 4000, -0.9151)                      # 0.9
    summary = palace_results.read_summary(str(output / "palace.json"))
    assert summary.refined and [p.label for p in summary.passes] == ["iteration1", "iteration2", "iteration10", "Final"]
    assert [p.unknowns for p in summary.passes] == [1000, 2000, 3000, 4000]
    assert [p.max_delta_s for p in summary.passes] == [None, pytest.approx(0.3, abs=1e-4), pytest.approx(0.0, abs=1e-9),
                                                       pytest.approx(0.1, abs=1e-4)]
    assert summary.passes[2].error_norm is None
    # no file tells the limits of the solver here
    assert (summary.max_iterations, summary.complex_coarse_solve) == (None, None)
    # the passes are no results of their own
    found = [r for r in simulators.get("palace").results(str(tmp_path)) if r.kind == "run summary"]
    assert [r.path for r in found] == [str(output / "palace.json")]


def test_palace_noted_its_input_in_the_output_folder(tmp_path):
    output = tmp_path / "output" / "line"
    palace_pass(output, 1000, -1.0, iterations=500)
    write(output / "config_resolved.json", json.dumps({"Solver": {"Linear": {"MaxIts": 300}}}))
    summary = palace_results.read_summary(str(output / "palace.json"))
    assert (summary.max_iterations, summary.complex_coarse_solve) == (300, False)
    warning, = summary.warnings()
    assert "250 iterations per solve" in warning and "(300)" in warning and "complex_coarse_solve" in warning


def test_a_summary_that_is_not_there_yet(tmp_path):
    write(tmp_path / "palace.json", '{"ElapsedTime": {')
    for name in ("palace.json", "none.json"):
        with pytest.raises(results.ResultError, match="Has the simulation ended"):
            palace_results.read_summary(str(tmp_path / name))


def test_s_parameters_as_palace_writes_them(tmp_path):
    path = write(tmp_path / "port-S.csv", PORT_S_HEADER + " 1.0e+01, -20.0, 180.0, -6.0206, 90.0\n 2.0e+01, -20.0\n")
    frequencies, values = palace_results.read_port_s(path)      # the last line is not finished
    assert frequencies.tolist() == [10e9] and sorted(values) == [(1, 1), (2, 1)]
    assert values[(1, 1)][0] == pytest.approx(-0.1) and values[(2, 1)][0] == pytest.approx(0.5j, abs=1e-6)
    assert palace_results.read_port_s(str(tmp_path / "missing.csv")) is None
    assert palace_results.read_port_s(write(tmp_path / "empty.csv", PORT_S_HEADER)) is None
    assert palace_results.max_delta_s(None, (frequencies, values)) is None


def pvd(path, steps):
    return write(path, '<?xml version="1.0"?>\n<VTKFile type="Collection" version="2.2">\n<Collection>\n'
                 + "".join(f'<DataSet timestep="{timestep}" group="" part="0" file="{file}" name="mesh"/>\n'
                           for timestep, file in steps) + '</Collection>\n</VTKFile>\n')


def test_fields_of_palace(tmp_path):
    folder = tmp_path / "output" / "line" / "paraview"
    volume = folder / "driven" / "excitation_2"
    write_pvtu(volume / "Cycle000001" / "data.pvtu", [], arrays=("E_real", "E_imag", "B_real"))
    write_pvtu(volume / "Cycle000002" / "data.pvtu", [], arrays=("E_real", "E_imag", "B_real"))
    write_pvtu(volume / "Cycle000003" / "data.pvtu", [], arrays=("Indicator", "Rank"))
    pvd(volume / "excitation_2.pvd", [("77.5", "Cycle000002/data.pvtu"), ("6", "Cycle000001/data.pvtu"),
                                      ("999", "Cycle000003/data.pvtu")])
    pvd(folder / "driven_boundary" / "excitation_2" / "excitation_2.pvd", [])
    found = [r for r in simulators.get("palace").results(str(tmp_path)) if r.kind == "fields"]
    assert [r.note for r in found] == ["port 2", "port 2, on the boundaries"]
    fields = found[0].read()
    assert (fields.port, fields.where, fields.note) == (2, "volume", "port 2")
    assert [(s.number, s.what, s.frequency_hz) for s in fields.steps] == [
        (1, "fields", 6e9), (2, "fields", 77.5e9), (3, "error indicator", None)]
    assert fields.frequencies == [6e9, 77.5e9]
    assert fields.steps[0].file == str(volume / "Cycle000001" / "data.pvtu")
    boundary = found[1].read()
    assert (boundary.port, boundary.where, boundary.steps) == (2, "boundaries", [])


# ----------------------------------------------------------------------------------------------------------- Elmer

def test_fields_of_elmer_em_take_their_frequencies_from_the_model(tmp_path):
    write(tmp_path / "frequencies.dat", "1  1.000e+10\n2  2.000e+10\n")
    pvd(tmp_path / "mesh" / "fields.pvd", [("1", "fields_t0001.vtu"), ("2", "fields_t0002.vtu"), ("3", "fields_t0003.vtu")])
    fields, = [r for r in simulators.get("elmer").results(str(tmp_path)) if r.kind == "fields"]
    data = fields.read()
    assert [(s.number, s.what, s.frequency_hz) for s in data.steps] == [(1, "fields", 1e10), (2, "fields", 2e10),
                                                                         (3, "fields", None)]
    assert data.port is None and data.steps[1].file == str(tmp_path / "mesh" / "fields_t0002.vtu")


CASE = """Header
  Mesh DB "mesh" "."
End

Body Force 1
  Name = "source_201"
  Volumetric Heat Source = -distribute 0.25
End

Body Force 2
  Volumetric Heat Source = -distribute 0.75
End

Equation 1
  Active Solvers(1) = 1   ! Heat Equation
End

Boundary Condition 1
  Name = "constanttemp_202"
  Temperature = Real 300.0
End

Boundary Condition 2
  Name = "constanttemp_bottom"
  Temperature = Real 350
End
"""
HEATFLOW_NAMES = """Metadata for SaveScalars file: mesh/../thermal_heatflow.dat
Elmer version: 26.2

Variables in columns of matrix:
   1: boundary sum: temperature loads over bc heatflow_constanttemp_202
   2: boundary sum: temperature loads over bc heatflow_constanttemp_bottom
"""


def thermal_model(folder):
    write(folder / "case.sif", CASE)
    write(folder / "thermal_results.dat", "   2.9E+002   3.1E+002\n   3.000000000000E+002   4.125000000000E+002\n")
    write(folder / "thermal_heatflow.dat", "  -0.8  -0.2\n")
    write(folder / "thermal_heatflow.dat.names", HEATFLOW_NAMES)
    return {r.kind + ("" if r.path.endswith(".dat") else " field"): r
            for r in simulators.get("elmer_thermal").results(str(folder))}


def test_temperatures_of_a_thermal_run(tmp_path):
    write_vtu(tmp_path / "thermal_results_t0001.vtu", [[0, 0, 0], [10e-6, -2e-6, 150e-6], [5e-6, 5e-6, 5e-6]],
              {"temperature loads": [9000, 0, 0], "temperature": [300, 412.5, 350]})
    found = thermal_model(tmp_path)
    data = found["temperatures"].read()
    assert (data.lowest_k, data.highest_k, data.note) == (300.0, 412.5, "lowest and highest")
    assert data.highest_at_um == pytest.approx((10, -2, 150))
    field = found["temperatures field"].read()
    assert [(s.what, s.file) for s in field.steps] == [("temperatures", str(tmp_path / "thermal_results_t0001.vtu"))]


def test_temperatures_of_a_run_with_several_processes(tmp_path):
    write_vtu(tmp_path / "thermal_results_1_t0001.vtu", [[0, 0, 0]], {"temperature": [300]})
    write_vtu(tmp_path / "thermal_results_2_t0001.vtu", [[1e-6, 0, 0], [2e-6, 0, 0]], {"temperature": [400, 412.5]})
    write_pvtu(tmp_path / "thermal_results_t0001.pvtu", ["thermal_results_1_t0001.vtu", "thermal_results_2_t0001.vtu"])
    found = thermal_model(tmp_path)
    assert found["temperatures field"].path == str(tmp_path / "thermal_results_t0001.pvtu")
    assert found["temperatures"].read().highest_at_um == pytest.approx((2, 0, 0))


def test_temperatures_without_a_field_file_and_before_the_end_of_a_run(tmp_path):
    found = thermal_model(tmp_path)
    assert found["temperatures"].read().highest_at_um is None
    write(tmp_path / "thermal_results.dat", "")
    with pytest.raises(results.ResultError, match="Has the simulation ended"):
        found["temperatures"].read()


def test_heat_flow_of_a_thermal_run(tmp_path):
    flow = thermal_model(tmp_path)["heat flow"].read()
    assert flow.input_power_w == 1.0 and flow.total_w == pytest.approx(1.0)
    assert [(row.name, row.temperature_k, row.heat_out_w, row.share(flow.input_power_w)) for row in flow.rows] == [
        ("constanttemp_202", 300.0, 0.8, 0.8), ("constanttemp_bottom", 350.0, 0.2, 0.2)]
    # a file of another model next to it
    write(tmp_path / "thermal_heatflow.dat", "  -0.8\n")
    with pytest.raises(results.ResultError, match="1 values for 2 fixed temperatures"):
        thermal_results.read_heat_flow(str(tmp_path / "thermal_heatflow.dat"))
    os.remove(tmp_path / "thermal_heatflow.dat.names")
    with pytest.raises(results.ResultError, match="names of the columns"):
        thermal_results.read_heat_flow(str(tmp_path / "thermal_heatflow.dat"))


def test_device_temperatures_without_the_record_of_the_model(tmp_path):
    write(tmp_path / "thermal_sources.dat", "  300.0  310.0\n")
    result, = [r for r in simulators.get("elmer_thermal").results(str(tmp_path)) if r.kind == "device temperatures"]
    with pytest.raises(results.ResultError, match="thermal_sources.json"):
        result.read()


def test_tables_of_elmer(tmp_path):
    path = write(tmp_path / "table.dat", "  1.0  2.0\n\n  3.0  4.0E+000\n\n")
    assert elmer_results.last_row(path) == [3.0, 4.0]
    assert elmer_results.last_row(str(tmp_path / "missing.dat")) is None
    write(tmp_path / "table.dat.names", HEATFLOW_NAMES)
    assert elmer_results.column_names(path) == ["boundary sum: temperature loads over bc heatflow_constanttemp_202",
                                                "boundary sum: temperature loads over bc heatflow_constanttemp_bottom"]


# ------------------------------------------------------------------------------------------------- all simulators

def test_every_result_of_every_simulator_can_be_read(tmp_path):
    """A simulator that finds a file also says how it is read."""
    for name in ("output/line/line.s2p", "output/line/palace.json", "output/line/paraview/driven/excitation_1/excitation_1.pvd",
                 "mesh/fields_t0001.vtu", "thermal_results_t0001.vtu", "thermal_results.dat", "thermal_sources.dat",
                 "thermal_heatflow.dat"):
        write(tmp_path / name, "x")
    kinds = set()
    for name in simulators.names():
        for result in simulators.get(name).results(str(tmp_path)):
            assert result.reader is not None or result.kind == "S-parameters", (name, result)
            kinds.add(result.kind)
    assert kinds == {"S-parameters", "run summary", "fields", "temperatures", "device temperatures", "heat flow"}


@pytest.mark.parametrize("order, s21", [("21_12", 0.3), ("12_21", 0.2), (None, 0.3)])
def test_a_touchstone_file_of_version_2(tmp_path, order, s21):
    """Version 2 says in which order a file with two ports has S21 and S12, and has a reference impedance for each
    port, which can go on in the next line."""
    lines = ["[Version] 2.0", "# GHZ S RI R 50", "[Number of Ports] 2"]
    lines += [f"[Two-Port Data Order] {order}"] if order else []
    lines += ["[Number of Frequencies] 1", "[Reference] 100", "25", "[Network Data]", "1 0.1 0 0.3 0 0.2 0 0.4 0",
              "[Noise Data]", "1 2 3 4 5", "[End]"]
    path = tmp_path / "v2.s2p"
    path.write_text("\n".join(lines) + "\n")
    data = results.read_touchstone(str(path))
    assert data.z0 == (100.0, 25.0) and data.frequencies[0] == 1e9
    assert data.value(2, 1)[0] == pytest.approx(s21) and data.value(2, 2)[0] == pytest.approx(0.4)


def test_version_2_with_the_same_reference_at_all_ports(tmp_path):
    """One number then, as for a file of version 1; and the number of ports can come from the file (.ts)."""
    path = tmp_path / "three.ts"
    path.write_text("[Version] 2.0\n# GHZ S RI R 50\n[Number of Ports] 3\n[Reference] 75 75 75\n[Network Data]\n"
                    "1 0 0 0 0 0 0\n 0 0 0 0 0.5 0\n 0 0 0 0 0 0\n[End]\n")
    data = results.read_touchstone(str(path))
    assert data.z0 == 75.0 and data.ports == 3 and data.value(2, 3)[0] == pytest.approx(0.5)
