"""Guard-rail and shape tests for the consolidated-text walker.

Hand-built snippets, deliberately: these pin the walker's behaviour on shapes
and error paths that must hold with no fetched document present (CI has none).
Whether a real consolidated text is parsed correctly is asserted against the
real document in test_generic_invariants.py (which now routes consolidated
files through this walker) and against the PDF in the QA recorded in the PR.
"""

from pathlib import Path

import pytest
from bs4 import BeautifulSoup

from sources.eu import consolidated
from sources.eu.definitions import extract_definitions
from sources.eu.export import to_json
from sources.eu.resolve import resolve

ARROW = '<p class="arrow"><a title="32018L0843">►M1</a></p>'
ACTS_TABLE = (
    "<table><tr><td>" + ARROW + '</td><td><p class="title-fam-member-star">'
    "DIRECTIVE (EU) 2018/843 OF THE EUROPEAN PARLIAMENT of 30 May 2018</p></td></tr></table>"
)


def marker(label, celex="32018L0843", change="INSERTED"):
    if label == "B":
        return '<p class="modref"><a title="32015L0849">▼B</a></p>'
    return f'<p class="modref"><a title="{celex}: {change}">▼{label}</a></p>'


def grid(key, content):
    return (
        '<div class="grid-container grid-list"><div class="list grid-list-column-1">'
        f'<span>({key}) </span></div><div class="grid-list-column-2">{content}</div></div>'
    )


def numbered(no, inner):
    return (
        f'<div class="norm"><span class="no-parag">{no}.  </span>'
        f'<div class="norm inline-element">{inner}</div></div>'
    )


def article(suffix, body):
    return (
        f'<div class="eli-subdivision" id="art_{suffix}">'
        f'<p class="title-article-norm">Article {suffix}</p>{body}</div>'
    )


def doc(*parts, annexes=""):
    return BeautifulSoup(
        f"<html><body>{ACTS_TABLE}<div class='eli-subdivision' id='enc_1'>{''.join(parts)}</div>{annexes}</body></html>",
        "html.parser",
    )


def parse(*parts):
    return consolidated.parse_articles(doc(*parts))


def test_numbered_paragraph_nested_points_labels_and_closing_text():
    body = numbered(
        1,
        '<p class="norm inline-element">Lead:</p>'
        + grid("a", '<p class="norm">first;</p>')
        + grid(
            "b",
            '<p class="norm">second:</p>' + grid("i", '<p class="norm">deep;</p>') + '<p class="norm">after deep.</p>',
        )
        + '<p class="norm">Closing words.</p>',
    )
    (art,) = parse(article("5", body))
    (para,) = art.paragraphs
    assert (para.id, para.number, para.label) == ("005.001", "1", "Article 5(1)")
    assert para.text == "Lead:"
    assert para.trailing_text == "Closing words."
    a, b = para.points
    assert (a.id, a.key, a.label, a.text) == ("005.001.point_a", "a", "Article 5(1)(a)", "first;")
    (deep,) = b.sub_points
    assert (deep.id, deep.label) == ("005.001.point_b.point_i", "Article 5(1)(b)(i)")
    assert b.trailing_text == "after deep."


def test_letter_suffixed_article_keeps_its_printed_number_and_unique_ids():
    first, second = parse(
        article("18", numbered(1, '<p class="norm inline-element">x</p>')),
        article("18a", numbered(1, '<p class="norm inline-element">y</p>')),
    )
    assert (second.number, second.id, second.label) == ("18a", "art_18a", "Article 18a")
    assert second.paragraphs[0].id == "018a.001"
    assert (first.ordinal, second.ordinal) == (1, 2)


def test_unnumbered_article_cites_its_points_without_an_invented_paragraph():
    """A definitions article prints no paragraph numbers: point (1) is
    "Article 3(1)", never "Article 3(1)(1)"."""
    body = '<p class="norm">The following definitions apply:</p>' + grid("1", '<p class="norm">‘x’ means y;</p>')
    (art,) = parse(article("3", body))
    (para,) = art.paragraphs
    assert para.number == ""
    assert para.points[0].label == "Article 3(1)"
    assert para.points[0].id == "003.001.point_1"


def test_continuation_paragraph_after_a_numbered_paragraph_is_not_a_new_paragraph():
    body = numbered(6, '<p class="norm inline-element">Sentence one.</p>') + '<p class="norm">Sentence two.</p>'
    (art,) = parse(article("18", body))
    (para,) = art.paragraphs
    assert para.text == "Sentence one. Sentence two."


