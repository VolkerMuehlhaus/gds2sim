########################################################################
#
# Copyright 2025 Volker Muehlhaus and IHP PDK Authors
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

"""The Python environment of mom25d on this computer: look at it, or make it.

    python -m gds2sim.simulators.mom25d.environment               what is there, and a small test model solved
    python -m gds2sim.simulators.mom25d.environment --install     make the environment, install mom25d, then the same

mom25d has a Python environment of its own (this_computer.py). --install makes it in ~/.gds2sim/mom25d_env, installs
the newest release of mom25d there with pip, and stores its python. It needs the internet, and no git: pip takes the
archive of that release from SOURCE, the repository of its author. If an earlier --install made an environment, in
whatever folder, the mom25d there is replaced (earlier(), install_folder()). A release that doesn't have the
interface that gds2sim uses is not kept: the tested one (this_computer.TESTED) is installed in its place.

    python -m gds2sim.simulators.mom25d.environment --use <python>   use the mom25d of an environment that is there
                                                                     already: stores its python, then the same

    --folder <folder>     another place for the environment
    --release <number>    this release, not the newest one
    --source <place>      another place of mom25d: the address of a repository on GitHub with releases, or a folder
                          with its source (installed as it is)

Exit code 0: ready. 1: the test model failed. 2: no mom25d here (the line starts with NOT_READY), or it could not
be installed.

setupSim shows the lines of this program in its window "Check MoM 2.5D Installation".
"""

import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request

from ...results import touchstone
from . import this_computer

LABEL = "MoM 2.5D"          # the simulator, for the designer
MODULE = __spec__.name if __spec__ else __name__        # not __name__: that is "__main__" in a run with python -m
SOLVER = "mom25d"
NOT_READY = "mom25d is not ready"       # what a program that shows the output looks for
FOUND = "Python environment of mom25d: "        # the same for the line that says where it is
# The same for a mom25d that is there and solves the test model, but is older than the tested one: a program can then
# offer the installation, which replaces it
OTHER_VERSION = "this mom25d is older than the one that this version of gds2sim was tested with"
SOURCE = "https://github.com/erdarnel/mom25d"       # the repository of its author, Eric Darnel
# Where gds2sim up to 0.1.0b13 took mom25d from: a copy of the repository, by commit. Those installations are still
# known by this address, and those versions still install from it
MIRROR = "https://github.com/VolkerMuehlhaus/mom25d"
DEFAULT_FOLDER = os.path.join("~", ".gds2sim", "mom25d_env")
# for a designer who has the solver already
DOCUMENT = "https://github.com/VolkerMuehlhaus/gds2sim/blob/main/doc/installation.md#a-solver-that-is-already-installed"
PACKAGE_FOLDER = "Engine"       # the folder of the Python package in the repository
EXTRAS = "chip"                 # what its solver for chips needs: shapely, numba

TEST_MODEL = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "testdata",
                          "mom25d_smoke")
EXPECTED = "expected.s2p"
TOLERANCE = 1e-3            # largest difference of an S-parameter to the stored result


def say (text=""):
    print(text, flush=True)


def default_folder ():
    return os.path.abspath(os.path.expanduser(DEFAULT_FOLDER))


def python_of (folder):
    """The python program of a Python environment in a folder."""
    return os.path.join(folder, "Scripts", "python.exe") if os.name == "nt" else os.path.join(folder, "bin", "python")


# ------------------------------------------------------------------------------------------ releases of mom25d

def release_address (tag, source=None):
    """The archive of a release, which pip installs from."""
    return f"{(source or SOURCE).rstrip('/')}/archive/refs/tags/{tag}.zip"


def newest_release (source=None, timeout=10):
    """The tag of the newest release, "v0.3.1": GitHub answers the address /releases/latest with the page of that
    release. Raises OSError if it can't be asked or has no release."""
    address = f"{(source or SOURCE).rstrip('/')}/releases/latest"
    request = urllib.request.Request(address, method="HEAD")
    with urllib.request.urlopen(request, timeout=timeout) as answer:
        found = re.search(r"/releases/tag/([^/?#]+)$", answer.geturl())
    tag = urllib.parse.unquote(found.group(1)) if found else ""
    if not re.fullmatch(r"[\w.+-]+", tag):
        raise OSError(f"{address} names no release")
    return tag


def update_there (newest):
    """What a program can say about the newest release (a tag) for the mom25d that install() put on this computer:
    "newer", "unfit" (newer, but this gds2sim can't use it: install() tried), or "" """
    here = on_this_computer()
    if here is None or not this_computer.is_newer(newest, here["version"]):
        return ""
    return "unfit" if this_computer.read_choice().get("unfit") == [newest, this_computer.TESTED] else "newer"


