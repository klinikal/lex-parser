"""Fail if any git-tracked file contains committed merge-conflict markers.

A marker is a line starting `<<<<<<< ` or `>>>>>>> `, or exactly `=======`.
Usage: check_conflict_markers.py [repo_root]   (default: current directory)
"""

import subprocess
import sys
from pathlib import Path


def is_marker(line: str) -> bool:
    return line.startswith(("<<<<<<< ", ">>>>>>> ")) or line == "======="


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
        for n, line in enumerate(text.splitlines(), 1):
            if is_marker(line):
                hits.append((rel, n, line))
    return hits


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    root = Path(argv[0]) if argv else Path.cwd()
    hits = find_markers(root)
    for rel, n, line in hits:
        print(f"{rel}:{n}: conflict marker {line[:20]!r}")
    if hits:
        print(f"FAIL: {len(hits)} conflict marker line(s) in tracked files")
        return 1
    print("OK: no conflict markers in tracked files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
