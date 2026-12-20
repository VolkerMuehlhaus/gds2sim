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

"""What the Code tab shows at the settings of a model script: which ones the simulator knows, which have no effect,
names and values that can't be right, and the text of their tooltips.

Everything comes from the description of the settings (gds2sim.core.settings), so a new setting needs nothing here.
A hint never stops anything: the script can do what can't be seen without running it, so whatever is not clear gets
no hint. No Qt in here; code_editor.py draws the hints.
"""

import ast
import dataclasses
import functools
import html
import re

from gds2sim.core import settings as described

if __package__ in (None, ""):
    from script_model import _module_constants, eval_simple_python_expression
else:
    from .script_model import _module_constants, eval_simple_python_expression

LAYER_ARGUMENTS = ("target_layername", "from_layername", "to_layername")     # of the port and heat source classes


@dataclasses.dataclass(frozen=True)
class Hint:
    """A part of one line of the script."""
    line: int           # from 0
    start: int          # characters
    end: int
    covers: str         # the text there, so that a hint is not drawn at a line that has changed since
    look: str           # "setting", "unused" (no effect) or "problem"
    tooltip: str        # HTML


describe = functools.lru_cache(maxsize=None)(described.describe)
look_up = functools.lru_cache(maxsize=4096)(described.look_up)


# ---------------------------------------------------------------- tooltips

def _paragraphs(*texts):
    return "".join(f"<p style='margin: 0 0 4px 0'>{text}</p>" for text in texts if text)


def setting_text(setting, problem=""):
    """The tooltip of a setting. problem: a sentence that comes first."""
    escape = html.escape
    unit = {"drawing units": "drawing units, normally µm"}.get(setting.unit, setting.unit)
    default = "No default, it must be set" if setting.required else f"Default: {setting.default_text or repr(setting.default)}"
    allowed = ""
    if setting.choices or setting.minimum is not None or setting.maximum is not None:
        allowed = f"Allowed: {described.allowed_text(setting)}"
    elif setting.type == "bool":
        allowed = "True or False"
    title = f"<b>{escape(setting.key)}</b>" + (f" &nbsp; {escape(setting.label)}" if setting.label else "")
    return _paragraphs(f"<b>{escape(problem)}</b>" if problem else "", title, escape(setting.help),
                       escape(". ".join(part for part in (default, f"Unit: {unit}" if unit else "") if part)),
                       escape(allowed))


def _needs(setting):
    """What active_if asks for, as text"""
    other, condition, wanted = setting.active_if
    return {"==": f"{other} = {wanted!r}", ">": f"{other} above {wanted!r}",
            "contains": f"{wanted!r} at a side in {other}"}[condition]


# ---------------------------------------------------------------- reading the script

def _parsed(text):
    """The syntax tree. While somebody types, a line is often not valid: it is left out, also more than one."""
    lines = text.split("\n")
    for _attempt in range(5):
        try:
            return ast.parse("\n".join(lines))
        except SyntaxError as error:
            number = (error.lineno or 0) - 1
            if not 0 <= number < len(lines):
                return None
            line = lines[number]
            indent = line[:len(line) - len(line.lstrip())]
            following = next((other for other in lines[number + 1:] if other.strip()), "")
            deeper = len(following) - len(following.lstrip()) > len(indent)
            new = indent + ("if 1:" if deeper else "pass")
            if new == line:
                return None
            lines[number] = new
        except (ValueError, RecursionError, MemoryError):
            return None
    return None


def _text_key(node):
    """'name' of settings['name'], else None"""
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