# ------------------------------------------------------------------------- the mom25d that gds2sim installed here

def _files (python):
    """(version, address) of the mom25d in the environment of this python, the address "" if it was not installed
    from one. None without a mom25d. Read from the files of the environment, without starting its python: quick
    enough for a button."""
    folder = os.path.dirname(os.path.dirname(python))
    for packages in (("Lib", "site-packages"), ("lib", "python*", "site-packages")):
        for path in glob.glob(os.path.join(glob.escape(folder), *packages, "mom25d-*.dist-info")):
            address = ""
            try:
                with open(os.path.join(path, "direct_url.json"), encoding="utf-8") as f:
                    address = json.load(f).get("url", "")
            except (OSError, ValueError, AttributeError):
                pass
            return os.path.basename(path)[len("mom25d-"):-len(".dist-info")], address
    return None


def installed_by_gds2sim (python):
    """The release of the mom25d that install() put into the environment of this python, "0.3.1", and "" for every
    other mom25d, as the one of a designer who tries a newer one or made the environment."""
    version, address = _files(python) or ("", "")
    if re.fullmatch(re.escape(MIRROR) + r"/archive/[0-9a-f]{40}\.zip", address):
        return version          # gds2sim up to 0.1.0b13. A designer has no reason to use this address
    release = re.fullmatch(re.escape(SOURCE) + r"/archive/refs/tags/(.+)\.zip", address)
    made = this_computer.read_choice().get("installed")
    if release and made and os.path.normcase(os.path.abspath(made)) == os.path.normcase(os.path.abspath(python)):
        return release.group(1).lstrip("v")
    return ""


def on_this_computer ():
    """For a program that lists what is installed, quick: {"version": "0.3.0", "earlier": True} for a mom25d that
    install() put on this computer, None if there is none or another one."""
    python = this_computer.python()
    version = installed_by_gds2sim(python) if python else ""
    return {"version": version, "earlier": this_computer.is_newer(this_computer.TESTED, version)} if version else None


def earlier ():
    """True if install() put the mom25d of this computer there, and it is older than the one that this version of
    gds2sim was tested with. Then --install replaces it."""
    here = on_this_computer()
    return here is not None and here["earlier"]


def update_to_offer ():
    """True once for each tested release: if the mom25d of this computer is an earlier one, and a program has not
    offered to replace it yet (update_offered())."""
    return earlier() and this_computer.read_choice().get("offered") != this_computer.TESTED


def update_offered ():
    this_computer.store(offered=this_computer.TESTED)


def install_folder ():
    """Where --install without a folder puts mom25d: the environment that install() put it into before, so that an
    update replaces it there, else DEFAULT_FOLDER. An environment that gds2sim did not make is never changed."""
    python = this_computer.python()
    if python and installed_by_gds2sim(python):
        return os.path.dirname(os.path.dirname(os.path.abspath(python)))
    return default_folder()


def ready ():
    """Quick: is a Python environment of mom25d stored for this computer, and still there?"""
    return this_computer.python() is not None


def command (*arguments):
    """(program, arguments) that run this module, for a program that shows its lines."""
    return sys.executable, ["-u", "-m", MODULE, *arguments]


def requirement (tag, source=None):
    """What pip is asked to install: a release from a repository on GitHub."""
    return f"{SOLVER}[{EXTRAS}] @ {release_address(tag, source)}#subdirectory={PACKAGE_FOLDER}"


def folder_requirement (folder):
    """The same for a folder with the source: as it is."""
    folder = os.path.abspath(os.path.expanduser(folder))
    package = os.path.join(folder, PACKAGE_FOLDER)
    return f"{package if os.path.isdir(package) else folder}[{EXTRAS}]"


def _run (arguments):
    """Run a program and pass on its lines. Returns the exit code, 1 if it could not be started."""
    try:
        process = subprocess.Popen(arguments, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                   encoding="utf-8", errors="replace")
    except OSError as error:
        say(f"ERROR: {arguments[0]} could not be started: {error}")
        return 1
    for line in process.stdout:
        say(line.rstrip("\r\n"))
    return process.wait()


# ------------------------------------------------------------------------------------ a mom25d that is there already

def use_command (python):
    """(program, arguments) that take the mom25d of the environment with this python, for a program with a window."""
    return command("--use", python)


