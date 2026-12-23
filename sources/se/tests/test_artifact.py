"""Mapping lagen.nu's model onto common/schema.py.

Real fixtures, per the sources/*/tests convention. The mapper's job is to be
faithful to Swedish citation conventions and loud about anything it cannot
represent — both are asserted here.
"""

import json

import pytest

from sources.se.artifact import UnmappedNode, parse, provision_label, stycke_label
from tests.conftest import require_source_document

FFFS_ARTIFACT = "source_documents/se/fffs/fffs-2017-2.json"


@pytest.fixture
def fffs():
    path = require_source_document(FFFS_ARTIFACT)
    return json.loads(open(path, encoding="utf-8").read())["artifact"]


def test_provision_label_uses_printed_designation():
    """`beteckning` wins over the ordinal: a provision inserted by amendment
    is printed "8 a §", which no integer can represent."""
    assert provision_label("3", "8 a §", 8) == "3 kap. 8 a §"
    assert provision_label(None, "5 §", 5) == "5 §"
    # 10,634 of 11,236 statutes have no chapters at all, so the chapterless
    # form is the normal case, not an edge case.
    assert provision_label(None, None, 12) == "12 §"


def test_stycke_label_uses_swedish_ordinal_words():
    """A stycke has no printed number; it is cited by ordinal word."""
    assert stycke_label("5 §", 1) == "5 § första stycket"
    assert stycke_label("3 kap. 5 §", 2) == "3 kap. 5 § andra stycket"
    # Past ten the numeral form is used rather than inventing a word.
    assert stycke_label("5 §", 11) == "5 § 11 stycket"


def test_maps_fffs_to_articles(fffs):
    articles, annexes, extras = parse(fffs)
    assert len(articles) == 98, "one Article per paragraf"
    assert articles[0].label == "1 kap. 1 §"
    assert extras["graphics_omitted"] == 0


def test_single_stycke_is_not_labelled_forsta_stycket(fffs):
    """A provision with one sub-paragraph is cited as the provision itself."""
    articles, _annexes, _extras = parse(fffs)
    single = next(a for a in articles if len(a.paragraphs) == 1)
    assert single.paragraphs[0].label == single.label


def test_general_guidance_is_distinguishable():
    """FFFS mix binding rules with non-binding allmänna råd under one
    numbering series. Losing that distinction would be a legal error, not a
    cosmetic one."""
    artifact = {
        "structure": [
            {"type": "paragraf", "id": "P1", "ordinal": "1", "beteckning": "1 §",
             "children": [{"type": "stycke", "id": "P1S1", "text": ["Ett bindande krav."]}]},
            {"type": "allmanna_rad", "id": "AR1", "ordinal": "1", "beteckning": "1 §",
             "children": [{"type": "stycke", "id": "AR1S1", "text": ["Ett allmänt råd."]}]},
        ]
    }
    articles, _annexes, _extras = parse(artifact)
    assert [a.type for a in articles] == ["paragraf", "allmanna_rad"]


