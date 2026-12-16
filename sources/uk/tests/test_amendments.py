"""Amendment markup is the single most error-prone part of CLML.

Text must read as clean consolidated prose with wrappers stripped, while the
provenance survives separately. Numbers hide inside those same wrappers, so
naive .text reads empty — that trap is asserted explicitly here."""

import json
import xml.etree.ElementTree as ET

import pytest

from sources.uk.amendments import (
    build_commentary_index,
    lead_and_trailing_text,
    number_of,
    text_of,
)

NS = "http://www.legislation.gov.uk/namespaces/legislation"


def parse(xml):
    return ET.fromstring(f'<Legislation xmlns="{NS}">{xml}</Legislation>')


def test_build_commentary_index_maps_ref_to_prose():
    root = parse("""
      <Commentaries>
        <Commentary id="key-abc"><Para><Text>Words substituted (31.12.2020).</Text></Para></Commentary>
        <Commentary id="key-def"><Para><Text>Reg. 5 inserted (1.1.2021).</Text></Para></Commentary>
      </Commentaries>
    """)
    index = build_commentary_index(root)
    assert index["key-abc"] == "Words substituted (31.12.2020)."
    assert index["key-def"] == "Reg. 5 inserted (1.1.2021)."


def test_substitution_wrapper_is_stripped_from_text_but_recorded():
    root = parse("""
      <Root>
        <Commentaries>
          <Commentary id="key-abc"><Para><Text>Words in reg. 2(1) substituted (31.12.2020) by S.I. 2018/1201.</Text></Para></Commentary>
        </Commentaries>
        <P2para>
          <Text>a person who acts on behalf of an <Substitution ChangeId="c1" CommentaryRef="key-abc">authorised payment institution</Substitution> in the provision of payment services</Text>
        </P2para>
      </Root>
    """)
    commentaries = build_commentary_index(root)
    para = root.find(f".//{{{NS}}}P2para")
    text, amendments = text_of(para, commentaries)

    assert text == (
        "a person who acts on behalf of an authorised payment institution "
        "in the provision of payment services"
    )
    assert len(amendments) == 1
    assert amendments[0].type == "substitution"
    assert amendments[0].ref == "key-abc"
    assert amendments[0].note.startswith("Words in reg. 2(1) substituted")


def test_addition_and_repeal_are_typed_correctly():
    root = parse("""
      <Root>
        <Commentaries><Commentary id="k"><Para><Text>note</Text></Para></Commentary></Commentaries>
        <P2para>
          <Text>alpha <Addition CommentaryRef="k">beta</Addition> gamma <Repeal CommentaryRef="k">delta</Repeal></Text>
        </P2para>
      </Root>
    """)
    commentaries = build_commentary_index(root)
    text, amendments = text_of(root.find(f".//{{{NS}}}P2para"), commentaries)
    assert text == "alpha beta gamma delta"
    assert sorted(a.type for a in amendments) == ["addition", "repeal"]


def test_amendments_are_deduplicated_by_ref():
    """One commentary often covers several wrappers in the same provision;
    the provision should cite it once, not once per wrapper."""
    root = parse("""
      <Root>
        <Commentaries><Commentary id="k"><Para><Text>note</Text></Para></Commentary></Commentaries>
        <P2para><Text><Addition CommentaryRef="k">a</Addition> and <Addition CommentaryRef="k">b</Addition></Text></P2para>
      </Root>
    """)
    commentaries = build_commentary_index(root)
    _, amendments = text_of(root.find(f".//{{{NS}}}P2para"), commentaries)
    assert len(amendments) == 1


def test_unresolvable_commentary_ref_fails_loudly():
    root = parse("""
      <Root>
        <Commentaries/>
        <P2para><Text><Addition CommentaryRef="key-missing">x</Addition></Text></P2para>
      </Root>
    """)
    commentaries = build_commentary_index(root)
    try:
        text_of(root.find(f".//{{{NS}}}P2para"), commentaries)
    except KeyError as error:
        assert "key-missing" in str(error)
    else:
        raise AssertionError("expected a KeyError for an unresolvable CommentaryRef")


