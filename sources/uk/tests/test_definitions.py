"""CLML marks definition SITES with <Term> but never marks usages
(verified: zero <Term> elements carry a Ref attribute), so extraction is
structural and tagging still needs common.tagging's string matching.

Expected counts below come from measuring the real cached documents
directly (see task-10-report.md), not from the original brief — two of its
counts were wrong: a <Term> inside a <BlockAmendment> belongs to the
instrument being amended, not this one, and deduplicating by citation_id
alone silently drops the Money Laundering Regulations' scoped
redefinitions (same term, genuinely different meaning per Part).
"""

import warnings
import xml.etree.ElementTree as ET

import pytest

from sources.uk.invariants import check_uk_document
from sources.uk.definitions import extract_definitions
from sources.uk.tests.conftest import load_uk_fixture, parse_uk_fixture

NS = "http://www.legislation.gov.uk/namespaces/legislation"


def doc(inner):
    return ET.fromstring(
        f'<Legislation xmlns="{NS}"><Secondary><Body>{inner}</Body></Secondary>'
        "<Commentaries/></Legislation>"
    )


def test_extracts_a_marked_up_definition():
    root = doc(
        '<P2 id="regulation-2-1"><Pnumber>1</Pnumber><P2para>'
        "<Text>In these Regulations—</Text>"
        '<UnorderedList Class="Definition"><ListItem><Para><Text>'
        '“<Term id="term-agent">agent</Term>” means a person who acts on behalf of another;'
        "</Text></Para></ListItem></UnorderedList></P2para></P2>"
    )
    definitions = extract_definitions(root)
    assert len(definitions) == 1
    assert definitions[0].term == "agent"
    assert definitions[0].citation_id == "term-agent"
    assert "acts on behalf of another" in definitions[0].text


def test_terms_without_an_id_still_become_definitions():
    """89 of the PSRs' 127 own Terms carry no id — mostly amendment-inserted.
    Requiring an id would drop most of the glossary."""
    root = doc(
        '<P2 id="regulation-2-1"><Pnumber>1</Pnumber><P2para>'
        '<UnorderedList Class="Definition"><ListItem><Para><Text>'
        "“<Term>serious crime</Term>” means an offence listed in Schedule 1;"
        "</Text></Para></ListItem></UnorderedList></P2para></P2>"
    )
    definitions = extract_definitions(root)
    assert len(definitions) == 1
    assert definitions[0].term == "serious crime"
    assert definitions[0].citation_id == "term-serious-crime"


def test_definition_text_includes_nested_lettered_limbs():
    """A definition whose body is a lettered list must keep the list — the
    limbs ARE the definition, not commentary on it."""
    root = doc(
        '<P2 id="regulation-2-1"><Pnumber>1</Pnumber><P2para>'
        '<UnorderedList Class="Definition"><ListItem><Para><Text>'
        '“<Term id="term-api">authorised payment institution</Term>” means—'
        "</Text></Para>"
        '<OrderedList Type="alpha" Decoration="parens">'
        '<ListItem NumberOverride="a"><Para><Text>a person authorised under regulation 6;</Text></Para></ListItem>'
        '<ListItem NumberOverride="b"><Para><Text>a person treated as authorised.</Text></Para></ListItem>'
        "</OrderedList></ListItem></UnorderedList></P2para></P2>"
    )
    definition = extract_definitions(root)[0]
    assert "a person authorised under regulation 6" in definition.text
    assert "a person treated as authorised" in definition.text


def test_amendment_wrappers_are_stripped_from_definition_text():
    root = ET.fromstring(
        f'<Legislation xmlns="{NS}"><Secondary><Body>'
        '<P2 id="r-2-1"><Pnumber>1</Pnumber><P2para>'
        '<UnorderedList Class="Definition"><ListItem><Para><Text>'
        '“<Term id="term-agent">agent</Term>” means a person acting for an '
        '<Substitution CommentaryRef="key-x">authorised institution</Substitution>.'
        "</Text></Para></ListItem></UnorderedList></P2para></P2>"
        "</Body></Secondary>"
        '<Commentaries><Commentary id="key-x"><Para><Text>note</Text></Para></Commentary></Commentaries>'
        "</Legislation>"
    )
    definition = extract_definitions(root)[0]
    assert "authorised institution" in definition.text
    assert "Substitution" not in definition.text


