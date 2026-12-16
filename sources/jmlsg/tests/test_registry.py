"""Registry, reference recognition and the manual-placement fetch. No publisher text."""

import json

import pytest

from sources.jmlsg import fetch
from sources.jmlsg.documents import DOCUMENTS, LICENCE, UnresolvableReference, resolve


@pytest.mark.parametrize("ref,slug", [
    ("JMLSG Part I", "jmlsg-part-1"), ("jmlsg part 1", "jmlsg-part-1"), ("JMLSG-Part-I", "jmlsg-part-1"),
    ("JMLSG Part II", "jmlsg-part-2"), ("jmlsg_part_2", "jmlsg-part-2"),
    ("JMLSG Part III", "jmlsg-part-3"), ("jmlsg-part-3", "jmlsg-part-3"),
])
def test_resolves_parts(ref, slug):
    assert resolve(ref).slug == slug


@pytest.mark.parametrize("ref", ["JMLSG Part IV", "JMLSG Part I, 5.3.94A", "JMLSG", "", "EBA/GL/2021/02", None])
def test_refuses_the_rest(ref):
    with pytest.raises(UnresolvableReference):
        resolve(ref)


def test_licence_says_user_responsible_and_no_consent():
    assert LICENCE["redistribution"] == "forbidden"
    assert "responsible" in LICENCE["storage_basis"] and "No consent" in LICENCE["storage_basis"]
    assert all(d.landing_url.startswith("https://www.jmlsg.org.uk/") for d in DOCUMENTS.values())


def test_place_verifies_pdf_and_writes_sidecar(tmp_path):
    doc = resolve("JMLSG Part I")
    good = tmp_path / "in.pdf"
    good.write_bytes(b"%PDF-1.7\nbody\n%%EOF\n")
    out = tmp_path / "cache"
    path = fetch.place(doc, good, out)
    meta = fetch.read_meta(doc, out)
    assert path.read_bytes() == good.read_bytes() and meta["manual_download"] is True
    assert json.loads(fetch.meta_path(doc, out).read_text())["sha256"] == meta["sha256"]


def test_place_refuses_an_access_denied_page(tmp_path):
    bad = tmp_path / "in.pdf"
    bad.write_bytes(b"<HTML><TITLE>Access Denied</TITLE></HTML>")
    with pytest.raises(fetch.FetchFailed):
        fetch.place(resolve("JMLSG Part I"), bad, tmp_path / "cache")
    assert not fetch.pdf_path(resolve("JMLSG Part I"), tmp_path / "cache").exists()


def test_gateway_routes_jmlsg_references():
    from gateway.adapters import guidance
    assert guidance._publisher("JMLSG Part I")[0] == "jmlsg"
    assert guidance.resolve("JMLSG Part II") == ("jmlsg-part-2", None)
    # sector numbers carry a letter before the dot: "1A.4", "7A.13"
    assert guidance.resolve("JMLSG Part II, paragraph 1A.4") == ("jmlsg-part-2", "paragraph 1A.4")
    assert guidance.resolve("JMLSG Part II, paragraph 22.70") == ("jmlsg-part-2", "paragraph 22.70")
    assert guidance.resolve("JMLSG Part I, paragraph 5.3.94A") == ("jmlsg-part-1", "paragraph 5.3.94A")
    assert guidance.ingest("JMLSG Part IV")["status"] == "error"


def test_ingest_writes_after_the_gate_and_the_gateway_serves_it(tmp_path, monkeypatch):
    from gateway.adapters import guidance
    from sources.jmlsg.documents import DOCUMENTS
    from sources.jmlsg.ingest import write_output
    from sources.jmlsg.tests.conftest import FIXTURE
    from common.licensed_fixtures import require

    require(FIXTURE)

    out = tmp_path / "guidance" / "jmlsg"
    result = write_output(DOCUMENTS["jmlsg-part-1"], FIXTURE, out, "2026-11-22T00:00:00Z")
    assert result["status"] == "ok", result
    monkeypatch.setattr(guidance, "GUIDANCE_DIR", tmp_path / "guidance")
    assert guidance.documents() == ["jmlsg-part-1"]
    assert guidance.resolve("JMLSG Part I, paragraph 5.7.8A") == ("jmlsg-part-1", "paragraph 5.7.8A")
    units = {u["label"]: u for u in guidance.provisions("jmlsg-part-1")}
    assert units["paragraph 1.2"]["text"].startswith("The ML Regulations require firms")
    assert units["paragraph 5.3.12"]["legal_weight"] == "industry_guidance"
    assert units["paragraph 5.3.12"]["issuer"] == "JMLSG"
    assert "paragraph 14" in units  # the Preface's own paragraph 14, cited without a chapter


def test_a_failed_gate_writes_nothing(tmp_path):
    from dataclasses import replace
    from sources.jmlsg.documents import DOCUMENTS
    from sources.jmlsg.ingest import write_output
    from sources.jmlsg.tests.conftest import FIXTURE
    from common.licensed_fixtures import require

    require(FIXTURE)

    out = tmp_path / "jmlsg"
    result = write_output(replace(DOCUMENTS["jmlsg-part-1"], numbered_paragraphs=872), FIXTURE, out)
    assert result["status"] == "incomplete" and not list(out.glob("*.json"))
