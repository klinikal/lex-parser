"""Fail if git-tracked files, or the commits being pushed, contain merge-conflict markers.

A marker is a line starting `<<<<<<< ` or `>>>>>>> `, or a lone `=======` line
that sits between an opening `<<<<<<< ` and a closing `>>>>>>> ` line (a bare
`=======` outside such a block is valid Markdown or a text rule, not a conflict).

Usage:
  check_conflict_markers.py [--check] [repo_root]   check every tracked file on disk (default: cwd)
  check_conflict_markers.py --pre-push              read git's pre-push stdin; check the files in the commits being pushed
"""

import subprocess
import sys
from pathlib import Path

ZERO = "0" * 40


def is_marker(line: str) -> bool:
    return line.startswith(("<<<<<<< ", ">>>>>>> ")) or line == "======="


def markers_in(text: str) -> list[tuple[int, str]]:
    """(line number, line) for each conflict marker in text; a lone ======= counts only inside a <<<<<<< ... >>>>>>> block."""
    hits, open_block, pending_mid = [], False, []
    for n, line in enumerate(text.splitlines(), 1):
        if line.startswith("<<<<<<< "):
            open_block, pending_mid = True, []
            hits.append((n, line))
        elif line.startswith(">>>>>>> "):
            hits.extend(pending_mid)
            pending_mid, open_block = [], False
            hits.append((n, line))
        elif line == "=======" and open_block:
            pending_mid.append((n, line))
    hits.sort()
    return hits


def find_markers(root: Path) -> list[tuple[str, int, str]]:
    out = subprocess.run(
        ["git", "ls-files", "-z"], cwd=root, capture_output=True, check=True
    ).stdout.decode()
    hits = []
    for rel in filter(None, out.split("\0")):
        path = root / rel
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue  # binary / unreadable: not text with markers
        hits += [(rel, n, line) for n, line in markers_in(text)]
    return hits


def find_markers_in_commits(rev_range: list[str], root: Path) -> list[tuple[str, int, str]]:
    """Markers in the files each commit of rev_range adds or changes, read from the commit, not the disk."""
    def git(*args: str) -> bytes:
        return subprocess.run(["git", *args], cwd=root, capture_output=True, check=True).stdout

    hits, seen = [], set()
    for commit in git("rev-list", *rev_range).decode().split():
        paths = git("diff-tree", "-m", "-r", "-z", "--root", "--no-commit-id", "--name-only", "--diff-filter=ACMR", commit)
        for rel in filter(None, paths.decode().split("\0")):
            try:
                text = git("cat-file", "blob", f"{commit}:{rel}").decode("utf-8")
            except (UnicodeDecodeError, subprocess.CalledProcessError):
                continue
            for n, line in markers_in(text):
                if (rel, n, line) not in seen:
                    seen.add((rel, n, line))
                    hits.append((f"{commit[:8]}:{rel}", n, line))
    return hits


def ranges_from_pre_push(stdin: str) -> list[list[str]]:
    ranges = []
    for line in stdin.splitlines():
        parts = line.split()
        if len(parts) != 4:
            continue
        _, local_sha, _, remote_sha = parts
        if local_sha == ZERO:
            continue  # deleting a remote branch publishes nothing
        ranges.append([local_sha, "--not", "--remotes"] if remote_sha == ZERO else [f"{remote_sha}..{local_sha}"])
    return ranges


def main(argv: list[str] | None = None, stdin: str | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv == ["--pre-push"]:
        text = sys.stdin.read() if stdin is None else stdin
        hits = [h for r in ranges_from_pre_push(text) for h in find_markers_in_commits(r, Path.cwd())]
        scope = "the commits being pushed"
    else:
        args = [a for a in argv if a != "--check"]  # --check is the default behaviour, accepted for symmetry with the other checkers
        hits = find_markers(Path(args[0]) if args else Path.cwd())
        scope = "tracked files"
    for rel, n, line in hits:
        print(f"{rel}:{n}: conflict marker {line[:20]!r}")
    if hits:
        print(f"FAIL: {len(hits)} conflict marker line(s) in {scope}")
        return 1
    print(f"OK: no conflict markers in {scope}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
