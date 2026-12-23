"""Fail if a commit would publish something this public repo must not hold.

Blocks, in any commit in the range (not just the final tree, because a file
added and later deleted still sits in public history):
  - downloaded law or parsed output: anything under source_documents/ or output/
  - licensed guidance: any PDF outside the EBA and ESMA test fixtures, and
    anything but the README in the FCA guidance or JMLSG fixture folders
  - environment files: .env and .env.* (except .env.example)
  - secrets: API keys, tokens and private keys in any text file, and any long
    random-looking value assigned to a name like token, secret, api_key or password
  - PDFs and archives (zip, tar, gz, 7z...) recognised by their first bytes, not their name
  - any single file over MAX_BLOB_BYTES
Known limits: a secret split across lines or built from concatenated strings, an
encoded (base64) secret, and law saved as .xml/.html/.json outside the blocked
directories are not detected. Symlinks are rejected outright. Tag a legitimate
high-entropy value with a trailing `publish-check: allow <reason>` comment.
Path rules match anywhere in the tree and in any letter case; merge commits' own changes are checked.

Usage:
  check_publishable.py                 check every file in HEAD
  check_publishable.py A..B            check every file added or changed in A..B
  check_publishable.py --pre-push      read git's pre-push stdin and check what is being pushed
"""

import math
import re
import subprocess
import sys

ZERO = "0" * 40
ALLOWED_PDF_DIRS = ("sources/eba/tests/fixtures/", "sources/esma/tests/fixtures/")
LICENSED_FIXTURE_DIRS = ("sources/fca_guidance/tests/fixtures/", "sources/jmlsg/tests/fixtures/")
CHUNK_BYTES = 4_000_000
OVERLAP = 4_096  # longer than any secret we match (private-key header is the longest)
MAX_BLOB_BYTES = 5_000_000  # largest committed file today is 1.7 MB (an EBA fixture PDF)

# File formats recognised by their first bytes, whatever the name says.
# (label, magic, offset)
MAGIC = [
    ("PDF", b"%PDF-", -1),  # offset -1: anywhere in the first 1024 bytes (readers accept a junk prefix)
    ("zip archive", b"PK\x03\x04", 0),
    ("gzip archive", b"\x1f\x8b", 0),
    ("7z archive", b"7z\xbc\xaf\x27\x1c", 0),
    ("bzip2 archive", b"BZh", 0),
    ("xz archive", b"\xfd7zXZ\x00", 0),
    ("tar archive", b"ustar", 257),
]
NAMED_FILES = {"secrets.json", "credentials.json", "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519", ".npmrc", ".netrc", ".pypirc"}
KEY_EXTENSIONS = (".pem", ".p12", ".pfx", ".keystore", ".jks")
ARCHIVE_EXTENSIONS = (".zip", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".7z", ".rar")

