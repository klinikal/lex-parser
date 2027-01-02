"""EBA/GL/2022/15 against the real PDF (committed under tests/fixtures).

Every expectation below was read off the PDF itself, not off the parser's
output: the paragraph run 1-54, the printed double space in "47.  In
addition", the cross-reference "4.32 to 4.37" that starts a wrapped line,
the nested `a.` list under 18(c), the roman list under 20.
"""

import re

from sources.eba.scheme import LAYOUT


def _paragraphs(narrative):
    return {p.number: p for a in narrative.articles for p in a.paragraphs}


def test_exactly_paragraphs_1_to_54_continuous(parsed):
    _, narrative, _ = parsed
    numbers = [p.number for a in narrative.articles for p in a.paragraphs if p.number]
    assert numbers == [str(n) for n in range(1, 55)]


def test_para_47_is_found_despite_its_printed_double_space(parsed):
    _, narrative, _ = parsed
    p = _paragraphs(narrative)["47"]
    assert p.text.startswith("In addition to the EBA Risk Factors Guidelines")
    assert p.label == "paragraph 47"
    assert [pt.key for pt in p.points] == ["a", "b"]


def test_cross_reference_at_a_wrapped_line_start_is_not_a_heading(parsed):
    _, narrative, data = parsed
    assert not any(h.startswith("4.32") for h in data["extraction"]["headings"])
    assert "4.32 to 4.37 of those Guidelines" in _paragraphs(narrative)["47"].text
    assert "4.32 to 4.37 of the EBA Risk Factors Guidelines" in _paragraphs(narrative)["48"].text


def test_headings_are_exactly_the_printed_ones(parsed):
    _, narrative, data = parsed
    headings = data["extraction"]["headings"]
    assert headings[0] == "1. Compliance and reporting obligations"  # wrapped over two lines
    assert "2. Subject matter, scope and definitions" in headings
    assert [h.split(" ")[0] for h in headings if h[0] == "4" and "." in h.split(" ")[0] and h.split(" ")[0] != "4."] == [
        "4.1", "4.1.1", "4.1.2", "4.1.3", "4.1.4", "4.2", "4.2.1", "4.2.2", "4.2.3", "4.2.4",
        "4.3", "4.4", "4.5", "4.5.1", "4.5.2", "4.6", "4.7",
    ]
    # The lowest heading is the Article; paragraph 9 sits under 4.1.1, not 4.1.
    art = next(a for a in narrative.articles if any(p.number == "9" for p in a.paragraphs))
    assert art.number == "4.1.1" and art.label == "section 4.1.1"
    assert art.title == "Policies and procedures relating to remote customer onboarding"


def _tree(points):
    return [(p.key, _tree(p.sub_points)) for p in points]


def test_points_nest_correctly(parsed):
    _, narrative, _ = parsed
    P = _paragraphs(narrative)
    assert [k for k, _ in _tree(P["9"].points)] == list("abcde")
    assert [k for k, _ in _tree(P["14"].points)] == list("abcde")
    # 18(c) holds its own a.-d. list; 18(a), (b) hold none
    assert _tree(P["18"].points) == [("a", []), ("b", []), ("c", [(k, []) for k in "abcd"])]
    # 19(b) holds a.-e.
    assert _tree(P["19"].points) == [("a", []), ("b", [(k, []) for k in "abcde"])]
    # 20: roman i.-v. directly under the paragraph (i. is NOT the ninth letter)
    assert _tree(P["20"].points) == [(k, []) for k in ("i", "ii", "iii", "iv", "v")]
    assert P["18"].points[2].sub_points[0].label == "paragraph 18(c)(a)"
    assert P["18"].points[2].sub_points[0].id == "p18.c.a"
    assert P["14"].points[0].label == "paragraph 14(a)" and P["14"].points[0].id == "p14.a"


def test_list_continues_across_a_page_break(parsed):
    _, narrative, _ = parsed
    # paragraph 27's a) is on page 16, its b) and c) on page 17
    assert [pt.key for pt in _paragraphs(narrative)["27"].points] == ["a", "b", "c"]


