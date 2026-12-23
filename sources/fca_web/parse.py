"""An FCA web page (www.fca.org.uk) -> the guidance JSON the PDF sources write.

Unlike the PDFs, the page says what each piece is: headings are heading tags, a list is a list, and the site builds
every page from the same few components. So there is no layout to declare per document: one reader takes them all, and
an element or component it has not met raises, never skips.

A unit is one printed paragraph together with the list that follows it ("We saw that:" + its bullets), or a list, a
table or a chart standing alone. A tab or an expandable box is a heading one level below where it sits, and what
follows the component goes back to the level above it.
"""

import hashlib
import json
import re
from dataclasses import asdict

from bs4 import BeautifulSoup, Comment, NavigableString

from common.schema import Article, Paragraph

# Page furniture inside <article>: site navigation, the page-update log (read into `lifecycle`), scripts, the tab
# strip (each tab's title is printed again as the heading of its panel) and the chart buttons.
FURNITURE_TAGS = {"script", "style", "svg", "noscript"}
FURNITURE = {"sidebar-jumplinks", "sticky-sentinel", "tabs__tablist", "pub-longform-page__revisions",
             "standard-page__revisions", "chapter__back-to-top", "toggle-chart", "toggle-table",
             "fca-charts__download"}
# Every component the 16 pages use. Another one is a new design to read, so it raises.
COMPONENTS = {"copy-block", "copy-highlighted", "tabs", "accordion-component", "infographic", "graph"}
INLINE = {"a", "strong", "em", "b", "i", "span", "br", "sup", "sub", "u", "button", "time", "font"}
CONTAINERS = {"div", "section", "body", "blockquote", "article"}
HEADINGS = {"h2", "h3", "h4", "h5", "h6"}
BOXED = {"tabs__accordion-heading", "accordion__heading"}
NUMBERED = re.compile(r"(\d+(?:\.\d+)*)\.?\s+(\S.*)")


class UnknownMarkup(NotImplementedError):
    pass


def clean(text: str) -> str:
    text = re.sub(r"[​﻿­]", "", text)
    return re.sub(r"\s+([.,;:)])", r"\1", re.sub(r"\s+", " ", text)).strip()


def classes(tag) -> set:
    return set(tag.get("class") or ())


def is_furniture(tag) -> bool:
    return tag.name in FURNITURE_TAGS or bool(classes(tag) & FURNITURE)


def inline_text(node) -> str:
    out = []
    for child in node.children:
        if isinstance(child, Comment):
            continue
        if isinstance(child, NavigableString):
            out.append(str(child))
        elif is_furniture(child):
            continue
        elif child.name == "br":
            out.append(" ")
        elif child.name in INLINE:
            out.append(inline_text(child))
        else:
            raise UnknownMarkup(f"<{child.name}> inside running text: {clean(child.get_text())[:80]!r}")
    return "".join(out)


def list_text(node, depth=0) -> list[str]:
    """The list as printed: "• " (or its number), nested items with "– ", in order."""
    lines, start = [], int(node.get("start") or 1)
    for n, item in enumerate(node.find_all("li", recursive=False), start):
        mark = f"{n}." if node.name == "ol" and node.get("type") is None else "–" if depth else "•"
        text, nested = [], []
        for child in item.children:
            if isinstance(child, NavigableString):
                text.append("" if isinstance(child, Comment) else str(child))
            elif child.name in ("ul", "ol"):
                nested += list_text(child, depth + 1)
            elif child.name in ("p", "div"):
                text.append(" " + inline_text(child) + " ")
            elif not is_furniture(child):
                text.append(" " if child.name == "br" else inline_text(child) if child.name in INLINE else _refuse(child))
        lines += [f"{mark} {clean(''.join(text))}", *nested]
    loose = [c for c in node.children if (c.name not in ("li", None) and not is_furniture(c))
             or (isinstance(c, NavigableString) and not isinstance(c, Comment) and c.strip())]
    if loose:
        raise UnknownMarkup(f"content in a list outside its items: {str(loose[0])[:80]!r}")
    return lines


def _refuse(tag):
    raise UnknownMarkup(f"<{tag.name} class={sorted(classes(tag))}>: {clean(tag.get_text())[:80]!r}")


def cell_text(cell) -> str:
    parts = []
    for child in cell.children:
        if isinstance(child, NavigableString):
            parts.append("" if isinstance(child, Comment) else str(child))
        elif child.name in ("ul", "ol"):
            parts.append(" " + " ".join(list_text(child)) + " ")
        elif child.name in ("p", "div"):
            parts.append(" " + cell_text(child) + " ")
        elif not is_furniture(child):
            parts.append(" " if child.name == "br" else inline_text(child) if child.name in INLINE else _refuse(child))
    return clean("".join(parts))