def test_pending_amendment_twins_are_both_kept_and_distinguishable():
    """Consolidated Swedish text prints a provision twice when an amendment is
    pending. Both are kept, each dated, and their ids must differ -- the
    future twin has no id in the source."""
    artifact = {
        "structure": [
            {"type": "kapitel", "id": "K1", "ordinal": "1", "children": [
                {"type": "paragraf", "id": "K1P2", "ordinal": "2", "beteckning": "2 §",
                 "upphor": "2026-11-20",
                 "children": [{"type": "stycke", "id": "K1P2S1", "text": ["Nuvarande lydelse."]}]},
                {"type": "paragraf", "id": None, "ordinal": "2", "beteckning": "2 §",
                 "ikrafttrader": "2026-11-20",
                 "children": [
                     {"type": "stycke", "id": None, "text": ["Kommande lydelse."],
                      "children": [{"type": "punkt", "id": None, "ordinal": "1", "text": ["En punkt."]}]},
                     {"type": "stycke", "id": None, "text": ["Andra stycket."]},
                     # Two id-less guidance blocks under one provision share a label.
                     {"type": "allmanna_rad", "id": None, "children": [
                         {"type": "stycke", "id": None, "text": ["Bolaget bör A."]},
                         {"type": "stycke", "id": None, "text": ["Bolaget bör B."]}]},
                     {"type": "allmanna_rad", "id": None, "children": [
                         {"type": "stycke", "id": None, "text": ["Bolaget bör C."]},
                         {"type": "stycke", "id": None, "text": ["Bolaget bör D."]}]},
                 ]},
                {"type": "upphavd", "id": None, "ordinal": "3", "beteckning": "3 §",
                 "children": [{"type": "stycke", "id": None, "text": ["Upphävd."]},
                              {"type": "stycke", "id": None, "text": ["Upphävd igen."]}]},
            ]},
        ]
    }
    articles, _annexes, _extras = parse(artifact)
    assert len(articles) == 5
    assert articles[0].label == articles[1].label == "1 kap. 2 §"
    assert articles[0].ceases == "2026-11-20" and not articles[0].in_force_from
    assert articles[1].in_force_from == "2026-11-20" and not articles[1].ceases
    assert articles[0].id != articles[1].id, "twins must stay addressable apart"
    # Issue #19: children of id-less provisions (pending twin, allmänna råd,
    # upphävd) were keyed off the raw None ("NoneS1", "None.1") and collided.
    ids = []
    for article in articles:
        ids.append(article.id)
        for paragraph in article.paragraphs:
            ids.append(paragraph.id)
            ids.extend(point.id for point in paragraph.points)
    assert not [i for i in ids if "None" in str(i)], ids
    assert len(ids) == len(set(ids)), ids
    assert articles[1].paragraphs[0].id == "1 kap. 2 §@2026-11-20S1"
    assert articles[1].paragraphs[0].points[0].id == "1 kap. 2 §@2026-11-20S1.1"


def test_loose_text_before_a_provision_becomes_preliminary():
    """2,380 statutes open with text before the first paragraf. Raising on
    those would reject a fifth of the corpus."""
    artifact = {"structure": [
        {"type": "stycke", "text": ["Inledande text."]},
        {"type": "paragraf", "id": "P1", "ordinal": "1", "beteckning": "1 §",
         "children": [{"type": "stycke", "id": "P1S1", "text": ["Ett krav."]}]},
    ]}
    articles, _annexes, extras = parse(artifact)
    assert extras["preliminary"] == ["Inledande text."]
    assert articles[0].trailing_text == ""


def test_a_document_with_no_provision_at_all_is_its_own_body():
    """65 of 171 FFFS — whole regulations of allmänna råd — have no paragraf
    anywhere. Classed as preamble, every one of them served NOTHING from
    `get`/`search` with status "ok": the third silent content loss in this
    source's review history. The text is the document, and is structured like
    a form annex but labelled as body text, never as a "Bilaga" it lacks."""
    artifact = {"structure": [
        {"type": "ingress", "children": [{"type": "stycke", "text": ["Finansinspektionen lämnar följande allmänna råd."]}]},
        {"type": "rubrik", "text": ["Kreditprövning"]},
        {"type": "stycke", "text": ["En kreditgivare bör bedöma konsumentens ekonomiska förutsättningar."]},
    ]}
    articles, annexes, extras = parse(artifact)
    assert articles == [] and extras["preliminary"] == []
    assert len(annexes) == 1 and annexes[0].type == "text" and annexes[0].id == "text"
    assert "Bilaga" not in annexes[0].label
    text = " ".join(item.text for part in annexes[0].parts for item in part.items)
    assert "Finansinspektionen lämnar" in text and "ekonomiska förutsättningar" in text
    assert "Kreditprövning" in [part.title for part in annexes[0].parts]


