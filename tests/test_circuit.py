"""An equivalent circuit from S-parameters: gds2sim starts snp2le and reads what it says."""
import os

import numpy as np
import pytest

from gds2sim.results import circuit
from gds2sim.results.data import ResultError

OUTPUT = """[WARN] --tolerances ignored, the wideband inductors are fitted over the band
[ OK ] coil.s2p -> coil_inductor_wideband.cir  (ngspice, fit to 23.5 GHz, 2 segments, 2.1 s)
       note: wideband fit 0.01 GHz to 23.51 GHz, 2 coil segments, symmetric substrate network
       note: SRF 19.9 GHz (data 19.84 GHz)
       element values:
         R_s      = 1.23 Ω
         L_s      = 1.62 nH
         C_ox1    = 62.7 fF
""".splitlines()
STRUCTURES = ["inductor-pi        Inductor  (2-port)", "mim-cap            MIM capacitor  (2-port)"]


def test_what_snp2le_printed_is_read_in_parts():
    read = circuit.read_output(OUTPUT)
    assert [line[:6] for line in read["status"]] == ["[WARN]", "[ OK ]"]
    assert read["notes"] == ["wideband fit 0.01 GHz to 23.51 GHz, 2 coil segments, symmetric substrate network",
                             "SRF 19.9 GHz (data 19.84 GHz)"]
    assert read["element_values"] == {"R_s": "1.23 Ω", "L_s": "1.62 nH", "C_ox1": "62.7 fF"}


@pytest.fixture
def snp2le(monkeypatch):
    """in place of the program: answers as snp2le does and writes the netlist; .calls has the arguments"""
    calls = []

    def run(arguments, timeout):
        calls.append(arguments)
        if arguments[0] == "list-structures":
            return STRUCTURES, 0
        if "empty" in arguments[1]:
            return ["[FAIL] no file matches"], 0
        with open(arguments[arguments.index("-o") + 1], "w") as netlist:
            netlist.write(".SUBCKT coil p1 p2\n.ENDS\n")
        return OUTPUT, 0

    monkeypatch.setattr(circuit, "_run", run)
    monkeypatch.setattr(circuit, "installed", lambda: True)
    return calls


def test_the_structures(snp2le):
    assert circuit.structures() == [{"key": "inductor-pi", "description": "Inductor  (2-port)"},
                                    {"key": "mim-cap", "description": "MIM capacitor  (2-port)"}]


def test_a_fit_writes_the_netlist_next_to_the_file(tmp_path, snp2le):
    file = tmp_path / "my-coil.s2p"
    file.write_text("# GHz S RI R 50\n")
    result = circuit.fit(str(file), "inductor-pi", extraction_hz=5e9, from_hz=1e8, to_hz=2.5e10)
    assert result["netlist_file"] == str(tmp_path / "my_coil_inductor_pi.cir")      # a name that SPICE takes
    assert result["netlist"].startswith(".SUBCKT") and result["element_values"]["L_s"] == "1.62 nH"
    arguments = snp2le[-1]
    assert arguments[:4] == ["convert", str(file), "--mode", "structure"]
    for option, value in (("--structure", "inductor-pi"), ("--fext", "5GHz"), ("--fmin", "0.1GHz"), ("--fmax", "25GHz")):
        assert arguments[arguments.index(option) + 1] == value
    universal = circuit.fit(str(file), order=8, netlist_format="vacask")
    assert universal["structure"] == "universal" and universal["netlist_file"].endswith("my_coil_universal.inc")
    assert snp2le[-1][snp2le[-1].index("--mode") + 1] == "universal" and "--structure" not in snp2le[-1]


def test_what_is_refused(tmp_path, snp2le):
    file = tmp_path / "coil.s2p"
    file.write_text("# GHz S RI R 50\n")
    with pytest.raises(ResultError, match="no structure 'coil'. It has: inductor-pi, mim-cap"):
        circuit.fit(str(file), "coil")
    with pytest.raises(ResultError, match="netlist_format 'pdf'"):
        circuit.fit(str(file), netlist_format="pdf")
    with pytest.raises(ResultError, match="is not a file"):
        circuit.fit(str(tmp_path / "none.s2p"))
    empty = tmp_path / "empty.s2p"
    empty.write_text("")
    with pytest.raises(ResultError, match="wrote no netlist:\n.FAIL. no file matches"):
        circuit.fit(str(empty), "mim-cap")


def test_a_netlist_of_an_earlier_fit_does_not_count(tmp_path, snp2le, monkeypatch):
    file = tmp_path / "coil.s2p"
    file.write_text("# GHz S RI R 50\n")
    circuit.fit(str(file), "inductor-pi")
    monkeypatch.setattr(circuit, "_run", lambda arguments, timeout: (STRUCTURES if arguments[0] == "list-structures"
                                                                     else ["Traceback ..."], 1))
    with pytest.raises(ResultError, match="wrote no netlist"):
        circuit.fit(str(file), "inductor-pi")


def test_without_snp2le(tmp_path, monkeypatch):
    monkeypatch.setattr(circuit, "installed", lambda: False)
    with pytest.raises(ResultError, match="pip install snp2le"):
        circuit.structures()


def test_the_command_for_the_window(tmp_path, snp2le):
    file = tmp_path / "coil.s2p"
    file.write_text("# GHz S RI R 50\n")
    command = circuit.plot_command(str(file), "mim-cap")
    assert command[1:5] == ["-m", "snp2le", "-b", "convert"] and command[-1] == "--plot"


def test_a_real_fit(tmp_path):
    """A coil of 1 nH and 2 ohm with 50 fF to ground at each end, fitted with the pi model at 2 GHz."""
    if not circuit.installed():
        pytest.skip("snp2le is not installed")
    file = tmp_path / "coil.s2p"
    lines = ["# Hz S RI R 50"]
    for frequency in np.linspace(1e8, 2e10, 200):
        w = 2 * np.pi * frequency
        series, shunt = 1 / (2.0 + 1j * w * 1e-9), 1j * w * 50e-15
        y = np.array([[series + shunt, -series], [-series, series + shunt]])
        s = (np.eye(2) - 50 * y) @ np.linalg.inv(np.eye(2) + 50 * y)
        lines.append(" ".join([f"{frequency:.6e}"] + [f"{part:.12e}" for value in (s[0, 0], s[1, 0], s[0, 1], s[1, 1])
                                                      for part in (value.real, value.imag)]))
    file.write_text("\n".join(lines) + "\n")
    assert "inductor-pi" in [entry["key"] for entry in circuit.structures()]
    result = circuit.fit(str(file), "inductor-pi", extraction_hz=2e9)
    assert os.path.isfile(result["netlist_file"]) and ".SUBCKT coil_inductor_pi" in result["netlist"]
    assert result["element_values"]["L_s"].split() == ["1", "nH"] and result["element_values"]["R_s"].split() == ["2", "Ω"]
