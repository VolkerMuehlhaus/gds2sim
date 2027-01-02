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
"""Help > Check for updates: the installed versions, the newest ones on PyPI, and a button that updates setupSim.
A solver that setupSim installed (MoM 2.5D) has a row too, and if there is a newer release, a button that opens the
check window of its simulator, which replaces it.

PyPI, and GitHub for the solver, are asked when this window opens, in a thread, and at no other time. What can be
updated and how: update.py.
"""

import os
import subprocess
import sys
import threading

from PySide6.QtCore import QObject, QProcess, Qt, Signal
from PySide6.QtWidgets import (QApplication, QDialog, QDialogButtonBox, QGridLayout, QLabel, QMessageBox, QPushButton,
                               QVBoxLayout)

if __package__ in (None, ""):
    import update
    from solver_check import SolverCheckDialog
else:
    from . import update
    from .solver_check import SolverCheckDialog

LABELS = {"setupsim": "setupSim"}
OFFLINE = "PyPI could not be reached, so the newest versions are not known. Is there an internet connection?"
RUNNING = "A simulation, meshing or Model Fit is still running. Update setupSim when it is finished."
SOLVER_EARLIER = ("{solver}, the solver of {label} models, is the one of an earlier setupSim. \"Update {solver}\" "
                  "replaces it with the newest release.")
SOLVER_NEWER = "There is a newer {solver}, the solver of {label} models. \"Update {solver}\" installs it."
SOLVER_UNFIT = "{newest}, needs a newer setupSim"


class Answer(QObject):
    """Brings the versions from the thread to the window: those of the packages, and {name of the simulator: what
    update.newest_solver() says}. No parent: the window may be closed before the answer comes."""
    ready = Signal(dict, dict)


class VersionWindow(QDialog):
    def __init__(self, main_window):
        super().__init__(main_window)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setWindowTitle("Check for updates")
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
        # the solvers that setupSim installed
        self.solvers = update.solvers()
        for row, (simulator, here) in enumerate(self.solvers, start=grid.rowCount()):
            grid.addWidget(QLabel(f"{simulator.own_environment.SOLVER} ({simulator.label})"), row, 0)
            version = QLabel(here["version"])
            version.setTextInteractionFlags(Qt.TextSelectableByMouse)
            grid.addWidget(version, row, 1)
            self.newest_labels[simulator.name] = QLabel("...")
            grid.addWidget(self.newest_labels[simulator.name], row, 2)
        grid.setColumnStretch(2, 1)
        layout.addLayout(grid)

        self.status = QLabel("Looking for newer versions ...")
        python = QLabel(f"Python {sys.version.split()[0]} in {sys.prefix}")
        python.setTextInteractionFlags(Qt.TextSelectableByMouse)
        for label in (self.status, python):
            label.setWordWrap(True)
            label.setMinimumWidth(440)
            layout.addWidget(label)
        layout.addStretch(1)

        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.close)
        self.update_button = QPushButton("Update and restart")
        self.update_button.clicked.connect(self.start_update)
        buttons.addButton(self.update_button, QDialogButtonBox.ActionRole)
        self.update_button.setVisible(False)        # after addButton(), which shows it
        self.solver_buttons = []
        for simulator, here in self.solvers:
            button = QPushButton(f"Update {simulator.own_environment.SOLVER}...")
            button.clicked.connect(lambda checked=False, simulator=simulator: self.update_solver(simulator))
            buttons.addButton(button, QDialogButtonBox.ActionRole)
            button.setVisible(False)
            self.solver_buttons.append((button, simulator, here["earlier"]))
        self.newer_solvers = {}         # name of the simulator -> newer release
        layout.addWidget(buttons)

        answer = Answer()
        answer.ready.connect(self.show_newest)
        self.look_up = threading.Thread(target=self._ask, args=(answer, list(self.have), [solver for solver, _ in self.solvers]),
                                        daemon=True)
        self.look_up.start()

    @staticmethod
    def _ask(answer, names, simulators):
        latest = {}
        try:
            for name in names:
                latest[name] = update.newest(name)
        except Exception:       # no internet, a proxy, an answer that is no JSON: all the same for the user
            latest = {}
        solvers = {}
        for simulator in simulators:
            try:
                solvers[simulator.name] = update.newest_solver(simulator)
            except Exception:
                pass
        answer.ready.emit(latest, solvers)

    def show_newest(self, latest, solvers):
        for name in self.have:
            self.newest_labels[name].setText(latest.get(name) or "unknown")
        for _, simulator, _ in self.solver_buttons:
            release, how = solvers.get(simulator.name, ("unknown", ""))
            self.newest_labels[simulator.name].setText(
                SOLVER_UNFIT.format(newest=release) if how == "unfit" else release)
            if how == "newer":
                self.newer_solvers[simulator.name] = release
        self.packages = update.newer(self.have, latest)
        reason = update.why_not()
        can_update = False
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
            can_update = True
        if not can_update:
            # an older solver. Not next to a newer setupSim, which can need another one
            for button, simulator, earlier in self.solver_buttons:
                if earlier or simulator.name in self.newer_solvers:
                    button.setVisible(True)
                    text += "\n\n" + (SOLVER_EARLIER if earlier else SOLVER_NEWER).format(
                        solver=simulator.own_environment.SOLVER, label=simulator.label)
        self.status.setText(text)
        self._fit_height()

    def _fit_height(self):
        """adjustSize() for the wrapped texts: it asks for a height that is too small for them first, and Qt then
        prints a warning on Windows."""
        layout = self.layout()
        layout.invalidate()
        width = self.sizeHint().width()
        self.resize(width, layout.totalHeightForWidth(width))

    def update_solver(self, simulator):
        """The check window of the simulator: it says what is there, and its button replaces the solver."""
        window = self.main_window
        self.close()
        window.check_own_environment(simulator, newest=self.newer_solvers.get(simulator.name, ""))

    def start_update(self):
        window = self.main_window
        if window.create_model_tab.process_running():
            QMessageBox.information(self, "Update", RUNNING)
            return
        packages = list(self.packages)
        # a model without a file would be gone after the restart; then the question of Exit about unsaved changes
        if not window.confirm_model_without_file() or not window.close():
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
