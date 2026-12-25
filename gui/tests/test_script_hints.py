# The Code tab: colors, what is marked at the settings of a script, and the tooltips.
#
# Run from the folder gui:   python -m pytest tests

import glob
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QHelpEvent, QMouseEvent, QPalette, QTextCharFormat, QTextCursor  # noqa: E402
from PySide6.QtWidgets import QApplication, QToolTip  # noqa: E402

from setupsim import code_editor, script_hints, simulator_choice  # noqa: E402
from setupsim.script_hints import Hint  # noqa: E402
from test_code_tab import boxes, code, script, window  # noqa: E402,F401  (fixtures)

HERE = os.path.dirname(os.path.abspath(__file__))
REPOSITORIES = os.path.join(HERE, "..", "..", "..")


def looks(text, simulator="palace", **kwargs):
    """{text of the script: look}, without the settings that are as they should be"""
    return {hint.covers: hint.look for hint in script_hints.read(text, simulator, **kwargs) if hint.look != "setting"}


def tooltip(text, covers, simulator="palace", **kwargs):
    return next(hint.tooltip for hint in script_hints.read(text, simulator, **kwargs) if hint.covers == covers)


# ---------------------------------------------------------------- what is marked

def test_names():
    text = ("settings = {}\nsettings['order'] = 2\nsettings['refined_celsize'] = 2\nsettings['Boundaries'] = sides\n"
            "settings['numthreads'] = 4\nsettings['_mine'] = 1\nprint(settings['fstp'])\n")
    assert looks(text) == {"'refined_celsize'": "problem", "'Boundaries'": "unused", "'numthreads'": "unused",
                           "'fstp'": "problem"}
    assert "Did you mean refined_cellsize?" in tooltip(text, "'refined_celsize'")
    assert "for openEMS" in tooltip(text, "'Boundaries'") and "Did you mean boundary?" in tooltip(text, "'Boundaries'")
    # capitals don't count, for the simulator that has it
    assert looks(text, "openems") == {"'order'": "unused", "'refined_celsize'": "problem", "'fstp'": "problem"}


def test_the_tooltip_of_a_setting():
    text = tooltip("settings['refined_cellsize'] = 2", "'refined_cellsize'")
    for part in ("<b>refined_cellsize</b>", "Unit: drawing units, normally µm", "a number", "must be set"):
        assert part in text, (part, text)
    assert "'surface', 'hybrid', 'solve_inside'" in tooltip("settings['conductor_model'] = 'surface'",
                                                  "'conductor_model'").replace("&#x27;", "'")


def test_settings_without_effect():
    off = "settings['adaptive_mesh_iterations'] = 0\nsettings['amr_tol'] = 0.01\n"
    assert looks(off) == {"'amr_tol'": "unused"}
    assert "it needs adaptive_mesh_iterations above 0" in tooltip(off, "'amr_tol'")
    assert looks("settings['amr_tol'] = 0.01") == {"'amr_tol'": "unused"}, "the default is no AMR"
    # it can have an effect: nothing is said
    for text in (off.replace("= 0\n", "= 3\n"), off + "settings['adaptive_mesh_iterations'] = 2\n",
                 off.replace("= 0\n", "= steps()\n"), off + "settings.update(more)\n", off + "settings[name] = 2\n",
                 "for n in (0, 2):\n    settings['adaptive_mesh_iterations'] = n\nsettings['amr_tol'] = 0.01\n",
                 "def f(**more):\n    settings = dict(more)\n    settings['amr_tol'] = 0.01\n"):
        assert looks(text) == {}, text
    wall = "settings['boundary'] = ['ABC'] * 6\nsettings['port_wall_extension'] = {'xmin': 5}\n"
    assert looks("settings['boundary'] = ['ABC', 'ABC', 'ABC', 'ABC', 'ABC', 'ABC']\n"
                 "settings['port_wall_extension'] = {'xmin': 5}\n") == {"'port_wall_extension'": "unused"}
    assert looks(wall.replace("['ABC'] * 6", "['PORTWALL'] + ['ABC'] * 5")) == {}


