"""Schema-level guarantees that both jurisdictions rely on."""

from dataclasses import fields

from common.schema import Article, AnnexPart, Paragraph, Point


def test_every_text_bearing_node_can_carry_amendments():
    for cls in (Article, Paragraph, Point, AnnexPart):
        names = {f.name for f in fields(cls)}
        assert "amendments" in names, f"{cls.__name__} is missing amendments"
