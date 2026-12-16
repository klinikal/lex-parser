"""ESMA35-24871704-2922 (knowledge and competence under MiCA), committed fixture.

New shapes: a PDF with NO table tags (two tables found by their printed headings and read from
text positions), a footnote number set on a heading at a size larger than a footnote number,
lettered definitions as points of paragraph 4, and an Annex of illustrative examples whose
paragraphs continue the numbering under unnumbered sub-headings.
"""

import copy
import dataclasses
from pathlib import Path

import pytest

from common.invariants import check_guidance_document
from common.ordered import unexplained
from sources.esma.documents import DOCUMENTS
from sources.esma.export import build
from common.tests.guidance_support import esma_served_tokens as served_tokens

FIX = Path(__file__).parent / "fixtures"
PDF = FIX / "ESMA35-24871704-2922.pdf"
DOC = DOCUMENTS["esma35-24871704-2922"]
SEQUENCE = FIX / "ESMA35-24871704-2922.poppler-sequence.txt"
WORDS = FIX / "ESMA35-24871704-2922.poppler-words.txt"


@pytest.fixture(scope="module")
def built():
    return build(PDF, DOC)


@pytest.fixture
def fresh(built):
    data, body = built
    return copy.deepcopy(data), body


def problems(data, body):
    return check_guidance_document(body, data, DOC.scheme, DOC.layout, DOC.numbered_paragraphs)


def fires(found, *needles):
    missing = [n for n in needles if not any(n in p for p in found)]
    assert not missing, f"no message contains {missing}; got {[p[:100] for p in found[:6]]}"


def paragraphs(data):
    return {p["id"]: p for a in data["articles"] for p in a["paragraphs"]}


def test_a_pdf_with_no_table_tags_still_gives_rows(built):
    data, body = built
    rows = [p["text"].split(" | ")[0] for a in data["articles"] for p in a["paragraphs"] if ".r" in p["id"]]
    assert rows == ["ESMA Regulation", "IDD", "MiCA", "MiFID II", "EU", "ESFS", "ESMA"]
    assert DOC.layout.untagged_tables == ("2.1 Legislative references", "2.2 Abbreviations")
    assert body.table_problems == []


def test_a_footnote_number_on_a_heading_is_found(built):
    """Footnote 4 is set at 10.5pt on a 16pt heading: larger than a footnote number, smaller and
    raised against the word before it."""
    data, body = built
    assert sorted(body.footnotes) == list(range(1, 14))
    assert {n: p for n, p, _ in body.positional_markers}[4] == 8
    assert "competence4" not in str(data["articles"]) and "5 Guidelines for the criteria" in str(data["extraction"])


def test_lettered_definitions_are_points_of_paragraph_four(built):
    data, _ = built
    p4 = paragraphs(data)["p4"]
    assert [x["key"] for x in p4["points"]] == list("abcdefg")
    assert p4["points"][0]["label"] == "paragraph 4(a)" and p4["points"][0]["text"].startswith("‘Staff’ means")


def test_annex_examples_continue_the_numbering_under_unnumbered_headings(built):
    data, _ = built
    titles = [a["title"] for a in data["articles"]]
    assert "Examples relating to the scope of the guidelines" in titles
    art = next(a for a in data["articles"] if a["title"] == "Examples relating to the scope of the guidelines")
    assert [p["number"] for p in art["paragraphs"]] == ["29"] and [x["key"] for x in art["paragraphs"][0]["points"]] == list("abcd")


def test_a_cross_reference_wrapped_onto_a_line_start_is_declared_prose(built):
    data, _ = built
    assert "paragraph 18. This should be demonstrated" in paragraphs(data)["p19"]["text"]
    assert DOC.scheme.prose_line_starts == ("18. This should be demonstrated",)


def test_a_merged_definition_point_fails(fresh):
    data, body = fresh
    p4 = paragraphs(data)["p4"]
    p4["points"][0]["text"] += " " + p4["points"][1]["text"]
    del p4["points"][1]
    fires(problems(data, body), "served markers differ from the source's")


def wrapped_joined(tokens):
    out = []
    for t in tokens:
        if out and len(out[-1]) > 1 and out[-1].endswith("-") and t[:1].islower():
            out[-1] += t
        else:
            out.append(t)
    return out


def vs_reference(data):
    return unexplained(SEQUENCE.read_text(encoding="utf-8").split(), wrapped_joined(served_tokens(data)), set(), [], [],
                       moved_numbers=True, moved_window=DOC.layout.moved_number_window,
                       moved_runs=DOC.layout.moved_number_runs)


def test_a_heading_footnote_marker_is_read_only_for_the_declared_number():
    """Footnote 4 sits on a 16pt heading at 10.5pt. The raised-and-smaller rule reads it for the numbers the
    layout declares; with none declared the page fails loudly instead of the rule applying everywhere."""
    from common.narrative_pdf import extract_body

    assert DOC.layout.heading_footnote_markers == (4,)
    with pytest.raises(ValueError, match="footnote 4 has 0 body-side"):
        extract_body(PDF, dataclasses.replace(DOC.layout, heading_footnote_markers=()))
    data, body = build(PDF, DOC)
    out = check_guidance_document(body, data, DOC.scheme, dataclasses.replace(DOC.layout, heading_footnote_markers=(4, 99)),
                                  DOC.numbered_paragraphs)
    assert any("declares footnote 99 as a heading marker" in p for p in out), out


