"""The tests don't read or change what the designer chose for this computer."""
import os
import tempfile

os.environ["GDS2SIM_OPENEMS"] = os.path.join(tempfile.mkdtemp(prefix="gds2sim_tests_"), "openems.json")
