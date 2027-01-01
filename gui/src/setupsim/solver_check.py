########################################################################
#
# Copyright 2025-2026 Volker Muehlhaus and IHP PDK Authors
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

"""
solver_check.py

setupEM's Simulator > Check Solver Installation... and setupThermal's Tools > Check Elmer
Installation...: run gds2palace's smoke test of the solver and show its output in a window.

- Palace: gds2palace's check_palace (a small thru line through run_palace and combine_snp, compared
  with stored values). On Windows it runs in WSL, with WSL's python3 (check_palace needs only the
  standard library) and the run_palace and combine_snp of a WSL login shell, as for a real run.
- Elmer: gds2palace's check_elmer (a small thermal model and, in setupEM, a small EM model, through
  ElmerGrid and ElmerSolver, compared with stored values). Elmer runs natively on Windows and Linux,
  as setupEM's run_elmer does.

- openEMS: whether its Python modules load (gds2sim.simulators.openems.python_modules). Its engines
  have a window of their own (engine_window.py).

When the check finds no solver, the window offers a button: for Palace gds2sim's setup_palace, in this
window on Linux (Apptainer container, or the pip package palace-solver without sudo), in a window of its
own on Windows (in WSL, which can ask for the Linux password); for openEMS the installation of the Python
modules from its folder (Windows), or building them from its source (Linux). Elmer is installed by the user. The Palace scripts come with gds2sim and are run
as files, not with python -m gds2sim.scripts.X: in WSL there is no gds2sim.
"""

import os
import shlex
import sys

from PySide6.QtCore import QProcess, QProcessEnvironment, Qt
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QPlainTextEdit, QPushButton, QVBoxLayout)

import gds2sim

# what the checks print when there is no solver (exit code 2)
NO_PALACE = "no run_palace on PATH"
NO_ELMER = "Elmer not found"

NO_OPENEMS = "The Python modules of openEMS are not ready"

INSTALLATION = "https://github.com/VolkerMuehlhaus/gds2sim/blob/main/doc/installation.md"
# for a designer who has the solver already: what the program looks for is in the output above
INSTALLED_ALREADY = "If {solver} is installed already, the output above says how setupSim finds it."
PALACE_MISSING_WINDOWS = ("No Palace found in WSL (Linux on Windows). The button below installs it there, in a window of "
                          "its own. " + INSTALLED_ALREADY.format(solver="Palace"))
PALACE_MISSING_LINUX = ("No Palace found. The button below installs it without sudo. To install the Apptainer container "
                        "on a computer where you have sudo, run this in a terminal instead: "
                        "python -m gds2sim.scripts.setup_palace. " + INSTALLED_ALREADY.format(solver="Palace"))
PALACE_IN_OTHER_WINDOW = "Palace is installed in the other window. When it is finished there, press Check Again."
OPENEMS_MISSING_WINDOWS = ("setupSim can't use openEMS yet: its Python modules are missing here or don't load. If openEMS is "
                           "not installed, get it from https://github.com/thliebig/openEMS-Project/releases first. Then "
                           "choose its folder with the button below.")
OPENEMS_MISSING_LINUX = ("setupSim can't use openEMS yet: its Python modules are missing here or don't load. The button "
                         "below builds them from the source of openEMS. If openEMS itself is not installed, build it "
                         f"first: {INSTALLATION}#openems")
# a solver with a Python environment of its own (gds2sim: Simulator.own_environment, a module)
OWN_ENVIRONMENT_INTRO = ("Looks for {solver}, the solver of {label} models, on this computer, and solves a small test "
                         "model with it.")
OWN_ENVIRONMENT_MISSING = ("{solver}, the solver of {label} models, is not installed on this computer. \"Install "
                           "{solver}\" installs it from GitHub into a Python environment of its own ({folder}). This "
                           "takes a few minutes. If it is installed already, \"Use an Existing {solver}...\" asks for the "
                           "python program of its environment.")
OWN_ENVIRONMENT_OTHER = ("{solver} is ready, but it is the one of an earlier setupSim: results can differ, and what "
                         "is new in {label} models can be missing. The button below replaces it, in {folder}, with "
                         "the newest release. This takes a few minutes.")