@pytest.mark.parametrize("line, marked, simulator", [
    ("settings['order'] = 5", "5", "palace"),
    ("settings['order'] = 3", "3", "elmer"),
    ("settings['refined_cellsize'] = -1", "-1", "palace"),
    ("settings['refined_cellsize'] = '2'", "'2'", "palace"),
    ("n = 7\nsettings['order'] = n", "n", "palace"),
    ("settings = {'order': 4}", "4", "palace"),
    ("settings.update({'order': 4})", "4", "palace"),
    ("settings['boundary'] = ['ABC', 'PEC']", "['ABC', 'PEC']", "palace"),
    ("settings['boundary'] = ['ABC', 'ABC', 'ABD', 'ABC', 'ABC', 'PEC']", "'ABD'", "palace"),
    ("settings['Boundaries'] = 'PEC'", "'PEC'", "openems"),       # openEMS needs a value for each side
    ("settings['Boundaries'] = ['MUR', 'MUR', 'MUR', 'ABC', 'PEC', 'PEC']", "'ABC'", "openems"),
])
def test_values_that_are_not_allowed(line, marked, simulator):
    assert looks(line, simulator) == {marked: "problem"}
    assert "Not allowed: must be" in tooltip(line, marked, simulator)


@pytest.mark.parametrize("line, simulator", [
    ("settings['order'] = None", "palace"),
    ("settings['order'] = choose()", "palace"),
    ("for n in (1, 2):\n    settings['order'] = n", "palace"),
    ("n = 7\nif fast:\n    n = 1\nsettings['order'] = n", "palace"),
    ("settings['fstop'] = 2 * 55e9", "palace"),
    ("settings['Boundaries'] = ['PML_12', 'MUR', 'PEC', 'PEC', 0, 2]", "openems"),
    ("settings['engine'] = 'multithreaded'", "openems"),
])
def test_values_that_are_allowed_or_not_known(line, simulator):
    assert looks(line, simulator) == {}


def test_layers_of_the_stackup():
    text = "x = simulation_port(portnumber=1, target_layername='TopMetal3', from_layername=None, to_layername=name)"
    assert looks(text, layers=["TopMetal1", "TopMetal2", "Metal1"]) == {"'TopMetal3'": "problem"}
    said = tooltip(text, "'TopMetal3'", layers=["TopMetal2", "Metal1"], stackup="mine.xml")
    assert "The stackup mine.xml has no layer TopMetal3." in said and "Did you mean TopMetal2?" in said
    assert looks(text) == {}, "no stackup is loaded"


def test_places_and_another_name_of_the_dictionary():
    text = "µ = 1; para['order'] = [\n    4,\n  5]   # µm\nother['x'] = 1"
    found = [(h.line, h.start, h.end, h.covers, h.look) for h in script_hints.read(text, "palace")]
    assert found == [(0, 12, 19, "'order'", "setting"), (0, 23, 24, "[", "problem"), (1, 4, 6, "4,", "problem"),
                     (2, 2, 4, "5]", "problem")]


def test_the_other_lines_keep_their_hints_while_one_is_typed():
    text = "settings['order'] = 5\n{}\nif x:\n    settings['refined_celsize'] = 2\n"
    for typed in ("settings['fst", "settings['fstop'] = ", "port(1, 2", "if y", "for k in :", "for k in :\n    pass", "x = '"):
        assert looks(text.format(typed)) == {"5": "problem", "'refined_celsize'": "problem"}, typed
    for nothing in ("", "(((", "a = \x00"):
        assert script_hints.read(nothing, "palace") == []


