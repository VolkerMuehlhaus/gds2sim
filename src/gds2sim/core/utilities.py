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

# -*- coding: utf-8 -*-

import os, shlex, tempfile, platform, sys, importlib

from . import messages

__version__ = "1.5.0"

# ============================== filename and path  =================================

def get_script_path(filename):
    """Get path from full filename
    Args:
        filename (string): full filename inclduing path
    Returns:
        string: path only
    """

    # Define paths and directories
    script_path = os.path.normcase(os.path.dirname(filename))
    return script_path


def get_basename (filename):
    """Remove suffix .py or .gds from filename
    Args:
        filename (string): filename including suffix
    Returns:
        string: filename without suffix
    """

    # get file basename without .gds or .py extension
    basename = os.path.basename(filename).replace('.gds', '')
    basename = basename.replace('.py','')
    return basename

def create_sim_path (script_path, model_basename, dirname='palace_model'):
    """set directory for simulation output, create path if it does not exist. 

    Args:
        script_path (string): path where simulation script is located
        model_basename (string): base name to be used for naming output directory

    Returns:
        _type_: _description_
    """
    # set directory for simulation output, create path if it does not exist
    base_path = os.path.join(script_path, dirname)

    # check if we might run into path length issues, leave some margin for nested subdiretories and filenames
    if platform.system() == "Windows" and len(base_path) > 200:
        messages.tell('[WARNING] Path length limitation, using temp directory for simulation data')
        base_path =  os.path.join(tempfile.gettempdir(), dirname)

    # try to create data directory
    try: 
        sim_path = os.path.join(base_path, model_basename + '_data')
        if not os.path.exists(sim_path):
            os.makedirs(sim_path, exist_ok=True)
    except OSError as error:
        messages.tell(f'[WARNING] Could not create simulation data directory {sim_path}: {error}')
        print('Now trying to use temp directory for simulation data!\n')
        base_path =  os.path.join(tempfile.gettempdir(), dirname)
        sim_path = os.path.join(base_path, model_basename + '_data')
        os.makedirs(sim_path, exist_ok=True)

    return sim_path


# ============================== stackup files  =================================

def get_stackup_dir ():
    """Folder with the IHP stackup files that ship with gds2sim: the stackups for all simulators
    (SG13G2_FEM_FDTD_300um.xml and its variants _passicut and _passi3D, SG13CMOS5L_FEM_FDTD_300um.xml,
    IntM4TM2_FEM_FDTD_300um.xml), and those for MoM 2.5D only (MoM in the name), for layouts with MIM capacitors. The
    older stackups are in its subfolder legacy, see get_legacy_stackup_dir().
    Returns:
        string: path of that folder, or None if it is not found
    """

    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))     # the folder of the package
    candidates = [os.path.join(here, 'XML_stackups'),                             # the package (gds2sim: XML_stackups)
                  os.path.join(here, '..', '..', 'XML_stackup', 'latest', 'IHP')]  # git clone or editable install
    for candidate in candidates:
        if os.path.isdir(candidate):
            return os.path.normpath(candidate)
    return None


LEGACY_FOLDER = 'legacy'


def get_legacy_stackup_dir ():
    """Folder with the legacy stackups: those for one kind of simulator (FEM or FDTD in the name) and the earlier chip
    heights. Models that use them keep working; new models use the stackups for all simulators.
    Returns:
        string: path of that folder, or None if it is not found
    """
    stackup_dir = get_stackup_dir()
    if stackup_dir is None:
        return None
    candidate = os.path.join(stackup_dir, LEGACY_FOLDER)
    return candidate if os.path.isdir(candidate) else None


def _has_word (name, word):
    import re
    return re.search(rf"(?<![A-Za-z]){word}(?![A-Za-z])", name, re.IGNORECASE) is not None


def for_all_simulators (filename):
    """Is the stackup file of this name for FEM and FDTD, so for all simulators (SG13G2_FEM_FDTD_300um.xml)? Its name
    has both words. A file with only one of them describes some layers the way of that kind of simulator."""
    name = os.path.basename(str(filename or ""))
    return all(_has_word(name, word) for word in ("FEM", "FDTD"))


def for_fdtd_only (filename):
    """Is the stackup file of this name for FDTD (openEMS) only, as SG13G2_FDTD_300um.xml?"""
    name = os.path.basename(str(filename or ""))
    return _has_word(name, "FDTD") and not _has_word(name, "FEM")


def for_mom_only (filename):
    """Is the stackup file of this name for MoM 2.5D only, as SG13G2_MoM_300um.xml?"""
    return _has_word(os.path.basename(str(filename or "")), "MoM")


