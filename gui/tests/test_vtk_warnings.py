# Field viewer: the four harmless warnings of VTK about the color buffer (Linux, some graphics drivers) are not printed,
# every other warning is. No window on the screen.
#
# Run from the gui folder:   python -m pytest tests

import os
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE = os.path.join(HERE, "..", "src")

# In a process of its own: what counts is what VTK really writes to the terminal, and that is not Python's sys.stderr
PROGRAM = """
import sys
from vtkmodules.vtkRenderingOpenGL2 import vtkGenericOpenGLRenderWindow
from setupsim import field_viewer
window = vtkGenericOpenGLRenderWindow()
field_viewer._hide_harmless_vtk_warnings(window)
for text in sys.argv[1:]:
    window.InvokeEvent("WarningEvent", text)
"""
COLORS = [f"vtkGenericOpenGLRenderWindow (0x4042a0b0): Failed to get {color} color buffer size (1282)"
          for color in ("red", "green", "blue", "alpha")]


@pytest.fixture(scope="module")
def terminal():
    """What the terminal shows for the four harmless warnings and one other."""
    paths = [SOURCE] + [path for path in [os.environ.get("PYTHONPATH")] if path]
    done = subprocess.run([sys.executable, "-c", PROGRAM, *COLORS, "Failed to create a texture"], capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=120,
                          env=dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONPATH=os.pathsep.join(paths)))
    assert done.returncode == 0, done.stderr
    return done.stdout + done.stderr


def test_the_harmless_warnings_are_hidden(terminal):
    assert "color buffer size" not in terminal


def test_other_warnings_are_printed_once(terminal):
    assert terminal.count("Failed to create a texture") == 1
    assert "WARN" in terminal
