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


def _rand(n, seed=7):
    """Random-looking filler built at run time, so this file holds no key-shaped literal."""
    import random
    import string

    rng = random.Random(seed)
    alphabet = string.ascii_letters + string.digits
    return "".join(rng.choice(alphabet) for _ in range(n - 2)) + "a1"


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
        "sources/x/source_documents/a.html",
        "tests/output/a.json",
        "a/.ENV",
        "a/Output/b.json",
        "config/secrets.json",
        "credentials.json",
        "home/id_rsa",
        "deploy/key.pem",
        "x.pdf.zip",
        "x.pdf.gz",
        "x.tgz",
        "Sources/JMLSG/tests/fixtures/a.txt",
        "Sources/Other/a.PDF",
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
        "OPENAI_API_KEY=sk-proj-" + "Ab_-9" * 30,  # real keys carry _ and - throughout
        "XAI_API_KEY=xai-" + "q7Zk" * 12,
        "g = 'AIza" + "Sy" + "0Ab-_" * 7 + "'",
        "hf_" + "aB3" * 12,
        "npm_" + "x9Y" * 12,
        "dp." + "st." + "prod." + "a1B2c3" * 5,
        "sk_" + "live_" + "A1b2C3d4" * 4,
        "Authorization: " + "eyJ" + "a" * 20 + ".eyJ" + "b" * 20 + "." + "c" * 20,
        "-----BEGIN PGP PRIVATE KEY " + "BLOCK-----",
        '"FCA_HANDBOOK_API_TOKEN"' + ': "' + "d" * 32 + '"',
        "FCA_HANDBOOK_API_TOKEN" + ": " + "d" * 32,
        '{"api_key": "' + _rand(30) + '"}',  # unknown vendor: caught by entropy on the name
        "password: " + _rand(32),
        'auth_token = "' + _rand(25) + '"',
        "Authorization: Bearer " + _rand(30),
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
        "api_key = os.environ['SOME_VERY_LONG_ENV_VARIABLE_NAME']",
        "token: the_name_of_a_long_descriptive_identifier",  # no digits
        "password = 'aaaaaaaaaaaaaaaaaaaaaaaa1'",  # low entropy placeholder
        "secret_name = 'x'",
        "The sk-learn and risk-based approach to anti-money-laundering supervision",
        "hf_short",
        "eyJ.eyJ.x",
    ],
)
def test_non_secrets_pass(line):
    assert cp.secret_problems(line) == []


def test_magic_bytes_beat_the_file_name():
    assert cp.content_problem("notes.txt", b"%PDF-1.7 ...")
    assert cp.content_problem("notes.bin", b"PK\x03\x04rest")
    assert cp.content_problem("notes.bin", b"\x1f\x8brest")
    assert cp.content_problem("notes.bin", b"7z\xbc\xaf\x27\x1crest")
    assert cp.content_problem("notes.bin", b"x" * 257 + b"ustar")
    assert cp.content_problem("sources/eba/tests/fixtures/a.PDF", b"%PDF-1.7") is None  # allowed fixture
    assert cp.content_problem("notes.txt", b"plain text") is None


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


def _commit_all(repo, msg="x"):
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", msg)


def test_renamed_pdf_oversize_and_merge_only_file_are_caught(tmp_path, monkeypatch):
    _git(tmp_path, "init", "-q", "-b", "main")
    (tmp_path / "README.md").write_text("hi\n")
    _commit_all(tmp_path, "base")
    base = _git(tmp_path, "rev-parse", "HEAD")
    (tmp_path / "doc.txt").write_bytes(b"%PDF-1.4 licensed")
    (tmp_path / "big.dat").write_bytes(b"\0" * (cp.MAX_BLOB_BYTES + 1))
    _commit_all(tmp_path)
    monkeypatch.chdir(tmp_path)
    problems = cp.check(cp.pairs_for_range([f"{base}..HEAD"]))
    assert any("doc.txt" in p and "PDF" in p for p in problems)
    assert any("big.dat" in p and "limit" in p for p in problems)


def test_file_that_exists_only_in_a_merge_commit_is_checked(tmp_path, monkeypatch):
    _git(tmp_path, "init", "-q", "-b", "main")
    (tmp_path / "a.txt").write_text("a\n")
    _commit_all(tmp_path, "base")
    base = _git(tmp_path, "rev-parse", "HEAD")
    _git(tmp_path, "checkout", "-q", "-b", "side")
    (tmp_path / "b.txt").write_text("b\n")
    _commit_all(tmp_path, "side")
    _git(tmp_path, "checkout", "-q", "main")
    (tmp_path / "c.txt").write_text("c\n")
    _commit_all(tmp_path, "main")
    _git(tmp_path, "merge", "-q", "--no-commit", "--no-ff", "side")
    (tmp_path / ".env").write_text("X=1\n")  # added only in the merge commit
    _git(tmp_path, "add", "-f", ".env")
    _git(tmp_path, "commit", "-q", "-m", "merge")
    monkeypatch.chdir(tmp_path)
    merge = _git(tmp_path, "rev-parse", "HEAD")
    problems = cp.check([(merge, p) for p in cp._changed_paths(merge)])
    assert any(".env" in p for p in problems)


def test_pdf_magic_is_found_after_a_junk_prefix():
    assert cp.content_problem("a.txt", b"junk\n" * 20 + b"%PDF-1.4")
    assert cp.content_problem("a.txt", b"x" * 1100 + b"%PDF-1.4") is None  # past the window readers accept


def test_secret_in_a_file_name_is_caught(tmp_path, monkeypatch):
    _git(tmp_path, "init", "-q", "-b", "main")
    (tmp_path / ("ghp_" + _rand(36, 3)[:36] + ".txt")).write_text("x\n")
    (tmp_path / "ok.txt").write_text("x\n")
    _commit_all(tmp_path)
    monkeypatch.chdir(tmp_path)
    problems = cp.check(cp.pairs_for_head())
    assert any("file name" in p for p in problems) and not any("ok.txt" in p for p in problems)


def test_symlink_entries_are_rejected(tmp_path, monkeypatch):
    _git(tmp_path, "init", "-q", "-b", "main")
    (tmp_path / "t.txt").write_text("x\n")
    (tmp_path / "link.txt").symlink_to("t.txt")
    _commit_all(tmp_path)
    monkeypatch.chdir(tmp_path)
    problems = cp.check(cp.pairs_for_head())
    assert any("link.txt" in p and "symlink" in p for p in problems)


def test_entropy_allow_marker_needs_a_reason_and_only_covers_the_entropy_rule():
    value = _rand(40)
    assert cp.secret_problems(f'token_hash = "{value}"')
    assert cp.secret_problems(f'token_hash = "{value}"  # publish-check: allow content hash, not a credential') == []
    assert cp.secret_problems(f'token_hash = "{value}"  # publish-check: allow')  # no reason
    key = "ghp_" + _rand(36, 5)[:36]
    assert cp.secret_problems(f'x = "{key}"  # publish-check: allow it is a test')  # known key still caught
