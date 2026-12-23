"""The mutation checks, once: a net that reports nothing is indistinguishable from one that does nothing, so each net is shown
to fire on a real document with one thing wrong in it. These were repeated per document (11 to 22 times); the nets are the
common modules', so one real document per publisher (the committed EBA and ESMA fixtures, plus FCA and JMLSG where fetched) is enough.

  gate     common/invariants.py::check_guidance_document: a changed word, a dropped section, a dropped paragraph
  ordered  common/ordered.py::unexplained: a split, a glue, a repeat, a dropped word, two swapped words
  landing  common/landing.py: a paragraph served on the end of the one before, one cut mid-line, and the three real faults
"""

import copy
import json
import re

import pytest

from common.invariants import check_guidance_document
from common.landing_faults import merge_into_previous, split_inside
from common.ordered import served_tokens, unexplained
from common.tests.guidance_support import built, esma_served_tokens, fixtures_dir, tiered
from common.tests.test_guidance_sections_landing import _landing

GATE_CASES = [("eba", "eba-gl-2019-02"), ("esma", "esma35-43-3448"), ("fca", "fca-ps26-12"), ("jmlsg", "jmlsg-part-1"),
              ("jmlsg", "jmlsg-part-2")]  # part 2 has the annexes and appendices


def _gate(case, data):
    doc, _, body, _ = built(*case)
    return check_guidance_document(body, data, doc.scheme, None if case[0] == "jmlsg" else doc.layout, doc.numbered_paragraphs)


def _a_paragraph(data, min_words=12):
    return next(p for a in data["articles"] for p in a["paragraphs"] if p["number"] and len(re.findall(r"[a-z]{6,}", p["text"])) >= 2
                and len(p["text"].split()) >= min_words)


@pytest.mark.parametrize("case", tiered(GATE_CASES))
def test_a_changed_word_a_glue_a_dropped_section_and_a_dropped_paragraph_fail_the_gate(case):
    _, data, _, _ = built(*case)
    assert _gate(case, data) == []
    changed = copy.deepcopy(data)
    p = _a_paragraph(changed)
    word = re.search(r"[a-z]{6,}", p["text"]).group(0)
    p["text"] = p["text"].replace(word, word + "x", 1)
    assert any("not found in the body" in x for x in _gate(case, changed))
    glued = copy.deepcopy(data)
    p = _a_paragraph(glued)
    p["text"] = p["text"].replace(" the ", "the ", 1) if " the " in p["text"] else p["text"].replace(" ", "", 1)
    assert _gate(case, glued)
    dropped = copy.deepcopy(data)
    victim = next(a for a in dropped["articles"][1:] if a["paragraphs"])
    dropped["articles"] = [a for a in dropped["articles"] if a["id"] != victim["id"]]
    assert any(victim["id"] in x and "missing" in x for x in _gate(case, dropped)), _gate(case, dropped)[:3]
    numbered = copy.deepcopy(data)
    art = next(a for a in numbered["articles"] if sum(1 for p in a["paragraphs"] if p["number"]) >= 2)
    art["paragraphs"].remove(next(p for p in art["paragraphs"] if p["number"]))
    assert _gate(case, numbered)


@pytest.mark.parametrize("case", tiered(GATE_CASES))
def test_a_dropped_last_unit_fails_the_gate(case):
    """The last unit (an annex or appendix where the document has them) is as gated as the first: dropped, the run fails."""
    _, data, _, _ = built(*case)
    dropped = copy.deepcopy(data)
    victim = dropped["articles"].pop()
    assert any(victim["id"] in x for x in _gate(case, dropped)), (victim["id"], _gate(case, dropped)[:3])


def _table_rows(data):
    """The first article holding two or more table-row units (ESMA prints a table as one unit per row, id `...rN`)."""
    for art in data["articles"]:
        rows = [p for p in art["paragraphs"] if ".r" in p["id"]]
        if len(rows) >= 2:
            return art, rows
    return None, []


ESMA_TABLE_CASES = [("esma", slug) for slug in ("esma35-43-3448", "esma35-43-3172", "esma35-24871704-2922", "esma75-453128700-1039",
                                                "esma75-223375936-6132")]


# two table documents guard the net in the per-change suite; the rest are document verification
@pytest.mark.parametrize("case", [pytest.param(c, id=c[1], marks=() if c[1] in ("esma35-43-3448", "esma35-24871704-2922")
                                               else pytest.mark.documents) for c in ESMA_TABLE_CASES])
