"""The documents: every link inside the repository has a target, and every command that they give exists.

    python -m pytest tests/test_documents.py
"""
import importlib.util
import re
from pathlib import Path
from urllib.parse import unquote

import pytest

ROOT = Path(__file__).resolve().parents[1]
OWN = re.compile(r"https://(?:github\.com/VolkerMuehlhaus/gds2sim/(?:blob|tree)/main"
                 r"|raw\.githubusercontent\.com/VolkerMuehlhaus/gds2sim/main)/(.*)")
SKIP = {".git", ".pytest_cache", "node_modules", "build", "dist"}

if not (ROOT / "doc").is_dir():
    pytest.skip("the documents are only in the repository", allow_module_level=True)

DOCUMENTS = [path for path in sorted(ROOT.rglob("*.md")) if not SKIP & set(path.relative_to(ROOT).parts)]


def anchors(path):
    """The names of the headings of a page, as GitHub makes them."""
    found, count = set(), {}
    text = re.sub(r"^ *```.*?^ *```", "", path.read_text(encoding="utf-8"), flags=re.S | re.M)
    for head in re.findall(r"^#+\s+(.*)$", text, re.M):
        head = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", head).replace("\\", "").strip().lower()
        name = re.sub(r"[^\w\- ]", "", head).replace(" ", "-")
        found.add(f"{name}-{count[name]}" if name in count else name)
        count[name] = count.get(name, 0) + 1
    return found


@pytest.mark.parametrize("path", DOCUMENTS, ids=lambda path: path.relative_to(ROOT).as_posix())
def test_links_have_a_target(path):
    text = re.sub(r"^ *```.*?^ *```", "", path.read_text(encoding="utf-8"), flags=re.S | re.M)
    wrong = []
    for link in re.findall(r'\]\(([^)\s]+)\)|(?:src|srcset)="([^"]+)"', text):
        link = link[0] or link[1]
        own = OWN.match(link)
        if not own and re.match(r"[a-z]+:", link):
            continue
        name, _, anchor = (own[1] if own else link).partition("#")
        target = (ROOT if own else path.parent) / unquote(name) if name else path
        if not target.exists() or anchor and target.suffix == ".md" and anchor not in anchors(target):
            wrong.append(link)
    assert not wrong


def test_the_faq_has_every_question_in_its_contents():
    text = (ROOT / "doc/FAQ.md").read_text(encoding="utf-8")
    contents, _, rest = text.partition("## Contents")[2].partition("\n## ")
    questions = re.findall(r"^#{2,3} (.*)$", re.sub(r"^ *```.*?^ *```", "", "## " + rest, flags=re.S | re.M), re.M)
    assert re.findall(r"^ *- \**\[(.*)\]\(#", contents, re.M) == questions


def test_commands_exist():
    """python -m gds2sim....: a module that was moved must not stay in a text."""
    wrong = {f"{path.relative_to(ROOT).as_posix()}: {name}" for path in DOCUMENTS if path.name != "migration.md"
             for name in re.findall(r"python(?:3)? (?:-\w )*-m (gds2sim(?:\.\w+)*)", path.read_text(encoding="utf-8"))
             if importlib.util.find_spec(name) is None}
    assert not wrong


def test_the_guide_for_agents_needs_only_gds2sim():
    """gds2palace is the name of another package, which users of gds2sim don't have."""
    text = (ROOT / "src/gds2sim/guide/AGENTS.md").read_text(encoding="utf-8")
    assert "from gds2sim.palace import *" in text and "from gds2sim.openems import *" in text
    assert not re.findall(r"-m gds2palace|-m gds2openEMS", text)
    assert not re.findall(r"^from gds2(?:palace|openEMS) import", text, re.M)
