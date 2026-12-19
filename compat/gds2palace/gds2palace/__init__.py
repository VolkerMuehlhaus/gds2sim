"""The old name gds2palace for gds2sim: existing model scripts and programs run with gds2sim, unchanged.

Every module is the one of gds2sim, not a copy. The table of the old names is in gds2sim/scripting/old_names.py.
__file__ stays this file: programs look for settings['name'] in the files next to it, and settings_read.py has them.
"""

from gds2sim.scripting import old_names

old_names.fill(globals())