def test_number_of_unwraps_amendment_markup():
    """<Pnumber><Addition>3</Addition></Pnumber> reads empty via .text —
    this is the trap that silently drops amendment-inserted provisions."""
    plain = parse("<P1><Pnumber>7</Pnumber></P1>").find(f".//{{{NS}}}P1")
    wrapped = parse('<P1><Pnumber><Addition ChangeId="c">23A</Addition></Pnumber></P1>').find(f".//{{{NS}}}P1")
    assert number_of(plain) == "7"
    assert number_of(wrapped) == "23A"


def test_lead_and_trailing_text_split_around_nested_provisions():
    """A paragraph often has a lead-in, then lettered points, then a closing
    sentence. Gluing the closing sentence onto the lead corrupts reading
    order — the same bug already fixed on the EU side."""
    root = parse("""
      <Root>
        <Commentaries/>
        <P2para>
          <Text>The provider must, before acting—</Text>
          <P3><Pnumber>a</Pnumber><P3para><Text>notify the payer;</Text></P3para></P3>
          <P3><Pnumber>b</Pnumber><P3para><Text>give reasons.</Text></P3para></P3>
          <Text>This paragraph does not apply in an emergency.</Text>
        </P2para>
      </Root>
    """)
    commentaries = build_commentary_index(root)
    lead, trailing, _ = lead_and_trailing_text(
        root.find(f".//{{{NS}}}P2para"), commentaries
    )
    assert lead == "The provider must, before acting—"
    assert trailing == "This paragraph does not apply in an emergency."


def test_lead_and_trailing_text_keeps_block_amendment_and_append_text():
    """Real shape from PSR regulation-15-c-ii: a P4para with children
    [Text, BlockAmendment, AppendText]. The old implementation only ever
    collected <Text> children, silently dropping the substituted wording
    inside BlockAmendment/AppendText — real operative law of this
    instrument, not another document's quoted text."""
    root = parse("""
      <Root>
        <Commentaries/>
        <P4para>
          <Text>for "provided that" to the end there were substituted&#8212;</Text>
          <BlockAmendment><Text>provided that the FCA is satisfied that the conditions
            set out in regulation 14(4) to (11) are being or are likely to be met</Text>
          </BlockAmendment>
          <AppendText>and that the monthly average over any period of 12 months of the
            total amount of payment transactions does not exceed the relevant limit.</AppendText>
        </P4para>
      </Root>
    """)
    commentaries = build_commentary_index(root)
    lead, trailing, _ = lead_and_trailing_text(
        root.find(f".//{{{NS}}}P4para"), commentaries
    )
    # No P1..P5 child is present here, so BlockAmendment/AppendText never
    # trigger the trailing split — they join lead rather than vanish.
    assert trailing == ""
    assert lead.startswith('for "provided that" to the end there were substituted—')
    assert "provided that the FCA is satisfied" in lead
    assert "monthly average over any period of 12 months" in lead


def test_quoted_provision_inside_block_amendment_gets_a_separated_marker():
    """A BlockAmendment can wrap a FULL QUOTED provision (another
    instrument's P1/P2/P3, being substituted in) rather than plain prose.
    Blindly itertext()-ing through it glues the quoted Pnumber straight onto
    the following words — "ethe person..." instead of "(e) the person...".
    Real corruption found in uksi-2017-752.xml regulation 15(d)/(e) and
    19(d)/(e)."""
    root = parse("""
      <Root>
        <Commentaries/>
        <P4para>
          <Text>for sub-paragraph (e) there were substituted&#8212;</Text>
          <BlockAmendment>
            <P1><Pnumber>e</Pnumber><P1para><Text>the person does not meet, or is unlikely to meet, the condition.</Text></P1para></P1>
          </BlockAmendment>
        </P4para>
      </Root>
    """)
    commentaries = build_commentary_index(root)
    lead, trailing, _ = lead_and_trailing_text(
        root.find(f".//{{{NS}}}P4para"), commentaries
    )
    assert trailing == ""
    assert "(e) the person does not meet" in lead
    assert "ethe person" not in lead