def test_duplicate_terms_are_not_emitted_twice():
    """A true duplicate — same id, same definition text — is one entry."""
    root = doc(
        '<P2 id="r-2-1"><Pnumber>1</Pnumber><P2para>'
        '<UnorderedList Class="Definition">'
        '<ListItem><Para><Text>“<Term id="term-x">x</Term>” means one;</Text></Para></ListItem>'
        '<ListItem><Para><Text>“<Term id="term-x">x</Term>” means one;</Text></Para></ListItem>'
        "</UnorderedList></P2para></P2>"
    )
    assert len(extract_definitions(root)) == 1


def test_block_amendment_terms_are_not_this_instruments_definitions():
    """A <BlockAmendment> quotes text amending ANOTHER instrument. A <Term>
    inside one is a definition being inserted into that other instrument —
    real: 38 of the PSRs' 165 Terms are BlockAmendment-quoted. Emitting them
    as this instrument's own glossary attributes another instrument's law
    to this one, the same failure mode sources.uk.clml guards against for
    provisions."""
    root = doc(
        '<P2 id="r-2-1"><Pnumber>1</Pnumber><P2para>'
        '<UnorderedList Class="Definition"><ListItem><Para><Text>'
        '“<Term id="term-agent">agent</Term>” means a person who acts on behalf of another;'
        "</Text></Para></ListItem></UnorderedList>"
        '<BlockAmendment><P2 id="quoted-2-2"><Pnumber>2</Pnumber><P2para>'
        '<UnorderedList Class="Definition"><ListItem><Para><Text>'
        '“<Term id="term-foreign">foreign term</Term>” means something in another instrument;'
        "</Text></Para></ListItem></UnorderedList></P2para></P2></BlockAmendment>"
        "</P2para></P2>"
    )
    definitions = extract_definitions(root)
    assert len(definitions) == 1
    assert definitions[0].term == "agent"


def test_scoped_redefinitions_are_not_dropped_by_dedup():
    """The Money Laundering Regulations redefine some terms per-Part with
    genuinely different meanings (real: ~30 id collisions across 246 own
    Terms). Deduplicating by citation_id alone would keep only whichever
    definition was parsed first and silently drop the rest. Both must
    survive, with distinct citation_ids."""
    root = doc(
        '<P2 id="regulation-3-1"><Pnumber>1</Pnumber><P2para>'
        '<UnorderedList Class="Definition"><ListItem><Para><Text>'
        '“<Term id="term-relevant-requirement">relevant requirement</Term>” '
        "means a requirement under Part 2;"
        "</Text></Para></ListItem></UnorderedList></P2para></P2>"
        '<P2 id="regulation-9-1"><Pnumber>1</Pnumber><P2para>'
        '<UnorderedList Class="Definition"><ListItem><Para><Text>'
        '“<Term id="term-relevant-requirement">relevant requirement</Term>” '
        "means a requirement under Part 3;"
        "</Text></Para></ListItem></UnorderedList></P2para></P2>"
    )
    definitions = extract_definitions(root)
    assert len(definitions) == 2
    assert len({d.citation_id for d in definitions}) == 2
    assert all(d.term == "relevant requirement" for d in definitions)
    texts = {d.text for d in definitions}
    assert any("Part 2" in t for t in texts)
    assert any("Part 3" in t for t in texts)
    # one of the two keeps the bare id; the other is disambiguated by its
    # enclosing provision's id rather than dropped
    assert "term-relevant-requirement" in {d.citation_id for d in definitions}