def test_buffered_lists_and_tables_keep_their_children():
    """A top-level `lista` after the last provision carries its text in
    `punkt` children; reading the container alone dropped 8,502 chars."""
    artifact = {"structure": [
        {"type": "paragraf", "id": "P1", "ordinal": "1", "beteckning": "1 §",
         "children": [{"type": "stycke", "id": "P1S1", "text": ["Ett krav."]}]},
        {"type": "lista", "children": [
            {"type": "punkt", "text": ["Filen ska endast innehålla ett slag."]},
            {"type": "punkt", "text": ["Filen ska vara komprimerad."]},
        ]},
        {"type": "tabell", "children": [
            {"type": "rad", "cells": [["INNEHÅLL", {"predicate": "dcterms:references", "text": "FFFS 2007:17", "uri": "x"}]]},
        ]},
    ]}
    _articles, annexes, _extras = parse(artifact)
    text = " ".join(item.text for part in annexes[0].parts for item in part.items)
    assert "ett slag" in text and "komprimerad" in text
    assert "INNEHÅLL | FFFS 2007:17" in text, "a citation object in a cell must print its text, not its keys"


def test_a_provisions_own_text_is_not_dropped_when_it_also_has_styckes():
    """An `allmanna_rad` node carries its marker line ("Allmänna råd") as its
    own text AND stycke children; the marker was silently dropped."""
    artifact = {"structure": [
        {"type": "allmanna_rad", "id": "AR1", "ordinal": "1", "text": ["Allmänna råd"],
         "children": [{"type": "stycke", "id": "AR1S1", "text": ["Bolaget bör dokumentera."]}]},
    ]}
    articles, _annexes, _extras = parse(artifact)
    assert articles[0].paragraphs[0].text == "Allmänna råd Bolaget bör dokumentera."


def test_consecutive_headings_are_joined_and_cross_a_chapter_boundary():
    """A chapter heading over a section heading used to overwrite it, and a
    heading just before a `kapitel` node was reset to None on entry —
    35,540 characters of headings had no home at all."""
    artifact = {"structure": [
        {"type": "rubrik", "text": ["1 kap. Tillämpningsområde"]},
        {"type": "kapitel", "ordinal": "1", "children": [
            {"type": "rubrik", "text": ["Inledande bestämmelser"]},
            {"type": "paragraf", "id": "K1P1", "ordinal": "1", "beteckning": "1 §",
             "children": [{"type": "stycke", "id": "K1P1S1", "text": ["Denna lag gäller."]}]},
        ]},
    ]}
    articles, _annexes, _extras = parse(artifact)
    assert articles[0].title == "1 kap. Tillämpningsområde Inledande bestämmelser"


def test_graphics_are_counted_not_silently_dropped():
    artifact = {
        "structure": [
            {"type": "paragraf", "id": "P1", "ordinal": "1", "beteckning": "1 §",
             "children": [{"type": "stycke", "id": "P1S1", "text": ["Text."]}]},
            {"type": "grafik", "id": "G1"},
        ]
    }
    _articles, _annexes, extras = parse(artifact)
    assert extras["graphics_omitted"] == 1


def test_unknown_node_type_raises_rather_than_dropping():
    artifact = {"structure": [{"type": "nagot_helt_nytt", "id": "X1", "text": ["?"]}]}
    with pytest.raises(UnmappedNode):
        parse(artifact)


def test_convention_text_is_refused_explicitly():
    """Parallel-language treaty text has no single authoritative language.
    Flattening it to one would silently pick a version of the law."""
    artifact = {"structure": [{"type": "konventionsartikel", "id": "B1A1"}]}
    with pytest.raises(UnmappedNode, match="convention"):
        parse(artifact)


def test_guidance_nested_inside_a_provision_survives():
    """366 of the 383 allmanna_rad blocks in the FFFS corpus sit INSIDE a
    paragraf. Filtering a provision's children to TEXT_TYPES dropped every one
    of them — 247,825 characters — while every count still reconciled."""
    artifact = {
        "structure": [
            {"type": "paragraf", "id": "P1", "ordinal": "1", "beteckning": "1 §",
             "children": [
                 {"type": "stycke", "id": "P1S1", "text": ["Ett bindande krav."]},
                 {"type": "allmanna_rad", "id": "AR1",
                  "children": [
                      {"type": "stycke", "id": "AR1S1", "text": ["Vägledning om kravet."]},
                      {"type": "stycke", "id": "AR1S2", "text": ["Ytterligare vägledning."]},
                  ]},
             ]},
        ]
    }
    articles, _annexes, _extras = parse(artifact)
    assert [a.type for a in articles] == ["paragraf", "allmanna_rad"]

    guidance = articles[1]
    text = " ".join(p.text for p in guidance.paragraphs)
    assert "Vägledning om kravet." in text
    assert "Ytterligare vägledning." in text
    # Cited through the provision it attaches to; it has no § number of its own.
    assert guidance.label == "Allmänna råd till 1 §"
    # The binding provision keeps only its own text.
    assert "Vägledning" not in " ".join(p.text for p in articles[0].paragraphs)


