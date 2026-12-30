"""An equivalent circuit from S-parameters, with snp2le (https://github.com/iic-jku/snp2le) in its batch mode.

snp2le is a program of its own and is started as one: `python -m snp2le -b ...` with the Python of this process.
Nothing of it is imported here. `structures()` lists the circuits it knows, `fit()` writes the netlist and returns
what snp2le says about the fit, `plot_command()` is the command that shows data and model in snp2le's window.

Frequencies in Hz. A problem is a `ResultError` with a text for the designer.
"""
import importlib.util
import os
import re
import subprocess
import sys

from .data import ResultError

URL = "https://github.com/iic-jku/snp2le"
FORMATS = {"ngspice": ".cir", "xyce": ".cir", "vacask": ".inc"}
MISSING = ("snp2le is not installed in the Python environment of this program "
           f"({os.path.dirname(sys.executable)}): pip install snp2le ({URL}).")
_VALUE = re.compile(r"^\s+(\S+)\s+=\s+(.+?)\s*$")
_STATUS = ("[ OK ]", "[FAIL]", "[WARN]")


def installed():
    importlib.invalidate_caches()
    return importlib.util.find_spec("snp2le") is not None


def _command(arguments):
    if not installed():
        raise ResultError(MISSING)
    return [sys.executable, "-m", "snp2le", "-b", *arguments]


def _run(arguments, timeout):
    """(lines of the output, exit code)"""
    environment = dict(os.environ, PYTHONIOENCODING="utf-8")
    try:
        done = subprocess.run(_command(arguments), stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8",
                              errors="replace", env=environment, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise ResultError(f"snp2le did not end within {timeout} s.") from None
    except OSError as error:
        raise ResultError(f"snp2le could not be started: {error}") from None
    return [line for line in (done.stdout + done.stderr).splitlines() if line.strip()], done.returncode


def structures():
    """[{"key", "description"}]: the circuits with a fixed structure that snp2le knows, e.g. inductor-pi."""
    lines, _code = _run(["list-structures"], 120)
    found = []
    for line in lines:
        parts = line.split(None, 1)
        if parts and re.fullmatch(r"[a-z0-9-]+", parts[0]):
            found.append({"key": parts[0], "description": parts[1].strip() if len(parts) > 1 else ""})
    if not found:
        raise ResultError("snp2le did not list its structures:\n" + "\n".join(lines[-10:]))
    return found


def _frequency(value):
    return f"{float(value) / 1e9:.12g}GHz"


def _arguments(file, structure, extraction_hz, from_hz, to_hz, order, netlist_format, output_file):
    arguments = ["convert", file, "--mode", "structure" if structure else "universal", "--no-progress",
                 "--format", netlist_format, "-o", output_file]
    if structure:
        arguments += ["--structure", structure]
    for option, value in (("--fext", extraction_hz), ("--fmin", from_hz), ("--fmax", to_hz)):
        if value is not None:
            arguments += [option, _frequency(value)]
    if order is not None:
        arguments += ["--order", str(int(order))]
    return arguments


def _checked(file, structure, netlist_format, output_file):
    file = os.path.abspath(os.path.expanduser(file))
    if not os.path.isfile(file):
        raise ResultError(f"{file} is not a file.")
    if netlist_format not in FORMATS:
        raise ResultError(f"netlist_format '{netlist_format}' is not one of {', '.join(FORMATS)}.")
    if structure:
        known = [entry["key"] for entry in structures()]
        if structure not in known:
            raise ResultError(f"snp2le has no structure '{structure}'. It has: {', '.join(known)}.")
    if not output_file:
        base = os.path.splitext(file)[0]
        # the file name is the name of the subcircuit: only letters, digits and _
        name = re.sub(r"\W", "_", f"{os.path.basename(base)}_{structure or 'universal'}")
        output_file = os.path.join(os.path.dirname(base), name + FORMATS[netlist_format])
    return file, os.path.abspath(os.path.expanduser(output_file))


def read_output(lines):
    """What snp2le printed, in parts: {"status": the lines [ OK ] / [WARN] / [FAIL], "notes": what it says about the
    fit (range, self-resonance, peak Q of model and data), "element_values": {name: value with unit}}."""
    status, notes, values, in_values = [], [], {}, False
    for line in lines:
        text = line.strip()
        if text.startswith(_STATUS):
            status.append(text)
            in_values = False
        elif text.startswith("note:"):
            notes.append(text[5:].strip())
            in_values = False
        elif text.endswith("element values:"):
            in_values = True
        elif in_values and _VALUE.match(line):
            name, value = _VALUE.match(line).groups()
            values[name] = value
        else:
            in_values = False
    return {"status": status, "notes": notes, "element_values": values}


def fit(file, structure="", extraction_hz=None, from_hz=None, to_hz=None, order=None, netlist_format="ngspice",
        output_file="", timeout=900):
    """Fits a circuit to a Touchstone file and writes its netlist.

    structure: a key of structures() for a circuit with that structure, or "" for snp2le's universal model, a
    passive rational fit of any S-parameters without physical elements (order: its largest order).
    extraction_hz: the frequency at which a structure with single values is extracted (snp2le: 10 GHz).
    from_hz, to_hz: the range that is fitted, the whole file if None.
    Returns {"file", "structure", "netlist_file", "netlist", "status", "notes", "element_values", "output"};
    ResultError if snp2le wrote no netlist, with what it said."""
    file, output_file = _checked(file, structure, netlist_format, output_file)
    arguments = _arguments(file, structure, extraction_hz, from_hz, to_hz, order, netlist_format, output_file)
    before = os.stat(output_file).st_mtime_ns if os.path.isfile(output_file) else None
    lines, code = _run(arguments + ["--values"], timeout)
    result = {"file": file, "structure": structure or "universal", **read_output(lines)}
    written = os.path.isfile(output_file) and os.stat(output_file).st_mtime_ns != before
    if code != 0 or not written or any(line.startswith("[FAIL]") for line in result["status"]):
        raise ResultError("snp2le wrote no netlist:\n" + "\n".join(lines[-15:]))
    with open(output_file, encoding="utf-8", errors="replace") as netlist:
        result.update(netlist_file=output_file, netlist=netlist.read(), output=lines[-40:])
    return result


def plot_command(file, structure="", extraction_hz=None, from_hz=None, to_hz=None, order=None,
                 netlist_format="ngspice", output_file=""):
    """The command that fits again and shows data and model in the window of snp2le. A program starts it as a process
    of its own, which runs until the designer closes the window."""
    file, output_file = _checked(file, structure, netlist_format, output_file)
    return _command(_arguments(file, structure, extraction_hz, from_hz, to_hz, order, netlist_format, output_file)
                    + ["--plot"])
