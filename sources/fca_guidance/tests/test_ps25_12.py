"""PS25/12 (Changes to the safeguarding regime, August 2025): chapters 1-10."""

import collections
import re
import subprocess
import unicodedata

import pypdf

from common.invariants import check_guidance_document
from sources.fca_guidance.tests.conftest import built, fixture_pdf
import pytest


PS_FIXTURE = fixture_pdf("fca-ps25-12")


@pytest.fixture(scope="session")
def ps():
    """(body, data, doc) for fca-ps25-12."""
    return built("fca-ps25-12")




def _paras(data):
    return {p["number"]: p for a in data["articles"] for p in a["paragraphs"] if p["number"]}


def test_every_chapter_title_is_served_even_when_its_first_line_is_a_sub_heading(ps):
    # chapters 2, 4, 5, 6 open with a sub-heading, not a paragraph (the CP26/38 lesson)
    _, data, doc = ps
    assert doc.scheme.title_unit_levels == (1, 3, 4, 5)
    chapters = {a["number"]: a["title"] for a in data["articles"] if a["type"] == "chapter"}
    assert sorted(chapters, key=int) == [str(n) for n in range(1, 11)]
    assert chapters["2"] == "The wider context" and chapters["4"].startswith("Feedback on enhanced monitoring")
    # printed as the PDF prints them, which is not always what its contents page says
    assert chapters["7"] == "Feedback on the Post-Repeal Regime"


def test_our_response_is_its_own_unit_not_the_tail_of_the_last_feedback_paragraph(ps):
    body, data, _ = ps
    answers = [a for a in data["articles"] if a["title"] == "Our response"]
    assert len(answers) == 17
    first = answers[0]["paragraphs"][0]
    assert first["number"] == "" and first["text"].startswith("We have added guidance to clarify that payments firms")
    assert "We have added guidance" not in _paras(data)["3.6"]["text"]
    # nothing numbered is ever filed under an "Our response" box
    assert not any(p["number"] for a in answers for p in a["paragraphs"])


def test_question_labels_are_text_not_headings(ps):
    body, data, _ = ps
    assert not any(re.fullmatch(r"Question \d+:", body.lines[i]) for i in body.heading_levels)
    assert "Question 8: Do you agree with our proposals to make prescriptive rules" in _paras(data)["5.2"]["text"]


def test_every_page_has_pypdfs_letters_and_every_printed_number_is_served(ps):
    body, data, doc = ps
    by_page = collections.defaultdict(list)
    for line, page in zip(body.lines, body.pages):
        by_page[page].append(line)

    def count(t):
        return collections.Counter(re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", t)).casefold())

    reader = pypdf.PdfReader(str(PS_FIXTURE))
    for page in range(doc.layout.first_page, doc.layout.last_page + 1):
        served = count(" ".join(by_page[page]) + " " + " ".join(body.furniture.get(page, [])))
        assert not ((served - count(reader.pages[page - 1].extract_text())) + (count(reader.pages[page - 1].extract_text()) - served)), page
    layout = subprocess.run(["pdftotext", "-layout", "-f", "4", "-l", "48", str(PS_FIXTURE), "-"],
                            capture_output=True, text=True, check=True).stdout
    printed = {m.group(1) for ln in layout.split("\n") if (m := re.match(r"\s{0,8}(\d{1,2}\.\d{1,3})\s+\S", ln))}
    assert printed == set(_paras(data))


# --- hyphens and dashes: the gate must see their spacing ---------------------

def test_a_compound_wrapped_at_its_hyphen_joins_and_the_authors_spaced_dashes_stay(ps):
    _, data, doc = ps
    text = " ".join(p["text"] for a in data["articles"] for p in a["paragraphs"])
    # "Post-" at a line end, "Repeal" at the start of the next: one word
    assert "Post- Repeal" not in text and "Post-Repeal Regimes" in text
    # printed spaced dashes are the author's and are kept as printed
    assert "payments firms - multi-firm review" in text
    assert "Supplementary Regime - central" in text
    assert "firms-multi" not in text and "Regime-central" not in text
    assert doc.scheme.wrapped_hyphen_rules and doc.scheme.keep_spaced_dashes == (
        "Money - Our", "firms - multi", "Regime - central")


def test_the_gate_sees_hyphen_spacing_in_both_directions(ps):
    import copy
    from dataclasses import replace

    body, data, doc = ps
    n = doc.numbered_paragraphs
    # closing a kept dash ("firms-multi") is a spacing change the gate reports
    d = copy.deepcopy(data)
    for a in d["articles"]:
        for p in a["paragraphs"]:
            p["text"] = p["text"].replace("payments firms - multi-firm", "payments firms-multi-firm")
    assert any("spacing of the served text" in x for x in check_guidance_document(body, d, doc.scheme, doc.layout, n))
    # re-opening a joined compound ("Post- Repeal") is one too
    d = copy.deepcopy(data)
    for a in d["articles"]:
        for p in a["paragraphs"]:
            p["text"] = p["text"].replace("the Post-Repeal Regime would", "the Post- Repeal Regime would")
    assert any("spacing of the served text" in x for x in check_guidance_document(body, d, doc.scheme, doc.layout, n))
    # and a spaced dash in the body that the scheme does not declare fails the gate
    scheme = replace(doc.scheme, keep_spaced_dashes=("Money - Our", "firms - multi"))
    problems = check_guidance_document(body, data, scheme, doc.layout, n)
    assert any("spaced dashes in the body differ" in x and "Regime - central" in x for x in problems), problems


def test_every_fca_scheme_declares_its_spaced_dashes_exactly():
    import collections

    from common.invariants import SPACED_DASH
    from sources.fca_guidance.documents import DOCUMENTS
    from sources.fca_guidance.extract import extract_body
    from sources.fca_guidance.tests import conftest

    pdfs = {slug: conftest.fixture_pdf(slug) for slug in DOCUMENTS}
    for slug, pdf in pdfs.items():
        doc = DOCUMENTS[slug]
        lines = extract_body(pdf, doc.layout).lines
        found = collections.Counter(m.group() for ln in lines for m in SPACED_DASH.finditer(ln))
        # a declared dash that the PDF breaks across two lines ("details -" / "such") is on no one line, but is real: it is
        # found in the lines read as one text, and is declared so that it is not joined as a wrapped hyphen
        text = " ".join(lines)
        found += collections.Counter(p for p in set(doc.scheme.keep_spaced_dashes) - set(found) if p in text)
        assert found == collections.Counter(doc.scheme.keep_spaced_dashes), (slug, found)


def test_landing_urls_and_dates_are_the_pages_own(ps):
    _, data, _ = ps
    d = data["document"]
    assert d["landing_url"].endswith("/ps25-12-changes-safeguarding-regime-payments-and-e-money-firms")
    lc = d["lifecycle"]
    assert (lc["published"], lc["published_precision"], lc["published_source"]) == ("2025-08-07", "day", d["landing_url"])
    assert lc["applies_from"] == "2026-05-07" and "Supplementary Regime only" in lc["applies_note"]
    assert "no date" in lc["applies_note"] and "Post-Repeal" in lc["applies_note"]