SECRET_PATTERNS = [
    ("GitHub token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{36}\b")),
    ("GitHub token", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{50,}")),
    ("Anthropic API key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}")),
    ("OpenAI-style API key", re.compile(r"\bsk-(?:proj-|svcacct-|admin-)?[A-Za-z0-9_-]{32,}")),
    ("xAI API key", re.compile(r"\bxai-[A-Za-z0-9]{40,}")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}")),
    ("Hugging Face token", re.compile(r"\bhf_[A-Za-z0-9]{30,}")),
    ("npm token", re.compile(r"\bnpm_[A-Za-z0-9]{36}\b")),
    ("Doppler token", re.compile(r"\bdp\.(?:st|ct|pt|sa|scim|audit)\.[A-Za-z0-9._-]{20,}")),
    ("Stripe live key", re.compile(r"\b[sr]k_live_[A-Za-z0-9]{20,}")),
    ("JSON web token", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Slack token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}")),
    ("private key", re.compile(r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY(?: BLOCK)?-----")),
    ("FCA Handbook API token", re.compile(r"FCA_HANDBOOK_API_TOKEN" r"[\"']?\s*[=:]\s*['\"]?([A-Za-z0-9._~+/=-]{16,})")),
]

# Any value assigned to a key-like name, in env, JSON, YAML or Python syntax,
# that is long and random-looking. Catches key shapes the list above does not know.
_ASSIGNED = re.compile(
    r"""(?ix)
    (?:token|secret|api[_-]?key|apikey|password|passwd|authorization|private[_-]?key)[\w.-]*
    ["']?\s*[=:]\s*["']?(?:bearer\s+|basic\s+)?
    ([A-Za-z0-9_+/=.~-]{20,})
    """
)
# A legitimate high-entropy value (a hash, an id) can carry a trailing comment
# `publish-check: allow <reason>` (reason required). It silences only the entropy
# rule on that line; known key patterns and path rules still apply.
ENTROPY_ALLOW = re.compile(r"publish-check: allow\s+\S")
ENTROPY_BITS = 3.5  # per character; English words and slugs sit near 3, random keys above 4


def _entropy(value: str) -> float:
    counts = {c: value.count(c) for c in set(value)}
    return -sum(n / len(value) * math.log2(n / len(value)) for n in counts.values())


def _random_looking(value: str) -> bool:
    return (
        any(c.isdigit() for c in value)
        and any(c.isalpha() for c in value)
        and _entropy(value) >= ENTROPY_BITS
    )


def _magic_kind(data: bytes) -> str | None:
    for label, magic, offset in MAGIC:
        if offset < 0:
            if magic in data[:1024]:
                return label
        elif data[offset : offset + len(magic)] == magic:
            return label
    return None


def path_problem(path: str) -> str | None:
    """Why this path may not be committed, or None if it may. Matches anywhere in the tree, any case."""
    lower = path.lower()
    name = lower.rsplit("/", 1)[-1]
    parts = "/" + lower
    if "/source_documents/" in parts or "/output/" in parts:
        return "downloaded law or parsed output (gitignored for a reason)"
    if name == ".env" or (name.startswith(".env.") and name != ".env.example"):
        return "environment file (may hold secrets)"
    if name in NAMED_FILES or name.endswith(KEY_EXTENSIONS):
        return "credential or key file"
    if lower.startswith(tuple(d.lower() for d in LICENSED_FIXTURE_DIRS)) and name != "readme.md":
        return "licensed FCA/JMLSG fixture (may not be redistributed)"
    if name.endswith(".pdf") and not lower.startswith(tuple(d.lower() for d in ALLOWED_PDF_DIRS)):
        return "PDF outside the EBA/ESMA fixtures (may be licensed)"
    if name.endswith(ARCHIVE_EXTENSIONS):
        return "archive (may hide licensed files)"
    return None


def content_problem(path: str, head: bytes) -> str | None:
    """Why a file's first bytes rule it out whatever its name, or None."""
    kind = _magic_kind(head)
    if kind is None:
        return None
    if kind == "PDF" and path.lower().startswith(tuple(d.lower() for d in ALLOWED_PDF_DIRS)):
        return None
    return f"{kind} by content, not by name (renamed files do not get past this check)"


def secret_problems(text: str) -> list[tuple[int, str]]:
    """(line number, kind) for each likely secret in text."""
    hits = []
    for n, line in enumerate(text.splitlines(), 1):
        for kind, pattern in SECRET_PATTERNS:
            if pattern.search(line):
                hits.append((n, kind))
        if ENTROPY_ALLOW.search(line):
            continue  # suppresses the entropy rule only, never a known-key pattern
        for m in _ASSIGNED.finditer(line):
            if _random_looking(m.group(1)):
                hits.append((n, "high-entropy value assigned to a secret-like name"))
    return hits


def secret_problems_in_bytes(data: bytes) -> list[tuple[int, str]]:
    """Like secret_problems, for a blob of any size or content.

    Binary data is read as latin-1 so every byte survives and ASCII secrets
    match wherever they sit. Large blobs are scanned in chunks that overlap by
    OVERLAP bytes, so a secret straddling a boundary is still seen whole; a hit
    in the overlap is reported once. For binary data "line" is the line in the
    blob as split on newlines (or 1 if there are none).
    """
    hits: list[tuple[int, str]] = []
    seen = set()
    lines_before = 0
    pos = 0
    while pos < len(data):
        end = min(pos + CHUNK_BYTES, len(data))
        chunk = data[pos:end].decode("latin-1")
        for n, kind in secret_problems(chunk):
            hit = (lines_before + n, kind)
            if hit not in seen:
                seen.add(hit)
                hits.append(hit)
        if end == len(data):
            break
        # advance, keeping OVERLAP bytes of context; count newlines left behind
        nxt = end - OVERLAP
        lines_before += data.count(b"\n", pos, nxt)
        pos = nxt
    return hits


def _git(*args: str) -> bytes:
    return subprocess.run(["git", *args], capture_output=True, check=True).stdout


def _paths_in_tree(rev: str) -> list[str]:
    return [p for p in _git("ls-tree", "-r", "-z", "--name-only", rev).decode().split("\0") if p]


def _changed_paths(commit: str) -> list[str]:
    # -m: for a merge commit, list what differs from each parent (a file that
    # exists only in a conflict resolution would otherwise never be seen).
    out = _git("diff-tree", "-m", "-r", "-z", "--root", "--no-commit-id", "--name-only", "--diff-filter=ACMR", commit)
    return [p for p in out.decode().split("\0") if p]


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
        mode = _git("ls-tree", commit, "--", path).split(b" ", 1)[0].decode()
        if mode == "120000":
            problems.append(f"{commit[:8]} {path}: symlink (its target is never scanned)")
            continue
        leak = secret_problems(path)
        if leak:
            problems.append(f"{commit[:8]} {path}: the file name looks like a {leak[0][1]}")
            continue
        try:
            size = int(_git("cat-file", "-s", f"{commit}:{path}"))
            if size > MAX_BLOB_BYTES:
                problems.append(f"{commit[:8]} {path}: {size:,} bytes exceeds the {MAX_BLOB_BYTES:,}-byte limit for one committed file")
                continue
            data = _git("cat-file", "blob", f"{commit}:{path}")
        except subprocess.CalledProcessError:
            problems.append(f"{commit[:8]} {path}: cannot read this entry (a submodule or missing object); not publishable unchecked")
            continue
        reason = content_problem(path, data[:1024])
        if reason:
            problems.append(f"{commit[:8]} {path}: {reason}")
            continue
        for n, kind in secret_problems_in_bytes(data):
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