def test_no_red_line_in_the_example_scripts():
    files = [path for pattern in (("gds2palace_ihp_sg13g2", "workflow", "*.py"),
                                  ("gds2palace_ihp_sg13g2", "more_examples", "**", "*.py"),
                                  ("openems_ihp_sg13g2", "workflow", "*.py"),
                                  ("openems_ihp_sg13g2", "more_examples", "**", "*.py"),
                                  ("gds2sim", "gui", "src", "examples", "**", "*.py"))
             for path in glob.glob(os.path.join(REPOSITORIES, *pattern), recursive=True)]
    checked = 0
    for path in files:
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read()
        if "settings" not in text or "modules" in path.split(os.sep):     # the last one: copies of the library
            continue
        simulator = simulator_choice.of_script(text, "thermal" if "create_elmer_thermal" in text else "em")
        wrong = [hint for hint in script_hints.read(text.replace("\r\n", "\n"), simulator.name)
                 if hint.look == "problem"]
        assert not wrong, (path, wrong)
        checked += 1
    assert checked


# ---------------------------------------------------------------- how it is drawn

TEXT = '''import os   # if 12 "x"
"""some
for 5"""
name = r"a\\"#b" + '# 7'
class Port: pass
x2 = 1.5e-3
settings['order'] = 5
'''


@pytest.fixture
def editor():
    app = QApplication.instance() or QApplication([])
    editor = code_editor.ScriptEditor()
    editor.read_hints = lambda text: script_hints.read(text, "palace", ["TopMetal2"], "s.xml")
    editor.resize(700, 300)
    editor.setPlainText(TEXT)
    editor.show()
    app.processEvents()
    editor.update_hints()
    yield editor
    editor.close()
    app.processEvents()


def test_which_names_lead_to_a_field():
    text = ("settings['order'] = 2\nsettings['amr_tol'] = 0.01\nsettings['refined_celsize'] = 2\n"
            "settings['Boundaries'] = sides\nprint(settings['fstop'])\n")
    assert [(hint.covers, hint.key) for hint in script_hints.read(text, "palace") if hint.key] == [
        ("'order'", "order"), ("'amr_tol'", "amr_tol"), ("'fstop'", "fstop")]


def test_the_hand_and_the_tooltip(editor, monkeypatch):
    def move(place, modifiers):
        event = QMouseEvent(QEvent.MouseMove, QPointF(place), QPointF(editor.viewport().mapToGlobal(place)),
                            Qt.NoButton, Qt.NoButton, modifiers)
        QApplication.sendEvent(editor.viewport(), event)
        return editor.viewport().cursor().shape()

    hint = next(hint for hint in editor._hints if hint.key)
    block = editor.document().findBlockByNumber(hint.line)
    cursor = QTextCursor(block)
    cursor.setPosition(block.position() + hint.start + 2)
    place = editor.cursorRect(cursor).center()
    assert editor.hint_at(place) == hint
    shown = []
    monkeypatch.setattr(QToolTip, "showText", lambda place, text, *more: shown.append(text))

    def tip():
        QApplication.sendEvent(editor.viewport(), QHelpEvent(QEvent.ToolTip, place, editor.mapToGlobal(place)))
        return shown[-1]

    assert move(place, Qt.ControlModifier) == Qt.IBeamCursor and "Ctrl+click" not in tip(), "no field"
    editor.has_field = lambda key: key == hint.key
    assert "Ctrl+click: go to its field" in tip()
    assert move(place, Qt.NoModifier) == Qt.IBeamCursor
    assert move(place, Qt.ControlModifier) == Qt.PointingHandCursor
    assert move(QPoint(690, 290), Qt.ControlModifier) == Qt.IBeamCursor


def color_at(editor, part, look=None):
    """(color, red line or not) of a part of the text"""
    place = editor.toPlainText().index(part)
    block = editor.document().findBlock(place)
    for found in block.layout().formats():
        if found.start <= place - block.position() < found.start + found.length:
            colors = editor.highlighter.COLORS
            name = next(name for name in colors
                        if QColor(colors[name][editor.highlighter.dark]) == found.format.foreground().color())
            return name, found.format.underlineStyle() == QTextCharFormat.WaveUnderline
    return None, False


