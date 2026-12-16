#!/usr/bin/env python3
"""Mirror .claude/skills/ into .agents/skills/ so Codex (and any other
agent that reads .agents/skills/ natively) discovers the same skills as
Claude Code.

.claude/skills/ is the hand-edited source; .agents/skills/ is a GENERATED
byte-for-byte copy — never hand-edit it directly.

Run after adding/editing any skill:

    python3 scripts/mirror-skills.py

Check freshness without writing (for CI, once this repo has one that
covers the outer-tracked-files case):

    python3 scripts/mirror-skills.py --check
"""

import argparse
import filecmp
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLAUDE_SKILLS = ROOT / ".claude" / "skills"
AGENTS_SKILLS = ROOT / ".agents" / "skills"


def _source_files():
    return sorted(p for p in CLAUDE_SKILLS.rglob("*") if p.is_file())


def check():
    problems = []
    source_files = _source_files()
    source_rel = {p.relative_to(CLAUDE_SKILLS) for p in source_files}
    mirror_rel = {p.relative_to(AGENTS_SKILLS) for p in AGENTS_SKILLS.rglob("*") if p.is_file()}

    for rel in sorted(source_rel - mirror_rel):
        problems.append(f"missing from .agents/skills/: {rel}")
    for rel in sorted(mirror_rel - source_rel):
        problems.append(f"stale (no longer in .claude/skills/): .agents/skills/{rel}")
    for rel in sorted(source_rel & mirror_rel):
        if not filecmp.cmp(CLAUDE_SKILLS / rel, AGENTS_SKILLS / rel, shallow=False):
            problems.append(f"out of sync: {rel}")

    if problems:
        print(".agents/skills/ is out of sync with .claude/skills/:")
        for problem in problems:
            print(f"  - {problem}")
        return False
    print(".agents/skills/ is current")
    return True


def mirror():
    if AGENTS_SKILLS.exists():
        shutil.rmtree(AGENTS_SKILLS)
    shutil.copytree(CLAUDE_SKILLS, AGENTS_SKILLS)
    print(f"mirrored {len(_source_files())} file(s) into .agents/skills/")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    if args.check:
        return 0 if check() else 1

    mirror()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