def test_runs_of_moved_numbers_are_an_opt_in():
    """poppler prints paragraph numbers 19 and 20 together ahead of 19's bullet list: allowed only because
    this layout declares `moved_number_runs`; without it a run is a difference."""
    assert DOC.layout.moved_number_runs is True
    data, _ = build(PDF, DOC)
    tokens = wrapped_joined(served_tokens(data))
    reference = SEQUENCE.read_text(encoding="utf-8").split()
    window = DOC.layout.moved_number_window
    assert unexplained(reference, tokens, set(), [], [], moved_numbers=True, moved_window=window, moved_runs=True) == []
    assert unexplained(reference, tokens, set(), [], [], moved_numbers=True, moved_window=window, moved_runs=False)


# --- closing paragraphs after a list of points (they must not land inside the last point) -------

def closing(data, number):
    """The unnumbered paragraphs that follow numbered paragraph `number`, up to the next numbered one."""
    out, seen = [], False
    for a in data["articles"]:
        for p in a["paragraphs"]:
            if p["number"] == number:
                seen = True
            elif seen and p["number"]:
                return out
            elif seen:
                out.append(p)
    return out


def test_paragraph_18_keeps_its_two_back_referring_introductions_as_their_own_paragraphs(built):
    """The (j) list ends at "...in relation to which the information is provided." The two unindented
    blocks after it ("For the purposes of a. above ...") are closing paragraphs with their own bullets,
    not bullets 6-12 of (j) and not (a)'s."""
    data, _ = built
    p18 = paragraphs(data)["p18"]
    j = next(q for q in p18["points"] if q["key"] == "j")
    assert j["text"].endswith("in relation to which the information is provided.") and j["sub_points"] == []
    first, second = closing(data, "18")
    assert first["text"].startswith("For the purposes of a. above, the key risks to be considered")
    assert [b["text"] for b in first["points"]][:2] == ["volatility;", "cyber security risks, such as risks of hacks and theft of clients’ crypto-assets;"]
    assert second["text"].startswith("For the purposes of a. above and, more specifically, the understanding of the key features")
    assert len(first["points"]) == 5 and len(second["points"]) == 7


def test_paragraphs_21_and_26_keep_their_unnumbered_closing_paragraphs_out_of_the_last_point(built):
    data, _ = built
    p21, p26 = paragraphs(data)["p21"], paragraphs(data)["p26"]
    assert p21["points"][-1]["text"].endswith("potential related risks for investors.")
    assert "For example" not in p26["points"][-1]["text"]
    a, b = closing(data, "21")
    assert a["text"].startswith("For example, staff giving information") and b["text"].startswith("Crypto-asset service providers should ensure that their staff")
    c, d = closing(data, "26")
    assert c["text"].startswith("For example, staff giving advice") and d["text"].startswith("Crypto-asset service providers should ensure that their staff giving advice")


def test_block_starts_are_read_from_the_page_not_guessed(built):
    _, body = built
    assert DOC.layout.block_starts and DOC.scheme.closing_blocks
    assert body.exclusions["closing_blocks"] == 6 == len(body.block_starts)  # counted in the extraction block
    starts = [body.lines[i] for i in body.block_starts]
    assert [x[:19] for x in starts] == ["For the purposes of", "For the purposes of", "For example, staff ",
                                        "Crypto-asset servic", "For example, staff ", "Crypto-asset servic"]
    assert starts[0].startswith("For the purposes of a. above, the key risks") and starts[1].startswith(
        "For the purposes of a. above and, more specifically")


def test_a_closing_paragraph_merged_into_the_last_point_fails_the_gate(fresh):
    """The one-block-per-unit rule: pull the first closing paragraph back into (j) and the unit runs
    across the start of a block."""
    data, body = fresh
    art = next(a for a in data["articles"] if a["number"] == "5.2")
    p18 = next(p for p in art["paragraphs"] if p["number"] == "18")
    first = closing(data, "18")[0]
    j = next(q for q in p18["points"] if q["key"] == "j")
    j["text"] += " " + first["text"]
    art["paragraphs"].remove(first)
    out = problems(data, body)
    assert any("runs across the start of a closing block" in p for p in out), out


def test_closing_blocks_need_the_layout_to_record_them():
    """Without `block_starts` nothing is recorded, so the scheme's `closing_blocks` finds no block and the
    closing text would be glued to the point: the scheme alone changes nothing."""
    import dataclasses
    from common.narrative_pdf import extract_body

    body = extract_body(PDF, dataclasses.replace(DOC.layout, block_starts=False))
    assert body.block_starts == []


def test_closing_paragraphs_and_their_bullets_have_unique_labels_and_the_extraction_counts_them(built):
    """Labels carry a per-article ordinal ("section 5.2 (unnumbered paragraph 1)"), so no two closing
    paragraphs, nor their bullets, share a citation; the count of blocks is in the extraction block."""
    data, _ = built
    labels = []
    for a in data["articles"]:
        for p in a["paragraphs"]:
            labels.append(p["label"])
            labels += [b["label"] for b in p["points"]]
    assert len(labels) == len(set(labels)), [x for x in set(labels) if labels.count(x) > 1][:4]
    art = next(a for a in data["articles"] if a["number"] == "5.2")
    closing_here = [p for p in art["paragraphs"] if not p["number"]]
    assert [p["label"] for p in closing_here] == [f"section 5.2 (unnumbered paragraph {k})" for k in (1, 2, 3, 4)]
    assert closing_here[0]["points"][0]["label"] == "section 5.2 (unnumbered paragraph 1) bullet 1"
    assert data["extraction"]["excluded"]["closing_blocks"] == 6
