"""Negative controls for the PDF cross-check.

A checker that reports nothing is indistinguishable from a checker that does
nothing, and this one reported 0/263 on its first real run. These tests exist
to prove it can still fail: each corrupts a real provision in a way the check
is supposed to notice, and asserts it does. Without them a later change could
quietly neuter the check and every run would keep looking clean.

Real fixtures, per sources/*/tests convention -- skipped when not fetched.
"""

import copy
import json

import pytest

from sources.se.verify_pdf import check, iter_nodes, node_text, page_words, words
from tests.conftest import require_source_document

ARTIFACT = "source_documents/se/fffs/fffs-2017-2.json"
PDF = "source_documents/se/fffs/fs1702.pdf"


@pytest.fixture
def artifact():
    path = require_source_document(ARTIFACT)
    return json.loads(open(path, encoding="utf-8").read())["artifact"]


@pytest.fixture
def pdf():
    return require_source_document(PDF)


def _first_long_node(artifact, minimum=25):
    for node, _page in iter_nodes(artifact.get("structure")):
        if len(words(node_text(node))) > minimum:
            return node
    raise AssertionError("fixture has no node long enough to corrupt")


def test_clean_artifact_passes(artifact, pdf):
    """The real artifact against the real PDF: no findings."""
    findings, stats = check(artifact, pdf)
    assert findings == []
    assert stats["checked"] > 200, "walker stopped finding provisions"


def test_invented_text_is_caught(artifact, pdf):
    corrupted = copy.deepcopy(artifact)
    _first_long_node(corrupted)["text"] = [
        "Kryptovalutor och rymdfarkoster omfattas av synnerligen egendomliga bestämmelser om gurkor."
    ]
    findings, _ = check(corrupted, pdf)
    assert len(findings) == 1
    assert "gurkor" in findings[0]["note"]


def test_wrong_page_attribution_is_caught(artifact, pdf):
    """Text that is real but attributed to the wrong page still fails --
    this is what makes the check page-scoped rather than document-wide."""
    corrupted = copy.deepcopy(artifact)
    _first_long_node(corrupted)["page"] = 19
    findings, _ = check(corrupted, pdf)
    assert len(findings) == 1


def test_partial_corruption_is_caught(artifact, pdf):
    """Half the words swapped for a word that IS in the document but not on
    this page -- the case a whole-document word check would miss."""
    corrupted = copy.deepcopy(artifact)
    node = _first_long_node(corrupted)
    original = node_text(node).split()
    half = len(original) // 2
    node["text"] = [" ".join(original[:half] + ["gurka"] * half)]
    findings, _ = check(corrupted, pdf)
    assert len(findings) == 1


def test_pages_are_distinct(pdf):
    """Guards the whole premise: if every page held much the same words, a
    page-scoped haystack would prove nothing."""
    pages = page_words(pdf)
    assert len(pages) > 10
    overlap = len(pages[0] & pages[-2]) / len(pages[0])
    assert overlap < 0.6, f"pages too similar ({overlap:.2f}) for page scoping to mean anything"


def test_citation_objects_count_as_text():
    """lagen.nu mixes bare strings and citation dicts in `text`; dropping the
    dicts would make every cross-reference look like missing words."""
    node = {"text": ["enligt lagen (", {"predicate": "dcterms:references", "text": "2007:528"}, ")"]}
    assert "2007:528" in node_text(node)
