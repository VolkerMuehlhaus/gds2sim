"""python -m setupsim.set_up, the last step of an installation, and the start scripts in installer/ that call it.
Nothing is installed, and the menu, the PATH and the home folder of the user are not touched.
"""
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from setupsim import set_up

INSTALLER = Path(__file__).resolve().parents[2] / "installer"


@pytest.fixture
def linux(tmp_path, monkeypatch):
    """An empty home folder on Linux, all libraries there, and a setup of Palace that only notes how it was called"""
    monkeypatch.setattr(set_up, "WINDOWS", False)
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    monkeypatch.setenv("PATH", str(tmp_path / "nothing"))
    monkeypatch.setattr(set_up, "command_path", lambda name: f"/my env/bin/{name}")
    monkeypatch.setattr(set_up, "libraries", lambda yes: True)
    calls = []
    monkeypatch.setattr(set_up.setup_palace, "main", lambda arguments: calls.append(arguments) or 0)
    return tmp_path, calls


def test_commands_and_menu_entry_on_linux_and_their_removal(linux, capsys):
    home, calls = linux
    assert set_up.main(["--palace", "no"]) == 0
    script = home / ".local" / "bin" / "setupSim"
    assert "exec '/my env/bin/setupSim' \"$@\"" in script.read_text() and b"\r" not in script.read_bytes()
    assert {path.name for path in script.parent.iterdir()} == set(set_up.COMMANDS)
    menu = home / ".local" / "share" / "applications" / "setupsim.desktop"
    assert f'Exec="{script}"' in menu.read_text()
    assert ".local" in (home / ".profile").read_text() and not calls
    assert set_up.main(["--palace", "no"]) == 0, "an update writes them again"
    assert "not changed" not in capsys.readouterr().out
    assert set_up.main(["--remove"]) == 0
    assert not list(script.parent.iterdir()) and not menu.exists()


def test_a_command_of_the_user_is_kept(linux, capsys):
    home, _ = linux
    mine = home / ".local" / "bin" / "setupSim"
    mine.parent.mkdir(parents=True)
    mine.write_text("#!/bin/bash\n# mine\n")
    set_up.main(["--palace", "no"])
    assert mine.read_text() == "#!/bin/bash\n# mine\n" and "is not changed" in capsys.readouterr().out
    assert 'Exec="/my env/bin/setupSim"' in (home / ".local" / "share" / "applications" / "setupsim.desktop").read_text()
    set_up.main(["--remove"])
    assert mine.exists()


def test_an_update_removes_a_command_that_is_gone(linux):
    home, _ = linux
    old = home / ".local" / "bin" / "setupSimThermal"
    old.parent.mkdir(parents=True)
    for text, kept in ((f"#!/bin/sh\n{set_up.MARKER}\n", False), ("#!/bin/sh\n# mine\n", True)):
        old.write_text(text)
        set_up.main(["--palace", "no"])
        assert old.exists() == kept


def test_palace_only_on_request(linux, monkeypatch):
    _, calls = linux
    monkeypatch.setattr(set_up, "confirm", lambda question, yes: yes)
    set_up.main([])
    assert not calls
    set_up.main(["--palace", "yes"])
    set_up.main(["--yes"])
    set_up.main(["--yes", "--palace", "no"])
    assert calls == [[], ["--yes"]]
    monkeypatch.setattr(set_up.setup_palace, "main", lambda arguments: 2)
    assert set_up.main(["--palace", "yes"]) == 2


@pytest.fixture
def windows(tmp_path, monkeypatch):
    """Folders of their own for menu and commands, and another place in the registry for the PATH of the user"""
    if sys.platform != "win32":
        pytest.skip("Start menu and registry of Windows")
    import winreg
    key = rf"Software\setupSim-test-{os.getpid()}"
    monkeypatch.setattr(set_up, "ENVIRONMENT", key)
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setenv("PATH", os.path.join(os.environ["SystemRoot"], "System32", "WindowsPowerShell", "v1.0"))
    scripts = tmp_path / "env"
    scripts.mkdir()
    for name in set_up.COMMANDS:
        (scripts / f"{name}.exe").write_bytes(name.encode())
    monkeypatch.setattr(set_up, "command_path", lambda name: str(scripts / f"{name}.exe"))
    Path(set_up.shortcut_file()).parent.mkdir(parents=True)
    winreg.CreateKey(winreg.HKEY_CURRENT_USER, key).Close()
    yield Path(set_up.commands_folder())
    winreg.DeleteKey(winreg.HKEY_CURRENT_USER, key)


