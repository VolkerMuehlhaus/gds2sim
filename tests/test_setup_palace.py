"""scripts/setup_palace.py: which way is taken, and that nothing of the user is lost. No Palace, no internet.

    python -m pytest tests/test_setup_palace.py
"""
import os
import subprocess
import sys

import pytest

from gds2sim.scripts import setup_palace

linux = pytest.mark.skipif(sys.platform == "win32", reason="sets up Palace on Linux")


@pytest.fixture
def home(tmp_path, monkeypatch):
    """An empty home folder, no run_palace, and programs that only say how they were called"""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("PATH", str(tmp_path / "programs"))
    monkeypatch.setenv("SHELL", "/bin/bash")
    calls = []
    monkeypatch.setattr(setup_palace, "check", lambda run_palace, touchstone: calls.append(("check", run_palace)) or 0)
    monkeypatch.setattr(setup_palace, "container", lambda args, folder: calls.append(("container", folder)))
    monkeypatch.setattr(setup_palace, "pip_package", lambda args, folder: calls.append(("pip", folder)))
    return tmp_path, calls


def set_up(*arguments, monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    return setup_palace.main(list(arguments))


def no_container(args, folder):
    raise setup_palace.SetupError("Apptainer is not installed.")


def test_the_container_comes_first_and_pip_is_the_way_without_it(home, monkeypatch, capsys):
    folder, calls = home
    place = os.path.join(str(folder), ".local", "bin")
    assert set_up(monkeypatch=monkeypatch) == 0
    assert calls == [("container", place), ("check", os.path.join(place, "run_palace"))]
    calls.clear()
    monkeypatch.setattr(setup_palace, "container", no_container)
    assert set_up(monkeypatch=monkeypatch) == 0
    assert calls[0] == ("pip", place) and "Apptainer is not installed" in capsys.readouterr().out
    calls.clear()
    assert set_up("--route", "container", monkeypatch=monkeypatch) == 2, "chosen on purpose: no other way"
    assert not calls and "ERROR: Apptainer is not installed." in capsys.readouterr().out


def test_a_run_palace_that_is_there_is_only_checked(home, monkeypatch, capsys):
    _, calls = home
    monkeypatch.setattr(setup_palace.shutil, "which", lambda name: "/somewhere/run_palace" if name == "run_palace" else None)
    assert set_up(monkeypatch=monkeypatch) == 0
    assert calls == [("check", "/somewhere/run_palace")]
    monkeypatch.setattr(setup_palace, "check", lambda run_palace, touchstone: 1)
    assert set_up(monkeypatch=monkeypatch) == 1
    assert "--force" in capsys.readouterr().out
    set_up("--force", monkeypatch=monkeypatch)
    assert calls[-1][0] == "container"


def test_a_run_palace_of_the_user_is_kept(tmp_path):
    mine = tmp_path / "run_palace"
    mine.write_text("#!/bin/bash\n# my own\n")
    setup_palace.write_run_palace(str(tmp_path), "/home/me/my palace.sif", 8)
    assert (tmp_path / "run_palace.before_gds2sim").read_text() == "#!/bin/bash\n# my own\n"
    text = mine.read_text()
    assert "'/home/me/my palace.sif' palace -np" in text and "-8}}}" in text and b"\r" not in mine.read_bytes()
    setup_palace.write_run_palace(str(tmp_path), "/other.sif", 4)       # its own is replaced, the kept one stays
    assert "/other.sif" in mine.read_text()
    assert (tmp_path / "run_palace.before_gds2sim").read_text() == "#!/bin/bash\n# my own\n"


@pytest.mark.parametrize("present, used", [((), ".profile"), ((".profile", ".bash_profile"), ".bash_profile")])
def test_the_folder_goes_on_the_path_once(home, monkeypatch, present, used):
    folder, _ = home
    for name in present:
        (folder / name).write_text("# mine")
    for _ in range(2):
        monkeypatch.setenv("PATH", "/usr/bin")
        setup_palace.put_on_path("/home/me/.local/bin")
    text = (folder / used).read_text()
    assert text.count('export PATH="$PATH:/home/me/.local/bin"') == 1, "at the end: hides no other program"
    assert not present or text.startswith("# mine\n")


def test_windows_hands_over_to_wsl(monkeypatch, capsys):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(setup_palace, "wsl_distributions", lambda: None)
    assert setup_palace.main([]) == 2
    assert "wsl --install" in capsys.readouterr().out
    started = []
    monkeypatch.setattr(setup_palace, "wsl_distributions", lambda: ["Ubuntu"])
    monkeypatch.setattr(setup_palace, "wsl_path", lambda path: "/mnt/c/my programs/setup_palace.py")
    monkeypatch.setattr(subprocess, "run",
                        lambda command, **_: started.append(command) or subprocess.CompletedProcess(command, 0))
    assert setup_palace.main(["--force"]) == 0
    assert started[-1] == ["wsl.exe", "-e", "bash", "-lc",
                           "python3 -u '/mnt/c/my programs/setup_palace.py' --force --no-touchstone"]


def test_it_is_a_program_that_needs_no_gds2sim():
    """WSL has a Python, but no gds2sim"""
    done = subprocess.run([sys.executable, "-I", "-S", setup_palace.__file__, "--help"], capture_output=True, text=True)
    assert done.returncode == 0 and "--route" in done.stdout