def test_unknown_type_nested_inside_a_provision_raises():
    """The same quiet filter that lost the guidance would have swallowed any
    future node type too — a provision's children are now checked, not
    filtered."""
    artifact = {
        "structure": [
            {"type": "paragraf", "id": "P1", "ordinal": "1", "beteckning": "1 §",
             "children": [{"type": "nagot_helt_nytt", "id": "X1", "text": ["?"]}]},
        ]
    }
    with pytest.raises(UnmappedNode, match="nagot_helt_nytt"):
        parse(artifact)


def test_content_after_the_last_provision_becomes_an_annex():
    """FFFS emit NO `bilaga` nodes at all (0 across 171). Their form annexes
    are a run of top-level text after the final paragraf — 35% of all FFFS
    text. Gluing it onto the last provision's trailing_text mis-attributed it
    to a § it does not belong to, and the gateway never surfaced it."""
    artifact = {
        "structure": [
            {"type": "paragraf", "id": "P1", "ordinal": "1", "beteckning": "1 §",
             "children": [{"type": "stycke", "id": "P1S1", "text": ["Ett krav."]}]},
            {"type": "rubrik", "level": 1, "text": ["Ansökan ägarprövning"]},
            {"type": "stycke", "text": ["Fyll i uppgifterna nedan."]},
            {"type": "rubrik", "level": 2, "text": ["1.1 Grundläggande uppgifter"]},
            {"type": "stycke", "text": ["Företag inklusive organisationsnummer."]},
        ]
    }
    articles, annexes, _extras = parse(artifact)

    assert len(articles) == 1
    assert articles[0].trailing_text == "", "annex content must not be glued onto the last §"
    assert len(annexes) == 1

    # The form's own headings survive as structure.
    titles = [part.title for part in annexes[0].parts]
    assert "Ansökan ägarprövning" in titles
    assert "1.1 Grundläggande uppgifter" in titles
    text = " ".join(item.text for part in annexes[0].parts for item in part.items)
    assert "organisationsnummer" in text


def test_stray_text_between_two_provisions_still_attaches_to_the_first():
    """The original trailing_text case must survive the annex change: text
    BETWEEN provisions belongs to the one it follows, not to an annex."""
    artifact = {
        "structure": [
            {"type": "paragraf", "id": "P1", "ordinal": "1", "beteckning": "1 §",
             "children": [{"type": "stycke", "id": "P1S1", "text": ["Första kravet."]}]},
            {"type": "tabell", "children": [], "cells": [["A", "B"]], "text": ["En lös tabell."]},
            {"type": "paragraf", "id": "P2", "ordinal": "2", "beteckning": "2 §",
             "children": [{"type": "stycke", "id": "P2S1", "text": ["Andra kravet."]}]},
        ]
    }
    articles, annexes, _extras = parse(artifact)
    assert len(articles) == 2
    assert "En lös tabell." in articles[0].trailing_text
    assert annexes == [], "text between provisions is not an annex"


def test_a_heading_titling_the_next_provision_is_not_duplicated_into_trailing_text():
    artifact = {
        "structure": [
            {"type": "paragraf", "id": "P1", "ordinal": "1", "beteckning": "1 §",
             "children": [{"type": "stycke", "id": "P1S1", "text": ["Första."]}]},
            {"type": "rubrik", "text": ["Rubrik för andra paragrafen"]},
            {"type": "paragraf", "id": "P2", "ordinal": "2", "beteckning": "2 §",
             "children": [{"type": "stycke", "id": "P2S1", "text": ["Andra."]}]},
        ]
    }
    articles, _annexes, _extras = parse(artifact)
    assert articles[1].title == "Rubrik för andra paragrafen"
    assert "Rubrik" not in articles[0].trailing_text


