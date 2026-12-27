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
  2. setupSim in the menu, and its commands in a folder on the PATH, so that both start it without activating its Python
     environment. The folder is ~/.local/bin on Linux and one of its own on Windows (commands_folder()): the folder
     Scripts of the environment also has python.exe and pip.exe, which must not get on the PATH.
  3. Asks whether to set up Palace now (gds2sim.scripts.setup_palace).

The start scripts in the folder installer/ call it. After an installation with pip it can be started by hand, and again
at any time. --update only renews what step 2 made, if it starts the setupSim of this Python environment: for the update
from the version window (update.py). --remove takes it away. A command or menu entry of the same name that was not made here is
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
COMMANDS = ("setupSim", "setupSimStackupEditor", "setupSimResultViewer", "setupSimFieldViewer")
OLD_COMMANDS = ("setupSimThermal",)     # of 0.1.0b2, on Linux: an update removes them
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
    for name in OLD_COMMANDS:
        if ours(os.path.join(folder, name)):
            os.remove(os.path.join(folder, name))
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


def gmsh_for_this_linux ():
    """gmsh 5 doesn't load on RHEL 8, but pip installs it there. Then gmsh 4 takes its place."""
    if not check_system_libs.too_old_libraries([check_system_libs.gmsh_library()]):
        return True
    older = check_system_libs.OLDER_GMSH
    say("   This Linux is too old for the newest gmsh, the mesher. An older gmsh is installed instead.")
    if setup_palace.run(sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", older):
        too_old = check_system_libs.too_old_libraries([check_system_libs.gmsh_library()])
        if not too_old:
            return True
        say("   That gmsh doesn't work here either: " + ", ".join(too_old))
    say(f"   setupSim needs a gmsh that works on this Linux. Try: {shlex.quote(sys.executable)} -m pip install \"{older}\"")
    return False


def libraries (yes):
    """The libraries of Linux that the mesher and the window need. pip can't install them."""
    if not gmsh_for_this_linux():
        return False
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


ENVIRONMENT = "Environment"         # where Windows keeps the PATH of the user, in HKEY_CURRENT_USER
NOTE = "made_by_setupsim.txt"       # in the folder with the commands: the folder was made here


def commands_folder ():
    return os.path.join(os.environ["LOCALAPPDATA"], "Programs", "setupSim", "bin")


def user_path ():
    """The PATH of the user as it is stored (with its %variables%), and its type in the registry"""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, ENVIRONMENT) as key:
            return winreg.QueryValueEx(key, "Path")
    except FileNotFoundError:
        return "", winreg.REG_EXPAND_SZ


def store_user_path (text, kind):
    import ctypes
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, ENVIRONMENT) as key:
        winreg.SetValueEx(key, "Path", 0, kind, text)
    # tell the desktop, else new terminals only know it after the next login (WM_SETTINGCHANGE to all windows)
    ctypes.windll.user32.SendMessageTimeoutW(ctypes.c_void_p(0xFFFF), 0x001A, None, ctypes.c_wchar_p(ENVIRONMENT), 2, 1000, None)


def same_folder (entry, folder):
    def plain (path):
        return os.path.normcase(os.path.normpath(os.path.expandvars(path.strip().strip('"'))))
    return bool(entry.strip()) and plain(entry) == plain(folder)


def commands_on_windows ():
    """Copies of the start programs that pip made: they contain the full path of their Python. True if they can be used."""
    folder = commands_folder()
    note = os.path.join(folder, NOTE)
    if os.path.isdir(folder) and os.listdir(folder) and not os.path.isfile(note):
        say(f"   {folder} is there already and is not changed.")
        return False
    try:
        os.makedirs(folder, exist_ok=True)
        with open(note, "w", encoding="utf-8") as f:
            f.write("The commands of setupSim. To remove them: python -m setupsim.set_up --remove\n")
        for name in COMMANDS:
            shutil.copyfile(command_path(name), os.path.join(folder, name + ".exe"))
        text, kind = user_path()
        if not any(same_folder(entry, folder) for entry in text.split(os.pathsep)):
            # at the end, so that no other program of the user is hidden
            store_user_path(text + (os.pathsep if text and not text.endswith(os.pathsep) else "") + folder, kind)
            say(f"   {folder} added to your PATH.")
    except OSError as error:
        say(f"   The commands could not be made: {error}\n   Close setupSim if it is open, and try again.")
        return False
    first = shutil.which("setupSim")
    if first and not any(same_folder(os.path.dirname(first), own) for own in (folder, os.path.dirname(command_path("setupSim")))):
        say(f"   The command setupSim starts another file: {first}")
        return False
    say("   The command setupSim works in new terminals.")
    return True


