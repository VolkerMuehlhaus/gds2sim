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
"""The engine of openEMS for this computer: the window that compares the engines, and the note at the top of the main
window when one of them can be faster than the default.

What works and how fast it is says the library (gds2sim/simulators/openems/engines.py, here `engines`:
simulator.engines). It starts openEMS in processes of their own. The choice is stored by the library too, because the
run command uses it, also for a run outside setupSim."""

from PySide6.QtCore import QObject, QProcess, Qt, QTimer, Signal
from PySide6.QtWidgets import (QButtonGroup, QDialog, QDialogButtonBox, QGridLayout, QLabel, QPushButton, QRadioButton,
                               QVBoxLayout)

GPU_GUIDE = ("https://github.com/VolkerMuehlhaus/gds2openEMS/blob/main/doc/userguide_md_format/"
             "Using_OpenEMS_Python_with_IHP_SG13G2_v3.md#running-on-the-gpu")


TEST = "Test speed (1 minute)"


class Command(QObject):
    """One command in the background. done: its whole output, also if it crashed or could not be started"""
    done = Signal(str)

    def __init__(self, command, parent=None):
        super().__init__(parent)
        self.process = QProcess(self)
        self.process.setProcessChannelMode(QProcess.MergedChannels)
        self.process.finished.connect(self._end)    # no lambda: Qt would call it when it deletes this object too
        self.process.errorOccurred.connect(
            # later: this can come before the caller has connected `done`
            lambda error: QTimer.singleShot(0, self._end) if error == QProcess.FailedToStart else None)
        self.process.start(command[0], command[1:])

    def _end(self, *_):
        self.done.emit(bytes(self.process.readAllStandardOutput()).decode("utf-8", errors="replace"))

    def stop(self):
        """End it without a word"""
        self.process.blockSignals(True)
        if self.process.state() != QProcess.NotRunning:
            self.process.kill()
            self.process.waitForFinished(3000)


def notice(engines, found):
    """What to say at the top of the main window after the first look at the engines: (text, [(button, action)]) with the
    actions "use gpu", "compare" and "guide". None: there is nothing to gain."""
    if engines.GPU in found.engines:
        return (f"openEMS can run on the GPU of this computer ({found.gpu}). That can be much faster.",
                [("Use GPU", "use gpu"), ("Compare speed...", "compare")])
    if found.faster:
        return ("This openEMS has a new CPU engine that can be much faster than the default one. openEMS calls it "
                "experimental.", [("Compare speed...", "compare")])
    card = engines.graphics_card()
    if not card:
        return None
    return (f"openEMS can run on a graphics card, which can be much faster. {_why_not(found, card)}",
            [("How to get it", "guide")])


def _why_not(found, card):
    if found.has_gpu_engine:
        return f"But it can't use the one of this computer ({card}). Is its driver up to date?"
    return f"This computer has one ({card}), but the installed openEMS has no GPU engine."


