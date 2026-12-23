"""Committed CLML fixture oracles — run on a fresh clone with no source_documents/.

Each fixture is a real slice plus a sibling .expected.json. The expected
file is the oracle: mutate a value and the matching test must go red.
"""

import pytest

from sources.uk.invariants import check_uk_document
from sources.uk.clml import parse_annexes, parse_articles, parse_explanatory_notes
from sources.uk.definitions import extract_definitions
from sources.uk.tests.conftest import (
    UK_FIXTURE_NAMES,
    assert_expected_subset,
    load_uk_fixture,
    parse_uk_fixture,
    uk_fixture_expected,
)


def _all_text(node):
    chunks = []

    def walk(obj):
        if isinstance(obj, dict):
            for key, value in obj.items():
                if key in ("text", "trailing_text") and isinstance(value, str):
                    chunks.append(value)
                else:
                    walk(value)
        elif isinstance(obj, list):
            for value in obj:
                walk(value)

    walk(node)
    return " ".join(chunks)


@pytest.mark.parametrize("name", UK_FIXTURE_NAMES)
def test_fixture_matches_oracle(name):
    actual = parse_uk_fixture(name)
    expected = uk_fixture_expected(name)
    parsed_fields = {
        key: value
        for key, value in expected.items()
        if key != "check_uk_document"
    }
    assert_expected_subset(actual, parsed_fields)


@pytest.mark.parametrize("name", UK_FIXTURE_NAMES)
def test_fixture_check_uk_document(name):
    root = load_uk_fixture(name)
    data = parse_uk_fixture(name)
    problems = check_uk_document(root, data)
    expected = uk_fixture_expected(name)["check_uk_document"]
    assert problems == expected


def test_block_amendment_quoted_provisions_are_excluded_from_counts_and_glossary():
    root = load_uk_fixture("block-amendment-quoted")
    data = parse_uk_fixture("block-amendment-quoted")
    articles = parse_articles(root)
    assert [a.label for a in articles] == ["regulation 15"]
    assert all(a.id for a in articles)
    blob = _all_text(data)
    assert "ethe person" not in blob
    assert "athe person" not in blob
    assert "(e) the person does not meet" in blob
    assert "(a) the person does not meet" in blob
    assert extract_definitions(root) == []
    problems = check_uk_document(root, data)
    assert problems == []


def test_term_multiple_definition_sites_are_kept():
    data = parse_uk_fixture("term-multiple-sites")
    owners = [d for d in data["definitions"] if d["term"] == "beneficial owner"]
    assert len(owners) == 2
    assert {d["citation_id"] for d in owners} == {
        "term-beneficial-owner",
        "term-beneficial-owner-regulation-5-3",
    }
    texts = {d["text"] for d in owners}
    assert any("body corporate" in text for text in texts)
    assert any("partnership (other than a limited liability partnership)" in text for text in texts)
    assert all(d["text"].strip() != d["term"] for d in data["definitions"])


def test_amendment_commentary_ref_resolves_to_a_note():
    data = parse_uk_fixture("amendment-commentary-ref")
    article = data["articles"][0]
    assert article["label"] == "regulation 36"
    notes = [
        amendment["note"]
        for paragraph in article["paragraphs"]
        for amendment in paragraph["amendments"]
    ]
    assert notes
    assert all(notes)
    assert any("Words in reg. 36 substituted" in note for note in notes)


def test_schedule_is_an_annex_with_a_schedule_label():
    annexes = parse_annexes(load_uk_fixture("schedule"))
    assert len(annexes) == 1
    annex = annexes[0]
    assert annex.label == "Schedule 1"
    assert annex.title == "Professional Bodies"
    assert annex.roman is None
    combined = " ".join(part.trailing_text for part in annex.parts)
    assert "Association of Accounting Technicians" in combined
    assert "Chartered Institute of Legal Executives" in combined


def test_explanatory_notes_are_kept_separate_from_the_body():
    root = load_uk_fixture("explanatory-notes")
    notes = parse_explanatory_notes(root)
    assert notes[0] == "(This note is not part of the Regulations)"
    assert any("PSD2" in note for note in notes)
    data = parse_uk_fixture("explanatory-notes")
    assert data["articles"] == []
    assert data["annexes"] == []


def test_table_is_flattened_to_pipe_separated_text():
    data = parse_uk_fixture("table-flattened")
    blob = _all_text(data)
    assert "Payment services | Initial capital requirement (euros)" in blob
    assert "money remittance" in blob.lower()
    assert "20,000" in blob
    assert "servicesInitial" not in blob
    schedule_9 = next(a for a in data["annexes"] if a["label"] == "Schedule 9")
    assert schedule_9["data_table"]
    assert any("Extent of revocation" in " ".join(row) for row in schedule_9["data_table"])


def test_p1_p2_p3_nesting_uses_regulation_labels():
    data = parse_uk_fixture("p1-p2-p3-nesting")
    article = data["articles"][0]
    assert article["label"] == "regulation 5"
    assert "Article" not in article["label"]
    paragraph_2 = next(p for p in article["paragraphs"] if p["number"] == "2")
    assert paragraph_2["label"] == "regulation 5(2)"
    keys = [pt["key"] for pt in paragraph_2["points"]]
    assert keys == ["a", "b", "c"]
    assert paragraph_2["points"][0]["label"] == "regulation 5(2)(a)"


def test_duplicate_source_id_emits_both_nodes():
    """Both elements are real text and both are kept; the second is keyed
    "<id>-dup2" so every emitted id is unique and addressable."""
    data = parse_uk_fixture("duplicate-source-id")
    ids = []

    def collect(node):
        if isinstance(node, dict):
            if isinstance(node.get("id"), str) and node["id"]:
                ids.append(node["id"])
            for value in node.values():
                collect(value)
        elif isinstance(node, list):
            for value in node:
                collect(value)

    collect(data)
    assert ids.count("schedule-5-paragraph-2-1B-c") == 1
    assert ids.count("schedule-5-paragraph-2-1B-c-dup2") == 1
    assert len(ids) == len(set(ids))
    texts = []

    def walk(node):
        if isinstance(node, dict):
            if node.get("id") in ("schedule-5-paragraph-2-1B-c", "schedule-5-paragraph-2-1B-c-dup2"):
                texts.append(node.get("text", ""))
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(data)
    assert any("regulation 34" in text for text in texts)
    assert any("regulation 71" in text for text in texts)
    assert texts[0] != texts[1]


def test_invariants_e2e_passes_the_structural_invariants():
    """check_uk_document returning [] means "no invention, no dropped run,
    no wholly silent unit - within what these checks know how to look for".
    It is not a proof of content correctness, and this test does not claim
    to be one: the oracle comparison in test_fixture_matches_oracle is what
    pins the actual text."""
    root = load_uk_fixture("invariants-e2e")
    data = parse_uk_fixture("invariants-e2e")
    problems = check_uk_document(root, data)
    assert problems == []
    assert data["articles"][0]["label"] == "regulation 5"
    assert data["annexes"][0]["label"] == "Schedule 1"
    assert data["definitions"]