def test_whitespace_is_collapsed_without_gluing_words():
    root = parse("""
      <Root><Commentaries/>
      <P2para><Text>alpha
        <Addition CommentaryRef="">beta</Addition>   gamma</Text></P2para></Root>
    """)
    text, _ = text_of(root.find(f".//{{{NS}}}P2para"), {})
    assert text == "alpha beta gamma"


def test_already_terminated_list_item_does_not_get_a_second_semicolon():
    """A <ListItem> whose OWN printed text already ends in ";" (real: PSR
    regulation 2's defined-terms list, each entry already punctuated) must
    not get our appended "; " doubled on top of it ("...2000;; "next")."""
    root = parse("""
      <Root><Commentaries/>
      <OrderedList>
        <ListItem><Para><Text>the Financial Services and Markets Act 2000;</Text></Para></ListItem>
        <ListItem><Para><Text>“account information service”</Text></Para></ListItem>
      </OrderedList>
      </Root>
    """)
    text, _ = text_of(root.find(f".//{{{NS}}}OrderedList"), {})
    assert ";;" not in text
    assert "2000; “account information service”" in text


def test_list_item_already_ending_in_terminal_punctuation_is_not_doubled():
    """A <ListItem> whose own printed text already ends in "."
    or "," (real: Companies Act 2006 s.1(1), "...this Act).") must not get
    our appended ";" doubled into ".;"/",;" — the same class of hazard
    test_already_terminated_list_item_does_not_get_a_second_semicolon
    covers for a source that already ends in ";", just with different
    terminal punctuation."""
    root = parse("""
      <Root><Commentaries/>
      <OrderedList>
        <ListItem><Para><Text>formed and registered under this Act).</Text></Para></ListItem>
        <ListItem><Para><Text>an existing company for this purpose,</Text></Para></ListItem>
        <ListItem><Para><Text>a company incorporated outside the UK</Text></Para></ListItem>
      </OrderedList>
      </Root>
    """)
    text, _ = text_of(root.find(f".//{{{NS}}}OrderedList"), {})
    assert ".;" not in text
    assert ",;" not in text
    assert "this Act). an existing company" in text
    assert "this purpose, a company incorporated" in text


def test_list_item_without_terminal_punctuation_still_gets_separated():
    """The normal case must keep working: a <ListItem> whose own text does
    NOT end in "." "," ";" or ":" still gets the "; " join so consecutive
    items don't glue together with no boundary at all."""
    root = parse("""
      <Root><Commentaries/>
      <OrderedList>
        <ListItem><Para><Text>the Financial Services and Markets Act 2000</Text></Para></ListItem>
        <ListItem><Para><Text>the Payment Services Regulations 2017</Text></Para></ListItem>
      </OrderedList>
      </Root>
    """)
    text, _ = text_of(root.find(f".//{{{NS}}}OrderedList"), {})
    assert "2000; the Payment Services Regulations 2017" in text


def test_adjacent_fragments_that_would_collide_get_a_space():
    """A source-literal "(b)" sitting in its own <Para> sibling with no
    tail whitespace must not glue onto the preceding sibling's text
    ("omitted;(b)") — real: PSR/EMR quoted-substitution lists rendered as
    consecutive <Para> elements, each holding one lettered limb as plain
    prose rather than a numbered provision."""
    root = parse("""
      <Root><Commentaries/>
      <P4para>
        <Para><Text>(a) subsection (1)(b) were omitted;</Text></Para>
        <Para><Text>(b) subsection (2) were substituted.</Text></Para>
      </P4para>
      </Root>
    """)
    text, _ = text_of(root.find(f".//{{{NS}}}P4para"), {})
    assert "omitted;(b)" not in text
    assert "omitted; (b)" in text



