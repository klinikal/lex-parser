"""UK-only extensions of the shared output dataclasses (common/schema.py).

CLML says more about a provision's legal state than the shared schema has a
place for: a provision can be repealed (its text is only dot fill), enacted but
not yet in force, or one half of a substitution that is not yet fully in force.
That is `status`, and only UK documents have it. It is carried by subclasses
rather than by a field on the shared classes so that every other source's
output (EU, Swedish, guidance, ...) stays byte-identical: `dataclasses.asdict`
emits `status` for these classes and for nothing else.

`status` is read from CLML's own markup, never from the prose of a commentary
note:

  ""                   in force (or no state is marked)
  "repealed"           CLML Status="Repealed", or the unit's whole text is the
                       dot fill CLML prints where text was omitted
  "prospective"        CLML Status="Prospective": enacted, not yet in force
  "repeal_pending"     the unit sits in <Repeal RetainText="true">: a repeal or
                       substitution is enacted but not yet in force for every
                       purpose, so the text still applies in part
  "insertion_pending"  the replacement text that goes with a "repeal_pending"
                       unit (the two share one printed number, e.g. reg 54(1A))
  "amended_pending"    the unit's own text holds a word-level substitution enacted
                       but not yet in force, shown "⟦old ⇒new⟧" (FPO art 12(1):
                       "⟦paragraphs (2) and (7) ⇒paragraphs (2), (7) and (8)⟧"); the
                       old words apply until it commences, the new ones after

Check it before quoting a unit as current law.
"""

from dataclasses import dataclass

from common.schema import Annex, Article, Paragraph, Point


@dataclass
class UkPoint(Point):
    status: str = ""


@dataclass
class UkParagraph(Paragraph):
    status: str = ""


@dataclass
class UkArticle(Article):
    status: str = ""


@dataclass
class UkAnnex(Annex):
    status: str = ""