@pytest.mark.parametrize("before", ["", r"%USERPROFILE%\bin;C:\a b;;C:\Tools\ ", "C:\\Tools;"])
@pytest.mark.parametrize("kind", [1, 2])        # REG_SZ, REG_EXPAND_SZ
def test_commands_and_path_on_windows(windows, before, kind, capsys, monkeypatch):
    # only the commands and the PATH: the menu entry and the message to all windows take seconds, and the tests below have them
    import ctypes
    monkeypatch.setattr(set_up, "menu_on_windows", lambda: True)
    monkeypatch.setattr(ctypes.windll.user32, "SendMessageTimeoutW", lambda *arguments: 1)
    set_up.store_user_path(before, kind)
    assert set_up.main(["--palace", "no"]) == 0
    assert {path.name for path in windows.iterdir()} == {f"{name}.exe" for name in set_up.COMMANDS} | {set_up.NOTE}
    text, kind_now = set_up.user_path()
    assert text.startswith(before) and text.endswith(str(windows)) and kind_now == kind
    assert "type setupSim in a new terminal" in capsys.readouterr().out
    assert set_up.main(["--palace", "no"]) == 0, "an update writes them again"
    assert set_up.user_path() == (text, kind)
    assert set_up.main(["--remove"]) == 0
    assert set_up.user_path() == (before.removesuffix(";"), kind) and not windows.exists()


def test_a_user_without_a_path_on_windows(windows):
    set_up.main(["--palace", "no"])
    assert set_up.user_path()[0] == str(windows)


def test_a_folder_of_the_user_is_kept_on_windows(windows, capsys):
    windows.mkdir(parents=True)
    (windows / "setupSim.exe").write_bytes(b"mine")
    set_up.main(["--palace", "no"])
    out = capsys.readouterr().out
    assert "is not changed" in out and "new terminal" not in out and set_up.user_path()[0] == ""
    set_up.main(["--remove"])
    assert (windows / "setupSim.exe").read_bytes() == b"mine" and len(list(windows.iterdir())) == 1


def test_setupsim_is_open_during_an_update_on_windows(windows, monkeypatch, capsys):
    def locked(source, target):
        raise PermissionError(13, "Permission denied", target)
    monkeypatch.setattr(set_up.shutil, "copyfile", locked)
    assert set_up.main(["--palace", "no"]) == 0
    out = capsys.readouterr().out
    assert "Close setupSim" in out and "in the Start menu" in out and set_up.user_path()[0] == ""


def test_start_menu_on_windows(windows, capsys):
    link = Path(set_up.shortcut_file())
    assert set_up.main(["--palace", "no"]) == 0
    assert set_up.is_our_shortcut(str(link)) and "in the Start menu" in capsys.readouterr().out
    assert set_up.main(["--remove"]) == 0 and not link.exists()
    set_up.powershell(set_up.SHORTCUT + "$s.TargetPath = 'C:\\Windows\\notepad.exe'; $s.Save()", SETUPSIM_LINK=str(link))
    set_up.main(["--palace", "no"])
    set_up.main(["--remove"])
    assert link.exists() and not set_up.is_our_shortcut(str(link)), "an entry of the user with this name"


# ------------------------------------------------------------------------------------------------------- the start scripts

@pytest.fixture
def installer():
    if not INSTALLER.is_dir():
        pytest.skip("the start scripts are only in the repository")
    return INSTALLER