def test_colors(editor):
    expected = {"import": "keyword", "# if": "comment", "12": "comment", '"x"': "comment", '"""some': "text",
                "for 5": "text", "name": None, 'r"a': "text", "#b": "text", "+": None, "# 7": "text", "class": "keyword",
                "Port": "name", "x2": None, "1.5e-3": "number", "'order'": "setting"}
    assert {part: color_at(editor, part)[0] for part in expected} == expected
    assert color_at(editor, "5\n") == ("number", True) and color_at(editor, "'order'") == ("setting", False)


def test_dark_mode(editor):
    palette = editor.palette()
    palette.setColor(QPalette.Base, QColor(30, 30, 30))
    editor.setPalette(palette)
    QApplication.processEvents()
    assert editor.highlighter.dark and color_at(editor, "'order'") == ("setting", False)


def test_hints_follow_the_typed_text(editor):
    cursor = editor.textCursor()
    cursor.movePosition(QTextCursor.Start)
    cursor.insertText("\n")                                     # everything moves down
    editor.update_hints()
    assert color_at(editor, "5\n") == ("number", True)
    cursor = editor.document().find("= 5")
    cursor.insertText("= 2")
    assert editor._hint_timer.isActive()
    editor.update_hints()
    assert color_at(editor, "2\n") == ("number", False)
    QApplication.processEvents()
    assert not editor._hint_timer.isActive(), "the new colors don't start it again"
    editor.undo()
    editor.undo()
    assert editor.toPlainText() == TEXT, "the colors are no step for Undo"


def test_a_character_that_counts_as_two(editor):
    editor.setPlainText("settings['order'] = 1; x = '\U0001f600'; settings['order'] = 5")
    editor.update_hints()
    line = editor.document().firstBlock()
    last = max(line.layout().formats(), key=lambda found: found.start)
    assert last.start + last.length == line.length() - 1 and last.format.underlineStyle() == QTextCharFormat.WaveUnderline


def test_tooltip(editor, monkeypatch):
    shown = []
    monkeypatch.setattr(QToolTip, "showText", staticmethod(lambda place, text, *a: shown.append(text)))

    def point(part):
        shown.clear()
        cursor = editor.document().find(part)
        cursor.setPosition(cursor.selectionStart())
        place = editor.cursorRect(cursor).center() + QPoint(2, 0)
        QApplication.sendEvent(editor.viewport(), QHelpEvent(QEvent.ToolTip, place,
                                                             editor.viewport().mapToGlobal(place)))
        return shown[0] if shown else None

    assert "<b>order</b>" in point("'order'")
    assert point("settings") is None and point("import") is None
    value = editor.document().find("= 5")
    value.setPosition(value.selectionEnd() - 1)
    assert "Not allowed: must be 1, 2 or 3." in editor.hint_at(editor.cursorRect(value).center() + QPoint(2, 0)).tooltip
    assert editor.hint_at(QPoint(400, 280)) is None, "below the last line"
    assert isinstance(editor.hint_at(editor.cursorRect(value).center() + QPoint(2, 0)), Hint)


# ---------------------------------------------------------------- in the window

def test_the_code_tab_of_the_window(code):  # noqa: F811
    window, editor = code.window, code.editor
    window.show()
    QApplication.processEvents()
    editor.update_hints()
    assert editor._hints and not [hint for hint in editor._hints if hint.look == "problem"]
    assert not window.script_has_unsaved_changes(), "colors are no change of the script"
    line = code.line("settings['fstop']")
    port = next(line for line in code.text().split("\n") if "add_port(" in line)
    code.type(line, line.replace("fstop", "fstopp"))
    code.type(port, port.replace("='TopMetal", "='TapMetal"))
    editor.update_hints()
    wrong = [hint for hint in editor._hints if hint.look == "problem"]
    assert "'fstopp'" in [hint.covers for hint in wrong] and len(wrong) >= 2, wrong
    assert any("has no layer TapMetal" in hint.tooltip for hint in wrong)
    assert window.script_has_unsaved_changes()


# ---------------------------------------------------------------- suggestions

