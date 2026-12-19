"""Australian additions to the shared output schema.

common/schema.py is shared by every jurisdiction and its dataclasses are
serialised with `asdict`, so adding a field there would change every EU, UK
and Swedish output. These subclasses add the fields Australian drafting needs
and nothing else; every extra field is optional, so a consumer written for the
shared shape reads an AU document unchanged.

Typed content (`Note`): Australian drafting keeps Notes, Examples, Penalties,
tables and forms on the provision they belong to. They are NOT part of the
subsection text and are not dropped:

  type "note" / "example"   explanatory, not operative
  type "penalty"            the penalty a provision carries (operative)
  type "table"              a table inside a provision (operative; `rows` holds it)
  type "form"               a form reproduced in an instrument (operative)
  type "heading"            a SubsectionHead nothing followed
  type "text"               running text under a Part/Division heading that has no sections of its own

`kind` on a unit says whether the unit itself is operative:
  "operative"            the law
  "simplified_outline"   an explanatory outline, never to be cited as the law
"""

from dataclasses import dataclass, field

from common.schema import Amendment, Annex, AnnexPart, Article, Definition, Paragraph, Point


@dataclass
class Note:
    id: str
    type: str
    label: str  # "Note", "Note 2", "Example", "Penalty", "Table 1"
    text: str
    after: str = ""  # id of the innermost unit this note followed in the source
    rows: list | None = None  # tables only: rows -> cells -> text


@dataclass
class AuAmendment(Amendment):
    """An amendment-history entry that has NOT commenced: the compilation text does not reflect it.

    Entries that have commenced stay plain `Amendment`s (no `commenced` key), so absence means "in the text".
    """

    commenced: bool = False


@dataclass
class AuDefinition(Definition):
    """A glossary entry that says where it applies and whether it only points at the real definition."""

    scope: str = ""  # "this Act", "section 556", "Part 5C.1": where the definition applies
    scope_id: str = ""  # id of the lead-in unit ("In this Part:") it sits under
    kind: str = "definition"  # "definition" | "signpost" ("has the meaning given by section 766C")
    points_to: list = field(default_factory=list)  # signpost: ids of the sections it names (in this document)
    defined_at: list = field(default_factory=list)  # signpost: citation_ids of the same term defined in those sections


@dataclass
class AuPoint(Point):
    notes: list = field(default_factory=list)
    kind: str = "operative"
    term: str = ""  # the defined term, for a Definition-style entry
    heading: str = ""  # a schedule subclause's SubsectionHead
    # words this item owns that were printed BETWEEN two of its sub-points ("if:"):
    # [{"after": <id of the sub-point above>, "text": ...}]. Words after the last sub-point are `trailing_text`.
    interstitial: list = field(default_factory=list)


@dataclass
class AuParagraph(Paragraph):
    heading: str = ""  # the SubsectionHead printed above a subsection
    notes: list = field(default_factory=list)
    kind: str = "operative"
    interstitial: list = field(default_factory=list)  # as on AuPoint


@dataclass
class AuArticle(Article):
    notes: list = field(default_factory=list)
    kind: str = "operative"
    repealed: bool = False
    # Headings above it, outermost first: ["Part 1", "Division 2"].
    ancestry: list = field(default_factory=list)


@dataclass
class AuAnnexPart(AnnexPart):
    id: str = ""
    notes: list = field(default_factory=list)
    heading: str = ""  # a schedule item's own heading ("1  Definitions")
    number: str = ""
    kind: str = "operative"


@dataclass
class AuAnnex(Annex):
    notes: list = field(default_factory=list)
    kind: str = "operative"
    ancestry: list = field(default_factory=list)


__all__ = ["AuDefinition", "AuAmendment", "Amendment", "Note", "AuPoint", "AuParagraph", "AuArticle", "AuAnnexPart", "AuAnnex", "AnnexPart"]
