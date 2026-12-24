"""write_output(built=...) reuses a parse already in hand: no second build, and the gate still guards the write."""

from types import SimpleNamespace

from common import guidance_ingest

DOC = SimpleNamespace(slug="x-1", scheme=None, numbered_paragraphs=0)


def _write(tmp_path, problems, built=None):
    calls = []

    def build(*args):
        calls.append("build")
        return {"from": "build"}, "body"

    def check(body, data, scheme, layout, numbered):
        calls.append("check")
        return problems

    result = guidance_ingest.write_output(DOC, "x.pdf", tmp_path, None, build=build, check=check, layout=None, built=built)
    return result, calls


def test_built_skips_build_but_not_the_gate(tmp_path):
    result, calls = _write(tmp_path, [], built=({"from": "caller"}, "body"))
    assert result["status"] == "ok" and calls == ["check"]
    assert '"caller"' in (tmp_path / "x-1.json").read_text()


def test_built_does_not_replace_the_served_file_when_the_gate_reports_a_problem(tmp_path):
    (tmp_path / "x-1.json").write_text("stale")
    result, calls = _write(tmp_path, ["dropped"], built=({"from": "caller"}, "body"))
    assert result["status"] == "incomplete" and calls == ["check"]
    assert (tmp_path / "x-1.json").read_text() == "stale" and result["kept_existing"] is True


def test_without_built_the_document_is_still_built(tmp_path):
    result, calls = _write(tmp_path, [])
    assert result["status"] == "ok" and calls == ["build", "check"]