def test_two_unnumbered_sentences_are_two_paragraphs():
    (art,) = parse(article("9", '<p class="norm">One.</p><p class="norm">Two.</p>'))
    assert [p.text for p in art.paragraphs] == ["One.", "Two."]


def test_dash_table_items_become_numbered_bullets():
    table = (
        '<table><tr><td><p class="dlist-term">—</p></td>'
        '<td><p class="dlist-definition">first;</p></td></tr></table>'
    )
    (art,) = parse(article("40", numbered(1, '<p class="norm inline-element">Lead:</p>' + table * 2)))
    keys = [p.key for p in art.paragraphs[0].points]
    assert keys == ["bullet_1", "bullet_2"]
    assert art.paragraphs[0].points[0].text == "first;"


def test_second_list_with_repeated_keys_gets_a_group_suffix_but_keeps_its_key():
    inner = (
        '<p class="norm inline-element">Lead:</p>'
        + grid("a", '<p class="norm">one;</p>')
        + '<p class="norm">bridge:</p>'
        + grid("a", '<p class="norm">again;</p>')
    )
    (art,) = parse(article("6", numbered(1, inner)))
    pts = art.paragraphs[0].points
    assert [p.id for p in pts] == ["006.001.point_a", "006.001.grp1"]
    assert pts[1].text == "bridge:" and [(q.id, q.key) for q in pts[1].sub_points] == [("006.001.grp1.point_a", "a")]


def test_reparsed_point_preserves_marker_state_at_its_start():
    inner = (grid("a", '<p class="norm">first</p>')
             + '<p class="norm">bridge</p>'
             + grid("a", '<p class="norm">original</p>' + marker("M1")
                    + grid("i", '<p class="norm">inserted</p>')))
    (art,) = parse(article("6", numbered(1, inner)))
    point = art.paragraphs[0].points[1].sub_points[0]
    assert point.amendments == []
    assert point.sub_points[0].amendments[0].ref == "32018L0843"


def test_marker_stamps_text_that_follows_it_until_the_next_marker():
    inner = (
        '<p class="norm inline-element">Lead:</p>'
        + grid("a", '<p class="norm">original;</p>')
        + marker("M1")
        + grid("b", '<p class="norm">inserted;</p>')
        + grid("c", '<p class="norm">also inserted;</p>')
        + marker("B")
        + grid("d", '<p class="norm">original again.</p>')
    )
    (art,) = parse(article("2", numbered(1, inner)))
    a, b, c, d = art.paragraphs[0].points
    assert [bool(x.amendments) for x in (a, b, c, d)] == [False, True, True, False]
    assert (b.amendments[0].type, b.amendments[0].ref) == ("addition", "32018L0843")
    assert "Directive (EU) 2018/843" in b.amendments[0].note and "▼M1" in b.amendments[0].note
    assert "▼" not in art.paragraphs[0].text + b.text + c.text


def test_marker_before_a_points_text_stamps_that_point():
    content = marker("M1", change="REPLACED") + '<p class="norm">replaced text</p>'
    (art,) = parse(article("2", numbered(1, '<p class="norm inline-element">Lead:</p>' + grid("a", content))))
    point = art.paragraphs[0].points[0]
    assert point.amendments[0].type == "substitution"
    assert art.paragraphs[0].amendments == []


def test_marker_before_an_article_stamps_the_article_and_deleted_alone_stamps_nothing():
    arts = parse(
        marker("M1", change="DELETED") + marker("M1", change="REPLACED") + article("7", numbered(1, "<p>x</p>".replace("<p>", '<p class="norm inline-element">'))),
        marker("B") + article("8", numbered(1, '<p class="norm inline-element">y</p>')),
    )
    assert [a.type for a in arts[0].amendments] == ["substitution"]
    assert arts[1].amendments == []


def test_eli_title_becomes_the_article_title():
    body = '<div class="eli-title" id="art_31a.tit_1"><p class="stitle-article-norm">Implementing acts</p></div>' + numbered(
        1, '<p class="norm inline-element">x</p>'
    )
    (art,) = parse(article("31a", body))
    assert art.title == "Implementing acts"


def test_footnote_reference_inside_a_sentence_does_not_split_it():
    text = 'of the Council (<a href="#E1"><span class="superscript">3</span></a>) or more.'
    (art,) = parse(article("4", numbered(1, f'<p class="norm inline-element">{text}</p>')))
    assert art.paragraphs[0].text == "of the Council (3) or more."