class EngineWindow(QDialog):
    """Which engines work here, how fast they are, and which one is used for models that name none."""

    def __init__(self, parent, engines, found=None):
        super().__init__(parent)
        self.engines = engines
        self.found = None
        self.speeds = {}            # {engine: {size: million cells per second, None: failed}}
        self.command = None         # the one that runs
        self.waiting = []           # (engine, size) still to be measured
        self.setWindowTitle("openEMS Engine")

        text = QLabel("Engine for openEMS models on this computer:")
        text.setToolTip("A model can name another engine: Mesh tab, advanced settings, openEMS engine.\n"
                        f"Installed: openEMS {engines.installed_version()}")
        self.buttons = QButtonGroup(self)
        self.rows, self.states, self.fields = {}, {}, {}
        grid = QGridLayout()
        grid.setHorizontalSpacing(24)
        self.titles = [QLabel(engines.SIZE_LABELS[size]) for size in engines.SIZES]      # shown with the first speeds
        for column, (title, size) in enumerate(zip(self.titles, engines.SIZES)):
            title.setToolTip(f"Speed in million cells per second, with {engines.cells(size) / 1e6:.1f} million cells")
            grid.addWidget(title, 0, 2 + column, Qt.AlignRight)
            title.hide()
        for row, engine in enumerate(engines.ENGINES):
            self.rows[engine] = QRadioButton(engines.LABELS[engine])
            self.rows[engine].setEnabled(False)
            self.buttons.addButton(self.rows[engine])
            grid.addWidget(self.rows[engine], row + 1, 0)
            self.states[engine] = QLabel()
            grid.addWidget(self.states[engine], row + 1, 1)
            for column, size in enumerate(engines.SIZES):
                self.fields[engine, size] = QLabel()
                grid.addWidget(self.fields[engine, size], row + 1, 2 + column, Qt.AlignRight)
        self.rows[engines.CPU].setToolTip("How much faster it is depends on the model. A small model can be slower than with\n"
                                          "the default engine.")
        grid.setColumnStretch(1, 1)

        self.status = QLabel("Looking for the engines...")
        self.status.setWordWrap(True)
        self.status.setOpenExternalLinks(True)
        self.status.setMinimumHeight(2 * self.status.fontMetrics().height())
        self.status.setAlignment(Qt.AlignTop)
        self.compare_button = QPushButton(TEST)
        self.compare_button.setToolTip(
            "Runs a small and a large test model for some seconds with each engine.\n"
            "Other programs that calculate at the same time change the result.")
        self.compare_button.setAutoDefault(False)
        self.compare_button.setEnabled(False)
        self.compare_button.clicked.connect(self.compare_or_stop)
        box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.ok_button = box.button(QDialogButtonBox.Ok)
        self.ok_button.setText("Use this engine")
        self.ok_button.setEnabled(False)
        box.addButton(self.compare_button, QDialogButtonBox.ActionRole)
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(text)
        layout.addSpacing(8)
        layout.addLayout(grid)
        layout.addSpacing(8)
        layout.addWidget(self.status)
        layout.addWidget(box)
        self.resize(640, self.sizeHint().height())

        if found is None:
            self._start(engines.probe_command(), lambda output: self.show_found(engines.read_probe(output)))
        else:
            self.show_found(found)

    def _start(self, command, then):
        self.command = Command(command, self)
        self.command.done.connect(then)

    def engine(self):
        return next((engine for engine, button in self.rows.items() if button.isChecked()), self.engines.DEFAULT)

    def show_found(self, found):
        engines, self.found, self.command = self.engines, found, None
        for engine, button in self.rows.items():
            works = engine in found.engines
            button.setEnabled(works)
            self.states[engine].setText("" if works and engine != engines.GPU else found.gpu if works
                                        else "no GPU that it can use" if engine == engines.GPU and found.has_gpu_engine
                                        else "not in this openEMS" if found.engines else "")
        if not found.engines:
            self.status.setText("openEMS could not set up a test model. Run this command to see why: "
                                "python -m gds2sim.simulators.openems.engines --probe")
            return
        chosen = engines.chosen()
        self.rows[chosen if chosen in found.engines else engines.DEFAULT].setChecked(True)
        self.ok_button.setEnabled(True)
        self.compare_button.setEnabled(found.faster)
        self.status.setText("" if found.faster else "There is only one engine to choose.")
        if engines.GPU not in found.engines:
            card = engines.graphics_card()
            if card:
                self.status.setText(f'{_why_not(found, card)} <a href="{GPU_GUIDE}">How to run openEMS on the GPU</a>')

    # ---------- the comparison: one process for each engine and size, one after another ----------
    def compare_or_stop(self):
        if self.command is not None:
            self.command.stop()
            self._compared("Stopped.")
            return
        self.speeds = {engine: {} for engine in self.found.engines}
        for field in self.fields.values():
            field.setText("")
        self.waiting = [(engine, size) for engine in self.found.engines for size in self.engines.SIZES]
        self.count = len(self.waiting)
        self.compare_button.setText("Stop")
        for title in self.titles:
            title.show()
        self._measure_next()

    def _measure_next(self):
        if not self.waiting:
            self.engines.store_speeds(self.speeds)      # what was measured, for the run time estimate of a model
            best, text = self.engines.verdict(self.speeds)
            self.rows[best].setChecked(True)
            self._compared(f"Million cells per second. {text}")
            return
        engine, size = self.waiting.pop(0)
        self.fields[engine, size].setText("...")
        self.status.setText(f"Measuring, {self.count - len(self.waiting)} of {self.count}...")
        self._start(self.engines.measure_command(engine, size),
                    lambda output: self._measured(engine, size, self.engines.read_speed(output, engine)))

    def _measured(self, engine, size, speed):
        self.speeds[engine][size] = speed
        self.fields[engine, size].setText("failed" if speed is None else f"{speed:.0f}")
        self._measure_next()

    def _compared(self, text):
        self.command, self.waiting = None, []
        for field in self.fields.values():
            if field.text() == "...":
                field.setText("")
        self.compare_button.setText(TEST)
        self.status.setText(text)

    def done(self, result):
        if self.command is not None:
            self.command.stop()
            self.command = None
        super().done(result)