def environment(folder, *packages):
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(folder)], check=True)
    site = folder / "Lib" / "site-packages" if sys.platform == "win32" else next((folder / "lib").glob("python*")) / "site-packages"
    for name in packages:
        info = site / f"{name}-1.0.dist-info"
        info.mkdir()
        (info / "METADATA").write_text(f"Metadata-Version: 2.1\nName: {name}\nVersion: 1.0\n")
    return folder


@pytest.mark.parametrize("packages, text", [(None, "is no Python environment"), ((), "was made for something else"),
                                            (("setupsim", "gds2palace"), "has gds2palace")])
def test_a_folder_with_something_else_is_refused(installer, tmp_path, packages, text):
    folder = tmp_path / "env"
    if packages is None:
        folder.mkdir()
        (folder / "thesis.txt").write_text("")
    else:
        environment(folder, *packages)
    command = [sys.executable, str(installer / "install_gds2sim.py")] if sys.platform == "win32" else \
        ["bash", str(installer / "install_gds2sim.sh")]
    before = sorted(folder.iterdir())
    done = subprocess.run(command + ["--venv-dir", str(folder)], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    assert done.returncode == 1 and text in done.stdout + done.stderr
    assert sorted(folder.iterdir()) == before


def test_both_start_scripts_do_the_same(installer):
    windows = (installer / "install_gds2sim.py").read_text(encoding="utf-8")
    linux = (installer / "install_gds2sim.sh").read_text(encoding="utf-8")
    options = set(re.findall(r'add_argument\("(--[a-z-]+)"', windows))
    assert options == set(re.findall(r"^    (?:-h\|)?(--[a-z-]+)\)", linux, re.M)) - {"--help"}
    for name in ("setupsim", "gds2sim", "simstackup", "setupem", "gds2palace", "gds2openems", "made_by_install_gds2sim"):
        assert name in windows and name in linux


def test_line_ends_of_the_start_scripts(installer):
    """Windows doesn't find the labels in a .bat file with the line ends of Linux, and bash fails with those of Windows."""
    assert b"\n" not in (installer / "install_gds2sim.bat").read_bytes().replace(b"\r\n", b"")
    assert b"\r" not in (installer / "install_gds2sim.sh").read_bytes()
    rules = (installer.parent / ".gitattributes").read_text()
    assert "*.bat -text" in rules and "installer/*.sh text eol=lf" in rules


@pytest.mark.parametrize("pip_works, works_then", [(True, True), (True, False), (False, False)])
def test_an_older_gmsh_on_an_old_linux(monkeypatch, capsys, pip_works, works_then):
    old, commands = ["libstdc++.so.6 without GLIBCXX_3.4.26"], []

    def run(*command):
        commands.append(command)
        return pip_works
    libs = set_up.check_system_libs
    monkeypatch.setattr(libs, "gmsh_library", lambda: "libgmsh.so")
    monkeypatch.setattr(libs, "pyside_plugin", lambda: (None, None))
    monkeypatch.setattr(libs, "missing_libraries", lambda *_: [])
    monkeypatch.setattr(libs, "too_old_libraries", lambda *_: [] if commands and works_then else old)
    monkeypatch.setattr(set_up.setup_palace, "run", run)
    assert set_up.libraries(yes=False) is works_then
    assert len(commands) == 1 and commands[0][0] == sys.executable and commands[0][-1] == "gmsh<5"
    text = capsys.readouterr().out
    assert "sudo" not in text and ("Try:" in text) is not works_then


def test_gmsh_is_kept_where_it_works(monkeypatch):
    libs = set_up.check_system_libs
    monkeypatch.setattr(libs, "gmsh_library", lambda: "libgmsh.so")
    monkeypatch.setattr(libs, "pyside_plugin", lambda: (None, None))
    monkeypatch.setattr(libs, "missing_libraries", lambda *_: [])
    monkeypatch.setattr(libs, "too_old_libraries", lambda *_: [])
    monkeypatch.setattr(set_up.setup_palace, "run", lambda *command: pytest.fail("nothing to install"))
    assert set_up.libraries(yes=False) is True
