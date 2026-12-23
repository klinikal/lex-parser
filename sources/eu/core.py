"""Schema-first walker for the ELI HTML structure (recitals, articles, paragraphs).

Recitals and articles are walked directly by id prefix (rct_N, art_N) since the
ELI schema already tags them explicitly — no generic tree recursion needed.
Lettered sub-points have no native id and are handled separately in points.py.
"""

import re

from bs4 import BeautifulSoup, Comment

from sources.eu.points import bridging_blocks, is_data_table, iter_blocks, parse_point_table, parse_points, table_row_text
from common.schema import QUOTE_CHARS, Article, Paragraph, Recital, clean_text
from sources.eu.schema import EuParagraph

_PARAGRAPH_LEAD_RE = re.compile(r"^\s*(\d+)\.\s*(.*)$", re.DOTALL)
_PARAGRAPH_ID_RE = re.compile(r"^\d{3}\.\d{3}$")


def load(html_path):
    with open(html_path, encoding="utf-8") as f:
        return BeautifulSoup(f.read(), "html.parser")


def parse_recitals(soup):
    recitals = []
    for div in soup.find_all("div", class_="eli-subdivision", id=re.compile(r"^rct_\d+$")):
        number = int(div["id"].removeprefix("rct_"))
        cells = div.find_all("td")
        if len(cells) != 2:
            raise ValueError(f"recital {div['id']}: expected 2 table cells, found {len(cells)}")
        text = " ".join(clean_text(p) for p in cells[1].find_all("p"))
        recitals.append(Recital(type="recital", number=number, id=div["id"], text=text))
    return recitals


def _parse_paragraph(div):
    paragraph_id = div["id"]
    # Walk <p> and <table> children together, in document order, to tell
    # apart <p>s before the point list (the lead + Art 8(6)-style
    # continuations) from a <p> that closes the paragraph AFTER its own
    # point table(s) (e.g. MiCA Art 16(2)) — found via adversarial audit
    # (2026-07-07): find_all("p", recursive=False) collected both groups
    # into one flat list regardless of table position, gluing the closing
    # sentence straight onto the lead ("...shall not apply where: Where
    # this paragraph applies, issuers shall..."), corrupting reading order.
    # oj-note (footnote citation) <p>s are excluded, matching points.py and
    # _parse_unnumbered_article_body's existing filters.
    lead_ps, trailing_parts = [], []
    seen_table = False
    blocks = list(iter_blocks(div, f"paragraph {paragraph_id}"))
    bridging = bridging_blocks(blocks)
    for child in blocks:
        if id(child) in bridging:
            continue  # stored with the list it follows, by parse_points
        if child.name == "table":
            seen_table = True
            if is_data_table(child):
                text = table_row_text(child)
                if text:
                    trailing_parts.append(text)
            continue
        if child.get("class") and "oj-note" in child["class"]:
            continue
        (trailing_parts if seen_table else lead_ps).append(child)

    if not lead_ps:
        raise ValueError(f"paragraph {paragraph_id}: no lead <p> found")

    # PSD2 Art 110 (32015L2366) quotes a single replacement paragraph from
    # another Directive (Art 4(5) of 2002/65/EC) directly as this article's
    # only body content — no lettered/numbered list wraps it, so it isn't
    # caught by points.py's own quote-stripping. The quoted text keeps a
    # leading (and closing) quotation mark around the borrowed "5." lead,
    # same reason points.py strips QUOTE_CHARS from a point key.
    lead_match = _PARAGRAPH_LEAD_RE.match(clean_text(lead_ps[0]).strip(QUOTE_CHARS))
    if not lead_match:
        raise ValueError(f"paragraph {paragraph_id}: lead <p> has no 'N.' prefix")
    number = int(lead_match.group(1))
    text_parts = [lead_match.group(2).strip()]

    # Any further <p> before the first point table are continuation
    # subparagraphs — e.g. Art 8(6)'s second sentence — concatenated in
    # order, not treated as a new paragraph.
    for p in lead_ps[1:]:
        text_parts.append(clean_text(p))

    points, interstitial = parse_points(div, paragraph_id)
    trailing_text = " ".join(
        t for t in (p if isinstance(p, str) else clean_text(p) for p in trailing_parts) if t
    )

    return EuParagraph(
        id=paragraph_id,
        number=str(number),
        text=" ".join(t for t in text_parts if t),
        points=points,
        trailing_text=trailing_text,
        interstitial=interstitial,
    )


