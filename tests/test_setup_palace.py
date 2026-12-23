"""scripts/setup_palace.py: which way is taken, and that nothing of the user is lost. No Palace, no internet.

    python -m pytest tests/test_setup_palace.py
"""
import argparse
import io
import os
import subprocess
import sys

import pytest

from gds2sim.scripts import check_palace, setup_palace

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
    calls.clear()
    monkeypatch.setattr(setup_palace, "check", lambda run_palace, touchstone: 1)
    assert set_up(monkeypatch=monkeypatch) == 1
    assert "--force" in capsys.readouterr().out and not calls
    set_up("--force", monkeypatch=monkeypatch)
    assert calls[-1][0] == "container"


def test_a_broken_run_palace_of_an_earlier_setup_is_made_again(home, monkeypatch):
    folder, calls = home
    place = folder / ".local" / "bin"
    place.mkdir(parents=True)
    old = place / "run_palace"
    monkeypatch.setattr(setup_palace.shutil, "which", lambda name: str(old) if name == "run_palace" else None)
    results = [1, 0]
    monkeypatch.setattr(setup_palace, "check", lambda run_palace, touchstone: results.pop(0))
    old.write_text("#!/bin/bash\n# my own\n")
    assert set_up(monkeypatch=monkeypatch) == 1 and not calls, "written by the user"
    results[:] = [1, 0]
    old.write_text(f"#!/bin/bash\n{setup_palace.MARKER}: Palace\n")
    assert set_up(monkeypatch=monkeypatch) == 0 and calls == [("container", str(place))]


@linux
def test_real_cores_are_counted_not_threads(monkeypatch):
    assert 1 <= setup_palace.real_cores() <= os.cpu_count()
    siblings = {0: "0-1", 1: "0-1", 2: "2-3", 3: "2-3"}
    monkeypatch.setattr(os, "sched_getaffinity", lambda pid: {0, 1, 2}, raising=False)
    monkeypatch.setattr("builtins.open", lambda path: io.StringIO(siblings[int(path.split("/cpu")[2].split("/")[0])] + "\n"))
    assert setup_palace.real_cores() == 2


def test_both_ways_give_the_real_cores_to_run_palace(tmp_path, monkeypatch):
    monkeypatch.setattr(setup_palace, "real_cores", lambda: 6)
    monkeypatch.setattr(setup_palace.platform, "machine", lambda: "x86_64")
    monkeypatch.setattr(setup_palace.shutil, "which", lambda name: name)
    monkeypatch.setattr(setup_palace, "get_image", lambda version: "/palace.sif")
    monkeypatch.setattr(setup_palace, "pip_python", lambda: "python")
    commands = []
    monkeypatch.setattr(subprocess, "run", lambda command, **_: commands.append(command) or subprocess.CompletedProcess(command, 0))
    for np, expected in ((None, 6), (3, 3)):
        args = argparse.Namespace(image="0200", np=np, yes=True)
        setup_palace.container(args, str(tmp_path))
        assert f"-{expected}}}}}" in (tmp_path / "run_palace").read_text()
        setup_palace.pip_package(args, str(tmp_path))
        assert commands[-1][-2:] == ["--np", str(expected)]
    monkeypatch.setattr(setup_palace, "real_cores", lambda: 64)
    setup_palace.container(argparse.Namespace(image="0200", np=None, yes=True), str(tmp_path))
    assert "-16}}}" in (tmp_path / "run_palace").read_text(), "not the whole server"


def test_an_incomplete_environment_is_made_new(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "prefix", sys.base_prefix)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    folder = tmp_path / ".local" / "share" / "gds2sim" / "palace" / "bin"
    folder.mkdir(parents=True)
    (folder / "python").write_text("")          # what is left when python3-venv is missing
    commands = []
    monkeypatch.setattr(setup_palace, "run", lambda *command: commands.append(command) or True)
    setup_palace.pip_python()
    assert "--clear" in commands[0]
    (folder / "pip").write_text("")
    setup_palace.pip_python()
    assert len(commands) == 1


@linux
@pytest.mark.parametrize("own, code", [(8, 0), (16, 1)])
def test_the_check_starts_palace_as_a_simulation_does(tmp_path, own, code, capsys):
    """A Palace that starts at most 8 processes, as MPI on a computer with 8 real cores"""
    data = os.path.join(os.path.dirname(os.path.dirname(setup_palace.__file__)), "testdata", "palace_smoke")
    program = tmp_path / "run_palace"
    program.write_text(f"""#!/bin/bash
np=${{PALACE_NP:-{own}}}
[ $np -gt 8 ] && exit 1
echo "Running with $np MPI processes"
mkdir -p output/smoke_line && cp '{data}/port-S.csv' output/smoke_line/
""")
    program.chmod(0o755)
    assert check_palace.main(["--run-palace", str(program), "--testdata", data, "--no-touchstone"]) == code
    assert ("its own number of processes" in capsys.readouterr().out) == bool(code)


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