OWN_ENVIRONMENT_NEWER = ("{solver} is ready. There is a newer release, {newest}: the button below installs it in {folder}. "
                         "This takes a few minutes.")
OWN_ENVIRONMENT_KEPT = ("{solver} is ready, but it is older than the one that this program was tested with: results can "
                        "differ. setupSim did not install it, so it stays as it is.")
ELMER_MISSING = ("No Elmer found. Install Elmer FEM from https://www.elmerfem.org/ (on Windows with its installer, "
                 "then set ELMER_HOME to its folder; on Linux with your distribution's Elmer package), and "
                 "restart this program. " + INSTALLED_ALREADY.format(solver="Elmer"))


def gds2sim_dir():
    """The folder of the gds2sim package."""
    return os.path.dirname(os.path.abspath(gds2sim.__file__))


def find_script(name, package_dir=None):
    """The path of scripts/<name>.py in the package gds2sim, or None."""
    candidate = os.path.join(package_dir or gds2sim_dir(), "scripts", name + ".py")
    return os.path.normpath(candidate) if os.path.isfile(candidate) else None


def smoke_testdata(name="palace_smoke", package_dir=None):
    """The folder of a smoke test model that ships with gds2sim (palace_smoke, elmer_smoke), or None."""
    folder = os.path.join(package_dir or gds2sim_dir(), "testdata", name)
    for marker in ("config.json", "expected.json"):
        if os.path.isfile(os.path.join(folder, marker)):
            return folder
    return None


def windows_to_wsl_path(win_path):
    """C:\\Users\\... -> /mnt/c/Users/... (the same conversion as the run of a model)."""
    win_path = win_path.strip()
    if not win_path or ":" not in win_path:
        return win_path
    drive, rest = win_path.split(":", 1)
    return f"/mnt/{drive.lower()}/{rest.replace(chr(92), '/').lstrip('/')}"


def check_command(script, testdata, wsl, extra=()):
    """(program, arguments) that run a smoke test. In WSL: a login shell, so that run_palace and
    combine_snp are found as for a real run, and -e, so that wsl.exe passes the line unchanged."""
    if wsl:
        line = (f"python3 -u {shlex.quote(windows_to_wsl_path(script))}"
                f" --testdata {shlex.quote(windows_to_wsl_path(testdata))}")
        line += "".join(" " + shlex.quote(a) for a in extra)
        return "wsl.exe", ["-e", "bash", "-lc", line]
    return sys.executable, ["-u", script, "--testdata", testdata, *extra]


def default_bin_dir():
    """Where setup_palace writes run_palace."""
    return os.path.join(os.path.expanduser("~"), ".local", "bin")


def install_command(script):
    """(program, arguments) that set up Palace (setup_palace.py). Without a terminal it doesn't ask for a password."""
    return sys.executable, ["-u", script]


def install_in_own_window(script):
    """Windows: start setup_palace.py in a console window, where it can ask for the Linux password."""
    import subprocess
    subprocess.Popen([sys.executable, "-u", script, "--pause"], creationflags=subprocess.CREATE_NEW_CONSOLE)


def openems_command(*arguments):
    """(program, arguments) that check the Python modules of openEMS, or install them with --folder (and --source)."""
    return sys.executable, ["-u", "-m", "gds2sim.simulators.openems.python_modules", *arguments]