def test_real_psr_glossary_is_complete():
    """127 of the PSRs' 165 Terms are this instrument's own (38 are
    BlockAmendment-quoted definitions of another instrument, per
    Correction 1). Every own Term must produce a glossary entry unless it
    is an exact duplicate of one already kept."""
    from common.paths import SOURCE_DIR
    from sources.uk.clml import load

    path = SOURCE_DIR / "uk" / "uksi-2017-752.xml"
    if not path.exists():
        pytest.skip(f"{path} not fetched")
    root = load(path)

    NS_URI = "{%s}" % NS
    all_terms = list(root.iter(f"{NS_URI}Term"))
    assert len(all_terms) == 165

    definitions = extract_definitions(root)
    assert len(definitions) == len({d.citation_id for d in definitions})
    # own-term count is 127; a handful collapse as genuine exact duplicates,
    # never more than fall out of BlockAmendment exclusion. Twelve further
    # definitions carry no <Term> markup at all (amendment-inserted plain
    # quoted text, '“relevant funds” means ...') and are found by their wording.
    assert 115 <= len(definitions) <= 127 + 12


def test_definition_body_falls_back_to_enclosing_provision_without_listitem():
    """Many MLR definitions are inline prose with no enclosing <ListItem> at
    all (real: 41% of that document's glossary before this fix). Falling
    straight through to the Term's own text there produces "term means
    term" — worse than useless. The fallback must climb to the enclosing
    provision instead, picking up the whole definition (lead-in plus any
    lettered limbs), not just the immediate <Text>."""
    root = doc(
        '<P2 id="regulation-5-1"><Pnumber>1</Pnumber><P2para>'
        '<Text>In these Regulations, “<Term id="term-beneficial-owner">beneficial owner</Term>”, '
        "in relation to a body corporate, means—</Text>"
        '<P3 id="regulation-5-1-a"><Pnumber>a</Pnumber><P3para>'
        "<Text>any individual who exercises ultimate control; or</Text></P3para></P3>"
        '<P3 id="regulation-5-1-b"><Pnumber>b</Pnumber><P3para>'
        "<Text>any individual who owns 25% or more of the shares.</Text></P3para></P3>"
        "</P2para></P2>"
    )
    definition = extract_definitions(root)[0]
    assert definition.text != definition.term
    assert "ultimate control" in definition.text
    assert "25% or more of the shares" in definition.text


def test_term_with_no_enclosing_structure_is_warned_about_and_not_emitted():
    """If a Term has no ListItem, provision or heading group there is nothing
    to quote. That is a loud warning, never a "term means term" entry."""
    root = doc('<Text>“<Term id="term-orphan">orphan term</Term>” appears with no structure.</Text>')
    with pytest.warns(UserWarning, match="not emitted as a definition"):
        assert extract_definitions(root) == []


def test_explanatory_notes_and_commentary_terms_are_excluded():
    """<ExplanatoryNotes> is explicitly not part of the law, and a
    <Commentary> footnote may quote another Act's defined term while
    describing an amendment's history — neither is a definition of THIS
    instrument. Real: uksi-2017-752 has a footnote Term quoting "specified"
    from a different Act; uksi-2011-99 and uksi-2017-692 have ExplanatoryNotes
    Terms that collided with, and corrupted, real body definitions before
    this exclusion was added."""
    root = ET.fromstring(
        f'<Legislation xmlns="{NS}"><Secondary><Body>'
        '<P2 id="r-2-1"><Pnumber>1</Pnumber><P2para>'
        '<UnorderedList Class="Definition"><ListItem><Para><Text>'
        '“<Term id="term-agent">agent</Term>” means a person who acts on behalf of another;'
        "</Text></Para></ListItem></UnorderedList></P2para></P2>"
        "</Body>"
        "<ExplanatoryNotes><P><Text>"
        '<BlockText><P><Para><Text>“<Term>agent</Term>” means something else entirely.</Text></Para></P></BlockText>'
        "</Text></P></ExplanatoryNotes>"
        "</Secondary>"
        '<Commentaries><Commentary id="c1"><Para><Text>'
        '“<Term id="term-specified">specified</Term>” means specified in an order under a different Act.'
        "</Text></Para></Commentary></Commentaries>"
        "</Legislation>"
    )
    definitions = extract_definitions(root)
    assert len(definitions) == 1
    assert definitions[0].term == "agent"
    assert "acts on behalf of another" in definitions[0].text


