"""scripts/check_publishable.py must block what this public repo may not hold.

The repo's earlier history had to be made private because licensed FCA/JMLSG
PDFs were committed. These tests prove the guard catches that class of
mistake (and secrets) in any commit of a push, not only in the final tree.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import check_publishable as cp  # noqa: E402


@pytest.mark.parametrize(
    "path",
    [
        "output/uk/uksi-2017-752.json",
        "source_documents/mica.html",
        ".env",
        "sources/fca/.env.local",
        "sources/fca_guidance/tests/fixtures/fg22-5.pdf",
        "sources/jmlsg/tests/fixtures/part1.txt",
        "docs/some-guidance.PDF",
    ],
)
def test_blocked_paths(path):
    assert cp.path_problem(path)


@pytest.mark.parametrize(
    "path",
    [
        ".env.example",
        "sources/eba/tests/fixtures/EBA-GL-2022-15.pdf",
        "sources/esma/tests/fixtures/ESMA35-43-3006.pdf",
        "sources/jmlsg/tests/fixtures/README.md",
        "sources/fca_guidance/tests/fixtures/README.md",
        "README.md",
    ],
)
def test_allowed_paths(path):
    assert cp.path_problem(path) is None


@pytest.mark.parametrize(
    "line",
    [
        "token = 'ghp_" + "a" * 36 + "'",
        "ANTHROPIC_API_KEY=sk-ant-" + "b" * 30,
        "AKIA" + "C" * 16,
        "-----BEGIN RSA " + "PRIVATE KEY-----",
        "FCA_HANDBOOK_API_TOKEN" + "=" + "d" * 32,
    ],
)
def test_secrets_caught(line):
    assert cp.secret_problems(line)


@pytest.mark.parametrize(
    "line",
    [
        "FCA_HANDBOOK_API_TOKEN" + "=",  # the empty example line
        "Set FCA_HANDBOOK_API_TOKEN in .env",
        "sk-ant-short",
        "an ordinary sentence about API keys",
    ],
)
def test_non_secrets_pass(line):
    assert cp.secret_problems(line) == []


def _git(repo, *args):
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
    return subprocess.run(["git", *args], cwd=repo, env=env, capture_output=True, check=True, text=True).stdout.strip()


def test_file_added_then_deleted_is_still_caught(tmp_path, monkeypatch):
    """History is public: a PDF removed in a later commit was still published."""
    _git(tmp_path, "init", "-q", "-b", "main")
    (tmp_path / "README.md").write_text("hi\n")
    _git(tmp_path, "add", "README.md")
    _git(tmp_path, "commit", "-q", "-m", "base")
    base = _git(tmp_path, "rev-parse", "HEAD")
    pdf = tmp_path / "sources/jmlsg/tests/fixtures/part1.pdf"
    pdf.parent.mkdir(parents=True)
    pdf.write_bytes(b"%PDF-1.4 licensed")
    _git(tmp_path, "add", "-f", str(pdf))
    _git(tmp_path, "commit", "-q", "-m", "oops")
    _git(tmp_path, "rm", "-q", str(pdf))
    _git(tmp_path, "commit", "-q", "-m", "remove")
    monkeypatch.chdir(tmp_path)

    assert cp.main([]) == 0  # final tree is clean
    assert cp.main([f"{base}..HEAD"]) == 1  # but the push range is not


KEY = "ghp_" + "a" * 36


def test_secret_in_binary_blob_is_caught():
    data = b"\x00\x01\x02" * 100 + KEY.encode() + b"\x00\xff" * 50
    assert [k for _, k in cp.secret_problems_in_bytes(data)] == ["GitHub token"]


def test_secret_in_large_file_is_caught_including_across_a_chunk_boundary():
    for offset in (0, cp.CHUNK_BYTES - 10, cp.CHUNK_BYTES - len(KEY) // 2, 5_500_000):
        data = bytearray((b"x" * 99 + b"\n") * 60_000)  # 6 MB
        if offset:
            data[offset - 1] = ord(" ")
        data[offset : offset + len(KEY) + 1] = KEY.encode() + b"\n"
        hits = cp.secret_problems_in_bytes(bytes(data))
        assert [k for _, k in hits] == ["GitHub token"], offset


def test_large_and_binary_files_are_scanned_end_to_end(tmp_path, monkeypatch):
    _git(tmp_path, "init", "-q", "-b", "main")
    big = tmp_path / "big.txt"
    big.write_bytes((b"x" * 99 + b"\n") * 60_000 + KEY.encode() + b"\n")
    binary = tmp_path / "blob.bin"
    binary.write_bytes(b"\x00\x01" * 5000 + KEY.encode())
    clean = tmp_path / "clean.bin"
    clean.write_bytes(b"\x00\x01" * 5000)
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-q", "-m", "x")
    monkeypatch.chdir(tmp_path)
    problems = cp.check(cp.pairs_for_head())
    assert any("big.txt" in p for p in problems)
    assert any("blob.bin" in p for p in problems)
    assert not any("clean.bin" in p for p in problems)