def existing_help ():
    """What a designer who has mom25d already can do, as lines for the report."""
    example = json.dumps({"python": python_of("<folder of that environment>")}, indent=4)
    lines = ["", "If mom25d is on this computer already, in a Python environment of its own, say where:",
             f"    python -m {MODULE} --use <the python of that environment>",
             f"or write the file {this_computer.choice_path()} yourself:",
             *("    " + line for line in example.splitlines())]
    if os.name == "nt":
        lines.append("In this file, every \\ of a path is written twice, or as /.")
    return "\n".join(lines + [f"More: {DOCUMENT}"])


def use (path):
    """Store the python of an environment that has mom25d already, and report. Returns the exit code."""
    path = os.path.abspath(os.path.expanduser(path))
    python = python_of(path) if os.path.isdir(path) else path
    if not os.path.isfile(python):
        say(f"ERROR: {python} is not there. Name the python program of the environment that has mom25d, for "
            f"example {python_of('<folder of that environment>')}. {NOT_READY}.")
        return 2
    this_computer.store(python=python)
    say(f"Stored in {this_computer.choice_path()}: {python}\n")
    return report()


# --------------------------------------------------------------------------------------------------------- install

def _pip (python, *arguments):
    """Run pip in the environment of this python. True if it worked."""
    # -I: nothing of this environment (PYTHONPATH) reaches the other one
    if _run([python, "-I", "-m", "pip", "install", "--disable-pip-version-check", *arguments]) == 0:
        return True
    say(f"\nERROR: mom25d could not be installed. {NOT_READY}.")
    return False


def _install_release (python, tag, source=None):
    """Install a release into the environment of this python. True if it is there then."""
    wanted = requirement(tag, source)
    say(f"\nInstalling {wanted}\nwith what it needs (numpy, scipy, numba, shapely, matplotlib). This takes a few "
        "minutes.\n")
    if not _pip(python, wanted):
        return False
    if (_files(python) or ("", ""))[1] == release_address(tag, source):
        return True
    # pip keeps a mom25d that is there if it has the version number of the one that was asked for
    say("\nAnother mom25d of this version number was there: it is replaced.\n")
    return _pip(python, "--force-reinstall", "--no-deps", wanted)


def _fits (python):
    """Whether the mom25d of this python loads and has the interface that gds2sim uses."""
    found = installed(python)
    return bool(found and found.get("version") and not found.get("problem") and not found.get("missing"))


def _tag (release):
    return "v" + release if release[:1].isdigit() else release


def install (folder=None, source=None, release=None):
    """Make the environment, install mom25d in it, store its python, and report. Returns the exit code."""
    folder = os.path.abspath(os.path.expanduser(folder)) if folder else install_folder()
    python = python_of(folder)
    if os.path.isfile(python):
        say(f"The Python environment {folder} is there already: mom25d is installed into it.")
    else:
        say(f"Making the Python environment {folder}")
        if _run([sys.executable, "-m", "venv", folder]) != 0 or not os.path.isfile(python):
            say(f"ERROR: the Python environment could not be made. {NOT_READY}.")
            return 2
    if source and "://" not in source:
        wanted = folder_requirement(source)
        say(f"\nInstalling {wanted}\n")
        if not _pip(python, wanted):
            return 2
    else:
        tested = _tag(this_computer.TESTED)
        if release:
            tag = _tag(release)
        else:
            try:
                tag = newest_release(source)
            except (OSError, ValueError) as error:
                tag = tested
                say(f"The newest release of mom25d could not be looked up ({error}). Taking {tested}, the one that "
                    "this version of gds2sim was tested with.")
        if not _install_release(python, tag, source):
            return 2
        if not release and this_computer.is_newer(tag, tested) and not _fits(python):
            say(f"\nThis version of gds2sim can't use the release {tag} of mom25d. Taking {tested}, the one that it "
                "was tested with.")
            if not _install_release(python, tested, source):
                return 2
            if _fits(python):       # else it is not the release
                this_computer.store(unfit=[tag, this_computer.TESTED])
    this_computer.store(python=python, installed=python)
    say(f"\nStored in {this_computer.choice_path()}: {python}\n")
    say("The first model in a new environment takes a minute or two longer: the solver is compiled then.\n")
    return report()


# ---------------------------------------------------------------------------------------------------------- report

def installed (python):
    """What the runner finds in the environment of this python (runner.report_installed). None: it didn't say."""
    runner = os.path.join(os.path.dirname(os.path.abspath(__file__)), "runner.py")
    try:
        done = subprocess.run([python, "-I", runner, "--installed"], capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=300)
        return json.loads(done.stdout.strip().splitlines()[-1])
    except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
        return None