def test_a_merged_table_row_fails_the_gate_and_a_wrong_row_count_fails_the_extraction(case):
    import dataclasses

    from common.narrative_pdf import extract_body

    doc, data, _, pdf = built(*case)
    assert _gate(case, data) == []
    merged = copy.deepcopy(data)
    art, rows = _table_rows(merged)
    assert rows, "a document registered here prints a table"
    rows[0]["text"] += " | " + rows[1]["text"]
    art["paragraphs"].remove(rows[1])
    assert _gate(case, merged)
    counts = list(doc.layout.table_row_counts)
    counts[-1] -= 1  # as if two rows were one
    wrong = dataclasses.replace(doc.layout, table_row_counts=tuple(counts))
    assert extract_body(pdf, wrong).table_problems


def test_a_dropped_table_word_is_caught_in_a_declared_table_block():
    """The block poppler reads column by column is compared as a bag: a word dropped from one row still fails."""
    case = ("esma", "esma35-43-3448")
    _, data, body, _ = built(*case)
    data = copy.deepcopy(data)
    row = next(p for a in data["articles"] for p in a["paragraphs"] if ".r" in p["id"] and " " in p["text"].split(" | ")[-1])
    cells = row["text"].split(" | ")
    cells[-1] = " ".join(cells[-1].split()[1:])
    row["text"] = " | ".join(cells)
    assert _problems(case, data, body, *_ordered(case)[2:])


def test_the_vocabulary_net_fires_on_a_split_no_heuristic_proposed():
    """`every served word is a word an independent engine reads` reports nothing on a clean document; shown here to fire on one
    with a kerning-style split ("acti ons")."""
    from common.tests.test_guidance_documents import _reference_stem, _served_words

    case = ("eba", "eba-gl-2019-02")
    _, data, _, _ = built(*case)
    data = copy.deepcopy(data)
    reference = set((fixtures_dir("eba") / f"{_reference_stem(case)}.poppler-words.txt").read_text(encoding="utf-8").split())
    p = next(p for a in data["articles"] for p in a["paragraphs"] if "actions" in p["text"])
    p["text"] = p["text"].replace("actions", "acti ons", 1)
    assert _served_words(data) - reference


# ---- ordered: the served words against the committed poppler sequence --------------------------------------------

def _ordered(case):
    from sources.eba.poppler_cases import CASES

    _, data, body, _ = built(*case)
    data = copy.deepcopy(data)  # the build is cached for the session: never mutate it
    if case[0] == "eba":
        c = CASES[case[1]]
        return data, body, (fixtures_dir("eba") / f"{c['fixture']}.poppler-sequence.txt"), c["tables"], c["artefacts"]
    return data, body, fixtures_dir("esma") / "ESMA35-43-3448.poppler-sequence.txt", [("ESMA Regulation", "to a client.", False)], []


def _problems(case, data, body, ref, tables, artefacts):
    tokens = esma_served_tokens(data) if case and case[0] == "esma" else served_tokens(data)
    return unexplained(ref.read_text(encoding="utf-8").split(), tokens, set(body.footnotes) if case is None or case[0] == "eba" else set(), tables, artefacts)


ORDERED = [("eba", "eba-gl-2019-02"), ("esma", "esma35-43-3448")]
MUTATIONS = {
    "a split into two existing words": lambda t: t.replace("should ensure", "should en sure", 1) if "should ensure" in t else t.replace(" the ", " th e ", 1),
    "a glue": lambda t: t.replace(" the ", "the ", 1),
    "a repeat": lambda t: t.replace(" the ", " the the ", 1),
    "a dropped word": lambda t: t.replace(" the ", " ", 1),
    "two swapped words": lambda t: " ".join(t.split()[1:2] + t.split()[:1] + t.split()[2:]),
}


@pytest.mark.parametrize("case", ORDERED, ids=lambda c: c[1])
def test_an_unmutated_document_equals_the_independent_reading_in_order(case):
    data, body, *rest = _ordered(case)
    assert _problems(case, data, body, *rest) == []


@pytest.mark.parametrize("name", MUTATIONS)
@pytest.mark.parametrize("case", ORDERED, ids=lambda c: c[1])
def test_a_split_a_glue_a_repeat_a_dropped_and_a_swapped_word_are_caught(case, name):
    """A split into two EXISTING words ("account able", "can not") leaves the word SET unchanged, which was the first version of
    this net's blind spot; the ordered alignment sees it."""
    data, body, *rest = _ordered(case)
    p = next(p for a in data["articles"] for p in a["paragraphs"] if p["number"] and " the " in p["text"] and len(p["text"].split()) > 12)
    before = p["text"]
    p["text"] = MUTATIONS[name](before)
    assert p["text"] != before
    assert _problems(case, data, body, *rest), (case, name)


def test_a_declared_artefact_that_explains_nothing_fails():
    """A dead declaration would hide a future difference of the same shape (EBA/GL/2017/11's heading 6.3 and GL/2021/02's
    'Identifying the beneficial owner...' were both dead once heading removal improved)."""
    data, body, ref, tables, artefacts = _ordered(("eba", "eba-gl-2019-02"))
    problems = _problems(None, data, body, ref, tables, list(artefacts) + [(("no", "such", "difference"), ())])
    assert any("explained no difference" in p for p in problems), problems


