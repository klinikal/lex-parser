"""Tests for scripts/check_new_skips.py (rule 12): the comparison, on synthetic reports."""

from scripts.check_new_skips import compare, main, read_baseline, skipped_ids

XML = """<testsuites><testsuite>
<testcase classname="a.test_x" name="test_one"><skipped message="no data"/></testcase>
<testcase classname="a.test_x" name="test_two[p]"/>
<testcase classname="b.test_y" name="test_three"><skipped/></testcase>
</testsuite></testsuites>"""


def test_skipped_ids_reads_only_skipped_cases():
    assert skipped_ids(XML) == {"a.test_x::test_one", "b.test_y::test_three"}


def test_compare_reports_new_and_stale():
    problems = compare({"a::new", "a::old"}, {"a::old", "a::gone"})
    assert len(problems) == 2
    assert "new skip a::new" in problems[0] and "Rule 12" in problems[0]
    assert "lists a::gone" in problems[1]
    assert compare({"a::old"}, {"a::old"}) == []


def test_main_fails_on_a_new_skip_and_update_rewrites(tmp_path, capsys):
    junit, base = tmp_path / "j.xml", tmp_path / "base.txt"
    junit.write_text(XML)
    base.write_text("# header\na.test_x::test_one\n")
    assert main(["--junit", str(junit), "--baseline", str(base)]) == 1
    assert "new skip b.test_y::test_three" in capsys.readouterr().out
    assert main(["--junit", str(junit), "--baseline", str(base), "--update"]) == 0
    assert read_baseline(base.read_text()) == skipped_ids(XML)
    assert main(["--junit", str(junit), "--baseline", str(base)]) == 0
