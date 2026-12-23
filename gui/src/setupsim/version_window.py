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
"""Help > Version information: the installed versions, the newest ones on PyPI, and a button that updates setupSim.

PyPI is asked when this window opens, in a thread, and at no other time. What can be updated and how: update.py.
"""

import os
import subprocess
import sys
import threading

from PySide6.QtCore import QObject, QProcess, Qt, Signal
from PySide6.QtWidgets import (QApplication, QDialog, QDialogButtonBox, QGridLayout, QLabel, QMessageBox, QPushButton,
                               QVBoxLayout)

from gds2sim.scripting import old_names

if __package__ in (None, ""):
    import update
    from solver_check import SolverCheckDialog
else:
    from . import update
    from .solver_check import SolverCheckDialog

LABELS = {"setupsim": "setupSim"}
OFFLINE = "PyPI could not be reached, so the newest versions are not known. Is there an internet connection?"
RUNNING = "A simulation is still running. Update setupSim when it is finished."


def included_text():
    """Which state of the older packages is in this version: for bug reports."""
    from setupsim import SETUPEM_VERSION
    versions = [("setupEM", SETUPEM_VERSION)] + [(name, package.version) for name, package in old_names.PACKAGES.items()]
    return ("The code of setupSim and gds2sim started from older programs. This version has their changes up to "
            + ", ".join(f"{name} {version}" for name, version in versions)
            + ". These programs are not used and need not be installed.\n\n"
            + f"Python {sys.version.split()[0]} in {sys.prefix}")


class Answer(QObject):
    """Brings the versions from the thread to the window. No parent: the window may be closed before the answer comes."""
    ready = Signal(dict)


class VersionWindow(QDialog):
    def __init__(self, main_window):
        super().__init__(main_window)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setWindowTitle("Version information")
        self.main_window = main_window
        self.have = update.installed()
        self.packages = []

        layout = QVBoxLayout(self)
        grid = QGridLayout()
        grid.setHorizontalSpacing(30)
        for column, text in enumerate(("", "Installed", "Newest")):
            grid.addWidget(QLabel(f"<b>{text}</b>"), 0, column)
        self.newest_labels = {}
        for row, name in enumerate(update.OWN + update.OPTIONAL, start=1):
            grid.addWidget(QLabel(LABELS.get(name, name)), row, 0)
            version = QLabel(self.have.get(name, "not installed"))
            version.setTextInteractionFlags(Qt.TextSelectableByMouse)
            grid.addWidget(version, row, 1)
            self.newest_labels[name] = QLabel("..." if name in self.have else "")
            grid.addWidget(self.newest_labels[name], row, 2)
        grid.setColumnStretch(2, 1)
        layout.addLayout(grid)

        self.status = QLabel("Looking for newer versions ...")
        self.details = QLabel(included_text())
        for label in (self.status, self.details):
            label.setWordWrap(True)
            label.setMinimumWidth(440)
            layout.addWidget(label)
        self.details.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.details.setVisible(False)
        layout.addStretch(1)

        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.close)
        self.details_button = QPushButton("Details")
        self.details_button.setCheckable(True)
        self.details_button.setAutoDefault(False)
        self.details_button.toggled.connect(self._show_details)
        buttons.addButton(self.details_button, QDialogButtonBox.ActionRole)
        self.update_button = QPushButton("Update and restart")
        self.update_button.clicked.connect(self.start_update)
        buttons.addButton(self.update_button, QDialogButtonBox.ActionRole)
        self.update_button.setVisible(False)        # after addButton(), which shows it
        layout.addWidget(buttons)

        answer = Answer()
        answer.ready.connect(self.show_newest)
        self.look_up = threading.Thread(target=self._ask, args=(answer, list(self.have)), daemon=True)
        self.look_up.start()

    @staticmethod
    def _ask(answer, names):
        latest = {}
        try:
            for name in names:
                latest[name] = update.newest(name)
        except Exception:       # no internet, a proxy, an answer that is no JSON: all the same for the user
            latest = {}
        answer.ready.emit(latest)

    def show_newest(self, latest):
        for name in self.have:
            self.newest_labels[name].setText(latest.get(name) or "unknown")
        self.packages = update.newer(self.have, latest)
        reason = update.why_not()
        if not latest:
            text = OFFLINE
        elif reason:
            text = reason
        elif not self.packages:
            text = "setupSim is up to date."
        else:
            text = ("There is a newer version. The update closes setupSim, installs the new version from PyPI and starts "
                    "setupSim again. The solvers stay as they are. Let all simulations finish first.")
            self.update_button.setVisible(True)
        self.status.setText(text)
        self.adjustSize()

    def _show_details(self, on):
        self.details.setVisible(on)
        self.adjustSize()

    def start_update(self):
        window = self.main_window
        if window.create_model_tab.simulation_running():
            QMessageBox.information(self, "Update", RUNNING)
            return
        packages = list(self.packages)
        if not window.close():      # asks about unsaved changes
            return
        run_update(packages, window._current_config_file())


def run_update(packages, settings_file):
    """setupSim has just closed its window: update it and start it again."""
    if update.WINDOWS:
        subprocess.Popen(update.command(packages, settings_file, own_window=True), cwd=os.path.expanduser("~"),
                         creationflags=subprocess.CREATE_NEW_CONSOLE)
        return None
    app = QApplication.instance()
    app.setQuitOnLastWindowClosed(False)        # the main window is closed already, the next one not there yet
    window = UpdateWindow(packages, settings_file)
    window.show()
    app.setQuitOnLastWindowClosed(True)
    app.update_window = window                  # keeps it alive
    return window


class UpdateWindow(SolverCheckDialog):
    """Linux: shows the update while it runs, and closes when the new setupSim starts."""

    def __init__(self, packages, settings_file):
        program, *arguments = update.command(packages, settings_file)
        super().__init__("Update setupSim", "setupSim is updated. It starts again by itself.", program, arguments,
                         solver="setupSim")
        self.stop_button.setVisible(False)      # half an update would be worse than none
        self.close_button.setEnabled(False)

    def _finished(self, exit_code, exit_status):
        self._read_output()
        self.exit_code = exit_code
        self.close_button.setEnabled(True)
        if exit_code == 0 and exit_status == QProcess.NormalExit:
            self.close()
        else:
            self._set_status("The update did not work: see the output above.", "red")

    def _error(self, error):
        super()._error(error)
        self.close_button.setEnabled(self.process.state() == QProcess.NotRunning)

    def reject(self):       # the Escape key
        self.close()

    def closeEvent(self, event):
        # without the one of QDialog, which calls reject() and so close() again
        event.setAccepted(self.process.state() == QProcess.NotRunning)
