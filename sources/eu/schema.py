"""EU extensions of the shared schema.

Subclasses rather than new fields on common.schema, so other sources' output stays byte-identical
(same approach as sources/ca/schema.py). A paragraph or point whose list is split by a sentence
("provided that:", "However, ...") keeps that sentence as `interstitial`: [{"after": <id of the last
point of the list above>, "text"}]. It is left out of the JSON when empty (sources.eu.export).
"""

from dataclasses import dataclass, field

from common.schema import Paragraph, Point


@dataclass
class EuPoint(Point):
    interstitial: list = field(default_factory=list)


@dataclass
class EuParagraph(Paragraph):
    interstitial: list = field(default_factory=list)