def mom_stackup (layer_names):
    """The stackup for MoM 2.5D that has the thin films of an IHP stackup as plain conductors (the MIM capacitor, and
    the thin film resistor of IntM4TM2). Found by the layers, because a stackup can have any file name.

    Args:
        layer_names: names of all layers of a stackup

    Returns:
        string: a file name as SG13G2_MoM_300um.xml, None for a stackup without these films or of another process
    """
    names = set(layer_names)
    if not {"MIM", "MIM_DK", "Vmim", "Metal5", "TopMetal1", "TopMetal2"} <= names:
        return None
    return "SG13G2_MoM_300um.xml" if "Metal1" in names else "IntM4TM2_MoM_300um.xml" if "TFR" in names else None


def unified_replacement (filename):
    """The stackup for all simulators that replaces a legacy IHP stackup: the same process and passivation variant,
    e.g. SG13G2_FEM_FDTD_300um_passi3D.xml for SG13G2_FEM_200um_passi3D.xml. None for a file of another process.
    The chip height of the legacy file can be set with the variables total_thickness and air_thickness."""
    name = os.path.basename(str(filename or "")).lower()
    for process in ("IntM4TM2", "SG13CMOS5L", "SG13G2"):
        if process.lower() in name:
            break
    else:
        return None
    variant = ""
    if process == "SG13G2":
        variant = "_passi3D" if "passi3d" in name else "_passicut" if "passicut" in name else ""
    return f"{process}_FEM_FDTD_300um{variant}.xml"


def mom_replacement (filename):
    """The stackup for MoM 2.5D of the same process as a legacy IHP stackup, e.g. SG13G2_MoM_300um.xml for
    SG13G2_FEM_200um.xml. None where there is none: SG13CMOS5L needs none, it has no MIM capacitor."""
    unified = unified_replacement(filename)
    process = unified.split("_")[0] if unified else ""
    return f"{process}_MoM_300um.xml" if process in ("SG13G2", "IntM4TM2") else None


def for_new_models (filename):
    """The end of a message about a legacy stackup: what new models take, "" if nothing replaces it. Both files,
    because a script asks for its stackup before it says which simulator it is for."""
    unified, mom = unified_replacement(filename), mom_replacement(filename)
    if not unified:
        return ""
    if not mom:
        return f" For new models: {unified}, the stackup for all simulators."
    return f" For new models: {unified} (Palace, Elmer, openEMS) or {mom} (MoM 2.5D)."


def legacy_stackup_note (filename):
    """The note for a model that uses a legacy stackup of gds2sim."""
    return (f"Note: {os.path.basename(filename)} is a legacy stackup (XML_stackups/{LEGACY_FOLDER})."
            + for_new_models(filename))


def stackup_path (filename=None, fdtd=False, package='gds2sim'):
    """Full path of a stackup file that ships with gds2sim, see get_stackup_path(). fdtd: list and offer the legacy
    stackups for FDTD (openEMS) instead of those for FEM (Palace, Elmer)."""
    stackup_dir = get_stackup_dir()
    legacy_dir = get_legacy_stackup_dir()
    def names (folder, legacy):
        if folder is None:
            return []
        found = sorted(f for f in os.listdir(folder) if f.endswith('.xml'))
        return [f for f in found if for_fdtd_only(f) == fdtd] if legacy else found
    if filename is None:
        print(f"Stackup folder: {stackup_dir}")
        for f in names(stackup_dir, False):
            print(f"  {f}")
        if legacy_dir is not None:
            print(f"Legacy stackups, for existing models: {legacy_dir}")
            for f in names(legacy_dir, True):
                print(f"  {f}")
        return stackup_dir
    if stackup_dir is not None and os.path.isfile(os.path.join(stackup_dir, filename)):
        return os.path.join(stackup_dir, filename)
    # a legacy stackup only for its own kind of simulator, as before: gds2openEMS never offered the FEM files
    if legacy_dir is not None and filename in names(legacy_dir, True):
        messages.tell(legacy_stackup_note(filename))
        return os.path.join(legacy_dir, filename)
    available = names(stackup_dir, False) + [f"{LEGACY_FOLDER}: {f}" for f in names(legacy_dir, True)]
    raise FileNotFoundError(f"Stackup file {filename} is not included with {package}, available files: {available}")


