"""Reading order of every FCA document that has a fixture here, against poppler, and the three pages that were wrong.

Found by comparing ORDER, not just the word set: a unit's words served under the wrong paragraph number leave every
count, word set and gate check unchanged (PS25/12 p36, FG17/6 p101 and p240 were merged that way).
"""

from common.licensed_fixtures import require
import pytest

from sources.fca_guidance.documents import DOCUMENTS
from sources.fca_guidance.export import build
from sources.fca_guidance.tests import conftest
from sources.fca_guidance.tests.order_check import order_problems

PDFS = {slug: conftest.fixture_pdf(slug) for slug in DOCUMENTS}  # every registered document, by one naming rule


def _paras(data):
    return {p["number"]: p for a in data["articles"] for p in a["paragraphs"] if p["number"]}


@pytest.mark.parametrize("slug", sorted(PDFS))
def test_every_non_table_page_reads_in_poppler_order_except_the_declared_figure_pages(slug):
    doc = DOCUMENTS[slug]
    data, body = build(require(PDFS[slug]), doc)
    assert set(order_problems(body, doc, PDFS[slug])) == set(doc.layout.block_order_pages), slug


def test_every_declared_position_order_page_is_a_page_that_was_wrong_without_it():
    """y_order_pages is not a free pass: undeclared, each of these pages reads out of order. Read from the registry, so a
    document that declares such pages is held to this without an entry here."""
    from dataclasses import replace

    declared = {slug: d.layout.y_order_pages for slug, d in DOCUMENTS.items() if d.layout.y_order_pages}
    assert declared  # the registry does declare some; an empty set would prove nothing
    for slug, pages in declared.items():
        doc = DOCUMENTS[slug]
        plain = replace(doc, layout=replace(doc.layout, y_order_pages=()))
        data, body = build(require(PDFS[slug]), plain)
        # a page the order check cannot see (a difference that is not a pure move) is declared with its reason in the
        # document's own module as Y_ORDER_NOT_SEEN and proved wrong without the fix by that document's own test
        unseen = set(conftest.doc_attr(slug, "Y_ORDER_NOT_SEEN", {}))
        assert set(pages) - unseen <= set(order_problems(body, plain, PDFS[slug])), slug


def test_ps25_12_question_12_is_in_the_paragraph_that_introduces_it():
    data, _ = build(require(conftest.fixture_pdf("fca-ps25-12")), DOCUMENTS["fca-ps25-12"])
    p = _paras(data)
    assert p["7.6"]["text"].endswith(
        "Question 12: Do you agree that firms should be able to invest relevant funds in secure, liquid assets in the end state?")
    assert "Do you agree that firms should be able to invest relevant funds" not in p["7.7"]["text"]
    assert p["7.7"]["text"].startswith("Many respondents raised concerns about the potential need to get additional regulatory")


def test_fg17_6_label_cells_sit_beside_their_text_on_the_two_column_table_pages():
    data, body = build(require(conftest.FIXTURE), DOCUMENTS["fca-fg17-6"])
    lines = [ln for ln, pg in zip(body.lines, body.pages) if pg == 101]
    # the label "Charges and interest" is the row's own: directly before its text, after the co-badged cards item
    i = lines.index("Charges and interest")
    assert lines[i + 1].startswith("Details of all charges payable by the customer to the PSP and,")
    assert lines[i - 1] == "the PSP)." and any(ln.startswith("In relation to co-badged card-based") for ln in lines[:i])
    lines = [ln for ln, pg in zip(body.lines, body.pages) if pg == 240]
    j = lines.index("Relevant EBA Guideline(s)")
    assert lines[j - 1] == "SCA-RTS critiera" or "SCA-RTS critiera" in lines[:j]
    assert lines[j + 1] == "EBA Guideline 8: Resolution of problems" or "EBA Guideline 8: Resolution of problems" in lines[j:j + 4]