def remove_commands_on_windows ():
    """The files that were removed. The entry in the PATH goes too, the other entries stay as they are."""
    folder = commands_folder()
    note = os.path.join(folder, NOTE)
    if not os.path.isfile(note):
        return []
    removed = []
    for path in [os.path.join(folder, name + ".exe") for name in COMMANDS] + [note]:     # the note last: it says "ours"
        if os.path.exists(path):
            os.remove(path)
            removed.append(path)
    if not os.listdir(folder):
        os.rmdir(folder)
    text, kind = user_path()
    entries = text.split(os.pathsep)
    others = [entry for entry in entries if not same_folder(entry, folder)]
    if others != entries:
        store_user_path(os.pathsep.join(others), kind)
        say(f"Removed from your PATH: {folder}")
    return removed


def start_on_windows ():
    typed = commands_on_windows()
    menu = menu_on_windows()
    command = command_path("setupSim")
    if menu and typed:
        return "setupSim in the Start menu, or type setupSim in a new terminal"
    if menu:
        return f"setupSim in the Start menu   (or {command})"
    return f"setupSim   (in a new terminal; or {command})" if typed else command


def menu_on_windows ():
    """True if setupSim is in the Start menu"""
    command, link = command_path("setupSim"), shortcut_file()
    if os.path.exists(link) and not is_our_shortcut(link):
        say(f"   {link} is there already and is not changed.")
        return False
    done, _ = powershell(SHORTCUT + "$s.TargetPath = $env:SETUPSIM_COMMAND; $s.WorkingDirectory = $env:USERPROFILE; "
                         "$s.Description = 'EM and thermal simulation of chip layouts'; $s.Save()",
                         SETUPSIM_LINK=link, SETUPSIM_COMMAND=command)
    if not done or not os.path.exists(link):
        say("   The entry in the Start menu could not be made.")
        return False
    say("   setupSim is in the Start menu.")
    return True


# ------------------------------------------------------------------------------------------------------------------ main

def remove ():
    commands = []
    if WINDOWS:
        try:
            commands = remove_commands_on_windows()
        except OSError as error:
            say(f"Not removed: {error}\nClose setupSim if it is open, and try again.")
            return 1
        files = [shortcut_file()] if os.path.exists(shortcut_file()) and is_our_shortcut(shortcut_file()) else []
    else:
        files = [path for path in [os.path.join(bin_folder(), name) for name in COMMANDS + OLD_COMMANDS] + [menu_file()]
                 if ours(path)]
    for path in files:
        os.remove(path)
    for path in commands + files:
        say(f"Removed: {path}")
    if not commands + files:
        say("No menu entry or command of setupSim to remove.")
    if sys.prefix != sys.base_prefix:
        say(f"To remove setupSim itself, delete the folder of its Python environment: {sys.prefix}")
    say("Palace, if it was set up, stays.")
    return 0


def starts_this_one ():
    """True if the menu entry or the command setupSim was made here for this Python environment"""
    command = command_path("setupSim")
    if WINDOWS:
        done, target = powershell(SHORTCUT + "$s.TargetPath", SETUPSIM_LINK=shortcut_file())
        return done and bool(target) and same_folder(target, command)
    for path in (os.path.join(bin_folder(), "setupSim"), menu_file()):
        if ours(path):
            with open(path, encoding="utf-8") as f:
                if command in f.read():
                    return True
    return False


def renew ():
    """After an update. An installation without menu entry and commands stays without, and another one keeps them."""
    if starts_this_one():
        say("Command and menu entry")
        start_on_windows() if WINDOWS else start_on_linux()
    return 0


def main (argv=None):
    parser = argparse.ArgumentParser(prog="python -m setupsim.set_up",
                                     description="Finish the installation of setupSim: menu entry, libraries, Palace.")
    parser.add_argument("--palace", choices=("ask", "yes", "no"), default="ask", help="set up Palace too (default: ask)")
    parser.add_argument("--yes", action="store_true", help="don't ask, answer all questions with yes")
    parser.add_argument("--remove", action="store_true", help="remove the menu entry and the commands again")
    parser.add_argument("--update", action="store_true", help="only renew the menu entry and the commands, if there are any")
    args = parser.parse_args(argv)
    if args.update:
        return renew()
    if args.remove:
        return remove()

    complete = True
    if WINDOWS:
        say("Command and Start menu")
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
        palace = "not set up. Later: Simulator > Check Palace Installation in setupSim"

    say(f"""
---------------------------------------------------------------
Start:     {start}{'' if complete else chr(10) + '           needs the missing libraries first, see above'}
Palace:    {palace}
openEMS, Elmer: install them yourself if you want to use them, see
           https://github.com/VolkerMuehlhaus/gds2sim/blob/main/doc/installation.md""")
    return code


if __name__ == "__main__":
    sys.exit(main())