def copy_combine_script (destination_path):
    """Copy combine_extend_snp.py (the version shipped with this gds2palace) next to the model, for run_sim.
    Returns:
        bool: True when the file was written
    """
    scripts_dir = get_scripts_dir()
    if scripts_dir is None:
        return False
    source = os.path.join(scripts_dir, 'combine_extend_snp.py')
    if not os.path.isfile(source):
        return False
    with open(source, 'r', encoding='utf-8') as f:
        txt = f.read()
    with open(os.path.join(destination_path, 'combine_extend_snp.py'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt)
    return True


def get_scripts_dir ():
    """Folder with the result tools combine_extend_snp.py (Palace/Elmer results to
    Touchstone) and palace_summary.py (run summary), which ship with gds2palace.
    They need scikit-rf, which gds2palace itself does not install.
    Returns:
        string: path of that folder, or None if it is not found
    """

    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))     # the folder of the package
    candidates = [os.path.join(here, 'scripts'),               # pip installed package
                  os.path.join(here, '..', '..', 'scripts')]  # git clone or editable install
    for candidate in candidates:
        if os.path.isfile(os.path.join(candidate, 'palace_summary.py')):
            return os.path.normpath(candidate)
    return None


def get_testdata_dir (name='palace_smoke'):
    """Folder with small ready-made test models that ship with gds2palace. 'palace_smoke': config.json,
    mesh, port_information.json and the expected port-S.csv, used by gds2palace.scripts.check_palace
    (the Palace smoke test) and by the tests with marker `palace`. 'elmer_smoke': a thermal and an EM
    model for Elmer with their expected results (expected.json), used by gds2palace.scripts.check_elmer.
    Args:
        name (string): model name, default 'palace_smoke'
    Returns:
        string: path of that folder, or None if it is not found
    """

    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))     # the folder of the package
    candidate = os.path.join(here, 'testdata', name)
    if os.path.isfile(os.path.join(candidate, 'config.json')) or os.path.isfile(os.path.join(candidate, 'expected.json')):
        return os.path.normpath(candidate)
    return None


def get_agents_guide_path ():
    """AGENTS.md, the guide for AI coding agents that write model scripts, as it ships with this
    version of gds2sim.
    Returns:
        string: path of AGENTS.md, or None if it is not found
    """

    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))     # the folder of the package
    candidates = [os.path.join(here, 'guide', 'AGENTS.md'),        # pip installed package
                  os.path.join(here, '..', '..', 'AGENTS.md')]     # git clone or editable install
    for candidate in candidates:
        if os.path.isfile(candidate):
            return os.path.normpath(candidate)
    return None


def get_stackup_path (filename=None):
    """Full path of a stackup file that ships with gds2sim, e.g.
    XML_filename = utilities.get_stackup_path('SG13G2_FEM_FDTD_300um.xml')
    A legacy stackup (subfolder legacy) is found too, with a note that names the stackups that
    replace it. Without a filename, prints the stackup folders and the available files.
    Args:
        filename (string): stackup file name without path
    Returns:
        string: full path of the stackup file, or of the stackup folder if no filename is given
    """
    return stackup_path(filename)


# OpenMPI loads hwloc, whose OpenGL plug-in asks every X display. On a Linux desktop with a display that doesn't answer,
# a solver waits there forever. The same line is in run/shell.py, for the runs that gds2sim starts itself
NO_DISPLAY_SEARCH = 'export HWLOC_COMPONENTS="${HWLOC_COMPONENTS--gl}"\n'


def _s_parameter_lines (own_command, wrapper_lines):
    """The end of a run script in bash: the S-parameter files, made by the Python that built the model, as in a run
    that gds2sim starts. The command combine_snp is for a model that was copied to another computer, and for WSL, where
    the Python of Windows is no use."""
    if os.name == 'nt':
        return wrapper_lines + 'combine_snp\n'
    python = shlex.quote(sys.executable)
    return (f'if [ -x {python} ]; then\n  {python} {own_command}\nelse\n'
            + ''.join('  ' + line + '\n' for line in (wrapper_lines + 'combine_snp').splitlines()) + 'fi\n')


