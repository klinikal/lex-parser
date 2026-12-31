import json

from scripts import compare_fca_held_vs_live as cmp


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
    assert result["X"]["held_only"] == ["X 2.1"]
    assert {p.name: p.read_bytes() for p in book.iterdir()} == before
    assert "| X | 2 | 1 | 0 | 1 | 0 |" in cmp.render(result)


def test_duplicate_provision_names_are_reported_not_collapsed():
    held = [_p("X 1.1", "<p>a</p>")]
    live = [_p("X 1.1", "<p>a</p>"), _p("X 1.1", "<p>b</p>")]
    assert cmp.compare_chapter(held, live)["duplicate_names"] == ["X 1.1"]
