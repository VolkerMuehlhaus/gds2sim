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
"""Bring the current gds2openEMS code into this repository, as the branch "from-gds2openems".

    python tools/update_from_gds2openems.py            # then: git merge from-gds2openems

The openEMS part of gds2sim started as a copy of gds2openEMS, and gds2openEMS still gets fixes. This tool takes the
history of what gds2sim uses of it: the package (to src/gds2sim/simulators/openems), its stackup files and the
de-embedding script. It works as update_from_gds2palace.py does: the same commit of gds2openEMS always gives the same
commit here, so "git merge" brings over only what is new. Never commit to that branch by hand.

Needs git-filter-repo (pip install git-filter-repo) and a clone of gds2openEMS, which is only read. The clone is the
folder openems_ihp_sg13g2 next to this repository.
"""

from update_from_gds2palace import update

BRANCH = "from-gds2openems"
PATHS = ["workflow/modules/", "scripts/deembed_openEMS.py"]
# the stackups go into the folder of the openEMS code, where it looks for them, and not to the ones for Palace:
# the two kinds can't be exchanged, and each old name lists only its own. The folder is XML_stackups since 2026-12-21:
# the path below stays, see update_from_gds2palace.py
GLOBS = ["XML_stackup/latest/IHP/*.xml"]
RENAMES = ["workflow/modules/:src/gds2sim/simulators/openems/", "scripts/:src/gds2sim/scripts/",
           "XML_stackup/latest/IHP/:src/gds2sim/simulators/openems/stackups/"]


if __name__ == "__main__":
    update("gds2openEMS", BRANCH, "openems_ihp_sg13g2", PATHS, RENAMES, GLOBS, description=__doc__.splitlines()[0])
