"""Tools > Simplify GDS, run on an example, and the pages of the menu Help.

    python -m pytest tests/test_simplify_gds.py
"""
import os
import shutil
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from setupsim import example_files  # noqa: E402
from setupsim.simplify_gds import SimplifyGdsDialog  # noqa: E402
from test_one_window import program  # noqa: E402,F401  (fixture)


@pytest.mark.parametrize("vias", [False, True], ids=["as offered", "with via arrays"])
def test_simplify_the_gsg_line(program, tmp_path, vias):  # noqa: F811
    folder = tmp_path / "palace_gsg_line"
    shutil.copytree(os.path.join(os.path.dirname(example_files.__file__), "examples", "palace_gsg_line"), folder)
    window = program("-simcfg", str(folder / "palace_gsg_line.simcfg"))
    dialog = SimplifyGdsDialog(window)
    output = folder / "simplified.gds"
    dialog.output_edit.setText(str(output))
    dialog.via_group.setChecked(vias)
    dialog._run()
    assert "Traceback" not in dialog.log_area.toPlainText()
    assert output.is_file() and dialog.compare_btn.isEnabled() and dialog.run_btn.isEnabled()
    dialog.close()


def test_the_pages_of_the_menu_help(program):  # noqa: F811
    window = program()
    root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
    if not os.path.isdir(os.path.join(root, "doc")):
        pytest.skip("the documents are only in the repository")
    assert [action.text() for action in window.web_actions] == [text for text, _ in window.HELP_PAGES]
    for _, page in window.HELP_PAGES:
        assert os.path.isfile(os.path.join(root, page)), page
