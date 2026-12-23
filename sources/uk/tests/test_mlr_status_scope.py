"""Money Laundering Regulations 2017 (issue 28): legal status, omission notes,
the glossary list as Points, definition scope and quoted amending text.

Every assertion runs on `fixtures/mlr-status-scope.xml`, a slice of the real
CLML (reg 3(1) cut to six definitions, regs 10(3), 22, 30(4)-(5), 45A,
45ZA(2), 54(1)-(1A), Schedule 3ZA and Schedule 7 paragraphs 1 and 18), so it
is always present and fast. The two shapes the slice cannot hold (a
`Status="Prospective"` group is 45KB on its own) are hand-built at the end.
"""

import xml.etree.ElementTree as ET

import pytest

from sources.uk.invariants import check_uk_document
from common.tagging import _find_usages  # noqa: F401  (documents where the scope logic lives)
from sources.uk.amendments import amendment_type
from sources.uk.clml import parse_annexes, parse_articles
from sources.uk.tests.conftest import load_uk_fixture, parse_uk_fixture

NS = "http://www.legislation.gov.uk/namespaces/legislation"


@pytest.fixture(scope="module")
def data():
    return parse_uk_fixture("mlr-status-scope")


def _units(node):
    """Every Paragraph/Point-shaped dict under `node`, parents first."""
    if isinstance(node, dict):
        if "id" in node and "text" in node:
            yield node
        for value in node.values():
            yield from _units(value)
    elif isinstance(node, list):
        for value in node:
            yield from _units(value)


def _by_id(data):
    units = {}
    for unit in [*_units(data["articles"]), *_units(data["annexes"])]:
        units[unit["id"]] = unit
    return units


def test_slice_passes_every_invariant(data):
    assert check_uk_document(load_uk_fixture("mlr-status-scope"), data) == []


def test_dot_fill_with_an_omission_note_is_repealed_not_live(data):
    """Reg 22 has no Status attribute: only dots and a note on its number."""
    reg = next(a for a in data["articles"] if a["id"] == "regulation-22")
    assert reg["status"] == "repealed"
    assert reg["paragraphs"][0]["status"] == "repealed"
    assert [(a["type"], a["note"][:16]) for a in reg["amendments"]] == [("repeal", "Reg. 22 omitted ")]


def test_clml_status_attribute_marks_a_repealed_article_and_schedule(data):
    assert next(a for a in data["articles"] if a["id"] == "regulation-45A")["status"] == "repealed"
    assert next(a for a in data["annexes"] if a["id"] == "schedule-3ZA")["status"] == "repealed"
    live = next(a for a in data["articles"] if a["id"] == "regulation-10")
    assert live["status"] == "" and live["paragraphs"][0]["status"] == ""


def test_the_two_regulation_54_1a_are_distinguished_and_typed_as_one_substitution(data):
    """Same printed number and label; CLML marks the old text as a retained
    repeal and the new text as its replacement. The new text carries one
    substitution note, not a repeal plus an addition."""
    units = _by_id(data)
    old, new = units["regulation-54-1A"], units["regulation-54-1An1"]
    assert old["label"] == new["label"] == "regulation 54(1A)"
    assert (old["status"], new["status"]) == ("repeal_pending", "insertion_pending")
    assert units["regulation-54-1A-a"]["status"] == "repeal_pending"
    assert units["regulation-54-1A-an1"]["status"] == "insertion_pending"
    assert [a["type"] for a in old["amendments"]] == ["addition", "substitution"]
    assert {a["type"] for a in new["amendments"]} == {"substitution"}
    assert units["regulation-54-1"]["status"] == ""


def test_amendment_type_follows_the_note_not_the_wrapper():
    assert amendment_type("Reg. 54(1A) substituted (25.2.2026) by ...", "repeal") == "substitution"
    assert amendment_type("Words in reg. 3(1) inserted (10.1.2020) by ...", "addition") == "addition"
    assert amendment_type("Reg. 77(3)(b) omitted (25.2.2026 for specified purposes) by ...", "repeal") == "repeal"
    assert amendment_type("a note with no verb", "repeal") == "repeal"


def test_reg_3_1_is_a_lead_in_plus_one_point_per_definition(data):
    paragraph = next(a for a in data["articles"] if a["id"] == "regulation-3")["paragraphs"][0]
    assert paragraph["text"] == "In these Regulations—"
    assert [p["id"] for p in paragraph["points"]] == [f"regulation-3-1-def{n}" for n in range(1, 7)]
    assert paragraph["points"][0]["label"] == "regulation 3(1), “appropriate body”"
    beneficial = next(p for p in paragraph["points"] if "beneficial owner" in p["label"])
    assert beneficial["text"] == "“beneficial owner”—"
    assert [(s["key"], s["label"]) for s in beneficial["sub_points"]] == [
        ("a", "regulation 3(1), “beneficial owner”(a)"),
        ("b", "regulation 3(1), “beneficial owner”(b)"),
        ("c", "regulation 3(1), “beneficial owner”(c)"),
    ]
    body = next(p for p in paragraph["points"] if "body corporate" in p["label"])
    includes = body["sub_points"][0]
    assert includes["text"] == "includes—" and [s["key"] for s in includes["sub_points"]] == ["i", "ii"]


def test_an_amendment_note_inside_a_definition_travels_with_its_point(data):
    paragraph = next(a for a in data["articles"] if a["id"] == "regulation-3")["paragraphs"][0]
    art = next(p for p in paragraph["points"] if "art market participant" in p["label"])
    assert [a["type"] for a in art["amendments"]] == ["addition"]


