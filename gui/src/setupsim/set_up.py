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
"""The last step of an installation: python -m setupsim.set_up

  1. Linux: are the system libraries there that the window and the mesher need? Offers to install missing ones.
  2. setupSim in the Start menu (Windows), or in the application menu and as a command in ~/.local/bin (Linux), so that
     it starts without activating its Python environment.
  3. Asks whether to set up Palace now (gds2sim.scripts.setup_palace).

The start scripts in the folder installer/ call it. After an installation with pip it can be started by hand, and again
at any time. --remove takes away what step 2 made. A command or menu entry of the same name that was not made here is
never changed.

Exit code: 0, or the one of setup_palace when Palace could not be set up.
"""

import argparse
import os
import shlex
import shutil
import subprocess
import sys
import sysconfig

from gds2sim.scripts import check_system_libs, setup_palace
from gds2sim.scripts.setup_palace import confirm, say

MARKER = "# written by python -m setupsim.set_up"
COMMANDS = ("setupSim", "setupSimThermal", "setupSimStackupEditor", "setupSimResultViewer", "setupSimFieldViewer")
WINDOWS = sys.platform == "win32"


def command_path (name):
    """The command in this Python environment"""
    return os.path.join(sysconfig.get_path("scripts"), name + (".exe" if WINDOWS else ""))


def ours (path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return MARKER in f.read(400)
    except OSError:
        return False


def write (path, text, executable=False):
    """False, and a line for the user, if there is a file that was not made here."""
    if os.path.lexists(path) and not ours(path):
        say(f"   {path} is there already and is not changed.")
        return False
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    if executable:
        os.chmod(path, 0o755)
    return True


# ----------------------------------------------------------------------------------------------------------------- Linux

def bin_folder ():
    return os.path.join(os.path.expanduser("~"), ".local", "bin")


def menu_file ():
    data = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(data, "applications", "setupsim.desktop")


START_SCRIPT = """#!/bin/sh
{marker}
# run_palace is in this folder; a program started from the menu doesn't always know it
PATH="$PATH:$HOME/.local/bin"
export PATH
exec {command} "$@"
"""

MENU_ENTRY = """[Desktop Entry]
{marker}
Type=Application
Name=setupSim
Comment=EM and thermal simulation of chip layouts
Exec="{command}"
Icon=applications-engineering
Terminal=false
Categories=Science;Engineering;Electronics;
"""


def start_on_linux ():
    folder = bin_folder()
    start = command_path("setupSim")
    for name in COMMANDS:
        command, script = command_path(name), os.path.join(folder, name)
        if os.path.realpath(command) == os.path.realpath(script):       # installed there by pip itself
            continue
        if write(script, START_SCRIPT.format(marker=MARKER, command=shlex.quote(command)), executable=True) and name == "setupSim":
            start = script
    setup_palace.put_on_path(folder)
    if write(menu_file(), MENU_ENTRY.format(marker=MARKER, command=start)):
        say("   setupSim is in the application menu.")
    first = shutil.which("setupSim")
    if first and os.path.realpath(first) not in (os.path.realpath(start), os.path.realpath(command_path("setupSim"))):
        say(f"   The command setupSim starts another file: {first}")
        return start
    return f"setupSim   (in a new terminal; or {start})"


def libraries (yes):
    """The libraries of Linux that the mesher and the window need. pip can't install them."""
    plugin, qt = check_system_libs.pyside_plugin()
    missing = set(check_system_libs.missing_libraries([check_system_libs.gmsh_library()]) or [])
    if plugin:
        missing |= set(check_system_libs.missing_libraries([plugin, os.path.join(qt, "libQt6XcbQpa.so.6")], qt) or [])
    if not missing:
        return True
    say("   Missing libraries: " + " ".join(sorted(missing)))
    command = check_system_libs.install_command(sorted(missing), check_system_libs.distro_family())
    if command is None:
        say("   setupSim needs them. Install the packages of your Linux that contain them.")
        return False
    if confirm(f"setupSim needs them. Install them now with: {command} ?", yes) and setup_palace.sudo_works():
        words = command.split()[0 if os.geteuid() else 1:]          # root: without sudo
        if setup_palace.run(*words):
            return True
    say(f"   Not installed. Before setupSim can start, an administrator has to run:\n      {command}")
    return False


# --------------------------------------------------------------------------------------------------------------- Windows

def shortcut_file ():
    return os.path.join(os.environ["APPDATA"], "Microsoft", "Windows", "Start Menu", "Programs", "setupSim.lnk")


def powershell (script, **values):
    """Run a line of PowerShell. The values reach it as environment variables: no quoting."""
    done = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script], text=True,
                          env={**os.environ, **values}, stdin=subprocess.DEVNULL, capture_output=True)
    return done.returncode == 0, done.stdout.strip()


