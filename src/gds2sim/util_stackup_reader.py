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

"""The stackup reader for model scripts. The reader itself is the package simstackup.

Everything in simstackup.reader is also available here, under the names that gds2palace had. One thing is different: a
bad file stops the script with a printed message, as before, where simstackup raises an exception. Programs that want
to handle the error themselves use simstackup.
"""

import functools
import sys
import warnings

from simstackup import StackupError, StackupWarning, reader as _reader

# The reader of gds2palace with the same features. Programs show it and write it into stackup files.
__version__ = "1.11.1"

_OLD_NAMES = {
    "_parse_schema_version": "parse_schema_version",
    "_expression_names": "expression_names",
    "_make_comment_preserving_parser": "comment_preserving_parser",
}


def __getattr__(name):
    try:
        return getattr(_reader, _OLD_NAMES.get(name, name))
    except AttributeError:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}") from None


def __dir__():
    return sorted(set(globals()) | set(dir(_reader)))


def stops_on_error(function):
    """Print a StackupError and the warnings about a stackup file, and end the program after an error."""
    @functools.wraps(function)
    def call(*args, **kwargs):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always", StackupWarning)
            try:
                return function(*args, **kwargs)
            except StackupError as e:
                error = e
            finally:
                for w in caught:
                    if issubclass(w.category, StackupWarning):
                        print(f"WARNING: stackup file, {w.message}")
                    else:
                        sys.stderr.write(warnings.formatwarning(w.message, w.category, w.filename, w.lineno))
        print(f"ERROR: {error}")
        sys.exit(1)
    return call


read_substrate = stops_on_error(_reader.read_substrate)
parse_substrate = stops_on_error(_reader.parse_substrate)


# setupEM's stackup writer builds these two itself and expects them to stop
class variable(_reader.variable):
    __init__ = stops_on_error(_reader.variable.__init__)


class variables_list(_reader.variables_list):
    apply_overrides = stops_on_error(_reader.variables_list.apply_overrides)
    resolve_all = stops_on_error(_reader.variables_list.resolve_all)
    check_allowed_values = stops_on_error(_reader.variables_list.check_allowed_values)
