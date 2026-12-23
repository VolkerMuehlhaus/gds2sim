"""No text of gds2sim or setupSim sends users to the installation of gds2palace or setupEM.

    python -m pytest tests/test_installation_texts.py
"""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
OLD = re.compile(r"install_gds2palace|scripts/install_(linux|windows)|pip install (--upgrade )?(setupEM|gds2palace)\b"
                 r"|install(ation|er)s? (script )?of gds2palace|gds2palace installer|building-palace-apptainer")

# what may name them: this file, the notes for developers, the lists of changes, and a leftover of setupEM's repository
NOT_FOR_USERS = {"tests/test_installation_texts.py", "CLAUDE.md", "doc/CHANGES_setupEM.md", "gui/scripts/build_pypi_readme.py"}


def texts():
    folders = [ROOT / name for name in ("doc", "src", "gui", "installer", "compat")]
    if not folders[0].is_dir():
        pytest.skip("the documents are only in the repository")
    for path in [*ROOT.glob("*.md"), *(p for folder in folders for p in folder.rglob("*"))]:
        name = path.relative_to(ROOT).as_posix()
        if path.suffix in (".md", ".py", ".sh", ".bat", ".toml") and name not in NOT_FOR_USERS and "egg-info" not in name \
                and "/build/" not in name:
            yield name, path.read_text(encoding="utf-8", errors="replace")


def test_no_way_back_to_the_installation_of_gds2palace():
    found = [f"{name}:{number}: {line.strip()[:120]}" for name, text in texts()
             for number, line in enumerate(text.splitlines(), 1) if OLD.search(line)]
    assert not found, "\n".join(found)


def test_the_links_to_the_installation_page_have_a_target():
    page = (ROOT / "doc" / "installation.md")
    if not page.is_file():
        pytest.skip("the documents are only in the repository")
    heads = {re.sub(r"[^\w\- ]", "", head.lower()).strip().replace(" ", "-")
             for head in re.findall(r"^#+ (.*)$", page.read_text(encoding="utf-8"), re.M)}
    for name, text in texts():
        for anchor in re.findall(r"installation\.md#([\w-]+)", text):
            assert anchor in heads, f"{name}: {anchor}"