@pytest.mark.documents  # EBA-GL-2021-02 is not the representative EBA document
def test_a_hyphen_difference_in_an_undeclared_word_is_not_explained():
    """poppler's spaced/joined hyphens are tolerated for DECLARED compounds only."""
    from sources.eba.poppler_cases import CASES

    _, data, body, _ = built("eba", "eba-gl-2021-02")
    c = CASES["eba-gl-2021-02"]
    ref = (fixtures_dir("eba") / f"{c['fixture']}.poppler-sequence.txt").read_text(encoding="utf-8").split()
    strict = unexplained(ref, served_tokens(data), set(body.footnotes), c["tables"], c["artefacts"], c.get("on_headings", ()), compounds=())
    assert any("risksensitive" in p or "noncooperative" in p for p in strict), strict[:3]


# ---- landing ---------------------------------------------------------------------------------------------------------

# (case, unit moved, the unit before it, its printed marker)
LANDING = [(("eba", "eba-gl-2019-02"), "p35", "p34", "35."), (("esma", "esma35-1872330276-2031"), "p36", "p35", "36."),
           (("fca", "fca-ps26-12"), "p2.10", "p2.9", "2.10")]


@pytest.mark.parametrize("case,unit,before,marker", LANDING, ids=lambda v: v[1] if isinstance(v, tuple) else str(v))
def test_a_paragraph_served_on_the_end_of_the_one_before_is_caught(case, unit, before, marker):
    """The word stream is identical to the real one, so the ordered check and the gate's word checks pass it."""
    _, data, _, _ = built(*case)
    mutated = merge_into_previous(data, unit)
    assert served_tokens(mutated) == served_tokens(data)
    assert any(p.startswith(f"{before}: marker '{marker}'") or (before in p and f"'{marker}'" in p) for p in _landing(case, mutated).problems)


@pytest.mark.parametrize("case,unit,before,marker", LANDING, ids=lambda v: v[1] if isinstance(v, tuple) else str(v))
def test_a_paragraph_cut_mid_line_into_two_units_is_caught(case, unit, before, marker):
    _, data, _, _ = built(*case)
    problems = _landing(case, split_inside(data, unit, 7)).problems
    assert any(f"{unit}.cut" in p and "does not start at the start of a poppler line" in p for p in problems)


@pytest.mark.parametrize("name,case,expect", [
    ("esma-2922-closing-block", ("esma", "esma35-24871704-2922"), "blank line before 'Crypto-asset service providers should ensure'"),
    ("esma-1039-closing-block", ("esma", "esma75-453128700-1039"), "list of 3 markers from 'a)'"),
    ("esma-6132-pre-roman", ("esma", "esma75-223375936-6132"), "list of 6 markers from 'i.'"),
])
def test_the_real_esma_faults_are_caught(name, case, expect):
    """`fixtures/faults/*.json` are real pre-fix outputs: closing paragraphs after a list, lettered lists and paragraphs
    not split, and roman points."""
    data = json.loads((fixtures_dir("esma") / "faults" / f"{name}.json").read_text(encoding="utf-8"))
    assert any(expect in p for p in _landing(case, data).problems)


def test_fg24_6_questions_served_on_the_end_of_a_paragraph_are_caught():
    """The real pre-fix FG24/6 output: Q2, Q4, Q6, Q7, Q8 and Q10 inside paragraphs 2.12, 2.19, 2.28, 2.32, 2.34, 2.38. The
    fault file is derived from the FCA PDF, so it is not shipped: the test skips when it is absent."""
    from common.licensed_fixtures import require

    path = require(fixtures_dir("fca") / "faults" / "fca-fg24-6-pre-96.json")
    problems = _landing(("fca", "fca-fg24-6"), json.loads(path.read_text(encoding="utf-8"))).problems
    for unit, q in (("p2.12", "Q2:"), ("p2.19", "Q4:"), ("p2.28", "Q6:"), ("p2.38", "Q10:")):
        assert any(p.startswith(f"{unit}: marker '{q}'") for p in problems), (unit, problems)
    assert any("not served as units (not units: ['Q2:', 'Q4:', 'Q6:', 'Q7:', 'Q8:', 'Q10:']" in p for p in problems), problems


def test_a_hyphen_difference_is_tolerated_only_for_a_declared_compound():
    """Synthetic tokens: poppler's spaced hyphen is explained for a DECLARED compound, never for an undeclared word."""
    ref, srv = ["the", "risk", "sensitive", "firm"], ["the", "risk-sensitive", "firm"]
    assert unexplained(ref, srv, set(), compounds=()) != []
    assert unexplained(ref, srv, set(), compounds=("risk-sensitive",)) == []