@pytest.mark.parametrize(
    "body, message",
    [
        ('<table class="x"><tr><td>?</td></tr></table>', "unrecognised block"),
        (grid("a", '<p class="norm">no paragraph to hang this on</p>'), "before any paragraph"),
        (numbered(1, '<p class="norm inline-element">L</p>' + grid("zz-", '<p class="norm">x</p>')), "unrecognised point key"),
    ],
)
def test_unrecognised_shapes_fail_loud(body, message):
    with pytest.raises(ValueError) as exc:
        parse(article("5", body))
    if message:
        assert message in str(exc.value)


def test_heading_that_disagrees_with_the_id_fails_loud():
    html = '<div class="eli-subdivision" id="art_5"><p class="title-article-norm">Article 6</p></div>'
    with pytest.raises(ValueError, match="does not match its id"):
        consolidated.parse_articles(doc(html))


def test_unknown_marker_change_fails_loud():
    with pytest.raises(ValueError, match="unrecognised change"):
        parse(marker("M1", change="MOVED") + article("5", numbered(1, '<p class="norm inline-element">x</p>')))


def test_annex_lead_items_closing_and_labels():
    annex = (
        '<div id="anx_II"><p><br/></p><hr class="separator-annex"/><p class="title-annex-1">ANNEX II</p>'
        '<p class="norm">Factors:</p>'
        + grid("1", '<p class="norm">Customer:</p>' + grid("a", '<p class="norm">detail;</p>'))
        + '<p class="norm">End.</p></div>'
    )
    soup = doc(article("1", numbered(1, '<p class="norm inline-element">x</p>')), annexes=annex)
    (parsed,) = consolidated.parse_annexes(soup)
    assert (parsed.id, parsed.roman, parsed.number, parsed.label) == ("anx_II", "II", "2", "Annex II")
    (part,) = parsed.parts
    assert part.trailing_text == "Factors: End."
    (item,) = part.items
    assert (item.id, item.label) == ("anx_II.001.point_1", "Annex II(1)")
    assert item.sub_points[0].label == "Annex II(1)(a)"


def test_annex_with_a_captioned_table_is_a_data_table():
    annex = (
        '<div id="anx_IV"><p class="title-annex-1">ANNEX IV</p><div class="centered"><p><br/></p>'
        '<p class="title-table">Correlation table</p>'
        '<table><tbody><tr><td><p>A</p></td><td><p>B</p></td></tr></tbody></table></div></div>'
    )
    (parsed,) = consolidated.parse_annexes(doc(annexes=annex, *[]))
    assert parsed.title == "Correlation table"
    assert parsed.data_table == [["A", "B"]]
    assert parsed.parts == []


def test_annex_heading_that_disagrees_with_the_id_fails_loud():
    annex = '<div id="anx_I"><p class="title-annex-1">ANNEX II</p></div>'
    with pytest.raises(ValueError, match="does not match its id"):
        consolidated.parse_annexes(doc(annexes=annex))


def test_unnumbered_numeric_annex():
    annex = '<div id="anx_1"><p class="title-annex-1">ANNEX</p><p class="norm">Text</p></div>'
    (parsed,) = consolidated.parse_annexes(doc(annexes=annex))
    assert (parsed.id, parsed.roman, parsed.number, parsed.label) == ("anx_1", "", "1", "Annex")
    assert parsed.parts[0].trailing_text == "Text"


@pytest.mark.parametrize("annex_id", ["anx_unknown", "anx_IXI"])
def test_unrecognised_annex_id_fails_loud(annex_id):
    with pytest.raises(ValueError, match=annex_id):
        consolidated.parse_annexes(doc(annexes=f'<div id="{annex_id}"></div>'))


def test_definitions_found_by_lead_sentence_and_includes_is_a_verb():
    body = (
        '<p class="norm">For the purposes of this Directive, the following definitions apply:</p>'
        + grid("1", '<p class="norm">‘credit institution’ means a bank;</p>')
        + grid("2", '<p class="norm">‘family members’ includes the following:</p>')
    )
    arts = parse(article("3", body))
    assert extract_definitions(arts) == []  # no title to find it by
    defs = extract_definitions(arts, r"following definitions apply")
    assert [d.term for d in defs] == ["credit institution", "family members"]
    assert defs[0].citation_id == "003.001.point_1"


def test_to_json_routes_a_consolidated_file_and_has_no_recitals(tmp_path):
    soup = doc(article("3", '<p class="norm">The following definitions apply:</p>' + grid("1", '<p class="norm">‘a’ means b;</p>')))
    path = tmp_path / "c.html"
    path.write_text(str(soup), encoding="utf-8")
    data = to_json(path)
    assert data["recitals"] == []
    assert [a["id"] for a in data["articles"]] == ["art_3"]
    assert [d["term"] for d in data["definitions"]] == ["a"]


