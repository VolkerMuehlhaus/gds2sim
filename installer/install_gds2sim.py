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
"""Install setupSim and gds2sim on Windows. Started by install_gds2sim.bat, which finds a Python.

  1. A Python environment of its own (default: venv\\gds2sim in your user folder)
  2. setupSim, gds2sim and simstackup from PyPI into it
  3. python -m setupsim.set_up: the entry in the Start menu, the commands on your PATH, and Palace if you want it

Run it again to update. Nothing else on the computer is changed, also not an installation of setupEM or gds2palace.
Only the standard library.
"""

import argparse
import os
import platform
import subprocess
import sys

PACKAGES = ["setupsim", "gds2sim", "simstackup"]
OTHERS = ("setupem", "gds2palace", "gds2openems")       # they need an environment of their own
MARK = "made_by_install_gds2sim"                        # this file in an environment: made here

INSTALLED = ("import importlib.metadata as m; "
             "print(' '.join((d.metadata['Name'] or '').lower() for d in m.distributions()))")


def stop (text):
    print(f"\nERROR: {text}")
    sys.exit(1)


def python_of (folder):
    return os.path.join(folder, "Scripts" if sys.platform == "win32" else "bin", "python")


def check_folder (folder):
    """Stops if the folder has something else than an environment for gds2sim. True: it is one already."""
    if not os.path.isdir(folder) or not os.listdir(folder):
        return False
    hint = "Choose another folder with --venv-dir."
    if not os.path.isfile(os.path.join(folder, "pyvenv.cfg")):
        stop(f"{folder} is not empty and is no Python environment. {hint}")
    done = subprocess.run([python_of(folder), "-c", INSTALLED], capture_output=True, text=True)
    if done.returncode:
        stop(f"The Python environment {folder} doesn't work any more, maybe because its Python was removed. "
             "Delete this folder and start again.")
    names = done.stdout.split()
    others = [name for name in names if name in OTHERS]
    if others:
        stop(f"The Python environment {folder} has {' and '.join(others)}. gds2sim needs an environment of its own. {hint}")
    if "setupsim" not in names and not os.path.isfile(os.path.join(folder, MARK)):
        stop(f"The Python environment {folder} was made for something else. {hint}")
    return True


def main ():
    parser = argparse.ArgumentParser(prog="install_gds2sim", description="Install or update setupSim and gds2sim.")
    default = os.path.join(os.path.expanduser("~"), "venv", "gds2sim")
    parser.add_argument("--venv-dir", default=default, metavar="FOLDER", help="Python environment (default: %(default)s)")
    palace = parser.add_mutually_exclusive_group()
    palace.add_argument("--with-palace", action="store_true", help="set up Palace too, without asking whether to")
    palace.add_argument("--skip-palace", action="store_true", help="don't set up Palace")
    parser.add_argument("--yes", action="store_true", help="don't ask, answer all questions with yes")
    args = parser.parse_args()

    if sys.version_info < (3, 10) or sys.maxsize < 2**32:
        stop(f"This is Python {platform.python_version()} ({platform.architecture()[0]}). setupSim needs Python 3.10 or "
             "newer, 64 bit. Python 3.13 is the best choice: https://www.python.org/downloads/")
    folder = os.path.abspath(os.path.expanduser(args.venv_dir))
    there = check_folder(folder)
    print(f"{'Updating' if there else 'Installing'} setupSim in {folder}\n", flush=True)
    if not there:
        if sys.version_info[:2] not in ((3, 13), (3, 14)):
            print(f"Note: this is Python {platform.python_version()}. openEMS 0.37 for Windows supports only Python 3.13 and "
                  "3.14. All other solvers work.\n", flush=True)
        if subprocess.run([sys.executable, "-m", "venv", folder]).returncode:
            stop(f"The Python environment could not be made, see above. Delete {folder} before you try again.")
        with open(os.path.join(folder, MARK), "w") as f:
            f.write("The installer of gds2sim made this Python environment and updates it.\n")
    python = python_of(folder)
    subprocess.run([python, "-m", "pip", "install", "--quiet", "--upgrade", "pip"])
    if subprocess.run([python, "-m", "pip", "install", "--upgrade", *PACKAGES]).returncode:
        stop("The packages could not be installed, see above. Is setupSim open? Close it and start again.")
    print(flush=True)
    command = [python, "-m", "setupsim.set_up"]
    command += ["--palace", "yes"] if args.with_palace else ["--palace", "no"] if args.skip_palace else []
    return subprocess.run(command + (["--yes"] if args.yes else [])).returncode


if __name__ == "__main__":
    sys.exit(main())