class _Reader:
    def __init__(self, text, simulator, layers, stackup):
        self.lines = text.split("\n")
        self.simulator = simulator
        self.own = describe(simulator)
        self.layers = layers
        self.stackup = stackup
        self.hints = []

    def mark(self, node, look, tooltip):
        for number in range(node.lineno - 1, node.end_lineno):
            line = self.lines[number]
            data = line.encode("utf-8")         # the places in the tree are bytes
            start = len(data[:node.col_offset].decode("utf-8")) if number == node.lineno - 1 else \
                len(line) - len(line.lstrip())
            end = len(data[:node.end_col_offset].decode("utf-8")) if number == node.end_lineno - 1 else \
                len(line.rstrip())
            if start < end:
                self.hints.append(Hint(number, start, end, line[start:end], look, tooltip))

    def read(self, tree):
        constants = _module_constants(tree)
        for name in self.changed_again(tree):
            constants.pop(name, None)
        names, writes, clear = self.settings_in(tree)
        values = {}             # what is known of each setting: all values that it gets
        for key, value in writes:
            try:
                known = eval_simple_python_expression(value, constants)
            except Exception:   # a call, a value of a loop, ...
                clear = clear and not any(s.active_if and s.active_if[0] == self.spelled(key) for s in
                                          self.own.values())
                continue
            values.setdefault(self.spelled(key), []).append(known)
            self.check_value(key, value, known)
        self.mark_names(names, self.single_values(values) if clear else {})
        self.check_layers(tree)
        return self.hints

    def spelled(self, name):
        return look_up(name, self.simulator)[1]

    @staticmethod
    def changed_again(tree):
        """names that get a value more than once, also in a loop or a function: not the value at the top"""
        seen, again = set(), set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
                (again if node.id in seen else seen).add(node.id)
        return again

    def settings_in(self, tree):
        """([node of a name], [(name, node of its value)], clear) of the settings dictionary. clear: there is
        nothing that writes settings without saying which."""
        subscripts = [node for node in ast.walk(tree) if isinstance(node, ast.Subscript)
                      and isinstance(node.value, ast.Name)]
        dictionary = "settings"
        if not any(isinstance(node, ast.Name) and node.id == dictionary for node in ast.walk(tree)):
            # another name in this script: the one that has the most names that are settings
            known = [node.value.id for node in subscripts if _text_key(node.slice)
                     and look_up(_text_key(node.slice), self.simulator)[0] == "setting"]
            if not known:
                return [], [], True
            dictionary = max(sorted(set(known)), key=known.count)
        names = [node.slice for node in subscripts if node.value.id == dictionary and _text_key(node.slice)]
        clear = all(_text_key(node.slice) for node in subscripts
                    if node.value.id == dictionary and isinstance(node.ctx, ast.Store))
        writes = []

        def whole(node):
            if not isinstance(node, ast.Dict):
                return isinstance(node, ast.Call) and not node.args and not node.keywords       # dict()
            for key, value in zip(node.keys, node.values):
                if key is None or not _text_key(key):
                    return False
                names.append(key)
                writes.append((key.value, value))
            return True

        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Subscript) and isinstance(target.value, ast.Name) \
                            and target.value.id == dictionary and _text_key(target.slice):
                        writes.append((target.slice.value, node.value))
                    elif isinstance(target, ast.Name) and target.id == dictionary:
                        clear = whole(node.value) and clear
            elif isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Subscript) \
                    and isinstance(node.target.value, ast.Name) and node.target.value.id == dictionary:
                clear = False
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "update" \
                    and isinstance(node.func.value, ast.Name) and node.func.value.id == dictionary:
                clear = len(node.args) == 1 and not node.keywords and whole(node.args[0]) and clear
        return names, writes, clear

    def single_values(self, values):
        """The settings that have one value in the whole script, with the defaults of the ones that it doesn't set"""
        single = {key: setting.default for key, setting in self.own.items()
                  if key not in values and setting.default is not None}
        for key, found in values.items():
            if all(type(value) is type(found[0]) and value == found[0] for value in found):
                single[key] = found[0]
        return single

    def mark_names(self, names, values):
        for node in names:
            kind, key, meant = look_up(node.value, self.simulator)
            label = described.SIMULATORS[self.simulator]
            if kind == "setting":
                setting = self.own[key]
                if described.is_active(setting, values):
                    self.mark(node, "setting", setting_text(setting))
                else:
                    self.mark(node, "unused", setting_text(setting, f"No effect here: it needs {_needs(setting)}."))
            elif kind == "other":
                having = [name for name in described.SIMULATORS if key in describe(name)]
                text = f"No effect here: a setting for {', '.join(described.SIMULATORS[n] for n in having)}, and " \
                       f"this is a model for {label}." + (f" Did you mean {meant}?" if meant else "")
                self.mark(node, "unused", setting_text(describe(having[0])[key], text))
            elif kind == "replaced":
                self.mark(node, "unused", _paragraphs(f"<b>{html.escape(key)}</b>", "A setting of an older version."))
            elif kind == "unknown" and not node.value.startswith("_"):
                self.mark(node, "problem", _paragraphs(
                    f"<b>{html.escape(node.value)} is not a setting, it is ignored.</b>",
                    f"Did you mean {html.escape(meant)}?" if meant else ""))

    def check_value(self, key, node, value):
        kind, key, _meant = look_up(key, self.simulator)
        if kind != "setting" or value is None:
            return
        setting = self.own[key]
        if not setting.on_invalid and setting.type not in ("int", "float"):
            if not setting.per_side or not setting.choices:
                return              # its choices are not all that there is
            value = self.same_kind(setting, value)
        if described.is_allowed(setting, value):
            return
        text = f"Not allowed: must be {described.allowed_text(setting)}."
        if setting.limit_note:
            text += " " + setting.limit_note
        if setting.on_invalid == "default":
            text += f" The default {setting.default!r} is used."
        wrong = [node]
        if setting.per_side and isinstance(node, (ast.List, ast.Tuple)) and len(node.elts) == setting.per_side:
            single = dataclasses.replace(setting, per_side=0)       # only the sides that are wrong
            wrong = [part for part, item in zip(node.elts, value) if not described.is_allowed(single, item)]
        for part in wrong:
            self.mark(part, "problem", setting_text(setting, text))

    @staticmethod
    def same_kind(setting, value):
        """The value with the choice of the same kind in place of each boundary: openEMS has PML of any number of
        cells (PML_12), and its boundaries as numbers."""
        kinds = {re.sub(r"\d+", "#", choice): choice for choice in setting.choices}

        def one(item):
            if isinstance(item, int) and 0 <= item <= 3:
                return setting.choices[0]
            return kinds.get(re.sub(r"\d+", "#", item), item) if isinstance(item, str) else item

        return [one(item) for item in value] if isinstance(value, (list, tuple)) else one(value)

    def check_layers(self, tree):
        if not self.layers:
            return
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            for keyword in node.keywords:
                name = _text_key(keyword.value)
                if keyword.arg in LAYER_ARGUMENTS and name and name not in self.layers:
                    meant = described.closest(name, self.layers)
                    self.mark(keyword.value, "problem", _paragraphs(
                        f"<b>The stackup {html.escape(self.stackup)} has no layer {html.escape(name)}.</b>",
                        f"Did you mean {html.escape(meant)}?" if meant else ""))


def read(text, simulator, layers=(), stackup=""):
    """The hints of a script, sorted by line.

    Args:
        text (str): the script, with \\n as line ends
        simulator (str): name of the simulator that the script is for
        layers: names of the layers of the stackup. Empty: not known, they are not checked
        stackup (str): name of the stackup file, for the tooltip
    """
    tree = _parsed(text)
    if tree is None:
        return []
    hints = _Reader(text, simulator, frozenset(layers), stackup).read(tree)
    return sorted(hints, key=lambda hint: (hint.line, hint.start))
