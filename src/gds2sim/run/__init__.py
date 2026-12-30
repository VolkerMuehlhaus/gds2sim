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
"""Running the steps of a run plan: on this computer, in WSL, or on a server over ssh.

    from gds2sim import run, simulators
    job = run.start(simulators.get("palace").run_plan(built), "wsl")
    job = run.start(run.read_plan(folder), "wsl")       # later, or in another program: a build leaves its plan

targets.py: where a plan can run. job.py: start, status, log, stop, and the runs that have not ended. worker.py: the
process that goes through the steps. target_state.py: a look at a target before a run. script.py: run_simulation() for model
scripts. Nothing here knows a simulator: a plan says which programs run, a target says how they are started there.
"""

from .target_state import TargetState, check, look_at
from .job import Job, find, going, missing_programs, start
from .plan import Plan, Step, read_plan, write_plan
from .targets import RunError, Target, get_target, load_targets, target_here

__all__ = ["Job", "Plan", "RunError", "Step", "Target", "TargetState", "check", "find", "get_target", "going",
           "load_targets", "look_at", "missing_programs", "read_plan", "start", "target_here", "write_plan"]
