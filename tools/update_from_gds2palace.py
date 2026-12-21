"""Bring the current gds2palace code into this repository, as the branch "from-gds2palace".

    python tools/update_from_gds2palace.py            # then: git merge from-gds2palace

gds2sim started as a copy of gds2palace, and gds2palace still gets fixes. This tool takes the history of the folders
that gds2sim uses, moves them to src/gds2sim (the package itself, scripts, stackups, guide) and puts it on the branch
from-gds2palace. The same commit of gds2palace always gives the same commit here, so each later run only adds the new
ones, and "git merge" brings over only what is new. Never commit to that branch by hand.

Needs git-filter-repo (pip install git-filter-repo) and a clone of gds2palace_ihp_sg13g2, which is only read.
"""

import argparse
import os
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BRANCH = "from-gds2palace"
PATHS = ["workflow/gds2palace/", "scripts/", "XML_stackup/latest/IHP/", "AGENTS.md"]
# the stackups are in src/gds2sim/XML_stackups since 2026-12-21: these paths stay, because other ones would give another
# history on the branch, which "git fetch" below refuses. "git merge" follows the move.
RENAMES = ["workflow/gds2palace/:src/gds2sim/", "scripts/:src/gds2sim/scripts/",
           "XML_stackup/latest/IHP/:src/gds2sim/stackups/", "AGENTS.md:src/gds2sim/guide/AGENTS.md"]


def git(*args, cwd=REPO, check=True):
    result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8")
    if check and result.returncode:
        sys.exit(f"git {' '.join(args)}\n{result.stderr.strip()}")
    return result.stdout.strip()


def update(name, branch, default_source, paths, renames, globs=(), description=""):
    """Put the history of some folders of another repository on a branch here, with new paths.

    name: of the package, for the messages. default_source: its clone, a folder next to this repository.
    paths, globs: what to take. renames: 'old/:new/' for each of them."""
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--source", default=os.path.join(REPO, "..", default_source),
                        help=f"clone of {default_source} (default: next to this repository)")
    parser.add_argument("--ref", default="refs/remotes/upstream/main",
                        help="what to take from it (default: main of the original repository, as last fetched)")
    args = parser.parse_args()
    source = os.path.abspath(args.source)
    commit = git("rev-parse", "--verify", args.ref + "^{commit}", cwd=source)
    before = git("rev-parse", "--verify", "-q", branch, check=False)

    work = tempfile.mkdtemp(prefix="gds2sim_import_")        # only new commits are written there, see --shared
    git("clone", "-q", "--bare", "--shared", source, work)
    git("update-ref", "refs/heads/import", commit, cwd=work)
    filtered = [item for path in paths for item in ("--path", path)]
    filtered += [item for glob in globs for item in ("--path-glob", glob)]
    filtered += [item for rename in renames for item in ("--path-rename", rename)]
    # --preserve-commit-hashes: commit messages stay as they are, so the result is the same in every run
    result = subprocess.run([sys.executable, "-m", "git_filter_repo", "--force", "--quiet", "--preserve-commit-hashes",
                             "--refs", "refs/heads/import", *filtered],
                            cwd=work, capture_output=True, text=True)
    if result.returncode:
        sys.exit(f"git filter-repo failed (pip install git-filter-repo?)\n{result.stderr.strip()}")
    # without "+": refused if the branch was changed here, or if the conversion gave another history
    git("fetch", "-q", work, f"refs/heads/import:refs/heads/{branch}")

    after = git("rev-parse", branch)
    print(f"{branch} is {name} {commit[:8]} ({git('log', '-1', '--format=%ad', '--date=short', commit, cwd=source)})")
    if before == after:
        print("Nothing new.")
    elif before:
        print(f"New since the last update:\n{git('log', '--no-merges', '--format=  %h %ad %s', '--date=short', f'{before}..{after}')}")
    print("Next: git merge " + branch)


def main():
    update("gds2palace", BRANCH, "gds2palace_ihp_sg13g2", PATHS, RENAMES, description=__doc__.splitlines()[0])


if __name__ == "__main__":
    main()
