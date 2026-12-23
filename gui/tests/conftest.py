"""The tests neither read nor change what the designer chose for this computer, and no window starts to look for the
engines of openEMS by itself."""
import json
import os
import tempfile

import pytest

from gds2sim.simulators.openems import engines, python_modules

os.environ[engines.CHOICE_ENV] = os.path.join(tempfile.mkdtemp(prefix="setupsim_tests_"), "openems.json")
with open(engines.choice_path(), "w") as f:
    json.dump({"seen": engines.installed_version()}, f)


@pytest.fixture(autouse=True)
def openems_modules_are_there(monkeypatch):
    """For the window, the Python modules of openEMS are installed and load, also where they are not (GitHub). A test
    that is about missing modules replaces these again."""
    monkeypatch.setattr(python_modules, "missing", lambda: [])
    monkeypatch.setattr(python_modules, "load_error", lambda: "")
