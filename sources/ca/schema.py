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

from dataclasses import dataclass

from common.schema import Article, Paragraph, Point


@dataclass
class CaPoint(Point):
    title: str = ""
    status: str = ""


@dataclass
class CaParagraph(Paragraph):
    title: str = ""
    status: str = ""


@dataclass
class CaArticle(Article):
    status: str = ""