def table_rows(table) -> list[str]:
    rows = [[cell_text(c) for c in row.find_all(["td", "th"], recursive=False)] for row in table.find_all("tr")]
    caption = table.find("caption")
    return ([clean(inline_text(caption))] if caption else []) + [" | ".join(r) for r in rows if any(r)]


def chart_rows(graph) -> list[str]:
    """A chart is drawn by script from data the page carries; served as its title, source and a row per category."""
    rows = []
    for holder in graph.select("[data-chart]"):
        chart = json.loads(holder["data-chart"])
        axis = chart.get("xAxis") or {}
        axis = axis[0] if isinstance(axis, list) else axis
        series = chart.get("series") or []
        if not series:
            raise UnknownMarkup("a chart with no data")
        rows += [t for t in (clean((chart.get(k) or {}).get("text") or "") for k in ("title", "subtitle")) if t]
        names = [clean(str(s.get("name") or "")) for s in series]
        rows.append(" | ".join([clean((axis.get("title") or {}).get("text") or ""), *names]).strip(" |"))
        points = [[p.get("y") if isinstance(p, dict) else p[-1] if isinstance(p, list) else p for p in s["data"]]
                  for s in series]
        labels = axis.get("categories") or [p.get("name") if isinstance(p, dict) else p[0] for p in series[0]["data"]]
        if any(len(p) != len(labels) for p in points):
            raise UnknownMarkup(f"chart {rows[0]!r}: {len(labels)} labels, {[len(p) for p in points]} values")
        rows += [" | ".join([clean(str(label)), *(f"{p[i]:g}" if isinstance(p[i], (int, float)) else str(p[i]) for p in points)])
                 for i, label in enumerate(labels)]
    if not rows:
        raise UnknownMarkup("a graph component with no chart data")
    return [r for r in rows if r]


class Reader:
    def __init__(self, chaptered):
        self.chaptered = chaptered
        self.seen = {}
        self.stack = []  # (level, heading as printed)
        self.articles = [Article(type="section", number="", id="s-0", title="", label="Opening text", ordinal=1)]
        self.levels = [0]
        self.charts, self.images = [], []
        self.joinable = False  # the last unit is a paragraph a list may join
        self.box_closed = False  # a tab group or box has just ended: text that follows is not in its last panel

    def unique(self, label):
        """Two worked examples can both be "Fixed fees > Good practice": the second is "... [2]", so a label is one place."""
        self.seen[label] = self.seen.get(label, 0) + 1
        return label if self.seen[label] == 1 else f"{label} [{self.seen[label]}]"

    def heading(self, text, level, chapter):
        self.stack = [h for h in self.stack if h[0] < level] + [(level, text)]
        m = NUMBERED.fullmatch(text)
        number, title = (m[1], m[2]) if m else ("", text)
        # "Examples of poor practice" is printed a dozen times on one page: the label carries the headings above it
        self.articles.append(Article(type="chapter" if chapter else "section", number=number, title=title,
                                     id=f"s-{len(self.articles)}", label=self.unique(" > ".join(h for _, h in self.stack)),
                                     ordinal=len(self.articles) + 1))
        self.levels.append(level)
        self.joinable = self.box_closed = False

    def unit(self, lines, joinable=False, kind=""):
        lines = [x for x in lines if x]
        if not lines:
            return
        if self.box_closed:
            self.box_closed = False
            label = " > ".join(h for _, h in self.stack) or "Opening text"
            self.articles.append(Article(type="section", number="", title="", id=f"s-{len(self.articles)}",
                                         label=self.unique(f"{label} (continued)"), ordinal=len(self.articles) + 1))
            self.levels.append(0)
        article = self.articles[-1]
        n = len(article.paragraphs) + 1
        article.paragraphs.append(Paragraph(id=f"{article.id}.u{n}", number="", text="\n".join(lines), ordinal=n,
                                            label=f"{article.label} ({kind or 'unnumbered paragraph'} {n})"))
        self.joinable = joinable

    def list(self, lines):
        if self.joinable:
            self.articles[-1].paragraphs[-1].text += "\n" + "\n".join(lines)
            self.joinable = False
        else:
            self.unit(lines)

    def walk(self, node):
        loose = []  # inline content directly in a container is a paragraph of its own

        def flush():
            text = clean("".join(loose))
            loose.clear()
            if text:
                self.unit([text], joinable=True)

        for child in node.children:
            if isinstance(child, Comment):
                continue
            if isinstance(child, NavigableString):
                loose.append(str(child))
                continue
            if is_furniture(child):
                continue
            if child.name in INLINE:
                loose.append(" " if child.name == "br" else inline_text(child))
                continue
            flush()
            self.block(child)
        flush()

    def block(self, tag):
        kinds = classes(tag)
        if "component" in kinds and not kinds & COMPONENTS:
            raise UnknownMarkup(f"a page component this reader has not met: {sorted(kinds)}")
        if tag.name in HEADINGS:
            text = clean(inline_text(tag))
            if text:
                level = self.level_of(tag, kinds)
                # a page built in chapters names them; on a plain page the top headings are the chapters
                self.heading(text, level, "chapter__title" in kinds if self.chaptered else level == 1)
        elif tag.name == "p":
            self.unit([clean(inline_text(tag))], joinable=True)
        elif tag.name in ("ul", "ol"):
            self.list(list_text(tag))
        elif tag.name == "table":
            self.unit(table_rows(tag), kind="table")
        elif "graph" in kinds:
            rows = chart_rows(tag)
            self.charts.append(rows[0])
            self.unit(rows, kind="chart data")
        elif tag.name == "img":
            self.images.append(clean(tag.get("alt") or tag.get("src", "")))
        elif tag.name == "a" or tag.name in CONTAINERS or tag.name == "figure":
            before = list(self.stack)
            if kinds & {"tabs", "accordion-component"}:
                self.box = max([h[0] for h in before], default=0) + 1
            if "infographic" in kinds:
                self.images += [clean(i.get("alt") or i.get("src", "")) for i in tag.find_all("img")]
                if clean(tag.get_text()):
                    raise UnknownMarkup("an infographic with text of its own")
                return
            self.walk(tag)
            if kinds & {"tabs", "accordion-component"} and self.stack != before:
                self.stack = before
                self.box_closed, self.joinable = True, False
        else:
            _refuse(tag)

    box = 0

    def level_of(self, tag, kinds):
        if kinds & BOXED:
            return self.box
        if "chapter__title" in kinds:
            return 1
        if "sub-chapter__title" in kinds:
            return 2
        # a heading typed in a chapter's text sits below the chapter, and below its sub-chapter ("5.2. Wind-down plans",
        # then "Good practice"), though the page may give both the same tag
        level = int(tag.name[1]) - 1 + (tag.find_parent(class_="chapter") is not None) + (
            tag.find_parent(class_="sub-chapter") is not None)
        # a heading typed inside a tab's or box's own text sits below that tab's title
        if tag.find_parent(class_=["tabs__tabpanel", "accordion__content"]):
            level = max(level, self.box + 1)
        return level