SHORTCUT = "$ErrorActionPreference = 'Stop'; $s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:SETUPSIM_LINK); "


def is_our_shortcut (path):
    done, target = powershell(SHORTCUT + "$s.TargetPath", SETUPSIM_LINK=path)
    return done and os.path.basename(target).lower() == "setupsim.exe"


def start_on_windows ():
    command, link = command_path("setupSim"), shortcut_file()
    if os.path.exists(link) and not is_our_shortcut(link):
        say(f"   {link} is there already and is not changed.")
        return command
    done, _ = powershell(SHORTCUT + "$s.TargetPath = $env:SETUPSIM_COMMAND; $s.WorkingDirectory = $env:USERPROFILE; "
                         "$s.Description = 'EM and thermal simulation of chip layouts'; $s.Save()",
                         SETUPSIM_LINK=link, SETUPSIM_COMMAND=command)
    if not done or not os.path.exists(link):
        say("   The entry in the Start menu could not be made.")
        return command
    say("   setupSim is in the Start menu.")
    return f"setupSim in the Start menu   (or {command})"


# ------------------------------------------------------------------------------------------------------------------ main

def remove ():
    if WINDOWS:
        files = [shortcut_file()] if os.path.exists(shortcut_file()) and is_our_shortcut(shortcut_file()) else []
    else:
        files = [path for path in [os.path.join(bin_folder(), name) for name in COMMANDS] + [menu_file()] if ours(path)]
    for path in files:
        os.remove(path)
        say(f"Removed: {path}")
    if not files:
        say("No menu entry or command of setupSim to remove.")
    if sys.prefix != sys.base_prefix:
        say(f"To remove setupSim itself, delete the folder of its Python environment: {sys.prefix}")
    say("Palace, if it was set up, stays.")
    return 0


def main (argv=None):
    parser = argparse.ArgumentParser(prog="python -m setupsim.set_up",
                                     description="Finish the installation of setupSim: menu entry, libraries, Palace.")
    parser.add_argument("--palace", choices=("ask", "yes", "no"), default="ask", help="set up Palace too (default: ask)")
    parser.add_argument("--yes", action="store_true", help="don't ask, answer all questions with yes")
    parser.add_argument("--remove", action="store_true", help="remove the menu entry and the commands again")
    args = parser.parse_args(argv)
    if args.remove:
        return remove()

    complete = True
    if WINDOWS:
        say("Start menu")
        start = start_on_windows()
    else:
        if sys.platform.startswith("linux"):
            say("System libraries")
            complete = libraries(args.yes)
            if complete:
                say("   All there.")
        say("\nCommand and menu entry")
        start = start_on_linux()

    say("\nPalace")
    code = 0
    if args.palace == "yes" or (args.palace == "ask" and
                                confirm("Set up the solver Palace now? Without it you can make models, but not solve them.",
                                        args.yes)):
        code = setup_palace.main(["--yes"] if args.yes else [])
        palace = "ready" if code == 0 else "not ready, see above"
    else:
        say("   Not now.")
        palace = "not set up. Later: Simulator > Check Solver Installation in setupSim"

    say(f"""
---------------------------------------------------------------
Start:     {start}{'' if complete else chr(10) + '           needs the missing libraries first, see above'}
Palace:    {palace}
openEMS, Elmer: install them yourself if you want to use them, see
           https://github.com/VolkerMuehlhaus/gds2sim/blob/main/doc/installation.md""")
    return code


if __name__ == "__main__":
    sys.exit(main())