def _list_artifact(first_item="första stycket och 2 § om värdering,"):
    """The shape of sfs/1995:1559 4 kap. 1 §: a header ending in a colon, then
    its list items read by lagen.nu as a second, id-less paragraf repeating 1."""
    return {
        "uri": "https://lagen.nu/1995:1559",
        "structure": [
            {"type": "kapitel", "ordinal": "4", "children": [
                {"type": "paragraf", "id": "K4P1", "ordinal": "1", "children": [
                    {"type": "stycke", "id": "K4P1S1", "beteckning": "1 §",
                     "text": ["Följande bestämmelser ska tillämpas:"]}]},
                {"type": "paragraf", "id": None, "ordinal": "1", "children": [
                    {"type": "stycke", "id": None, "beteckning": "1 §", "text": [first_item]},
                    {"type": "stycke", "id": None, "text": ["3 § om anskaffningsvärde,"]},
                    {"type": "stycke", "id": None, "text": ["4 § om avskrivning."]}]},
                {"type": "paragraf", "id": "K4P2", "ordinal": "2", "children": [
                    {"type": "stycke", "id": "K4P2S1", "text": ["Ett nytt stycke."]}]},
            ]}
        ],
    }


def test_list_items_misparsed_as_a_paragraf_are_folded_into_the_provision():
    """#23: items served as phantom provisions, each labelled "4 kap. 1 §"."""
    articles, _annexes, _extras = parse(_list_artifact())
    assert [a.label for a in articles] == ["4 kap. 1 §", "4 kap. 2 §"]
    points = articles[0].paragraphs[0].points
    assert [p.text for p in points] == [
        "första stycket och 2 § om värdering,", "3 § om anskaffningsvärde,", "4 § om avskrivning."
    ]
    assert [p.label for p in points] == ["4 kap. 1 § 1", "4 kap. 1 § 2", "4 kap. 1 § 3"]
    assert len({p.id for p in points}) == 3


def test_a_repeated_number_that_is_a_real_provision_is_not_folded():
    """Only a fragment is folded; a provision that starts a sentence is kept."""
    articles, _a, _e = parse(_list_artifact(first_item="Detta är en egen bestämmelse."))
    assert len(articles) == 3


def test_gateway_serves_the_folded_list_items_with_the_provision():
    """#23 QA: `get "4 kap. 1 §"` returned only the lead-in; the list items must
    come back with it."""
    from gateway.adapters import se as se_adapter
    from sources.se.export import to_json

    artifact = _list_artifact()
    data = to_json(artifact, "1995:1559")
    original = se_adapter.document
    se_adapter.document = lambda _id: data
    try:
        units = se_adapter.provisions("1995:1559")
    finally:
        se_adapter.document = original
    unit = next(u for u in units if u["label"] == "4 kap. 1 §")
    assert "ska tillämpas:" in unit["text"]
    assert "3 § om anskaffningsvärde," in unit["text"] and "4 § om avskrivning." in unit["text"]
