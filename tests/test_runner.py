"""scripts/_runner.py: arguments before work, a failing document never stops the run or replaces
a good output, and the exit code says so."""

import json

import pytest

from common.atomic import write_gated_json

from scripts import _runner as runner


@pytest.fixture(autouse=True)
def no_index(monkeypatch):
    monkeypatch.setattr(runner, "refresh_index", lambda: (True, "index refreshed"))


def regen_two(tmp_path, argv, bad="gate"):
    docs = {"good": 1, "bad": 2}
    for name in docs:
        (tmp_path / f"{name}.json").write_text('{"old": true}')

    def one(key, _item):
        if bad == "boom" and key == "bad":
            raise ValueError("parser exploded")
        problems = ["a unit was dropped"] if key == "bad" else []
        path = write_gated_json(tmp_path, key, {"new": key}, problems)
        return runner.gate_outcome(path, problems)

    return runner.regen_main("fake.py", "doc", docs, one, argv)


@pytest.mark.parametrize("bad", ["gate", "boom"])
def test_failing_document_keeps_old_file_and_fails_the_run(tmp_path, bad, capsys):
    assert regen_two(tmp_path, [], bad) == 1
    assert json.loads((tmp_path / "good.json").read_text()) == {"new": "good"}  # the run went past the failure
    assert json.loads((tmp_path / "bad.json").read_text()) == {"old": True}  # and kept the previous output
    if bad == "gate":
        assert json.loads((tmp_path / "_failed" / "bad.json").read_text()) == {"new": "bad"}
    assert "bad" in capsys.readouterr().err


def test_help_dry_run_and_unknown_argument_write_nothing(tmp_path, capsys):
    assert regen_two(tmp_path, ["--help"]) == 0
    assert regen_two(tmp_path, ["--bogus"]) == 2
    assert regen_two(tmp_path, ["--only", "nope"]) == 2
    assert regen_two(tmp_path, ["--dry-run"]) == 0
    assert json.loads((tmp_path / "good.json").read_text()) == {"old": True}
    assert "would regenerate good" in capsys.readouterr().out


def test_only_limits_the_run_and_index_failure_fails_it(tmp_path, monkeypatch):
    assert regen_two(tmp_path, ["--only", "good"]) == 0
    assert json.loads((tmp_path / "bad.json").read_text()) == {"old": True}
    monkeypatch.setattr(runner, "refresh_index", lambda: (False, "locked"))
    assert regen_two(tmp_path, ["--only", "good"]) == 1


def test_only_rejects_unknown_and_ambiguous_ids(capsys):
    docs = {"mica": 1, "secondary/32024R1503": 2, "ondemand/32024R1503": 3}
    assert [k for k, _ in runner.select(docs, ["mica"])] == ["mica"]
    assert [k for k, _ in runner.select(docs, ["secondary/32024R1503"])] == ["secondary/32024R1503"]
    with pytest.raises(SystemExit, match="secondary/32024R1503 and ondemand/32024R1503"):
        runner.select(docs, ["32024R1503"])
    with pytest.raises(SystemExit, match="unknown document id: bogus"):
        runner.select(docs, ["bogus"])


def test_ambiguous_only_exits_2_naming_both_keys(capsys):
    docs = {"secondary/32024R1503": 1, "ondemand/32024R1503": 2}
    code = runner.regen_main("fake.py", "doc", docs, lambda *_: pytest.fail("no work"), ["--only", "32024R1503"])
    assert code == 2
    err = capsys.readouterr().err
    assert "secondary/32024R1503" in err and "ondemand/32024R1503" in err
