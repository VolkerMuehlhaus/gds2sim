########################################################################
#
# Copyright 2025 Volker Muehlhaus and IHP PDK Authors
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
"""A run of gds2sim.run, followed from a window.

The library runs the steps of a run plan in a process of its own and keeps the log and the state of the run as files
in the folder of the model. RunFollower reads them with a timer and passes them on as Qt signals: each new line of
the log, a change of the state (step, memory), and the end.

    follower = RunFollower(tab)
    follower.line.connect(...)
    follower.finished.connect(...)          # exit code (0: all steps done) and the state of the run
    follower.start(plan, target, memory_limit_gb=24)
    follower.stop()

It knows no simulator. What a line means is read by the simulator (simulator.progress), in the tab.
"""

from PySide6.QtCore import QObject, QTimer, Signal

from gds2sim import run
from gds2sim.run.job import GOING

ENDED_WITHOUT_WORKER = "interrupted"    # the process that runs the steps is gone before the end


class RunFollower(QObject):
    line = Signal(str)              # a new line of the log
    changed = Signal()              # the record of the run has changed: state, step, memory
    finished = Signal(int, str)     # the run is over: exit code (0: finished), state

    def __init__(self, parent=None, interval=300):
        super().__init__(parent)
        self.job = None
        self.record = None          # what job.status() returned last
        self._position = 0
        self._going = False
        self._stop_asked = False
        self._timer = QTimer(self)
        self._timer.setInterval(interval)
        self._timer.timeout.connect(self.poll)

    # ---------- start and stop ----------

    def start(self, steps, target=None, memory_limit_gb=None, memory_interval=5):
        """Start a run plan and follow it. Raises run.RunError with a text for the designer."""
        self.follow(run.start(steps, target, memory_limit_gb=memory_limit_gb, memory_interval=memory_interval))

    def follow(self, job, position=0):
        """Follow a run that is going on, from a position in its log."""
        self.job = job
        self.record = None
        self._position = position
        self._going = True
        self._stop_asked = False
        self._timer.start()

    def going(self):
        """Is a run followed that has not ended?"""
        return self._going

    def stop(self):
        """Ask the run to stop. It ends its running step with all its processes; finished comes when that is done."""
        if self._going and not self._stop_asked:
            self._stop_asked = True
            self.job.stop(wait=0)

    def stop_asked(self):
        return self._stop_asked

    def release(self):
        """Follow no longer. The run itself goes on."""
        self._timer.stop()
        self._going = False

    # ---------- what the run says ----------

    def state(self):
        return self.record["state"] if self.record else ""

    def memory_gb(self):
        """The memory of the running step as measured last, None when not known"""
        return self.record.get("memory_gb") if self.record else None

    def message(self):
        """Why the run failed or stopped, in the words of the library"""
        return (self.record or {}).get("message", "")

    def poll(self):
        """Read what is new. Called by the timer; a test calls it directly."""
        if not self._going:
            return
        try:
            record = self.job.status()
        except (OSError, ValueError):
            return                  # the record is replaced just now: the next call reads it
        self._read_log()
        if record != self.record:
            self.record = record
            self.changed.emit()
        if record["state"] in GOING:
            return
        self._read_log()            # what was written between the two reads
        self._timer.stop()
        self._going = False
        self.finished.emit(self.exit_code(record), record["state"])

    def _read_log(self):
        text, self._position = self.job.log(self._position)
        for line in text.splitlines():
            self.line.emit(line)

    @staticmethod
    def exit_code(record):
        """0 for a run that finished. Else the exit code of the step that failed, or 1."""
        if record["state"] == "finished":
            return 0
        for step in record["steps"]:
            if step["state"] in ("failed", "stopped") and step.get("exit_code"):
                return step["exit_code"]
        return 1
