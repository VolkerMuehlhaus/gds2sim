"""The tests don't read or change what the designer has on this computer: the engine choice, the list of runs, the
targets file."""
import os
import tempfile

_folder = tempfile.mkdtemp(prefix="gds2sim_mcp_tests_")
os.environ["GDS2SIM_OPENEMS"] = os.path.join(_folder, "openems.json")
os.environ["GDS2SIM_RUNS"] = os.path.join(_folder, "runs")
os.environ["GDS2SIM_TARGETS"] = os.path.join(_folder, "targets.toml")       # no such file: this computer and its WSL
