"""The tests don't read or change what the designer chose for this computer."""
import os
import tempfile

import pytest

_folder = tempfile.mkdtemp(prefix="gds2sim_tests_")
os.environ["GDS2SIM_OPENEMS"] = os.path.join(_folder, "openems.json")
os.environ["GDS2SIM_RUNS"] = os.path.join(_folder, "runs")      # nor the list of the runs that are going on
os.environ["GDS2SIM_MOM25D"] = os.path.join(_folder, "mom25d.json")      # nor where mom25d is


@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(items):
    """The fixtures with the name "solved" run openEMS: their tests are slow ones (pyproject.toml)."""
    for item in items:
        if "solved" in getattr(item, "fixturenames", ()):
            item.add_marker(pytest.mark.slow)