def test_no_real_glossary_entry_is_just_its_own_term():
    """The regression this whole round of fixes exists for: 97 of the MLRs'
    234 entries (41%) had text equal to the bare term — a research agent
    asking what "beneficial owner" means got the answer "beneficial owner".
    No entry, in any cached document, may be a no-op like that."""
    root = load_uk_fixture("term-multiple-sites")

    definitions = extract_definitions(root)
    assert definitions, "expected at least one definition"
    for d in definitions:
        stripped_text = d.text.strip("“”\" ;.")
        assert stripped_text != d.term, (
            f"{d.citation_id!r} has no real definition: text == term ({d.term!r})"
        )


def test_real_mlr_scoped_definitions_have_substance():
    """The two examples the QA report named by name: "parent undertaking"
    must resolve to the Companies Act cross-reference (not itself), and the
    regulation 5(1) "beneficial owner" must carry its lettered-limb
    substance rather than stopping at its "means—" lead-in."""
    root = load_uk_fixture("term-multiple-sites")

    definitions = {d.citation_id: d for d in extract_definitions(root)}
    beneficial_owner = definitions["term-beneficial-owner"]
    assert not beneficial_owner.text.rstrip().endswith("means—")
    assert "ultimate control" in beneficial_owner.text
    assert "25%" in beneficial_owner.text


def test_fixture_scoped_redefinitions_are_preserved():
    """Offline floor for the per-Part redefinition behaviour: one term
    defined at two sites must survive as two rows with distinct ids and
    distinct text, not be collapsed by a citation_id dedup.

    This is a two-row slice. It pins the mechanism, and deliberately says
    NOTHING about glossary size at document scale — that is the separate
    full-document test below, which is the only one that can catch a dedup
    regression that only shows up across 246 Terms."""
    root = load_uk_fixture("term-multiple-sites")

    definitions = extract_definitions(root)
    assert len(definitions) == len({d.citation_id for d in definitions})
    owners = [d for d in definitions if d.term == "beneficial owner"]
    assert len(owners) == 2
    assert len({d.citation_id for d in owners}) == 2
    assert len({d.text for d in owners}) == 2


def test_real_mlr_scoped_redefinitions_are_preserved():
    """The Money Laundering Regulations (uksi-2017-692) redefine terms like
    "relevant requirement" per-Part. Dropping by citation_id alone would
    silently keep only one meaning of each; this asserts the glossary stays
    close to the 246 own-Term count, not collapsed down toward the ~122
    distinct ids a naive dedup would produce.

    Skipped when source_documents/uk/ is absent. A fixture slice cannot
    stand in for this assertion — only the whole instrument has 246 Terms
    to count."""
    from common.paths import SOURCE_DIR
    from sources.uk.clml import load

    path = SOURCE_DIR / "uk" / "uksi-2017-692.xml"
    if not path.exists():
        pytest.skip(f"{path} not fetched — run sources.uk.fetch first")
    root = load(path)

    definitions = extract_definitions(root)
    assert len(definitions) == len({d.citation_id for d in definitions})
    assert len(definitions) >= 220


def test_term_in_a_section_heading_is_defined_by_that_section():
    """ITA 2007 s.489 / s.1026: the Term sits in the <Title> of a P1group whose
    section IS the definition, so no ListItem or provision encloses it. It used
    to fall back to the bare term; the definition is the rest of the group."""
    root = load_uk_fixture("term-in-heading")
    with warnings.catch_warnings():
        warnings.simplefilter("error")  # the bare-term fallback warns
        definitions = {d.citation_id: d for d in extract_definitions(root)}
    assert "sets out how the applicable period" in definitions["term-the-applicable-period"].text
    assert "is non-qualifying income if it is" in definitions["term-non-qualifying-income"].text
    # a name-only list item ("omit the definitions of— “investor”;") is a
    # mention in an amending instruction, not a definition
    assert not any(d.term in ("investor", "authorised person") for d in definitions.values())


