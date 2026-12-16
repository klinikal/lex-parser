"""A generic "sections + numbered paragraphs" scheme, derived from the PDF itself.

The aim: a new guidance document should need no per-document scheme. This builds one from what the
file already says about itself:

  * HEADINGS come from the PDF's own outline, else its contents page (`common.sections`). Each entry whose title
    is, exactly, a line of the extracted body becomes a literal heading, its level from the outline depth (or,
    for a contents page, from the depth of its dotted number). An entry that is not a body line is dropped.
  * Everything else is a PARAGRAPH: a line opening with the next whole number and a full stop starts the next
    paragraph; a line opening "a)", "a." or "i." (and the successors the splitter's sequence rule allows) starts
    a point; any other line continues what is open.

Nothing is declared per document: no heading regex, no point exceptions, no jumps, no prose lines. So a document
that prints something this does not read (a "3.10" scope numbering, unnumbered paragraphs, a heading whose
outline title is worded differently from the printed one) fails the blocking checks. That is the intended
signal; `scripts/measure_default_scheme.py` reports which documents pass with this alone and why the rest do not.

The PDF LAYOUT (body page range, running headers, footnotes) is a separate declaration this does not derive.
"""

import re

from common.narrative import NumberingScheme, PointRule
from common.sections import _contents, _outline

POINTS = (
    PointRule("alpha_paren", r"(?P<key>[a-z])\)", "alpha"),
    PointRule("alpha_dot", r"(?P<key>[a-z])\.", "alpha"),
    PointRule("roman_dot", r"(?P<key>[ivx]+)\.", "roman"),
)

_PAGE_TAIL = re.compile(r"[\s.·…]*\s\d{1,3}\s*$")
_DOTTED = re.compile(r"^\s*(\d+(?:\.\d+)*)[.)]?\s")


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("\x07", " ").replace("\xa0", " ")).strip()


def entries(pdf_path, first_page: int) -> tuple[str | None, list[tuple[int, str]]]:
    """(source, [(level, title)]) from the outline, else the contents page, else (None, [])."""
    import pypdf

    reader = pypdf.PdfReader(str(pdf_path))
    found = _outline(reader)
    if found:
        top = min(d for d, _ in found)
        return "outline", [(d - top + 1, _norm(_PAGE_TAIL.sub("", _norm(t)))) for d, t in found]
    found = _contents(reader, first_page)
    if found:
        out = []
        for _, title in found:
            title = _norm(_PAGE_TAIL.sub("", title))
            m = _DOTTED.match(title)
            out.append(((m.group(1).count(".") + 1) if m else 1, title))
        return "contents", out
    return None, []


def _find(lines: list[str], title: str) -> str | None:
    """The key a literal heading is declared under: the body line equal to `title`, or the 2-4 consecutive lines
    whose words, joined, are `title` (a heading wrapped over lines), as one "\\n"-joined key."""
    for n in (1, 2, 3, 4):
        for i in range(len(lines) - n + 1):
            if " ".join(lines[i:i + n]) == title:
                return "\n".join(lines[i:i + n])
    return None


def default_scheme(pdf_path, body, layout) -> NumberingScheme:
    """The default scheme for `pdf_path`, whose body (already extracted with `layout`) is `body`.

    The layout facts it reads: `block_starts` (a block that starts back at the paragraph's indent after a list is a
    closing paragraph of the unit, not text of the last point) and `positional_footnotes` (the PDF's bold and italic
    lines are then cross-checked against the headings: one that is not an outline entry is emphasised prose)."""
    lines = [_norm(line) for line in body.lines]
    _, found = entries(pdf_path, layout.first_page)
    literal: dict[str, int] = {}
    for level, title in found:
        key = _find(lines, title)
        if key is not None and key not in literal:
            literal[key] = level
    heads = {part for key in literal for part in key.split("\n")}
    prose = ()
    if getattr(layout, "positional_footnotes", False):
        prose = tuple(l for l in body.emphasis_lines if l not in heads)
    return NumberingScheme(noun="paragraph", headings=(), literal_headings=literal, points=(),
                           positional_heading_ids=True, closing_blocks=bool(getattr(layout, "block_starts", False)),
                           emphasised_prose=prose,
                           # every outline level is served: a heading with no paragraph of its own is still found by its title
                           title_unit_levels=tuple(sorted(set(literal.values()))),
                           title_unit_h_levels=tuple(sorted(set(literal.values()))))