def create_run_script (destination_path):
    """Create run script that can be used to start Palace simulation and then run postprocessing.
    With port walls, the calibration standards listed in port_information.json are solved first (an earlier result
    with the same key is reused), then the device. "run_sim --combine" only does the postprocessing, with the results
    that are there.
    Args:
        destination_path (string): target path for run script file
    """
    from . import port_walls as util_calibration
    txt = '#!/bin/bash\n'
    txt = txt + NO_DISPLAY_SEARCH
    txt = txt + '# ./run_sim --combine: no simulation, only the S-parameter files from the results that are there\n'
    txt = txt + 'if [ "$1" != "--combine" ]; then\n'
    for line in util_calibration.run_script_lines(destination_path):
        txt = txt + line + '\n'
    txt = txt + 'run_palace config.json\n'
    txt = txt + 'fi\n'
    # the model's own copy of combine_extend_snp.py, from the gds2palace that wrote the model: the combine_snp
    # wrapper runs it when it is there, so the result conversion can't be older than the model (a wrapper from
    # before gds2palace 0.10.0 runs the copy in ~/scripts instead, which may lack e.g. the port wall calibration)
    own_command, wrapper_lines = '-m gds2sim.scripts.combine_extend_snp .', ''
    if copy_combine_script(destination_path):
        own_command = './combine_extend_snp.py'
        wrapper_lines = ('wrapper=$(command -v combine_snp)\n'
                     'if [ -n "$wrapper" ] && ! grep -q "\\./combine_extend_snp.py" "$wrapper"; then echo "WARNING: your '
                     'combine_snp runs the copy of combine_extend_snp.py in ~/scripts, not the one written next to '
                     'this model; update combine_snp from the folder scripts of gds2sim"; fi\n')
    txt = txt + _s_parameter_lines(own_command, wrapper_lines)

    cmd_filename = os.path.join(destination_path, 'run_sim')
    with open(cmd_filename, "w", newline='\n') as f:  # write with UNIX EOL
        f.write(txt)
    f.close()   
    
    if sys.platform.startswith("linux"):
        # make it executable
        os.chmod(cmd_filename, 0o755)        


def create_elmer_run_script (destination_path, settings):
    """Create run script that can be used to start Elmer simulation and then run postprocessing.
    "run_elmer --combine" only does the postprocessing, with the results that are there. A thermal model has no
    postprocessing: its script only starts Elmer.
    Args:
        destination_path (string): target path for run script file
        settings (dict): dictionary of model settings, we need to check multithreading setting here
    """

    from ..simulators import elmer_files as util_elmer
    ELMER_MPI_THREADS = util_elmer.get_ELMER_MPI_THREADS(settings)
    s_parameters = not settings.get('elmer_thermal')
    # Linux: made by the Python that built the model, or by the command combine_snp if that Python isn't there.
    # Windows: the other way round
    combine_module = 'gds2sim.scripts.combine_extend_snp'

    if platform.system() == "Windows":
        # No mpirun on Windows - MS-MPI ships mpiexec instead (different flag: -n, not -np).
        # Plain .bat content, no "#!/bin/bash" shebang line (that's meaningless to cmd.exe
        # and would print a bogus "not recognized" line, though otherwise harmless there).
        txt = ''
        if s_parameters:
            txt = ('@rem run_elmer --combine: no simulation, only the S-parameter files from the results that are there\n'
                   '@if "%~1"=="--combine" goto combine\n')
        if ELMER_MPI_THREADS == 1:
            txt = txt + 'ElmerSolver\n'
        else:
            txt = txt + f'mpiexec -n {ELMER_MPI_THREADS} ElmerSolver case.sif\n'
        if s_parameters:
            python = sys.executable.replace('%', '%%')
            txt = txt + (':combine\n@where combine_snp >nul 2>nul || goto python\ncombine_snp\n@exit /b\n'
                         f':python\n"{python}" -m {combine_module} .\n')
        cmd_filename = os.path.join(destination_path, 'run_elmer.bat')
        # write with Windows EOL, in the code page that cmd.exe reads
        with open(cmd_filename, "w", newline='\r\n', encoding='oem' if os.name == 'nt' else None, errors='replace') as f:
            f.write(txt)
    else:
        txt = '#!/bin/bash\n' + NO_DISPLAY_SEARCH
        if s_parameters:
            txt = txt + '# ./run_elmer --combine: no simulation, only the S-parameter files from the results that are there\n'
            txt = txt + 'if [ "$1" != "--combine" ]; then\n'
        if ELMER_MPI_THREADS==1:
            txt = txt + 'ElmerSolver\n'
        else:
            txt = txt + f'mpirun -np {ELMER_MPI_THREADS} ElmerSolver case.sif\n'
        if s_parameters:
            txt = txt + 'fi\n'
            txt = txt + _s_parameter_lines(f'-m {combine_module} .', '')

        cmd_filename = os.path.join(destination_path, 'run_elmer')
        with open(cmd_filename, "w", newline='\n') as f:  # write with UNIX EOL
            f.write(txt)
        os.chmod(cmd_filename, 0o755)  # make it executable


def check_module_version(module_name, expected_version):
    """Check version of a module
    Args:
        module_name (string): name of module
        expected_version (_type_): expected module version

    Raises:
        RuntimeError: version mismatch
        RuntimeError: does not provide version information
    """
    module = importlib.import_module(module_name)
    version = getattr(module, "__version__", None)
    if version is not None:
        if getattr(module, "__version__", None) < expected_version:
            raise RuntimeError(f"{module_name} version mismatch: expected {expected_version}, got {module.__version__}")
    else:
            raise RuntimeError(f"{module_name} does not provide version information, please update!")
