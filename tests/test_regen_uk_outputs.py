"""regen_uk_outputs must cover every fetched UK document, not a fixed list of SIs
(issue #21: Acts and dated versions were silently left stale)."""

from scripts.regen_uk_outputs import sources


def test_acts_and_dated_versions_are_picked_up(tmp_path):
    names = ["uksi-2017-752.xml", "ukpga-2018-12.xml", "uksi-2017-692@2020-01-01.xml"]
    for name in names:
        (tmp_path / name).write_text("<x/>")
    (tmp_path / "notes.txt").write_text("not a source")
    assert [p.name for p in sources(tmp_path)] == sorted(names)
