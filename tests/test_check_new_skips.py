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
    assert len(problems) == 3  # new, stale, and the one regenerate command
    assert "a::new" in problems[0] and "Rule 12" in problems[0]
    assert "a::gone" in problems[1] and "--update" in problems[2]
    assert compare({"a::old"}, {"a::old"}) == []


def test_main_fails_on_a_new_skip_and_update_rewrites(tmp_path, capsys):
    junit, base = tmp_path / "j.xml", tmp_path / "base.txt"
    junit.write_text(XML)
    base.write_text("# header\na.test_x::test_one\n")
    assert main(["--junit", str(junit), "--baseline", str(base), "--root", str(tmp_path)]) == 1
    assert "b.test_y::test_three" in capsys.readouterr().out
    assert main(["--junit", str(junit), "--baseline", str(base), "--root", str(tmp_path), "--update"]) == 0
    assert read_baseline(base.read_text()) == skipped_ids(XML)
    assert main(["--junit", str(junit), "--baseline", str(base), "--root", str(tmp_path)]) == 0


def test_refuses_in_a_checkout_that_has_data(tmp_path, capsys):
    junit, base = tmp_path / "j.xml", tmp_path / "base.txt"
    junit.write_text(XML)
    base.write_text("")
    (tmp_path / "output").mkdir()
    (tmp_path / "output" / "x.json").write_text("{}")
    assert main(["--junit", str(junit), "--baseline", str(base), "--root", str(tmp_path)]) == 2
    assert "hold data here" in capsys.readouterr().err