def _flat_blocks(parent):
    """The <p>/<div>/<table> children of `parent`, descending into a bare wrapper <div> (no id, no class:
    MiCA Articles 144-145 wrap each quoted amending paragraph in one) so its text is not dropped."""
    for tag in parent.find_all(["p", "div", "table"], recursive=False):
        if tag.name == "div" and not tag.get("id") and not tag.get("class"):
            yield from _flat_blocks(tag)
        else:
            yield tag


def _parse_unnumbered_article_body(div, article_number):
    """Fallback for articles with no numbered-paragraph divs at all.

    Found via QA fan-out (2026-07-07): articles like 54, 55, 69, 74, 98, 99,
    101, 116, 121, 128, 129, 136, 141, 144-147 have their content sitting
    directly in the article div, with no "N." numbering anywhere. Silently
    returning an empty paragraph list here (the old behaviour) is exactly
    the kind of silent truncation this parser is built to avoid.

    Each direct <p> starts a new implicit paragraph (Art 101 confirms this:
    two standalone unnumbered sentences are two separate paragraphs, not
    one merged blob — unlike the numbered-paragraph case, e.g. Art 8(6),
    where trailing <p>s without their own "N." are continuations of the
    preceding numbered paragraph) — UNLESS the current implicit paragraph
    already has its own point table(s), in which case a further <p> is a
    closing sentence for that same paragraph (Art 141: lead <p>, a second
    <p> introducing its own 13-item lettered list, then "Competent
    authorities shall provide ESMA with the information..." — the same
    "closing sentence after a list" shape the numbered-paragraph
    `trailing_text` fix handles, found via adversarial audit 2026-07-07).
    The signal distinguishing this from Art 101's genuinely-separate
    sentences is mechanical, not semantic: Art 101's two <p>s never have a
    table between them at all, so this branch never fires there — the
    existing "two separate paragraphs" behaviour is unaffected. Any
    <table> (lettered/numbered point) attaches to whichever <p> precedes it
    (Art 54: lead <p> + 2 point tables).
    """
    paragraphs = []
    current = None
    for tag in _flat_blocks(div):
        if tag.name == "div":
            # A quoted paragraph borrowed from another document's own
            # numbering (e.g. PSD2 Art 110/32015L2366 quoting Directive
            # 2002/65/EC Art 4(5) directly as its only body content, no
            # lettered list wrapping it) — parse_articles() already
            # excluded this from the article's own numbered-paragraph
            # divs since its id doesn't belong to this article, so it
            # falls through to here. Treated exactly like a <p>: its
            # (quote-stripped) text either starts a new implicit
            # paragraph or, if the current one already has point tables,
            # is a closing/trailing sentence — same rule as any <p>.
            if not _PARAGRAPH_ID_RE.match(tag.get("id") or ""):
                continue
            text = clean_text(tag).strip(QUOTE_CHARS)
            if current is not None and current["tables"]:
                current["trailing"].append(text)
                continue
            if current is not None:
                paragraphs.append(current)
            current = {"text": text, "tables": [], "trailing": []}
        elif tag.name == "p":
            if tag.get("class") and "oj-normal" not in tag["class"]:
                continue
            if current is not None and current["tables"]:
                current["trailing"].append(clean_text(tag))
                continue
            if current is not None:
                paragraphs.append(current)
            current = {"text": clean_text(tag), "tables": [], "trailing": []}
        elif current is not None:
            current["tables"].append(tag)
        else:
            # A <table> before any <p> at all — there's no implicit
            # paragraph yet to attach it to. Not seen on any current
            # fixture, but the old code silently dropped it here (found via
            # adversarial audit, 2026-07-07); raise instead of guessing.
            raise ValueError(
                f"article {article_number}: point table appears before any <p>"
            )
    if current is not None:
        paragraphs.append(current)

    result = []
    for i, para in enumerate(paragraphs, start=1):
        paragraph_id = f"{article_number:03d}.{i:03d}"
        # dash_index=j+1: unlettered "—" bullets get distinct ids
        # (bullet_1, bullet_2, ...) as in points.parse_points.
        points = [
            parse_point_table(table, paragraph_id, dash_index=j)
            for j, table in enumerate(para["tables"], start=1)
        ]
        trailing_text = " ".join(t for t in para["trailing"] if t)
        result.append(
            Paragraph(
                id=paragraph_id,
                number=str(i),
                ordinal=i,
                text=para["text"],
                points=points,
                trailing_text=trailing_text,
            )
        )
    return result