def page_updates(soup) -> list[dict]:
    """The page's own "Page updates" log, newest first: [{date, note}]."""
    out = []
    for row in soup.select("article .view-page-update-revision-logs .views-row"):
        stamp = row.find("time")
        note = clean(row.get_text(" "))
        out.append({"date": stamp["datetime"][:10], "note": clean(re.sub(r"^\d\d/\d\d/\d{4}\s*:?\s*", "", note))})
    return out


def _meta(soup, prop):
    tag = soup.find("meta", property=prop)
    return tag["content"] if tag else None


def chapters_listed(soup) -> list[str]:
    """The chapter list in the page's own metadata (JSON-LD `hasPart`): not what the reader reads, so a check on it."""
    out = []
    for tag in soup.find_all("script", type="application/ld+json"):
        data = json.loads(tag.string)
        for item in data if isinstance(data, list) else [data]:
            out += [clean(BeautifulSoup(p["name"], "html.parser").get_text()) for p in item.get("hasPart", []) if p.get("@type") == "Chapter"]
    return out


def article_of(soup):
    found = soup.find_all("article", class_="content-main")
    if len(found) != 1:
        raise UnknownMarkup(f"{len(found)} main articles on the page (an error page, a consent page or a new design)")
    return found[0]


def parse(html: str) -> dict:
    """{"title", "articles", "extraction", "dates"}; pure, no network, no clock."""
    soup = BeautifulSoup(html, "html.parser")
    root = article_of(soup)
    reader = Reader(bool(root.select(".chapter__title")))
    reader.walk(root)
    articles = [a for a in reader.articles if a.title or a.paragraphs]
    updates = page_updates(soup)
    return {
        "title": clean(soup.find("h1").get_text()),
        "articles": [asdict(a) for a in articles],
        "dates": {"created": (_meta(soup, "article:published_time") or "")[:10] or None,
                  "modified": (_meta(soup, "article:modified_time") or "")[:10] or None, "updates": updates},
        "extraction": {
            "headings": [f"{a.number} {a.title}".strip() for a in articles if a.title],
            "heading_levels": [n for a, n in zip(reader.articles, reader.levels) if a.title],
            "charts_read_from_data": reader.charts,
            "images_not_read": reader.images,
        },
    }


def text_sha256(parsed: dict) -> str:
    """The page's identity for "has it changed?": the raw HTML differs on every fetch (Cloudflare scripts, view ids)."""
    lines = [x for a in parsed["articles"] for x in (a["title"], *(p["text"] for p in a["paragraphs"]))]
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()