def suggested(text, simulator="palace", **kwargs):
    """(names in the list, the line after the first one is taken) with the cursor at |, or None"""
    before, after = text.split("|")
    line = before.count("\n")
    column = len(before.split("\n")[-1])
    text = before + after
    found = script_hints.suggest(text, line, column, simulator, **kwargs)
    if found is None:
        return None
    old = text.split("\n")[line]
    return [item.shown for item in found.items], old[:found.start] + found.items[0].text + old[found.end:]


def test_suggested_names():
    names, line = suggested("settings['|")
    assert len(names) == len(script_hints.describe("palace")) and "Boundaries" not in names
    assert suggested("settings['refined_|") == (["refined_cellsize", "refined_cellsize_override"],
                                                "settings['refined_cellsize'] = ")
    assert suggested('settings["refined|"] = 2')[1] == 'settings["refined_cellsize"] = 2', "the rest of the line stays"
    assert suggested("settings['ord|xyz']")[1] == "settings['order'] = "
    assert suggested("print(settings['ord|")[1] == "print(settings['order']"
    assert "adaptive_mesh_iterations" in suggested("settings['iterations|")[0], "also in the middle"
    assert "amr_tol" in suggested("settings['goal|")[0], "by the name of the field in the window"
    assert suggested("para['fstop'] = 1\npara['ord|")[1] == "para['order'] = "
    # the ones that are set already come last
    assert suggested("settings['refined_cellsize'] = 2\nsettings['refined_|")[0] == ["refined_cellsize_override",
                                                                                     "refined_cellsize"]
    for nothing in ("other['ord|", "# settings['ord|", "x = 'settings' # ['|", "settings['order|']", "settings['qqq|",
                    "settings[|", "|"):
        assert suggested(nothing) is None, nothing


def test_suggested_values():
    assert suggested("settings['order'] = |")[0] == ["1", "2", "3"]
    assert suggested("settings['order'] = |", "elmer")[0] == ["1", "2"]
    assert suggested("settings['no_gui'] = F|") == (["False"], "settings['no_gui'] = False")
    assert suggested("settings['conductor_model'] = \"solve|\"  # x") == (
        ['"solve_inside"', '"solve_inside_skin"'], "settings['conductor_model'] = \"solve_inside\"  # x")
    assert suggested("settings['Boundaries'] = |", "openems")[1] == f"settings['Boundaries'] = {['PEC'] * 6}"
    assert suggested("settings['Boundaries'] = ['PEC', 'M|]", "openems") == (
        ["'MUR'"], "settings['Boundaries'] = ['PEC', 'MUR']")
    # a port wall is for the sides where a line can end
    assert "'PORTWALL'" in suggested("settings['boundary'] = [|")[0]
    assert "'PORTWALL'" not in suggested("settings['boundary'] = ['ABC', 'ABC', 'ABC', 'ABC', |")[0]
    for nothing in ("settings['fstop'] = |", "settings['order'] = 2|", "settings['order'] = 2 |", "x = |",
                    "settings['boundary'] = ['ABC'] * 6|", "settings['order'] == |", "settings['Boundaries'] = |",
                    "settings['boundary'] = ['ABC', 'ABC', 'ABC', 'ABC', 'ABC', 'ABC', |"):
        assert suggested(nothing) is None, nothing


def test_suggested_layers():
    layers = ["Metal1", "TopMetal1", "TopMetal2"]
    assert suggested("port(1, target_layername='top|')", layers=layers) == (
        ["TopMetal1", "TopMetal2"], "port(1, target_layername='TopMetal1')")
    assert suggested("port(1, from_layername='|", layers=layers)[0] == layers
    assert suggested("port(1, target_layername='|") is None, "no stackup is loaded"


@pytest.fixture
def typing(editor):
    """the editor with a new last line, and a function that types"""
    from PySide6.QtTest import QTest
    editor.read_suggestions = lambda text, line, column: script_hints.suggest(text, line, column, "palace",
                                                                              ["TopMetal2"])
    editor.setPlainText("x = '\U0001f600'\n")
    editor.moveCursor(QTextCursor.End)

    def press(*keys):
        for key in keys:
            if isinstance(key, str):
                QTest.keyClicks(editor, key)
            else:
                QTest.keyClick(editor, key)
        return editor.toPlainText().split("\n", 1)[1]
    editor.press = press
    return editor


