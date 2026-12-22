"""python -m setupsim.set_up, the last step of an installation, and the start scripts in installer/ that call it.
Nothing is installed, and the menu and home folder of the user are not touched.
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


@pytest.mark.skipif(sys.platform != "win32", reason="Start menu")
def test_start_menu_on_windows(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    link = Path(set_up.shortcut_file())
    link.parent.mkdir(parents=True)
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
