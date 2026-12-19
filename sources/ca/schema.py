"""Canadian extensions of the shared schema.

Subclasses rather than new fields on common.schema, so EU, UK and Swedish
output stays byte-identical. Canadian text needs two things the shared nodes
lack: the node's own marginal note (subsections and nested paragraphs carry
one) and a lifecycle status.

`status` is "" (in force), "repealed" (a stub such as "[Repealed, SOR/94-289,
s. 1]", kept as text) or "not_in_force" (marked in-force="no" in the source,
or carrying a future lims:inforce-start-date, which Article.in_force_from
then holds).
"""

from dataclasses import dataclass, field

from common.schema import Article, AnnexPart, Definition, Paragraph, Point


@dataclass
class CaPoint(Point):
    title: str = ""
    status: str = ""
    quoted: bool = False  # inside quoted amending text (another instrument's words): never tagged with terms_used
    # Text printed BETWEEN two of this node's sub-points: [{"after": <id of the sub-point above>, "text"}].
    # Omitted from the JSON when empty (sources.ca.export), so a document without any is unchanged.
    interstitial: list = field(default_factory=list)


@dataclass
class CaParagraph(Paragraph):
    title: str = ""
    status: str = ""
    interstitial: list = field(default_factory=list)  # as on CaPoint, after one of `points`


@dataclass
class CaArticle(Article):
    status: str = ""
    # A <FootnoteRef> inside the section's <Label> ("*83"): `number` is "83"; the marker and the
    # footnote it points to stay here, the footnote text is in `trailing_text`.
    footnote_marker: str = ""
    footnote_ref: str = ""


@dataclass
class CaDefinition(Definition):
    """A glossary entry. `status` is "" or "repealed": a repealed definition keeps its term and its
    "[Repealed, ...]" stub as text (it is not in force), and is not used to tag terms_used."""

    status: str = ""


@dataclass
class CaAnnexPart(AnnexPart):
    """A schedule part. `tables` holds the part's CALS tables with their row/column structure
    (the flattened " | " rows stay in `items` for search/validate):

        {"id", "caption", "title", "footnotes": [str],
         "header_rows": [[cell, ...]], "rows": [[cell, ...]],
         "spans": [{"section": "header"|"body", "row", "col", "colspan", "rowspan"}],
         "row_ids": [id of the flattened item for each body row]}

    Cells are strings in source order; `spans` lists only cells that span (namest/nameend give
    `colspan`, morerows give `rowspan`); `row`/`col` index the cell's position in `header_rows`/`rows`.
    """

    tables: list = field(default_factory=list)