def test_unnumbered_date_of_application_and_para_8_definition_are_kept(parsed):
    _, narrative, _ = parsed
    unnumbered = [p for a in narrative.articles for p in a.paragraphs if not p.number]
    assert [p.text for p in unnumbered] == ["These Guidelines apply from 02.10.2023."]
    assert unnumbered[0].label == "Date of application (unnumbered paragraph)"
    text = _paragraphs(narrative)["8"].text
    assert "Biometric data" in text and "facial images or dactyloscopic data, which is obtained" in text


def test_words_once_split_by_extraction_are_whole_and_need_no_repair(parsed):
    """pypdf 6 split these words ("r emote", "staf f"); the layout declares no repair for them now."""
    body, narrative, data = parsed
    assert "a remote customer onboarding solution only once" in _paragraphs(narrative)["17"].text
    assert "wider internal control system" in _paragraphs(narrative)["17"].text
    for split in ("staf f", "r emote", "intern al", "inf ormation", "a ccount", "regardi ng", "th ese", "para graph",
                  "custom er", "tha t", "train ed", "th e ", "finan cial", "Factor s", "suffi cient", "informe d",
                  "A dditional", "201 5/849"):
        assert not re.search(rf"(?<!\w){re.escape(split.strip())}(?!\w)", body.text), split
    assert data["extraction"]["word_repairs"] == []


def test_no_stray_fragments_remain(parsed):
    """Every one- or two-letter token left in the served text is a real word,
    a defined abbreviation or a list reference — so a split the repair did
    not cover would show up here as a new entry."""
    from common.invariants import _guidance_units

    allowed = {"a", "an", "as", "at", "be", "by", "do", "if", "in", "is", "it", "no", "of", "on",
               "or", "so", "to", "up", "eu", "ad", "ip", "eg", "s", "b", "c", "d", "e", "i", "ii"}
    _, _, data = parsed
    seen = set()
    for _, text in _guidance_units(data["articles"]):
        for tok in text.split():
            core = re.sub(r"\W", "", tok)
            if core.isalpha() and len(core) <= 2:
                seen.add(core.lower())
    assert seen <= allowed, seen - allowed


def test_no_running_headers_or_glued_footnote_numbers(parsed):
    body, narrative, data = parsed
    served = " ".join(t for t in (p.text for a in narrative.articles for p in a.paragraphs))
    assert "FINAL REPORT" not in served and "REMOTE CUSTOMER ONBOARDING SOLUTIONS" not in served
    assert "Directive (EU) 2015/849 to onboard new customers" in _paragraphs(narrative)["5"].text  # was "... 2015/849 10 to"
    assert "Regulation (EU) No 1093/2010. In accordance" in _paragraphs(narrative)["1"].text  # was "... 1093/2010 9 ."
    assert "Risk Factors Guidelines, in particular" in _paragraphs(narrative)["47"].text  # was "Guidelines16,"
    assert "EBA Guidelines on ICT and security risk management;" in _paragraphs(narrative)["14"].points[3].text  # was "...management\n13;"
    # footnote text itself is excluded, and counted
    assert "europa.eu" not in served and "consilium" not in served
    assert body.exclusions == {
        "header_lines": 15, "page_number_lines": 15, "footnote_lines": 14,
        "footnote_markers": 10, "word_repairs": 0,
    }
    assert sorted(body.footnotes) == list(range(9, 19))
    assert LAYOUT.footnote_first == 9


def test_picture_s_is_one_word(parsed):
    """Real text: 2022/15 prints "the picture(s) retrieved"; pypdf read "picture (s)"."""
    _, narrative, _ = parsed
    text = " ".join(p.text for a in narrative.articles for p in a.paragraphs)
    text += " ".join(x.text for a in narrative.articles for p in a.paragraphs for x in p.points)
    assert "the picture(s) retrieved" in text and "picture (s)" not in text
