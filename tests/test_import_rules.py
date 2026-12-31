"""The rules for dependencies of doc/architecture (4. Structure), checked by reading the imports of every file."""
import ast
import os
import subprocess
import sys

import pytest

import gds2sim

PACKAGE = os.path.dirname(gds2sim.__file__)
# from top to bottom: a part uses only itself and the parts after it
LAYERS = ["scripting", "simulators", "mesh", "run", "results", "core"]
# the stackup reader only forwards to simstackup, the lowest part of all
# palace.py and openems.py are what model scripts import: they only name modules of other parts
LOWEST = {"util_stackup_reader": "core", "": "core", "palace": "scripting", "openems": "scripting"}
SIMULATORS = ["palace", "elmer_em", "elmer_thermal", "openems", "mom25d"]
NOT_IN_CORE = {"gmsh", "PySide6", "PyQt5", "PyQt6", "openEMS", "CSXCAD", "skrf"}
QT = {"PySide6", "PySide2", "PyQt5", "PyQt6"}

# What does not follow the rules yet, with the reason. An entry that is no longer needed fails the test.
KNOWN = {
    # the run scripts are copied into the model folder by create_run_script() and friends, which need to know the
    # Elmer file names and the port wall standards. They move to run/ with the code that starts a solver
    ("core/utilities.py", "gds2sim.simulators.elmer_files"),
}
# Files of the library that import Qt, with the reason. An entry that is no longer needed fails the test.
KNOWN_QT = {
    # the window of convert2settings, the program that turns an old openEMS model script into one with settings.
    # It came with the code of gds2openEMS (step 5) and moves to setupSim (step 6)
    "simulators/openems/convert2settings_gui.py",
}


def files():
    for folder, _, names in os.walk(PACKAGE):
        for name in sorted(names):
            if name.endswith(".py"):
                path = os.path.join(folder, name)
                yield os.path.relpath(path, PACKAGE).replace(os.sep, "/"), path


def imports(relative, path):
    """Full names of all that a file imports, also inside functions. 'from . import x' gives the name with x."""
    with open(path, encoding="utf-8") as f:
        tree = ast.parse(f.read())
    package = ["gds2sim"] + relative.split("/")[:-1]
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            base = package[:len(package) - node.level + 1] if node.level else []
            module = ".".join(base + ([node.module] if node.module else []))
            modules = set()
            if module.split(".")[0] == "gds2sim":
                for alias in node.names:
                    name = module + "." + alias.name
                    parts = name.split(".")[1:]
                    if os.path.isdir(os.path.join(PACKAGE, *parts)) or os.path.isfile(os.path.join(PACKAGE, *parts) + ".py"):
                        modules.add(name)
            found |= modules if len(modules) == len(node.names) else modules | {module}
    return found


ALL = {relative: imports(relative, path) for relative, path in files()}


def layer(name):
    """The part that a file or module of gds2sim belongs to. None: not a part of the library (scripts for the solver)."""
    first = name.replace("/", ".").removeprefix("gds2sim.").removesuffix(".py").split(".")[0]
    first = "" if first in ("gds2sim", "__init__") else first
    first = LOWEST.get(first, first)
    return first if first in LAYERS else None


def simulator_of(name):
    parts = name.replace("/", ".").removeprefix("gds2sim.").split(".")
    return parts[1] if parts[0] == "simulators" and len(parts) > 1 and parts[1] in SIMULATORS else None


def test_every_file_belongs_to_a_part():
    assert sorted({relative.split("/")[0] for relative in ALL if layer(relative) is None}) == ["scripts"]
    for name in SIMULATORS:
        assert os.path.isdir(os.path.join(PACKAGE, "simulators", name))


def test_a_part_uses_only_the_parts_below_it():
    found = set()
    for relative, names in ALL.items():
        own = layer(relative)
        for name in names:
            if own and name.split(".")[0] == "gds2sim" and LAYERS.index(layer(name)) < LAYERS.index(own):
                found.add((relative, name))
    assert found == KNOWN


def test_core_imports_no_solver_and_no_window_package():
    found = {(relative, name) for relative, names in ALL.items() if layer(relative) == "core"
             for name in names if name.split(".")[0] in NOT_IN_CORE}
    assert not found


def test_no_simulator_imports_another_simulator():
    found = {(relative, name) for relative, names in ALL.items() for name in names
             if simulator_of(relative) and simulator_of(name) not in (None, simulator_of(relative))}
    assert not found


def test_no_part_of_the_library_imports_qt():
    # scripts/check_system_libs.py tries Qt, to tell what is missing for a GUI: it is a program, not a part
    assert {relative for relative, names in ALL.items() for name in names
            if layer(relative) and name.split(".")[0] in QT} == KNOWN_QT


@pytest.mark.parametrize("module", ["gds2sim", "gds2sim.simulators", "gds2sim.core.settings", "gds2sim.core.ports",
                                    "gds2sim.core.thermal.objects", "gds2sim.core.messages", "gds2sim.openems",
                                    "gds2sim.palace", "gds2sim.scripting.old_names"])
def test_solver_packages_are_loaded_when_they_are_needed(module):
    code = f"import sys, {module}; print(sorted({sorted(NOT_IN_CORE)!r} & sys.modules.keys()))"
    assert subprocess.run([sys.executable, "-c", code], capture_output=True, text=True).stdout.strip() == "[]"


# packages that the library imports and that are not in its requirements, with the reason
NOT_REQUIRED = {
    "CSXCAD": "comes with openEMS", "openEMS": "comes with openEMS",
    "h5py": "only for the field output of openEMS, which requires it",
    "PySide6": "only convert2settings_gui.py, and check_system_libs.py tries it",
    "matplotlib": "only for the picture of palace_summary.py",
    "palace_solver": "the solver itself, where it is installed with pip",
    "mom25d": "the solver itself: only runner.py, which runs in the Python environment of mom25d",
}


def test_what_the_library_imports_is_in_its_requirements():
    import re
    with open(os.path.join(PACKAGE, os.pardir, os.pardir, "pyproject.toml"), encoding="utf-8") as f:
        text = re.search(r"^dependencies = \[(.*?)^\]", f.read(), re.DOTALL | re.MULTILINE)[1]
    required = {re.match(r"[A-Za-z0-9_-]+", name)[0] for name in re.findall(r'^\s*"([^"]+)"', text, re.MULTILINE)}
    required = {{"scikit-rf": "skrf"}.get(name, name) for name in required}
    own = {os.path.splitext(os.path.basename(relative))[0] for relative in ALL}      # scripts import each other by name
    found = {name.split(".")[0] for names in ALL.values() for name in names} - {"gds2sim", ""}
    assert found - set(sys.stdlib_module_names) - own - required == set(NOT_REQUIRED)