def test_typing_with_suggestions(typing):
    from PySide6.QtCore import Qt
    assert typing.press("sett") == "sett" and not typing.suggestions_open()
    typing.press("ings['")
    assert typing.suggestions_open() and typing._suggestions.chosen() == -1, "nothing typed: nothing is chosen"
    typing.press("ord")
    assert typing.suggestions_open() and typing._suggestions.chosen() == 0
    assert "<b>order</b>" in typing._suggestions.info.text()
    # the name, then the list of its values. Enter there is a new line as long as none is chosen
    assert typing.press(Qt.Key_Return) == "settings['order'] = " and typing.suggestions_open()
    assert typing.press(Qt.Key_Down, Qt.Key_Down, Qt.Key_Return) == "settings['order'] = 2"
    assert not typing.suggestions_open()
    assert typing.press(Qt.Key_Return, "settings['no_gui'] = ") and typing.suggestions_open()
    assert typing.press(Qt.Key_Return).endswith("settings['no_gui'] = \n") and not typing.suggestions_open()
    typing.undo()
    typing.undo()
    assert typing.toPlainText().startswith("x = ")


def test_the_list_closes(typing):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    typing.press("settings['or")
    for close in (Qt.Key_Escape, Qt.Key_Left, Qt.Key_Home, Qt.Key_F5):
        typing.moveCursor(QTextCursor.End)
        typing.suggest()
        assert typing.suggestions_open()
        assert typing.press(close) == "settings['or" and not typing.suggestions_open(), close
    typing.moveCursor(QTextCursor.End)
    QTest.keyClick(typing, Qt.Key_Space, Qt.ControlModifier)
    assert typing.suggestions_open() and typing.toPlainText().endswith("['or"), "Ctrl+Space types no space"
    assert typing.press(Qt.Key_Backspace).endswith("['o") and typing.suggestions_open(), "it follows"
    QTest.mouseClick(typing.viewport(), Qt.LeftButton)
    assert not typing.suggestions_open()
    # taken with the mouse
    typing.moveCursor(QTextCursor.End)
    typing.press("rder")
    typing.press(Qt.Key_Backspace)
    row = typing._suggestions.list.topLevelItem(0)
    typing._suggestions.list.itemClicked.emit(row, 0)
    assert typing.toPlainText().endswith("settings['order'] = ")
    typing.close_suggestions()
    typing.setReadOnly(True)
    typing.suggest(asked=True)
    assert not typing.suggestions_open(), "a script that can't be typed in"


def test_the_list_stays_in_the_editor(typing):
    for size in ((700, 300), (300, 120)):
        typing.resize(*size)
        typing.setPlainText("\n" * 40 + "settings['")
        typing.moveCursor(QTextCursor.End)
        QApplication.processEvents()
        typing.suggest(asked=True)
        assert typing.suggestions_open() and typing.rect().contains(typing._suggestions.geometry()), size
        assert typing._suggestions.list.height() > 20
        assert not typing._suggestions.geometry().contains(typing.cursorRect().center())


def test_suggestions_in_the_window(code):  # noqa: F811
    window, editor = code.window, code.editor
    line = code.line("settings['fstop']")
    code.type(line, line + "\nsettings['amr_t")
    place = editor.document().find("settings['amr_t")
    place.setPosition(place.selectionEnd())
    editor.setTextCursor(place)
    window.show()
    editor.suggest()
    assert [item.shown for item in editor._suggestions.found.items] == ["amr_tol"]
    editor.take_suggestion()
    assert "settings['amr_tol'] = " in code.text() and not editor.suggestions_open(), "no list of values for a number"
    text, layers = code.text(), [metal.name for metal in window.metals_list.metals]
    found = window.script_suggestions(text + "\np(target_layername='", text.count("\n") + 1, 20)
    assert {item.shown for item in found.items} == set(layers)
    assert not window.metals_list.getbylayername(found.items[0].shown).is_via, "vias come last"
