"""Write the list of settings into the stand-in for gds2palace, compat/gds2palace.

    python tools/update_stand_in.py

Programs for gds2palace find the settings that it reads by looking through the source files in its folder, for
settings['name'] (the MCP server does, for its check of a model script). gds2sim has its files in folders, where they
don't look. So the folder of the stand-in has one file with all these names, made here from the source of gds2sim.
tests/test_old_name.py fails when it is out of date.
"""

import glob
import os
import re

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE = os.path.join(REPO, "src", "gds2sim")
LIST = os.path.join(REPO, "compat", "gds2palace", "gds2palace", "settings_read.py")
# the three ways to read a setting, as gds2palace_mcp looks for them
KEY = re.compile(r"""get_optional_setting\s*\(\s*settings\s*,\s*['"](\w+)['"]"""
                 r"""|settings\s*\[\s*['"](\w+)['"]\s*\]"""
                 r"""|settings\.get\s*\(\s*['"](\w+)['"]""")
EXAMPLES = {"key", "name"}      # settings['key'] in comments
# not from gds2palace: the settings of these folders belong to gds2openEMS, and to MoM 2.5D
OTHER = (os.path.join("simulators", "openems"), os.path.join("mesh", "grid"),
         os.path.join("simulators", "mom25d"), os.path.join("mesh", "planar"))


def names():
    found = set()
    for path in glob.glob(os.path.join(SOURCE, "**", "*.py"), recursive=True):
        if os.path.relpath(path, SOURCE).startswith(tuple(part + os.sep for part in OTHER)):
            continue
        with open(path, encoding="utf-8", errors="replace") as f:
            found |= {next(name for name in match.groups() if name) for match in KEY.finditer(f.read())}
    return sorted(found - EXAMPLES)


def text():
    lines = ['"""The settings that gds2sim reads, for programs that look for them in the source files of gds2palace.',
             'Made by tools/update_stand_in.py: do not change it by hand."""', '']
    return "\n".join(lines + [f"# settings['{name}']" for name in names()]) + "\n"


if __name__ == "__main__":
    with open(LIST, "w", encoding="utf-8", newline="\n") as f:
        f.write(text())
    print(f"{len(names())} settings in {os.path.relpath(LIST, REPO)}")
