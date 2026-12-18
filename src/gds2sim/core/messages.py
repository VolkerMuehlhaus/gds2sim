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

Warnings and notes are printed where they come up, with tell(), so that a model script shows them as before. A
program gets them as messages too, with collect():

    with messages.collect() as found:
        layout = gds_reader.read_layout(...)
    # found: list of Message

Only Python's standard library is used here.
"""

import contextlib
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


# how a printed line starts: what it is
_STARTS = (("ERROR:", ERROR), ("Error:", ERROR), ("[ERROR]", ERROR), ("WARNING:", WARNING), ("Warning:", WARNING),
           ("[WARNING]", WARNING), ("Note:", NOTE), ("NOTE:", NOTE))
_collecting = []    # the lists that collect() fills at the moment


def from_line (line, setting=None, layer=None):
    """The Message of a printed line that starts with 'WARNING:', 'Note:' or 'ERROR:', or None for other lines."""
    for start, level in _STARTS:
        if line.startswith(start):
            return Message(level, line[len(start):].strip(), setting, layer)
    return None


def tell (*parts, setting=None, layer=None):
    """Print as print() does. A line that starts with 'WARNING:' or 'Note:' also goes to who collects messages, see
    collect(). Other lines are only printed: they tell what is being done."""
    line = " ".join(str(part) for part in parts)
    print(line)
    if _collecting:
        message = from_line(line, setting, layer)
        if message is not None:
            for found in _collecting:
                found.append(message)


@contextlib.contextmanager
def collect ():
    """Gives a list that gets every warning and note that is printed with tell() inside the with block."""
    found = []
    _collecting.append(found)
    try:
        yield found
    finally:
        _collecting[:] = [other for other in _collecting if other is not found]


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