def test_to_json_refuses_a_page_with_no_recognisable_structure(tmp_path):
    path = tmp_path / "empty.html"
    path.write_text("<html><body><p>nothing here</p></body></html>", encoding="utf-8")
    with pytest.raises(ValueError, match="no recitals, articles or annexes recognised"):
        to_json(path)


# --- the pinned document: Directive (EU) 2015/849 as consolidated 2024-07-09 ---

FIXTURES = Path(__file__).parent / "fixtures"


def test_4mld_fixture_is_the_2024_07_09_consolidation_with_5mld_wording():
    """Pins WHICH consolidated version the 4MLD output is. The 2024-12-30
    version folds in Regulation 2023/1113 and no longer carries the 5MLD
    wording ("virtual currencies"), so a swap of fixture or version must fail
    here rather than pass silently. Runs without any fetched document.
    """
    html = (FIXTURES / "consolidated_4mld.html").read_text(encoding="utf-8")
    assert 'rel="canonical" href="https://eur-lex.europa.eu/eli/dir/2015/849/2024-07-09/eng"' in html
    assert "09.07.2024" in html
    assert resolve("https://eur-lex.europa.eu/eli/dir/2015/849/2024-07-09/eng") == "02015L0849-20240709"
    assert resolve("32015L0849") == "32015L0849"

    data = to_json(FIXTURES / "consolidated_4mld.html")
    by_id = {a["id"]: a for a in data["articles"]}
    art_47 = by_id["art_47"]["paragraphs"][0]
    assert art_47["label"] == "Article 47(1)"
    assert "providers of exchange services between virtual currencies and fiat currencies" in art_47["text"]
    assert art_47["amendments"][0]["ref"] == "32018L0843"
    points = {p["key"]: p for p in by_id["art_2"]["paragraphs"][0]["points"][2]["sub_points"]}
    assert points["h"]["label"] == "Article 2(1)(3)(h)" and points["h"]["text"] == "custodian wallet providers;"
    assert "crypto-asset" not in html


# Shapes the 2025-01-17 consolidated PSD2 (02015L2366-20250117) uses.
def _raw_grid(key, content):
    return (
        '<div class="grid-container grid-list"><div class="list grid-list-column-1">'
        f'<span>{key} </span></div><div class="grid-list-column-2">{content}</div></div>'
    )


def test_dash_item_laid_out_as_a_grid_list_is_a_bullet():
    body = numbered(1, '<p class="norm inline-element">lead:</p>' + _raw_grid("—", '<div class="list">first</div>') + _raw_grid("—", '<div class="list">second</div>'))
    (art,) = parse(article("3", body))
    assert [(p.key, p.text) for p in art.paragraphs[0].points] == [("bullet_1", "first"), ("bullet_2", "second")]


def test_numbered_point_key_in_an_unnumbered_paragraph():
    body = '<p class="norm">Lead:</p>' + _raw_grid("1.", '<p class="norm">one</p>') + _raw_grid("2.", '<p class="norm">two</p>')
    (art,) = parse(article("52", body))
    assert [p.key for p in art.paragraphs[0].points] == ["1", "2"]


def test_paragraph_quoted_from_another_act_keeps_its_text():
    body = '<p class="norm">In Article 4 of Directive X, paragraph 5 is replaced:</p>' + numbered("‘5", '<p class="norm inline-element">Where it applies.</p>')
    (art,) = parse(article("110", body))
    assert "Where it applies." in " ".join(p.text for p in art.paragraphs)


def test_list_div_wrapping_grid_points_is_walked():
    inner = '<div class="list">' + grid("a", '<p class="norm">A</p>') + grid("b", '<p class="norm">B</p>') + "</div>"
    (art,) = parse(article("9", numbered(1, '<p class="norm inline-element">Methods:</p>' + inner)))
    assert [p.key for p in art.paragraphs[0].points] == ["a", "b"]


def test_method_heading_and_text_lines_make_one_bullet_with_its_list():
    d = lambda t: f'<div class="list">{t}</div>'
    inner = (
        '<p class="norm inline-element">Methods:</p>' + d("Method A") + d("text A") + d("Method B") + d("text B")
        + d(grid("a", '<p class="norm">x;</p>') + grid("b", '<p class="norm">y.</p>'))
    )
    (art,) = parse(article("9", numbered(1, inner)))
    pts = art.paragraphs[0].points
    assert [(p.key, p.text) for p in pts] == [("bullet_1", "Method A text A"), ("bullet_2", "Method B text B")]
    assert [s.key for s in pts[1].sub_points] == ["a", "b"] and not pts[0].sub_points


