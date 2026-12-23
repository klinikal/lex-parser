"""Tests for scripts/check_conflict_markers.py, using a throwaway git repo."""

import os
import subprocess

from scripts.check_conflict_markers import find_markers, is_marker, main


def _repo(tmp_path, files):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    for name, content in files.items():
        (tmp_path / name).write_text(content)
    subprocess.run(["git", "add", "."], cwd=tmp_path, check=True)
    return tmp_path


def test_is_marker_exact_forms():
    assert is_marker("<<<<<<< HEAD")
    assert is_marker(">>>>>>> branch")
    assert is_marker("=======")
    assert not is_marker("========")  # markdown setext underline, longer
    assert not is_marker("<<<<<<<")  # no trailing space
    assert not is_marker(" =======")


def test_clean_repo_passes(tmp_path):
    repo = _repo(tmp_path, {"a.md": "Title\n=====\ntext\n"})
    assert main([str(repo)]) == 0


def test_committed_markers_fail_and_are_located(tmp_path):
    repo = _repo(
        tmp_path,
        {"a.py": "x = 1\n<<<<<<< HEAD\ny\n=======\nz\n>>>>>>> other\n", "b.txt": "ok\n"},
    )
    hits = find_markers(repo)
    assert [(f, n) for f, n, _ in hits] == [("a.py", 2), ("a.py", 4), ("a.py", 6)]
    assert main([str(repo)]) == 1


def test_untracked_files_ignored(tmp_path):
    repo = _repo(tmp_path, {"a.txt": "fine\n"})
    (repo / "untracked.txt").write_text("=======\n")
    assert main([str(repo)]) == 0


def test_valid_markdown_rules_are_not_conflicts(tmp_path):
    repo = _repo(tmp_path, {"a.md": "Heading\n=======\ntext\n\n=======\n", "b.txt": "=======\n"})
    assert find_markers(repo) == []
    assert main(["--check", str(repo)]) == 0


def test_check_flag_is_accepted_without_a_path(tmp_path, monkeypatch):
    repo = _repo(tmp_path, {"a.txt": "ok\n"})
    monkeypatch.chdir(repo)
    assert main(["--check"]) == 0


def _commit(repo, msg):
    env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t", "PATH": os.environ["PATH"]}
    subprocess.run(["git", "commit", "-q", "-m", msg], cwd=repo, env=env, check=True)
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True, check=True).stdout.strip()


def test_pre_push_checks_the_pushed_commits_not_the_disk(tmp_path, monkeypatch):
    repo = _repo(tmp_path, {"a.txt": "ok\n"})
    base = _commit(repo, "base")
    (repo / "a.txt").write_text("x\n<<<<<<< HEAD\ny\n=======\nz\n>>>>>>> o\n")
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    _commit(repo, "bad")
    (repo / "a.txt").write_text("ok\n")  # fixed on disk and committed later: history still holds the markers
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    tip = _commit(repo, "fix")
    monkeypatch.chdir(repo)
    assert main([]) == 0  # tracked files are clean
    push = f"refs/heads/b {tip} refs/heads/b {base}\n"
    assert main(["--pre-push"], stdin=push) == 1
    assert main(["--pre-push"], stdin=f"(delete) {'0' * 40} refs/heads/b {tip}\n") == 0
