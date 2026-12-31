"""End-to-end shape of a UK document, and its compatibility with EU output."""

import json

import pytest

from common.paths import SOURCE_DIR
from sources.uk.tests.conftest import parse_uk_fixture


def psr_json():
    return parse_uk_fixture("p1-p2-p3-nesting")


def full_psr_json():
    path = SOURCE_DIR / "uk" / "uksi-2017-752.xml"
    if not path.exists():
        pytest.skip(f"{path} not fetched")
    from sources.uk.export import to_json

    return to_json(path)


def test_top_level_keys_match_the_eu_shape_plus_uk_additions():
    data = psr_json()
    assert set(data) == {
        "document", "preliminary", "recitals", "articles",
        "annexes", "definitions", "explanatory_notes", "unextracted_definitions", "unapplied_effects",
    }


def test_recitals_is_present_but_empty():
    """UK legislation has no recitals. The key stays so consumers need no
    jurisdiction branch; prelims go in `preliminary` instead."""
    data = psr_json()
    assert data["recitals"] == []
    assert data["preliminary"]


def test_document_metadata():
    meta = psr_json()["document"]
    assert meta["jurisdiction"] == "UK"
    assert meta["id"] == "uksi/2017/752"
    assert meta["type"] == "secondary"


def test_every_provision_carries_a_native_label():
    """The whole point of `label`: a UK regulation must never be cited as
    'Article 5'."""
    data = psr_json()
    for article in data["articles"]:
        assert article["label"].startswith("regulation "), article["id"]
        assert "Article" not in article["label"]
        for paragraph in article["paragraphs"]:
            assert paragraph["label"].startswith("regulation ")


def test_terms_used_are_tagged():
    data = full_psr_json()
    tagged = sum(
        1 for a in data["articles"] for p in a["paragraphs"] if p.get("terms_used")
    )
    assert tagged > 0, "no defined-term usages tagged anywhere"


def test_output_is_json_serialisable():
    json.dumps(psr_json(), ensure_ascii=False)


def test_ingest_reports_a_bad_reference_without_raising():
    from sources.uk.ingest import ingest

    result = ingest("not a reference")
    assert result["status"] == "error"
    assert result["path"] is None