def _label_points(points, prefix):
    """Assign each point its full citation, e.g. "Article 5(1)(a)(i)"."""
    for point in points:
        point.label = f"{prefix}({point.key})"
        _label_points(point.sub_points, point.label)


def _label_article(article):
    """Assign citation labels and sibling ordinals across one article.

    Done as a post-pass rather than threaded through parsing: _parse_paragraph
    receives only its own div and points.py is a generic table-walker that
    knows nothing about its parent provision. Both would have to grow a
    parameter they otherwise have no use for.
    """
    article.label = f"Article {article.number}"
    for index, paragraph in enumerate(article.paragraphs, start=1):
        paragraph.ordinal = index
        paragraph.label = (
            f"{article.label}({paragraph.number})" if paragraph.number else article.label
        )
        _label_points(paragraph.points, paragraph.label)


def _article_tail(div, number, numbered):
    """Only prose after the last numbered paragraph can be stored in order."""
    remaining = iter(numbered)
    next_para = next(remaining)
    tail = []
    for child in div.children:
        if child is next_para:
            next_para = next(remaining, None)
            continue
        if isinstance(child, Comment):
            continue
        classes = child.get("class", []) if child.name else []
        if child.name == "p" and {"oj-ti-art", "oj-sti-art", "oj-note"}.intersection(classes):
            continue
        if child.name == "div" and "eli-title" in classes:
            continue
        text = clean_text(child) if child.name else child.strip()
        if not text:
            continue
        if next_para is None and child.name == "p" and "oj-normal" in classes:
            tail.append(text)
            continue
        raise ValueError(
            f"article {number}: unsupported {child.name or 'text'} "
            f"before {next_para['id'] if next_para else 'article end'}"
        )
    return " ".join(tail)


def parse_articles(soup):
    articles = []
    for div in soup.find_all("div", class_="eli-subdivision", id=re.compile(r"^art_\d+$")):
        number = int(div["id"].removeprefix("art_"))
        # The heading block can carry more than one subtitle line (32017R0565 prints the empowering article
        # under each title: "(Article 2(1) of Directive 2014/65/EU)"); all are the printed title.
        title = " ".join(
            clean_text(p) for t in div.find_all("div", class_="eli-title", recursive=False)
            for p in t.find_all("p", class_="oj-sti-art")
        ) or (clean_text(div.find("p", class_="oj-sti-art")) if div.find("p", class_="oj-sti-art") else "")

        # A direct-child NNN.NNN-shaped div only counts as this article's
        # OWN numbered paragraph if NNN matches this article's own number.
        # PSD2 Art 110 (32015L2366) quotes a single replacement paragraph
        # from another Directive with no lettered list wrapping it, so the
        # quoted div (borrowing THAT document's own "004.005" numbering)
        # sits as a direct child of art_110 with no colliding sibling to
        # filter it out the way the DORA-style nested-in-a-point-table
        # collision already does — excluded here instead, so it falls
        # through to _parse_unnumbered_article_body() like any article with
        # no real numbering of its own, rather than being wrongly adopted
        # as one of article 110's own paragraphs under a foreign citation id.
        own_prefix = f"{number:03d}."
        numbered = [
            child for child in div.find_all("div", id=_PARAGRAPH_ID_RE, recursive=False)
            if child["id"].startswith(own_prefix)
        ]
        if numbered:
            paragraphs = [_parse_paragraph(child) for child in numbered]
            trailing_text = _article_tail(div, number, numbered)
        else:
            paragraphs = _parse_unnumbered_article_body(div, number)
            trailing_text = ""

        article = Article(
            type="article",
            number=str(number),
            ordinal=number,
            id=div["id"],
            title=title,
            paragraphs=paragraphs,
            trailing_text=trailing_text,
        )
        _label_article(article)
        articles.append(article)
    return articles