def test_every_point_of_a_list_after_text_is_namespaced_not_only_the_colliding_ones():
    # 35a(1): points (a)-(c); text; a list (a)-(c) and (d). Without namespacing, (d) would read as (1)(d) of the first list.
    body = numbered(
        1,
        '<p class="norm inline-element">Lead:</p>' + grid("a", '<p class="norm">A</p>') + grid("b", '<p class="norm">B</p>')
        + '<p class="norm">For the purposes of point (a):</p>' + grid("a", '<p class="norm">A2</p>') + grid("d", '<p class="norm">D2</p>'),
    )
    (art,) = parse(article("35a", body))
    pts = art.paragraphs[0].points
    assert [p.id for p in pts] == ["035a.001.point_a", "035a.001.point_b", "035a.001.grp1"]
    assert pts[2].text == "For the purposes of point (a):" and [q.id for q in pts[2].sub_points] == ["035a.001.grp1.point_a", "035a.001.grp1.point_d"]


def test_each_lead_in_stays_with_its_own_list_and_only_the_last_text_is_closing():
    body = numbered(
        1,
        '<p class="norm inline-element">Lead:</p>' + grid("a", '<p class="norm">A</p>')
        + '<p class="norm">Lead one:</p>' + grid("a", '<p class="norm">A1</p>')
        + '<p class="norm">Lead two:</p>' + grid("a", '<p class="norm">A2</p>')
        + '<p class="norm">Winding-up.</p>',
    )
    (art,) = parse(article("35a", body))
    p = art.paragraphs[0]
    assert [(q.key, q.text) for q in p.points if q.key.startswith("grp")] == [("grp1", "Lead one:"), ("grp2", "Lead two:")]
    assert p.trailing_text == "Winding-up."


def test_several_closing_subparagraphs_each_get_an_id_of_their_own():
    body = numbered(1, '<p class="norm inline-element">Lead:</p>' + grid("a", '<p class="norm">A</p>') + '<p class="norm">Tail one.</p>' + marker("M1") + '<p class="norm">Tail two.</p>')
    (art,) = parse(article("5", body))
    p = art.paragraphs[0]
    assert p.trailing_text == ""
    assert [(q.id, q.text) for q in p.points[1:]] == [("005.001.closing1", "Tail one."), ("005.001.closing2", "Tail two.")]
    assert p.points[1].amendments == [] and p.points[2].amendments[0].ref == "32018L0843"


def test_a_single_closing_subparagraph_stays_trailing_text():
    body = numbered(1, '<p class="norm inline-element">Lead:</p>' + grid("a", '<p class="norm">A</p>') + '<p class="norm">Tail.</p>')
    (art,) = parse(article("5", body))
    assert art.paragraphs[0].trailing_text == "Tail." and len(art.paragraphs[0].points) == 1


def test_text_before_the_first_list_and_closing_text_after_the_last_are_never_wrapped_in_a_grp():
    body = numbered(
        1,
        '<p class="norm inline-element">Lead before the list:</p>' + grid("a", '<p class="norm">A</p>') + grid("b", '<p class="norm">B</p>')
        + '<p class="norm">Closing one.</p>' + '<p class="norm">Closing two.</p>',
    )
    (art,) = parse(article("6", body))
    p = art.paragraphs[0]
    assert p.text == "Lead before the list:"
    assert [q.id for q in p.points] == ["006.001.point_a", "006.001.point_b", "006.001.closing1", "006.001.closing2"]
    assert not any(q.key.startswith("grp") for q in p.points)


def test_article_without_text_between_lists_keeps_exactly_its_ids():
    body = (
        numbered(1, '<p class="norm inline-element">One:</p>' + grid("a", '<p class="norm">A</p>') + grid("b", '<p class="norm">B</p>'))
        + numbered(2, '<p class="norm inline-element">Two:</p>' + grid("a", '<p class="norm">A2</p>') + '<p class="norm">Tail.</p>')
    )
    (art,) = parse(article("7", body))
    ids = [(p.id, [q.id for q in p.points], p.trailing_text) for p in art.paragraphs]
    assert ids == [("007.001", ["007.001.point_a", "007.001.point_b"], ""), ("007.002", ["007.002.point_a"], "Tail.")]
