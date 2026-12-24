"""Closing paragraphs after a bullet list are their own units, in every FCA document (the ESMA mechanism on the poppler path).

The extractor records each line that starts a block back at the paragraph's own indent after a bullet list
(`FcaLayout.block_starts`, counted as `closing_blocks`); the scheme's `closing_blocks` turns each into an unnumbered
unit; the gate refuses a unit that runs across one. Before this, a closing paragraph was served as the tail of the
list's last bullet (32 cases across the nine documents, found by the unit-landing audit)."""

import copy
import re

import pytest

from common.invariants import check_guidance_document
from common.licensed_fixtures import require
from common.tests.guidance_support import tiered
from sources.fca_guidance.documents import DOCUMENTS
from sources.fca_guidance.export import build
from sources.fca_guidance.tests import conftest
from sources.fca_guidance.tests.order_check import closing_hits

PDFS = {slug: conftest.fixture_pdf(slug) for slug in DOCUMENTS}  # every registered document, by one naming rule
# closing_blocks per document, as recorded in the extraction block
COUNTS = {"fca-payments-approach": 26, "fca-fcg": 0, "fca-cp26-38": 2, "fca-ps25-12": 6, "fca-fg24-6": 0, "fca-ps26-11": 23,
          "fca-ps26-13": 9, "fca-ps26-10": 7, "fca-ps26-12": 78, "fca-cp26-36": 5, "fca-ps26-9": 0, "fca-ps26-18": 1, "fca-fg26-5": 8, "fca-fg26-6": 1, "fca-fg26-7": 0}
# the only recorded starts that begin lowercase: the rest of a sentence whose lead-in came before the list ("... has: •
# knowledge • training  to be able to perform ..."), a real block of its own, not a start cut mid-sentence
LOWERCASE_STARTS = {"fca-payments-approach": [(45, "to be able to perform"), (260, "and the relevant communication")],
                    "fca-ps26-11": [(29, "unless the firm is arranging")],
                    # the byline under the foreword's heading, not the end of a sentence
                    "fca-fg20-1": [(2, "by ")]}
# what the independent poppler detector finds that is NOT served as its own unit, and why
UNSPLIT = {
    # a closing paragraph indented to its bullets' own marker (163pt), inside a nested list: not at the paragraph's indent
    "fca-fcg": [(49, "Where the customer is the beneficiary of a life insurance policy")],
    # not a closing paragraph: a wrapped line of the last bullet that happens to sit at the paragraph's indent
    "fca-ps25-12": [(42, "they did not provide evidence of the uplift that may be required")],
    # not a closing paragraph: a wrapped line of the last bullet (p6, "Communicating transparently ... even / where these are outside the firm's control")
    "fca-fg26-5": [(6, "where these are outside the firm’s control")],
    # not closing paragraphs: wrapped lines of bullets in a list (p7). Entries are compared on the first entry's length (26 characters)
    "fca-fg26-4": [(7, "arrangement on the firm’s:"), (7, "stressed and non-stressed ")],
}


def _units(data):
    return [re.sub(r"\s+", " ", p["text"]) for a in data["articles"] for p in a["paragraphs"]]


@pytest.fixture(scope="module", params=tiered(sorted(PDFS), key=str))
def built(request):
    doc = DOCUMENTS[request.param]
    data, body = build(require(PDFS[request.param]), doc)
    return request.param, doc, data, body


def test_every_fca_scheme_records_and_reads_closing_blocks_and_counts_them(built):
    slug, doc, data, body = built
    assert doc.layout.block_starts and doc.scheme.closing_blocks, slug
    # a pinned count where one is recorded below; a document registered later is held to the consistency checks only
    n = COUNTS.get(slug, len(body.block_starts))
    assert body.exclusions["closing_blocks"] == len(body.block_starts) == n
    assert data["extraction"]["excluded"]["closing_blocks"] == n
    assert check_guidance_document(body, data, doc.scheme, doc.layout, doc.numbered_paragraphs) == []