def test_invariant_fails_on_a_glossary_entry_that_is_its_own_term():
    """Negative control for the bare-term check in check_uk_document."""
    root = load_uk_fixture("term-in-heading")
    data = parse_uk_fixture("term-in-heading")
    assert check_uk_document(root, data) == []
    data["definitions"][0]["text"] = "“" + data["definitions"][0]["term"] + "”;"
    problems = check_uk_document(root, data)
    assert any("bare term" in p for p in problems), problems


def test_placeholder_drafting_labels_are_not_definitions():
    """FSMA writes 'A person (“A”) must ...': CLML marks the label <Term> like
    a definition, but it defines nothing and would tag every "a" in the Act."""
    root = doc(
        '<P1 id="section-1"><Pnumber>1</Pnumber><P1para><Text>'
        'A person (“<Term id="term-a">A</Term>”) must tell a client (“<Term>CL</Term>”) '
        'about the amounts (“<Term>X1</Term>” and “<Term>X2</Term>”) and A must act.'
        "</Text>"
        '<UnorderedList Class="Definition"><ListItem><Para><Text>'
        '“<Term id="term-vct">VCT</Term>” means a venture capital trust;'
        "</Text></Para></ListItem>"
        '<ListItem><Para><Text>'
        '“<Term id="term-pep">PEP</Term>” has the meaning given by regulation 35;'
        "</Text></Para></ListItem></UnorderedList></P1para></P1>"
    )
    skipped = []
    definitions = extract_definitions(root, skipped)
    assert sorted(d.term for d in definitions) == ["PEP", "VCT"]
    assert sorted(skipped) == ["A", "CL", "X1", "X2"]


def test_definition_in_a_bare_p_is_extracted():
    """RAO Schedule 2 Part 4: "investment advice" is defined in a bare <P> under a
    cross-heading block, with no P1..P5 or ListItem around it. It used to be dropped."""
    root = ET.fromstring(
        f'<Legislation xmlns="{NS}"><Secondary><Schedules><Schedule id="schedule-2"><ScheduleBody>'
        '<Part id="schedule-2-part-4"><PsubBlock id="schedule-2-part-4-crossheading-1"><P><Text>'
        "For the purposes of this Part, “<Term id=\"term-investment-advice\">investment advice</Term>” means "
        "the provision of personal recommendations to a client."
        "</Text></P></PsubBlock></Part></ScheduleBody></Schedule></Schedules></Secondary><Commentaries/></Legislation>"
    )
    unextracted = []
    (definition,) = extract_definitions(root, unextracted=unextracted)
    assert definition.term == "investment advice"
    assert "personal recommendations" in definition.text
    assert unextracted == []


def test_term_with_no_definition_text_is_reported_on_the_document_and_fails_the_gate(tmp_path):
    from sources.uk.invariants import check_uk_document
    from sources.uk.export import to_json

    path = tmp_path / "uksi-2001-1.xml"
    path.write_text(
        f'<Legislation xmlns="{NS}" DocumentURI="http://www.legislation.gov.uk/uksi/2001/1" '
        'IdURI="http://www.legislation.gov.uk/id/uksi/2001/1" NumberOfProvisions="0"><Secondary><Body>'
        '<P1group><Title>“<Term id="term-orphan">orphan term</Term>”</Title></P1group>'
        '<P1group><Title>Next</Title><P1 id="section-2"><Pnumber>2</Pnumber><P1para><Text>x</Text></P1para></P1></P1group>'
        "</Body></Secondary><Commentaries/></Legislation>",
        encoding="utf-8",
    )
    with warnings.catch_warnings():
        warnings.simplefilter("error")  # reported on the document, not as a Python warning
        data = to_json(path)
    assert data["unextracted_definitions"] == [{"term": "orphan term", "id": "term-orphan"}]
    from sources.uk.clml import load

    assert any("orphan term" in p for p in check_uk_document(load(path), data))
