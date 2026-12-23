"""Point-in-time ingest: the requested date is recorded, the dated and
current versions never share a file, and a source that does not identify
itself as the requested version is refused rather than recorded as it."""

import json

import pytest

import sources.uk.ingest as ingest_module
from sources.uk.tests.conftest import UK_FIXTURES_DIR

FIXTURE = UK_FIXTURES_DIR / "invariants-e2e.xml"
REF = "uksi/2017/692"
DATED = "2020-01-01"


def _stub(monkeypatch, tmp_path, identifier_suffix):
    xml = tmp_path / "src.xml"
    xml.write_text(
        FIXTURE.read_text(encoding="utf-8").replace(
            "<dc:identifier>http://www.legislation.gov.uk/uksi/2017/692",
            "<dc:identifier>http://www.legislation.gov.uk/uksi/2017/692" + identifier_suffix,
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(ingest_module, "fetch", lambda ref, force=False, date=None: xml)
    monkeypatch.setattr(ingest_module, "UK_OUTPUT_DIR", tmp_path / "out")


def test_dated_ingest_records_requested_date_and_writes_a_separate_file(monkeypatch, tmp_path):
    _stub(monkeypatch, tmp_path, "/" + DATED)
    result = ingest_module.ingest(REF, date=DATED)
    assert result["id"] == f"uksi/2017/692@{DATED}"
    out = tmp_path / "out" / f"uksi-2017-692@{DATED}.json"
    assert result["path"] == str(out)
    document = json.loads(out.read_text(encoding="utf-8"))["document"]
    assert document["requested_date"] == DATED
    assert document["source_url"].endswith("/" + DATED)
    assert not (tmp_path / "out" / "uksi-2017-692.json").exists()


def test_undated_ingest_output_is_unchanged(monkeypatch, tmp_path):
    _stub(monkeypatch, tmp_path, "")
    result = ingest_module.ingest(REF)
    assert result["path"] == str(tmp_path / "out" / "uksi-2017-692.json")
    document = json.loads((tmp_path / "out" / "uksi-2017-692.json").read_text(encoding="utf-8"))["document"]
    assert "requested_date" not in document


def test_source_that_is_not_the_requested_version_is_refused(monkeypatch, tmp_path):
    _stub(monkeypatch, tmp_path, "")  # undated identifier = current text
    result = ingest_module.ingest(REF, date=DATED)
    assert result["status"] == "error"
    assert "identifies itself" in result["error"]
    assert not (tmp_path / "out").exists()


def test_future_date_is_an_error_not_current_text():
    result = ingest_module.ingest(REF, date="2099-01-01")
    assert result["status"] == "error"
    assert "future" in result["error"]


@pytest.mark.network
def test_ita_2007_s8_rate_differs_between_dated_and_current(monkeypatch, tmp_path):
    """ITA 2007 s8(1): 8.75% as at 2026-03-01, 10.75% in the current text.
    The Act reconstructs with known failures, so status is 'incomplete' —
    the point here is the provision text, not the invariants."""
    import sources.uk.fetch as fetch_module

    monkeypatch.setattr(fetch_module, "UK_SOURCE_DIR", tmp_path / "src")
    monkeypatch.setattr(ingest_module, "UK_OUTPUT_DIR", tmp_path / "out")

    def s8_text(date):
        result = ingest_module.ingest("ukpga/2007/3", date=date)
        assert result["status"] in ("ok", "incomplete"), result
        data = json.loads(open(result["path"], encoding="utf-8").read())
        article = next(a for a in data["articles"] if a["id"] == "section-8")
        return data["document"], next(
            p["text"] for p in article["paragraphs"] if "dividend ordinary rate" in p["text"]
        )

    dated_doc, dated_text = s8_text("2026-03-01")
    current_doc, current_text = s8_text(None)
    assert "8.75%" in dated_text and "10.75%" not in dated_text
    assert "10.75%" in current_text
    assert dated_doc["requested_date"] == "2026-03-01"
    assert dated_doc["source_url"].endswith("/ukpga/2007/3/2026-03-01")
    assert "requested_date" not in current_doc
    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == [
        "ukpga-2007-3.json", "ukpga-2007-3@2026-03-01.json"]


# --- dated-version follow-ups ---------------------------------------------------------

from sources.uk.resolve import UnresolvableReference, resolve  # noqa: E402


@pytest.mark.parametrize("suffix", ["enacted", "made", "enacted/data.xml", "section/1/enacted"])
def test_original_version_urls_are_refused(suffix):
    with pytest.raises(UnresolvableReference, match="original"):
        resolve(f"https://www.legislation.gov.uk/ukpga/2007/3/{suffix}")


def test_original_version_ingest_writes_nothing(monkeypatch, tmp_path):
    monkeypatch.setattr(ingest_module, "UK_OUTPUT_DIR", tmp_path / "out")
    result = ingest_module.ingest("https://www.legislation.gov.uk/ukpga/2007/3/enacted")
    assert result["status"] == "error"
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("bad", ["20200101", "2020-W01-1", "2020-1-1"])
def test_only_yyyy_mm_dd_is_accepted_everywhere(bad):
    with pytest.raises(UnresolvableReference):
        resolve(REF, date=bad)
    with pytest.raises(UnresolvableReference):
        resolve(f"{REF}@{bad}")
    with pytest.raises(UnresolvableReference):
        resolve(f"https://www.legislation.gov.uk/{REF}/{bad}")


def test_cli_date_without_value_prints_usage_and_exits_2(capsys, monkeypatch):
    import scripts.ingest_uk_cli as cli

    for argv in (["x", REF, "--date"], ["x", REF, "--date", "--force"]):
        monkeypatch.setattr("sys.argv", argv)
        assert cli.main() == 2
        assert "argument --date: expected one argument" in capsys.readouterr().err


def test_refused_dated_fetch_caches_nothing(monkeypatch, tmp_path):
    import sources.uk.fetch as fetch_module

    current = FIXTURE.read_bytes()  # identifier is the undated current text
    monkeypatch.setattr(fetch_module, "UK_SOURCE_DIR", tmp_path / "src")
    monkeypatch.setattr(fetch_module, "_download", lambda url: current)
    with pytest.raises(fetch_module.FetchFailed, match="identifies itself"):
        fetch_module.fetch(REF, date=DATED)
    assert not (tmp_path / "src").exists()


def test_unscoped_documents_exclude_dated_versions_but_get_and_validate_reach_them(monkeypatch, tmp_path):
    from gateway import verbs
    from gateway.adapters import uk

    out = tmp_path / "uk"
    out.mkdir()
    doc = {"document": {"source_url": "u"}, "articles": [{"id": "section-1", "paragraphs": [
        {"id": "section-1-1", "label": "section 1(1)", "text": "zebra clause"}]}], "definitions": []}
    for name in ("ukpga-2007-3", "ukpga-2007-3@2026-03-01"):
        (out / f"{name}.json").write_text(json.dumps(doc), encoding="utf-8")
    monkeypatch.setattr(uk, "UK_OUTPUT_DIR", out)

    assert uk.documents() == ["ukpga/2007/3"]
    hits = verbs.search(["zebra"], source="uk")["provisions"]
    assert [h["document_id"] for h in hits] == ["ukpga/2007/3"]
    assert verbs.get("ukpga/2007/3@2026-03-01", source="uk")["status"] == "ok"
    checked = verbs.validate("ukpga/2007/3@2026-03-01", quote="zebra clause", source="uk")
    assert checked["result"]["quote_found"] is True