class OpenEMSFoldersDialog(QDialog):
    """Linux: asks for the source of openEMS and for the folder where openEMS is installed, and suggests the ones that
    are found. `modules` is python_modules.py of gds2sim. After OK, `source` and `folder` are right."""

    def __init__(self, modules, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Build openEMS Modules")
        self.resize(680, 0)
        self._modules = modules
        self.source = self.folder = None
        layout = QVBoxLayout(self)
        intro = QLabel("The Python modules of openEMS are built from its source, for the openEMS that you built from the "
                       "same source. This takes a minute or more.")
        intro.setWordWrap(True)
        layout.addWidget(intro)
        rows = QGridLayout()
        self.source_edit = self._row(rows, 0, f"Source of openEMS ({modules.SOURCE_NAME}):", modules.find_source())
        self.folder_edit = self._row(rows, 1, "openEMS is installed in:", modules.find_folder())
        layout.addLayout(rows)
        self.problem = QLabel("")
        self.problem.setWordWrap(True)
        self.problem.setStyleSheet("color: red;")
        layout.addWidget(self.problem)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Build")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _row(self, rows, number, label, suggestion):
        edit = QLineEdit(suggestion or "")
        browse = QPushButton("Browse...")
        browse.setAutoDefault(False)
        browse.clicked.connect(lambda: self._browse(edit, label))
        rows.addWidget(QLabel(label), number, 0)
        rows.addWidget(edit, number, 1)
        rows.addWidget(browse, number, 2)
        return edit

    def _browse(self, edit, label):
        chosen = QFileDialog.getExistingDirectory(self, label.rstrip(":"), edit.text() or os.path.expanduser("~"))
        if chosen:
            edit.setText(chosen)

    def accept(self):
        source, folder = self.source_edit.text().strip(), self.folder_edit.text().strip()
        self.source = self._modules.source_folder(source) if source else None
        self.folder = self._modules.openems_folder(folder) if folder else None
        problems = []
        if self.source is None:
            problems.append("The first folder must be the source of openEMS, with the folders "
                            f"{' and '.join(self._modules.SOURCE_PARTS)}.")
        if self.folder is None:
            problems.append("The second folder must be the one where openEMS is installed, with the folders bin, include "
                            "and lib.")
        if problems:
            self.problem.setText("\n".join(problems))
            return
        super().accept()


class SolverCheckDialog(QDialog):
    """Runs a solver check and shows its output; own top-level window, non-modal, like Simplify GDS.

    When the output contains `missing_mark` and the check ends with exit code 2, there is no solver: the
    window shows `missing_text`, and with `install` also a button that runs an installation in the same
    window. `install()` asks the user and returns (program, arguments), or None, or a text to show when it
    has started the installation somewhere else: then the button checks again.

    When a check that ends well contains `other_mark`, the solver is there but can be replaced by a newer one: the
    window shows `other_text`, and with `other_install` the same button.

    `existing()`: for a solver that is on the computer but was not found. A second button, shown where the first
    one is: it asks the user where the solver is and returns (program, arguments) that take it from there, or
    None."""

    def __init__(self, title, intro, program, arguments, solver="Palace", missing_mark=NO_PALACE,
                 missing_text=PALACE_MISSING_WINDOWS, install=None, install_text="Install Palace...",
                 missing_codes=(2,), other_mark="", other_text="", other_install=True, existing=None,
                 existing_text="", parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setWindowTitle(title)
        self.resize(820, 560)
        self.exit_code = None
        self._solver = solver
        self._missing_mark = missing_mark
        self._missing_text = missing_text
        self._install = install
        self._missing_codes = missing_codes
        self._other_mark = other_mark
        self._other_text = other_text
        self._other_install = other_install
        self._existing = existing
        self._looking = False       # the command of `existing` runs
        self._check = (program, arguments)
        self._installing = False

        layout = QVBoxLayout(self)
        intro_label = QLabel(intro)
        intro_label.setWordWrap(True)
        layout.addWidget(intro_label)

        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        font = QFontDatabase.systemFont(QFontDatabase.FixedFont)
        font.setStyleHint(QFont.Monospace)
        self.output.setFont(font)
        layout.addWidget(self.output, 1)

        self.status = QLabel("Running ...")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.install_button = QPushButton(install_text)
        self.install_button.setVisible(False)
        self.install_button.clicked.connect(self._start_install)
        buttons.addWidget(self.install_button)
        self.existing_button = QPushButton(existing_text)
        self.existing_button.setVisible(False)
        self.existing_button.clicked.connect(self._use_existing)
        buttons.addWidget(self.existing_button)
        self.again_button = QPushButton("Check Again")
        self.again_button.setVisible(False)
        self.again_button.clicked.connect(self._check_again)
        buttons.addWidget(self.again_button)
        self.stop_button = QPushButton("Stop")
        self.stop_button.clicked.connect(self.stop)
        buttons.addWidget(self.stop_button)
        self.close_button = QPushButton("Close")
        self.close_button.clicked.connect(self.close)
        buttons.addWidget(self.close_button)
        layout.addLayout(buttons)

        self.process = QProcess(self)
        self.process.setProcessChannelMode(QProcess.MergedChannels)
        env = QProcessEnvironment.systemEnvironment()
        env.insert("PYTHONUNBUFFERED", "1")
        env.insert("PYTHONIOENCODING", "utf-8")
        self.process.setProcessEnvironment(env)
        self.process.readyReadStandardOutput.connect(self._read_output)
        self.process.finished.connect(self._finished)
        self.process.errorOccurred.connect(self._error)
        self._start(program, arguments)

    def _start(self, program, arguments):
        self.exit_code = None
        self.status.setText("Running ...")
        self.status.setStyleSheet("")
        self.stop_button.setEnabled(True)
        self.output.appendPlainText("> " + " ".join([program] + [shlex.quote(a) for a in arguments]) + "\n")
        self.process.start(program, arguments)

    def _read_output(self):
        text = bytes(self.process.readAllStandardOutput()).decode("utf-8", errors="replace")
        self.output.moveCursor(self.output.textCursor().MoveOperation.End)
        self.output.insertPlainText(text.replace("\r\n", "\n"))
        self.output.ensureCursorVisible()

    def _set_status(self, text, color):
        self.status.setText(text)
        self.status.setStyleSheet(f"color: {color}; font-weight: bold;" if color else "font-weight: bold;")
        self.stop_button.setEnabled(False)

    def _finished(self, exit_code, exit_status):
        self._read_output()
        self.exit_code = exit_code
        if exit_status == QProcess.CrashExit:
            self._set_status("Stopped.", "red")
        elif (exit_code == 0 and self._other_mark and self._install is not None
              and (not self._installing or self._looking) and self._other_mark in self.output.toPlainText()):
            self._set_status(self._other_text, "")
            self.install_button.setVisible(self._other_install)
        elif exit_code == 0:
            self._set_status(f"{self._solver} is ready.", "green")
        elif self._looking and exit_code in self._missing_codes:
            self._set_status(f"{self._solver} was not found there: see the output above.", "red")
            self.again_button.setVisible(True)      # shows both buttons again
        elif exit_code in self._missing_codes and not self._installing and self._missing_mark in self.output.toPlainText():
            self._set_status(self._missing_text, "red")
            self.install_button.setVisible(self._install is not None)
            self.existing_button.setVisible(self._existing is not None)
        elif exit_code == 1:
            self._set_status("The smoke test failed: see the output above.", "red")
        elif exit_code == 2 and self._installing:
            self._set_status(f"{self._solver} could not be installed: see the output above.", "red")
            self.again_button.setVisible(True)      # shows the button for the installation again
        else:
            self._set_status(f"The check could not run (exit code {exit_code}): see the output above.", "red")

    def _use_existing(self):
        command = self._existing()
        if command is None:
            return
        self.install_button.setVisible(False)
        self.existing_button.setVisible(False)
        self._installing = self._looking = True
        self.output.appendPlainText("")
        self._start(*command)

    def _start_install(self):
        command = self._install()
        if command is None:
            return
        self.install_button.setVisible(False)
        self.existing_button.setVisible(False)
        if isinstance(command, str):
            self._set_status(command, "")
            self.again_button.setVisible(True)
            return
        self._installing = True
        self.output.appendPlainText("")
        self._start(*command)

    def _check_again(self):
        self.again_button.setVisible(False)
        self._installing = self._looking = False
        self.output.clear()
        self._start(*self._check)

    def _error(self, error):
        if error == QProcess.FailedToStart:
            self.exit_code = -1
            self._set_status(f"Could not start {self.process.program()}: {self.process.errorString()}", "red")

    def stop(self):
        if self.process.state() != QProcess.NotRunning:
            self.process.kill()
            self.process.waitForFinished(3000)

    def closeEvent(self, event):
        self.stop()
        super().closeEvent(event)