def test_every_recorded_block_start_begins_a_served_unit(built):
    slug, doc, data, body = built
    units = _units(data)
    headings = [re.compile(r.pattern) for r in doc.scheme.headings]
    for i in body.block_starts:
        if body.lines[i] in doc.scheme.literal_headings or any(h.fullmatch(body.lines[i]) for h in headings):
            continue  # a heading that follows a gap (a letter's underlined sub-heading) starts an article, not a unit
        # the served text joins a compound the PDF wraps after its hyphen ("indicators- personal" -> "indicators-personal")
        head = re.sub(r"\s+", " ", body.lines[i])[:40].replace("- ", "-")
        assert any(u.startswith(head) or (u.split(" ", 1)[1:] and u.split(" ", 1)[1].startswith(head)) for u in units), \
            (slug, body.pages[i], head)


def test_the_independent_poppler_detector_finds_each_closing_paragraph_served_as_its_own_unit(built):
    slug, doc, data, body = built
    units = _units(data)
    hits = closing_hits(body, doc, PDFS[slug])
    unsplit = [(pg, t) for pg, t in hits if not any(u.startswith(re.sub(r"\s+", " ", t)[:50]) for u in units)]
    # a document declares its own exceptions as UNSPLIT_CLOSING in its module (this table is not edited per document)
    expected = UNSPLIT.get(slug) or conftest.doc_attr(slug, "UNSPLIT_CLOSING", [])
    assert [(pg, t[:len(expected[0][1]) if expected else 0]) for pg, t in unsplit] == [(pg, t) for pg, t in expected], slug


def test_the_32_closing_paragraphs_the_audit_found_are_now_their_own_units():
    """6 (Approach Document) + 1 (FCG) + 4 (PS25/12) + 5 (PS26/11) + 3 (PS26/13) + 2 (PS26/10) + 11 (PS26/12) + 1 (PS26/18) + 1 (FG26/5, a wrapped bullet line) = 34; 31 are split,
    the other two are the documented exceptions above."""
    total = split = 0
    for slug, pdf in PDFS.items():
        if slug not in COUNTS:  # the audit total is over the documents pinned above
            continue
        doc = DOCUMENTS[slug]
        data, body = build(require(pdf), doc)
        units = _units(data)
        hits = closing_hits(body, doc, pdf)
        total += len(hits)
        split += sum(1 for _, t in hits if any(u.startswith(re.sub(r"\s+", " ", t)[:50]) for u in units))
    assert (total, split) == (34, 31)


def test_a_closing_block_merged_back_into_its_list_fails_the_gate(built):
    slug, doc, data, body = built
    n = doc.numbered_paragraphs
    if COUNTS.get(slug, len(body.block_starts)) == 0:
        # FCG and FG24/6 record no closing block: nothing to merge back, and no closing unit was produced
        assert body.block_starts == []
        return
    # merge each of the first closing units back into the unit before it, one at a time: every one fails
    tried = 0
    for a_i, a in enumerate(data["articles"]):
        for k, q in enumerate(a["paragraphs"]):
            if k and q["number"] == "" and q["id"].split(".")[-1].startswith("u") and "•" in a["paragraphs"][k - 1]["text"]:
                mutated = copy.deepcopy(data)
                prev = mutated["articles"][a_i]["paragraphs"][k - 1]
                prev["text"] = prev["text"] + " " + q["text"]
                del mutated["articles"][a_i]["paragraphs"][k]
                problems = check_guidance_document(body, mutated, doc.scheme, doc.layout, n)
                assert any("runs across the start of a closing block" in x for x in problems), (slug, q["id"], problems[:2])
                tried += 1
                if tried == 5:
                    return
    # a document whose lists all end their section has no closing paragraph to merge back, and says so in its module
    assert tried >= 1 or conftest.doc_attr(slug, "NO_CLOSING_AFTER_LIST", False), slug


def test_no_block_start_begins_mid_sentence_except_the_three_that_finish_a_lead_in_sentence_after_a_list(built):
    """A recorded start never begins lowercase (a lettered label "a)" aside), except the named continuations of a lead-in
    sentence that sits above the list: a dash that wraps mid-sentence ("– particularly ...") is not a bullet, so it does not
    open a phantom list whose next line would be recorded here (PS26/12 3.66, p38, p43: 81 recorded, three wrong)."""
    slug, doc, data, body = built
    found = [(body.pages[i], body.lines[i]) for i in body.block_starts
             if body.lines[i][:1].islower() and not re.match(r"[a-z]\) ", body.lines[i])]
    want = LOWERCASE_STARTS.get(slug, [])
    assert len(found) == len(want), (slug, found)
    for (pg, text), (wpg, start) in zip(found, want):
        assert pg == wpg and text.startswith(start), (slug, pg, text)