def test_letter_points_nested_under_a_numbered_point_carry_its_number():
    """#22: sfs/2014:275 7 §. lagen.nu flattens P7S1N2Na into a sibling of
    P7S1N2 but the id names its parent; the label was "7 § första stycket a"."""
    artifact = {
        "uri": "https://lagen.nu/2014:275",
        "structure": [{"type": "paragraf", "id": "P7", "ordinal": "7", "children": [
            {"type": "stycke", "id": "P7S1", "text": ["Vid bedömningen:"], "children": [
                {"type": "punkt", "id": "P7S1N1", "ordinal": "1", "text": ["innehavaren"]},
                {"type": "punkt", "id": "P7S1N2", "ordinal": "2", "text": ["innehavet"]},
                {"type": "punkt", "id": "P7S1N2Na", "ordinal": "a", "text": ["penningtvätt"]},
                {"type": "punkt", "id": "P7S1N2Nb", "ordinal": "b", "text": ["terrorism"]},
                {"type": "punkt", "id": "P7S1N3", "ordinal": "3", "text": ["tredje"]},
            ]},
            {"type": "stycke", "id": "P7S2", "text": ["Andra."]},
        ]}],
    }
    articles, _a, _e = parse(artifact)
    top = articles[0].paragraphs[0].points
    assert [p.label for p in top] == ["7 § första stycket 1", "7 § första stycket 2", "7 § första stycket 3"]
    assert [p.label for p in top[1].sub_points] == ["7 § första stycket 2 a", "7 § första stycket 2 b"]
    assert [p.text for p in top[1].sub_points] == ["penningtvätt", "terrorism"]


def test_id_less_pending_twin_nests_by_numbering_and_keeps_ids_unique():
    """A pending-amendment twin has no ids, so the nesting is read off the
    numbering. sfs/2004:329 5 kap. 2 §: items 1, 2 restart under punkt 12, and
    before the fix every id collided (`...S1.1` twice)."""
    def punkt(ordinal, text):
        return {"type": "punkt", "id": None, "ordinal": ordinal, "text": [text]}
    artifact = {
        "uri": "https://lagen.nu/2004:329",
        "structure": [{"type": "paragraf", "id": None, "ordinal": "2", "ikrafttrader": "2030-01-10",
                       "children": [{"type": "stycke", "id": None, "text": ["Regeringen får meddela:"],
                                     "children": [punkt("1", "ett"), punkt("12", "tolv"), punkt("1", "tolv ett"),
                                                  punkt("2", "tolv två"), punkt("13", "tretton")]}]}],
    }
    articles, _a, _e = parse(artifact)
    top = articles[0].paragraphs[0].points
    assert [p.key for p in top] == ["1", "12", "13"]
    assert [p.label for p in top[1].sub_points] == ["2 § 12 1", "2 § 12 2"]
    ids = [p.id for t in top for p in [t, *t.sub_points]]
    assert len(ids) == len(set(ids))


def _provision(kind, ordinal=None, text=None):
    node = {"type": kind, "children": []}
    if ordinal is not None:
        node["ordinal"] = ordinal
    if text is not None:
        node["text"] = [text]
    return node


def _article_labels(structure):
    articles, _a, _e = parse({"structure": structure})
    return [(a.label, a.id, a.number) for a in articles]


def test_repealed_stub_takes_its_number_from_its_text():
    """A repealed `upphavd` stub has no beteckning or ordinal; it was labelled
    "None §" (#126). The printed number is the first thing in its text."""
    structure = [
        {
            "type": "kapitel",
            "ordinal": "5",
            "children": [
                _provision("upphavd", text="13 f § Har upphävts genom förordning (2018:381)."),
                _provision("upphavd", text="14 § Har upphävts genom förordning (2018:381)."),
            ],
        }
    ]
    assert _article_labels(structure) == [
        ("5 kap. 13 f §", "5 kap. 13 f §", "13 f"),
        ("5 kap. 14 §", "5 kap. 14 §", "14"),
    ]


def test_provision_without_any_number_is_refused_not_labelled_none():
    with pytest.raises(UnmappedNode):
        provision_label("5", None, None)


def test_rubrik_before_stray_table_is_not_duplicated_into_previous_provision():
    """A heading ahead of a stray table was served as the previous provision's
    trailing text and again as the next provision's title."""
    p = lambda n: {"type": "paragraf", "ordinal": n, "id": f"P{n}", "text": [f"Text {n}."]}
    structure = [
        p("1"),
        {"type": "rubrik", "text": ["Rubrik H"]},
        {"type": "tabell", "cells": [["T"]]},
        p("2"),
    ]
    (first, second), _a, _e = parse({"structure": structure})
    assert second.title == "Rubrik H"
    assert "Rubrik H" not in first.trailing_text
    assert "T" in first.trailing_text