def test_table_cells_are_pipe_separated_not_glued():
    """Plain itertext() over a <Tabular>'s inner table glues adjacent cells
    with no separator ("Payment servicesInitial capital..."), the same
    class of bug as the Pnumber-gluing trap above. Real documents mix
    xhtml:-prefixed and bare-namespace td/th for the identical namespace —
    both must be caught by local name."""
    root = parse("""
      <Root><Commentaries/>
      <Tabular><xhtml:table xmlns:xhtml="http://www.w3.org/1999/xhtml">
        <xhtml:tbody>
          <xhtml:tr><xhtml:th>Payment services</xhtml:th><xhtml:th>Initial capital requirement (euros)</xhtml:th></xhtml:tr>
          <xhtml:tr><td>Money remittance</td><td>20,000</td></xhtml:tr>
        </xhtml:tbody>
      </xhtml:table></Tabular>
      </Root>
    """)
    text, _ = text_of(root.find(f".//{{{NS}}}Tabular"), {})
    assert "servicesInitial" not in text
    assert "Payment services | Initial capital requirement (euros)" in text
    assert "Money remittance | 20,000" in text


# --- real document regression ----------------------------------

# A handful of provisions in the Companies Act 2006 genuinely contain ".;"
# in their OWN source text — not our synthetic list-item ";" separator
# colliding with terminal punctuation, but a real <AppendText>/<Addition>/
# <Substitution> wrapper whose literal content is ";"/"; and"/"...;",
# immediately following another wrapper's own real trailing ".". These are
# correct as rendered and must stay excluded from the regression check
# below, or the check would demand corrupting genuine source text:
#   - section-181-2-a: a whole-provision <BlockAmendment> quoting a
#     substituted subsection that itself ends in a real "." (not a
#     ListItem), followed by a sibling <AppendText>;</AppendText>
#   - section-911-3-e: <Text>...section 910.<Addition>; and</Addition></Text>
#     — "; and" is itself the literal inserted text
#   - schedule-2-paragraph-37-a / schedule-11A-paragraph-52-a:
#     <Substitution>...;</Substitution> — the trailing "...;" is itself the
#     literal substituted text
_KNOWN_GENUINE_DOT_SEMICOLON_IDS = {
    "section-181-2-a",
    "section-911-3-e",
    "schedule-2-paragraph-37-a",
    "schedule-11A-paragraph-52-a",
}


def _iter_rendered_text_fields(obj, current_id=None):
    """Yield (id, field_name, value) for every "text"/"trailing_text"
    string in an ingested document's JSON — the fields built by
    sources.uk.amendments.text_of, i.e. the actual code under test here.
    Deliberately excludes Amendment "note" fields (built by
    build_commentary_index's plain itertext() flatten, a different code
    path that legitimately contains ";"-separated citation lists like
    "reg. 1, Sch.; 2020 c. 1, Sch. 5 para. 1(1)")."""
    if isinstance(obj, dict):
        node_id = obj.get("id", current_id)
        for key, value in obj.items():
            if key in ("text", "trailing_text") and isinstance(value, str):
                yield node_id, key, value
            else:
                yield from _iter_rendered_text_fields(value, node_id)
    elif isinstance(obj, list):
        for item in obj:
            yield from _iter_rendered_text_fields(item, current_id)


def test_real_companies_act_2006_has_no_doubled_join_punctuation():
    """Regression, confirmed on the Companies Act 2006
    (ukpga/2006/46): the list-item joiner used to append ";" even when a
    <ListItem>'s own text already ended in "." or "," — producing ".;"/
    ",;" artifacts (e.g. section-1-1's "...this Act).;") — and that
    doubling made the section-12-paragraph-2-2-style CommentaryRef-in-
    <Text> case (a source structurally different from the 352 other
    dot-only repealed provisions) fail check_uk_document's invariant 6."""
    from common.paths import SOURCE_DIR

    xml_path = SOURCE_DIR / "uk" / "ukpga-2006-46.xml"
    if not xml_path.exists():
        pytest.skip(f"{xml_path} not fetched — run sources.uk.fetch first")

    from sources.uk.ingest import ingest

    result = ingest("ukpga/2006/46")
    assert result["status"] == "ok", result["error"]

    data = json.loads(open(result["path"], encoding="utf-8").read())

    for node_id, field, value in _iter_rendered_text_fields(data):
        assert ",;" not in value, f"{node_id}.{field}: {value!r}"
        if ".;" in value:
            assert node_id in _KNOWN_GENUINE_DOT_SEMICOLON_IDS, (
                f"unexpected doubled-punctuation-looking ',;' in "
                f"{node_id}.{field}: {value!r}"
            )
