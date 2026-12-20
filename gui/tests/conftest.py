"""The tests neither read nor change what the designer chose for this computer, and no window starts to look for the
engines of openEMS by itself."""
import json
import os
import tempfile

from gds2sim.simulators.openems import engines

os.environ[engines.CHOICE_ENV] = os.path.join(tempfile.mkdtemp(prefix="setupsim_tests_"), "openems.json")
with open(engines.choice_path(), "w") as f:
    json.dump({"seen": engines.installed_version()}, f)