def report ():
    """Say what is on this computer, and solve the test model. Returns the exit code."""
    python = this_computer.python()
    if python is None:
        stored, problem = this_computer.read_choice().get("python"), this_computer.choice_problem()
        if problem:
            say(f"{NOT_READY}: the file {this_computer.choice_path()}, which says where it is, can't be read: "
                f"{problem}")
        elif stored:
            say(f"{NOT_READY}: its Python environment is no longer there ({stored}, from "
                f"{this_computer.choice_path()}).")
        else:
            say(f"{NOT_READY}: no Python environment of it is stored for this computer "
                f"({this_computer.choice_path()}).")
        say(existing_help())
        return 2
    say(FOUND + python)
    found = installed(python)
    if not found or not found.get("version"):
        say(f"{NOT_READY}: it is not installed in this Python environment.")
        say(existing_help())
        return 2
    if found.get("problem"):
        say(f"{NOT_READY}: it is installed, but its solver for chips doesn't load.\n{found['problem']}")
        return 2
    how = this_computer.standing(found)
    say(f"{this_computer.name_of(found)}, Python {found['python']}")
    say({this_computer.SAME: "This is the release that this version of gds2sim was tested with.",
         this_computer.EARLIER: f"WARNING: {OTHER_VERSION} ({this_computer.TESTED}). Results can differ.",
         this_computer.NEWER: f"This version of gds2sim was tested with {this_computer.TESTED}, an older release.",
         this_computer.OWN: f"This version of gds2sim was tested with the release {this_computer.TESTED}. This one is "
                            f"from {found.get('source')}.",
         this_computer.UNKNOWN: "WARNING: it can't be told which mom25d this is. This version of gds2sim was tested "
                                f"with {this_computer.TESTED}."}[how])
    if found.get("missing"):
        say("ERROR: this mom25d does not have the interface that gds2sim was written for:")
        for line in found["missing"]:
            say("  " + line)
        say(f"The release {this_computer.TESTED} has it: python -m {MODULE} --install --release "
            f"{this_computer.TESTED}")
        return 1
    return solve_test_model(how == this_computer.SAME)


def solve_test_model (tested=True):
    """Solve the stored test model and compare with its stored S-parameters. Returns the exit code."""
    from . import run
    say("\nSolving a small test model: a line over a ground plane")
    folder = tempfile.mkdtemp(prefix="gds2sim_mom25d_")
    try:
        shutil.copy(os.path.join(TEST_MODEL, run.MODEL_FILE), folder)
        code = run.solve(folder)
        if code != 0:
            say(f"\nERROR: the test model was not solved (exit code {code}).")
            return 1
        (result,) = glob.glob(os.path.join(glob.escape(folder), "*.s2p"))
        solved, expected = touchstone.read_touchstone(result), touchstone.read_touchstone(
            os.path.join(TEST_MODEL, EXPECTED))
        difference = float(abs(solved.s - expected.s).max())
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    if difference <= TOLERANCE:
        say(f"\nThe S-parameters are the stored ones (largest difference {difference:.1e}).\nmom25d is ready.")
        return 0
    text = f"the S-parameters differ from the stored ones by up to {difference:.1e} (allowed: {TOLERANCE:g})"
    if tested:
        say(f"\nERROR: {text}.")
        return 1
    say(f"\nWARNING: {text}. They are from mom25d {this_computer.TESTED}.\nmom25d runs.")
    return 0


def main (argv=None):
    parser = argparse.ArgumentParser(prog=f"python -m {MODULE}", description="The Python environment of mom25d, "
                                     "the solver of MoM 2.5D models: look at it, or make it.")
    parser.add_argument("--install", action="store_true", help="make the environment and install mom25d in it")
    parser.add_argument("--folder", help="with --install: the folder of the environment (default: the one that "
                                         f"an earlier --install made, else {DEFAULT_FOLDER})")
    parser.add_argument("--release", help="with --install: this release of mom25d, for example "
                                          f"{this_computer.TESTED} (default: the newest one)")
    parser.add_argument("--source", help="with --install: another place of mom25d, the address of a repository "
                                         "on GitHub with releases or a folder with its source")
    parser.add_argument("--use", metavar="PYTHON", help="use the mom25d that is installed already: the python "
                                                        "program of its environment, or the folder of the environment")
    arguments = parser.parse_args(argv)
    if (arguments.folder or arguments.source or arguments.release) and not arguments.install:
        parser.error("--folder, --release and --source belong to --install")
    if arguments.release and arguments.source and "://" not in arguments.source:
        parser.error("a folder with the source has no releases: give --release or that folder")
    if arguments.use and arguments.install:
        parser.error("--use takes a mom25d that is there, --install makes one: give one of the two")
    if arguments.use:
        return use(arguments.use)
    if arguments.install:
        return install(arguments.folder, arguments.source, arguments.release)
    return report()


if __name__ == "__main__":
    sys.exit(main())
