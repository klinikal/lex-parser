"""Schema-level guarantees that both jurisdictions rely on."""

from dataclasses import asdict, fields

from common.schema import Amendment, Annex, AnnexPart, Article, Paragraph, Point


def test_amendment_roundtrips():
    a = Amendment(type="substitution", ref="key-abc", note="Words substituted (31.12.2020)")
    assert asdict(a) == {
        "type": "substitution",
        "ref": "key-abc",
        "note": "Words substituted (31.12.2020)",
    }


def test_number_is_a_string_so_amendment_inserted_provisions_fit():
    """UK inserts regulations numbered 23A / 3ZA / A1; ints cannot hold those,
    and truncating to the numeric part collides 23 with 23A."""
    a = Article(type="article", number="23A", ordinal=24, id="regulation-23A", title="T")
    p = Paragraph(id="regulation-23A-1A", number="1A", ordinal=2, text="x")
    assert a.number == "23A"
    assert p.number == "1A"


def test_label_carries_the_native_citation():
    """Class names are EU-flavoured for historical reasons; label is the
    legally correct citation. Consumers cite from label, never the class name."""
    uk = Article(type="article", number="5", ordinal=5, id="regulation-5",
                 title="T", label="regulation 5")
    eu = Article(type="article", number="5", ordinal=5, id="art_5",
                 title="T", label="Article 5")
    assert uk.label == "regulation 5"
    assert eu.label == "Article 5"


def test_every_text_bearing_node_can_carry_amendments():
    for cls in (Article, Paragraph, Point, AnnexPart):
        names = {f.name for f in fields(cls)}
        assert "amendments" in names, f"{cls.__name__} is missing amendments"


def test_new_fields_all_have_defaults():
    """sources.eu constructs these positionally; new fields must not break it."""
    Article(type="article", number="1", ordinal=1, id="art_1", title="T")
    Point(id="p", key="a", text="t")
    Annex(type="annex", roman=None, number="1", id="sch_1", title="T")


def test_annex_roman_is_optional_for_uk_schedules():
    """UK has 'Schedule 1', not 'Schedule I'."""
    s = Annex(type="annex", roman=None, number="1", id="schedule-1",
              title="Payment Services", label="Schedule 1")
    assert s.roman is None
    assert s.label == "Schedule 1"


def test_annex_number_is_a_string_so_amendment_inserted_schedules_fit():
    """UK inserts schedules numbered 1A / 11A / A1; ints cannot hold "A1",
    and truncating to digits-only collides "Schedule A1" with "Schedule 1"."""
    s = Annex(type="annex", roman=None, number="A1", id="schedule-A1", title="T")
    assert s.number == "A1"