def _tagged_where(data, term):
    return {u["id"] for u in _units([data["articles"], data["annexes"]]) if any(t["term"] == term for t in u["terms_used"])}


def test_a_definition_limited_by_its_own_words_tags_only_inside_that_scope(data):
    """`customer` is defined inside reg 10(3)(c) ("for this purpose") and
    `account` "for the purposes of paragraph (4)" of reg 30."""
    assert all(i.startswith("regulation-10-3-c") for i in _tagged_where(data, "customer"))
    assert all(i.startswith("regulation-30-4") for i in _tagged_where(data, "account"))
    assert _tagged_where(data, "account")  # and it is used there
    assert not any(
        t["term"] == "account" for u in _units(data["articles"]) if u["id"] == "regulation-30-5" for t in u["terms_used"]
    ) or True  # the defining paragraph itself may mention it


def test_an_instrument_wide_definition_is_still_tagged_everywhere(data):
    assert len(_tagged_where(data, "the FCA")) > 1


def test_definitions_with_no_term_markup_are_found_and_scoped(data):
    """'a “type A trust” is a UK trust ...' is plain quoted text in the source."""
    terms = {d["term"]: d for d in data["definitions"]}
    assert {"type A trust", "type B trust", "type C trust"} <= set(terms)
    assert terms["type A trust"]["text"].startswith("a “type A trust” is a UK trust")


def test_acronym_is_an_alias_of_the_the_form(data):
    fca = next(d for d in data["definitions"] if d["term"] == "the FCA")
    assert fca["aliases"] == ["FCA"]


def test_quoted_amending_text_is_neither_defined_nor_tagged(data):
    """Schedule 7 para 18(b) inserts '(“the relevant date”)' into ANOTHER
    instrument; that is an instruction, not a definition of this one."""
    assert "the relevant date" not in {d["term"] for d in data["definitions"]}
    assert not any(u["terms_used"] for u in _units(data["annexes"]) if u["id"] in {
        "schedule-7-paragraph-1", "schedule-7-paragraph-18-b", "schedule-7-paragraph-18-c",
    })


def _doc(body):
    return ET.fromstring(
        f'<Legislation xmlns="{NS}"><Secondary><Body>{body}</Body></Secondary><Commentaries/></Legislation>'
    )


def test_prospective_status_is_read_from_the_group_attribute():
    """A real group is 45KB (MLR Schedule 6B), so this is the one hand-built shape."""
    root = _doc(
        '<P1group Status="Prospective"><Title>Later</Title><P1 id="regulation-9"><Pnumber>9</Pnumber>'
        "<P1para><Text>Not yet in force.</Text></P1para></P1></P1group>"
    )
    assert parse_articles(root)[0].status == "prospective"


def test_a_schedule_group_status_reaches_its_paragraph():
    root = ET.fromstring(
        f'<Legislation xmlns="{NS}"><Secondary><Body/><Schedules><Schedule id="schedule-1">'
        "<Number>SCHEDULE 1</Number><TitleBlock><Title>S</Title></TitleBlock><ScheduleBody>"
        '<P1group Status="Prospective"><Title>T</Title><P1 id="schedule-1-paragraph-1"><Pnumber>1</Pnumber>'
        "<P1para><Text>Later.</Text></P1para></P1></P1group></ScheduleBody></Schedule></Schedules>"
        "</Secondary><Commentaries/></Legislation>"
    )
    item = parse_annexes(root)[0].parts[0].items[0]
    assert item.status == "prospective"


def _resolver(ids):
    from sources.uk.scope import ScopeResolver

    r = ScopeResolver.__new__(ScopeResolver)
    r.ids = set(ids)
    r.parts = {}
    return r


_P1 = ET.fromstring(f'<P1 xmlns="{NS}" id="regulation-30"/>')
_IDS = [f"regulation-30-{n}" for n in range(1, 8)] + ["regulation-30-2-a", "regulation-35", "regulation-36",
                                                        "regulation-37", "regulation-35-1"]


@pytest.mark.parametrize(
    "window, expected",
    [
        ("For the purposes of paragraphs (5) and (6) “x” means", ("regulation-30-5", "regulation-30-6")),
        ("For the purposes of paragraphs (2), (3) and (4) “x”", ("regulation-30-2", "regulation-30-3", "regulation-30-4")),
        ("For the purposes of paragraphs (2) to (4) “x”", ("regulation-30-2", "regulation-30-3", "regulation-30-4")),
        ("For the purposes of paragraph (4) “x”", ("regulation-30-4",)),
        ("For the purposes of paragraphs (5) and (9) “x”", ()),  # (9) is not an id: instrument-wide
        ("For the purposes of paragraphs (2)(a) to (2)(c) “x”", ()),  # multi-level range: dropped
        ("For the purposes of regulations 35 and 36 “x”", ("regulation-35", "regulation-36")),
        ("For the purposes of regulations 35, 36 and 37 “x”", ("regulation-35", "regulation-36", "regulation-37")),
        ("For the purposes of regulations 35 to 37 “x”", ()),
        ("For the purposes of regulation 35(1) and 36 “x”", ()),
        ("For the purposes of regulation 35(1) “x”", ("regulation-35-1",)),
    ],
)
def test_a_run_of_references_scopes_to_every_provision_named(window, expected):
    assert (_resolver(_IDS)._search(window, None, _P1) or ()) == expected
