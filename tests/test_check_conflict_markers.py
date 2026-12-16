"""Tests for scripts/check_conflict_markers.py, using a throwaway git repo."""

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
