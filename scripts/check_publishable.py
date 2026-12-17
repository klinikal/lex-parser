"""Fail if a commit would publish something this public repo must not hold.

Blocks, in any commit in the range (not just the final tree, because a file
added and later deleted still sits in public history):
  - downloaded law or parsed output: anything under source_documents/ or output/
  - licensed guidance: any PDF outside the EBA and ESMA test fixtures, and
    anything but the README in the FCA guidance or JMLSG fixture folders
  - environment files: .env and .env.* (except .env.example)
  - secrets: API keys, tokens and private keys in any text file

Usage:
  check_publishable.py                 check every file in HEAD
  check_publishable.py A..B            check every file added or changed in A..B
  check_publishable.py --pre-push      read git's pre-push stdin and check what is being pushed
"""

import re
import subprocess
import sys

ZERO = "0" * 40
ALLOWED_PDF_DIRS = ("sources/eba/tests/fixtures/", "sources/esma/tests/fixtures/")
LICENSED_FIXTURE_DIRS = ("sources/fca_guidance/tests/fixtures/", "sources/jmlsg/tests/fixtures/")
MAX_SCAN_BYTES = 5_000_000

SECRET_PATTERNS = [
    ("GitHub token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{36}\b")),
    ("GitHub token", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{50,}")),
    ("Anthropic API key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}")),
    ("OpenAI-style API key", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9]{32,}")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Slack token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}")),
    ("private key", re.compile(r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----")),
    ("FCA Handbook API token", re.compile(r"FCA_HANDBOOK_API_TOKEN" r"\s*=\s*['\"]?([A-Za-z0-9._~+/=-]{16,})")),
]


def path_problem(path: str) -> str | None:
    """Why this path may not be committed, or None if it may."""
    lower = path.lower()
    name = path.rsplit("/", 1)[-1]
    if path.startswith(("source_documents/", "output/")):
        return "downloaded law or parsed output (gitignored for a reason)"
    if name == ".env" or (name.startswith(".env.") and name != ".env.example"):
        return "environment file (may hold secrets)"
    if path.startswith(LICENSED_FIXTURE_DIRS) and name != "README.md":
        return "licensed FCA/JMLSG fixture (may not be redistributed)"
    if lower.endswith(".pdf") and not path.startswith(ALLOWED_PDF_DIRS):
        return "PDF outside the EBA/ESMA fixtures (may be licensed)"
    return None


def secret_problems(text: str) -> list[tuple[int, str]]:
    """(line number, kind) for each likely secret in text."""
    hits = []
    for n, line in enumerate(text.splitlines(), 1):
        for kind, pattern in SECRET_PATTERNS:
            if pattern.search(line):
                hits.append((n, kind))
    return hits


def _git(*args: str) -> bytes:
    return subprocess.run(["git", *args], capture_output=True, check=True).stdout


def _paths_in_tree(rev: str) -> list[str]:
    return [p for p in _git("ls-tree", "-r", "-z", "--name-only", rev).decode().split("\0") if p]


def _changed_paths(commit: str) -> list[str]:
    out = _git("diff-tree", "-r", "-z", "--root", "--no-commit-id", "--name-only", "--diff-filter=ACMR", commit)
    return [p for p in out.decode().split("\0") if p]


def _blob_text(commit: str, path: str) -> str | None:
    size = int(_git("cat-file", "-s", f"{commit}:{path}").decode().strip())
    if size > MAX_SCAN_BYTES:
        return None
    data = _git("cat-file", "blob", f"{commit}:{path}")
    if b"\0" in data[:8000]:
        return None  # binary
    return data.decode("utf-8", errors="replace")


def check(pairs: list[tuple[str, str]]) -> list[str]:
    """pairs: (commit, path). Returns one message per problem."""
    problems, seen = [], set()
    for commit, path in pairs:
        if (path, commit) in seen:
            continue
        seen.add((path, commit))
        reason = path_problem(path)
        if reason:
            problems.append(f"{commit[:8]} {path}: {reason}")
            continue
        text = _blob_text(commit, path)
        for n, kind in secret_problems(text or ""):
            problems.append(f"{commit[:8]} {path}:{n}: looks like a {kind}")
    return problems


def pairs_for_range(rev_range: list[str]) -> list[tuple[str, str]]:
    commits = [c for c in _git("rev-list", *rev_range).decode().split() if c]
    return [(c, p) for c in commits for p in _changed_paths(c)]


def pairs_for_head() -> list[tuple[str, str]]:
    head = _git("rev-parse", "HEAD").decode().strip()
    return [(head, p) for p in _paths_in_tree(head)]


def pairs_for_pre_push(stdin: str) -> list[tuple[str, str]]:
    pairs = []
    for line in stdin.splitlines():
        parts = line.split()
        if len(parts) != 4:
            continue
        _, local_sha, _, remote_sha = parts
        if local_sha == ZERO:
            continue  # deleting a remote branch publishes nothing
        rev_range = [local_sha, "--not", "--remotes"] if remote_sha == ZERO else [f"{remote_sha}..{local_sha}"]
        pairs += pairs_for_range(rev_range)
    return pairs


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv == ["--pre-push"]:
        pairs = pairs_for_pre_push(sys.stdin.read())
    elif argv:
        pairs = pairs_for_range(argv)
    else:
        pairs = pairs_for_head()
    problems = check(pairs)
    for p in problems:
        print(p)
    if problems:
        print(f"FAIL: {len(problems)} item(s) must not be published from this public repo")
        return 1
    print(f"OK: nothing unpublishable in {len(pairs)} file version(s) checked")
    return 0


if __name__ == "__main__":
    sys.exit(main())
