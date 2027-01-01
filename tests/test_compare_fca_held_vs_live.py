import json

import pytest

from scripts import compare_fca_held_vs_live as cmp
from sources.fca.fetch import FcaApiError


def _p(name, html):
    return {"ProvisionName": name, "Content": html}


def test_compare_counts_identical_different_and_one_sided():
    held = [_p("X 1.1", "<p>a</p>"), _p("X 1.2", "<p>old</p>"), _p("X 1.3", "<p>gone</p>")]
    live = [_p("X 1.1", "<div>a</div>\n"), _p("X 1.2", "<p>new</p>"), _p("X 1.4", "<p>added</p>")]
    r = cmp.compare_chapter(held, live)
    assert r == {"identical": 1, "different": ["X 1.2"], "held_only": ["X 1.3"], "live_only": ["X 1.4"],
                 "duplicate_names": []}


def test_run_reads_held_without_writing_and_reports_a_vanished_chapter(tmp_path):
    book = tmp_path / "x"
    book.mkdir()
    (book / "x1.json").write_text(json.dumps({"_meta": {"fetched_at": "2026-12-21"}, "provision": [_p("X 1.1", "<p>a</p>")]}))
    (book / "x2.json").write_text(json.dumps({"provision": [_p("X 2.1", "<p>b</p>")]}))
    before = {p.name: p.read_bytes() for p in book.iterdir()}
    live = {"x1": [_p("X 1.1", "<p>a</p>")], "x2": None}
    result = cmp.run(tmp_path, None, live.get, pace=0, log=lambda *_: None)
    assert result["X"]["identical"] == 1 and result["X"]["chapters_not_live"] == ["x2"]
    assert result["X"]["held_only"] == []  # no answer is not proof of removal
    assert {p.name: p.read_bytes() for p in book.iterdir()} == before
    assert "| X | 2 | 1 | 0 | 0 | 0 | 1 |" in cmp.render(result)


def test_duplicate_provision_names_are_reported_not_collapsed():
    held = [_p("X 1.1", "<p>a</p>")]
    live = [_p("X 1.1", "<p>a</p>"), _p("X 1.1", "<p>b</p>")]
    assert cmp.compare_chapter(held, live)["duplicate_names"] == ["X 1.1"]


def _held(tmp_path, n):
    book = tmp_path / "held" / "x"
    book.mkdir(parents=True)
    for i in range(1, n + 1):
        (book / f"x{i}.json").write_text(json.dumps({"provision": [_p(f"X {i}.1", "<p>a</p>")]}))
    return tmp_path / "held", tmp_path / "r.md"


def _run(held, report, fetch):
    return cmp.run(held, None, fetch, pace=0, log=lambda *_: None, report=report)


def test_a_stopped_run_keeps_its_report_and_the_next_run_fetches_only_the_rest(tmp_path):
    held, report = _held(tmp_path, 4)

    def stops_at_x3(chapter):
        if chapter == "x3":
            raise KeyboardInterrupt
        return [_p(f"X {chapter[1:]}.1", "<p>a</p>")]

    with pytest.raises(KeyboardInterrupt):
        _run(held, report, stops_at_x3)
    assert "INCOMPLETE: 2 of 4" in report.read_text()
    (held / "x" / "x1.json").write_text(json.dumps({"provision": [_p("X 1.1", "<p>refreshed</p>")]}))  # held text changed
    asked = []
    result = _run(held, report, lambda c: asked.append(c) or [_p(f"X {c[1:]}.1", "<p>a</p>")])
    assert asked == ["x1", "x3", "x4"]
    assert result["X"]["identical"] == 3 and result["X"]["different"] == ["X 1.1"]
    assert "INCOMPLETE" not in report.read_text()
    assert [p.name for p in tmp_path.iterdir() if p.is_file()] == ["r.md"]  # finished: the next run starts afresh


def test_a_failing_chapter_is_reported_as_not_compared_never_as_a_difference(tmp_path):
    held, report = _held(tmp_path, 2)

    def fetch(chapter):
        if chapter == "x1":
            raise FcaApiError("503")
        return [_p("X 2.1", "<p>a</p>")]

    row = _run(held, report, fetch)["X"]
    assert row["not_compared"] == {"x1": "503"} and row["identical"] == 1 and row["held_only"] == []
    assert "INCOMPLETE: 1 of 2" in report.read_text()


def test_five_errors_in_a_row_stop_the_run(tmp_path):
    held, report = _held(tmp_path, 7)
    asked = []

    def down(chapter):
        asked.append(chapter)
        raise FcaApiError("503")

    assert _run(held, report, down)["X"]["not_compared"]["x7"] == "not reached"
    assert len(asked) == 5


def test_a_sourcebook_includes_its_annexes_but_not_a_longer_named_neighbour(tmp_path):
    for folder in ("gen", "gensch", "gentp", "genapp", "genpru", "genprusch", "glossary"):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / f"{folder}1.json").write_text("{}")
    assert set(cmp.held_chapters(tmp_path, {"GEN"})) == {"GEN", "GENSCH", "GENTP", "GENAPP"}
    assert set(cmp.held_chapters(tmp_path, {"GENSCH"})) == {"GENSCH"}
    with pytest.raises(SystemExit, match="NOPE"):  # a typo must not read as "nothing differs"
        cmp.held_chapters(tmp_path, {"GEN", "NOPE"})


def test_finishing_one_sourcebook_keeps_the_progress_of_a_larger_unfinished_run(tmp_path):
    held, report = _held(tmp_path, 1)
    (held / "y").mkdir()
    (held / "y" / "y1.json").write_text(json.dumps({"provision": []}))

    def y_fails(chapter):
        if chapter == "y1":
            raise FcaApiError("503")
        return []

    _run(held, report, y_fails)
    cmp.run(held, {"Y"}, lambda c: [], pace=0, log=lambda *_: None, report=report)
    asked = []
    _run(held, report, lambda c: asked.append(c) or [])
    assert asked == ["y1"]  # x1's result was kept


@pytest.mark.parametrize("bad", ["{not json", '{"x1": {"identical": 1}}', "[1]"])
def test_unreadable_progress_says_how_to_start_over(tmp_path, bad):
    held, report = _held(tmp_path, 1)
    (tmp_path / "r.md.progress.json").write_text(bad)
    with pytest.raises(SystemExit, match="--fresh"):
        _run(held, report, lambda c: [])
