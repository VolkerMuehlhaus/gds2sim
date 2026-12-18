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

"""Messages for the designer: errors, warnings and notes.

The library doesn't end the program. Where a model can't be built, it raises ModelError with a Message. A program
with a window shows the message at the setting or layer it belongs to. The functions of model scripts, such as
create_palace(), print it and stop: stop().

Only Python's standard library is used here.
"""

import dataclasses
import sys

ERROR, WARNING, NOTE = "error", "warning", "note"

_PREFIX = {ERROR: "ERROR: ", WARNING: "WARNING: ", NOTE: "Note: "}


@dataclasses.dataclass(frozen=True)
class Message:
    """One message for the designer."""
    level: str              # ERROR, WARNING or NOTE
    text: str               # without "ERROR:" in front
    setting: str = None     # the setting it belongs to, as in settings['key']
    layer: str = None       # the stackup layer it belongs to

    def __str__ (self):
        """As a line for the console."""
        return _PREFIX[self.level] + self.text


def error (text, setting=None, layer=None):
    return Message(ERROR, text, setting, layer)


def warning (text, setting=None, layer=None):
    return Message(WARNING, text, setting, layer)


def note (text, setting=None, layer=None):
    return Message(NOTE, text, setting, layer)


def has_errors (messages):
    return any(message.level == ERROR for message in messages)


class ModelError (Exception):
    """The model can't be built. message is for the designer."""

    def __init__ (self, text, setting=None, layer=None, exit_code=1):
        super().__init__(text)
        self.message = error(text, setting, layer)
        self.exit_code = exit_code      # for stop(): what the program returned for this error before


def stop (error):
    """Print the message of a ModelError and end the program, as a model script expects it."""
    print(error.message)
    sys.exit(error.exit_code)
