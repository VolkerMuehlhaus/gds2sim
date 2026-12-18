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
"""Bring the current setupEM code into this repository, as the branch "from-setupem".

    python tools/update_from_setupem.py            # then: git merge from-setupem

setupSim started as a copy of setupEM and setupThermal, and setupEM still gets fixes. This tool takes the history of
setupEM: its package (to gui/src/setupsim), its scripts, examples, tests and documents (to gui/). It works as
update_from_gds2palace.py does: the same commit of setupEM always gives the same commit here, so "git merge" brings
over only what is new. Never commit to that branch by hand.

Needs git-filter-repo (pip install git-filter-repo) and a clone of setupEM, which is only read. The clone is the
folder setupEM next to this repository.
"""

from update_from_gds2palace import update

BRANCH = "from-setupem"
# not taken: LICENSE and .gitattributes (the ones of this repository hold), CITATION.cff (it cites setupEM)
PATHS = ["src/", "tests/", "doc/", "scripts/", "pyproject.toml", "README.md", ".gitignore"]
# in this order: everything into gui/, then the package to its new name
RENAMES = [":gui/", "gui/src/setupEM/:gui/src/setupsim/"]


if __name__ == "__main__":
    update("setupEM", BRANCH, "setupEM", PATHS, RENAMES, description=__doc__.splitlines()[0])
