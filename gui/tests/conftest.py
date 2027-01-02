"""The tests neither read nor change what the designer chose for this computer, and no window starts to look for the
engines of openEMS by itself. Every test starts without settings from an earlier one, so the order of the tests doesn't
matter."""
import gc
import json
import os
import sys
import tempfile

import pytest
from PySide6 import QtCore

from gds2sim.simulators.openems import engines, python_modules

_folder = tempfile.mkdtemp(prefix="setupsim_tests_")
os.environ[engines.CHOICE_ENV] = os.path.join(_folder, "openems.json")
os.environ["GDS2SIM_RUNS"] = os.path.join(_folder, "runs")      # nor the list of the runs that are going on
os.environ["GDS2SIM_MOM25D"] = os.path.join(_folder, "mom25d.json")      # nor where mom25d is
with open(engines.choice_path(), "w") as f:
    json.dump({"seen": engines.installed_version()}, f)

# Before a module of the program takes QSettings from PySide6: the tests have their own stored settings, in a folder that
# is deleted at the end. Else the recent files of the tests push those of the user out of the lists, 10 files each.
SETTINGS_FOLDER = tempfile.TemporaryDirectory(prefix="test_settings_", ignore_cleanup_errors=True)


class OwnSettings(QtCore.QSettings):
    def __init__(self, organization, application):
        super().__init__(QtCore.QSettings.IniFormat, QtCore.QSettings.UserScope, organization, application)


QtCore.QSettings.setPath(QtCore.QSettings.IniFormat, QtCore.QSettings.UserScope, SETTINGS_FOLDER.name)
QtCore.QSettings = OwnSettings


@pytest.fixture(autouse=True)
def no_settings_from_an_earlier_test():
    """saved_values is one dictionary per application for the whole process: the program opens one window, the tests
    open many. Only where the module is loaded already: some tests check what an import loads."""
    for name in ("setupsim.setupEM", "setupsim.setupThermal"):
        module = sys.modules.get(name)
        if module is not None:
            module.saved_values.clear()


@pytest.fixture(autouse=True, scope="module")
def no_windows_left_for_the_end():
    """The tests leave windows that nothing refers to any more. Qt deletes them after each file, as it does in the
    program (WA_DeleteOnClose, deleteLater()), and not Python: PySide makes a Python object for each entry of a filled
    layout that goes into another layout. When Python frees such an entry before its layout, the layout still has it, and
    Qt crashes at the next widget that goes (exit code 139). That depends on earlier collections, and so on which test
    files run together (found 2027-01-02 with the version window)."""
    yield
    widgets = sys.modules.get("PySide6.QtWidgets")
    if widgets is not None and isinstance(widgets.QApplication.instance(), widgets.QApplication):
        for window in widgets.QApplication.topLevelWidgets():
            if window.parent() is None:         # the others are windows inside of Qt, e.g. the list of a combo box
                window.deleteLater()
        window = None
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
    gc.collect()


@pytest.fixture(autouse=True)
def openems_modules_are_there(monkeypatch):
    """For the window, the Python modules of openEMS are installed and load, also where they are not (GitHub). A test
    that is about missing modules replaces these again."""
    monkeypatch.setattr(python_modules, "missing", lambda: [])
    monkeypatch.setattr(python_modules, "load_error", lambda: "")
