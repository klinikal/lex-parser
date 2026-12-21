"""Walker for EUR-Lex *consolidated* texts (CELEX `0YYYYLNNNN-YYYYMMDD`).

A consolidated text is a different HTML dialect from the Official Journal
text that `core.py`/`points.py`/`annexes.py` read, not a variant of it:

  - articles are `div.eli-subdivision#art_N` (N may carry a letter, "18a")
    headed by `p.title-article-norm` ("Article 18a"); most have NO title;
  - a numbered paragraph is `div.norm` holding `span.no-parag` ("1.") and
    `div.norm.inline-element`; an unnumbered one is a bare `p.norm`;
  - lettered/numbered points are `div.grid-container.grid-list` (a key span
    in column 1, content in column 2) NESTED inside each other, not flat
    tables; dash bullets are one-row `dlist-term`/`dlist-definition` tables;
  - annexes are `div#anx_X` with the same grid-lists;
  - there are no recitals (the preamble is not part of a consolidated text);
  - `p.modref` markers (▼B, ▼M1, ...) sit between blocks and say which
    instrument a stretch of text comes from.

Markers are not text of the law. They are removed from every text field and
their information is kept in the one place the schema already has for it,
`amendments`: a provision whose text begins inside a ▼Mn stretch carries
one `Amendment` naming the amending act and whether that text was inserted
or replaced. ▼B (the original act) carries none. A marker covers everything
after it up to the next marker, so a node is stamped from the marker in
force where its own text starts. A "deleted" marker is always followed
straight away by a "replaced" one (the deleted words are not printed), so it
never governs any text and is not recorded on its own.

Anything this walker does not recognise raises: the older, markup-light
consolidated versions and any other layout must fail loudly, not parse to a
partial document.
"""

import re

from bs4 import NavigableString

from common.schema import (
    Amendment,
    Annex,
    AnnexPart,
    Article,
    Paragraph,
    Point,
    clean_text,
)
from sources.eu.annexes import roman_to_int
from sources.eu.core import _label_article, _label_points

_BLOCK_TAGS = {"p", "div", "table"}
_ARTICLE_TITLE_RE = re.compile(r"^Article\s+(\d+[a-z]*)$")
_PARAGRAPH_NO_RE = re.compile(r"^(\d+[a-z]*)\.$")
_POINT_KEY_RE = re.compile(r"^(?:\(([A-Za-z0-9]+)\)|([0-9]+)\.)$")  # "(a)", or "1." (PSD2 Art 52)
_ACT_RE = re.compile(r"(DIRECTIVE|REGULATION|DECISION)\s*\((EU|EC|EEC)\)\s*(?:No\s*)?(\d+/\d+|\d{4}/\d+)", re.I)
_CHANGE_TYPE = {"INSERTED": "addition", "REPLACED": "substitution", "DELETED": "repeal"}
_CHANGE_WORD = {"INSERTED": "inserted", "REPLACED": "replaced", "DELETED": "deleted"}
_TEXT_P_CLASSES = {"norm", "list", "normal"}
_QUOTE_OPENERS = "‘“'\""
_ANNEX_ITEM_RE = re.compile(r"^(\d+)\.\s*(.+)$", re.S)
_METHOD_HEAD_RE = re.compile(r"^Method [A-Z]$")
_DASH_KEYS = {"—", "–", "-"}


def is_consolidated(soup):
    """True for a consolidated text: its articles are headed `title-article-norm`."""
    return soup.find("p", class_="title-article-norm") is not None


def _classes(tag):
    return set(tag.get("class") or [])


def _is_modref(tag):
    return tag.name == "p" and "modref" in _classes(tag)


def _is_grid_point(tag):
    return tag.name == "div" and "grid-list" in _classes(tag) and "grid-container" in _classes(tag)


def _is_dash_table(tag):
    return tag.name == "table" and tag.find(class_="dlist-term") is not None


def _is_quoted_div(tag):
    """A quoted replacement paragraph from ANOTHER act: a bare styled div."""
    return tag.name == "div" and not tag.get("class") and bool(tag.get("style"))


def _is_list_div(tag):
    return tag.name == "div" and _classes(tag) == {"list"}


def _blocks(node):
    """Children of `node` as ("text", str) for each run of inline content
    (text, <a>, <span>...) and ("tag", Tag) for each block (p/div/table).

    Inline runs are kept whole so a footnote reference mid-sentence does not
    split the sentence: "Council (<a>3</a>) or" is one run.
    """
    run = []

    def flush():
        text = " ".join("".join(run).split())
        run.clear()
        return text

    for child in node.children:
        if isinstance(child, NavigableString):
            run.append(str(child))
        elif child.name in _BLOCK_TAGS:
            text = flush()
            if text:
                yield "text", text
            yield "tag", child
        else:
            run.append(child.get_text())
    text = flush()
    if text:
        yield "text", text


_CURRENT = object()  # "the marker in force right now", distinct from None (= original act)


class _Markers:
    """The ▼ marker in force at the current point of the document."""

    def __init__(self, acts):
        self.acts = acts  # "M1" -> "Directive (EU) 2018/843"
        self.state = None  # None = original act (▼B); else (label, celex, change)

    def consume(self, tag):
        link = tag.find("a")
        label = clean_text(link) if link else ""
        if not label.startswith("▼"):
            raise ValueError(f"unrecognised marker paragraph: {clean_text(tag)!r}")
        label = label.removeprefix("▼")
        if label == "B":
            self.state = None
            return
        celex, _, change = (link.get("title") or "").partition(":")
        change = change.strip().upper()
        if change not in _CHANGE_TYPE:
            raise ValueError(f"marker ▼{label}: unrecognised change {link.get('title')!r}")
        self.state = (label, celex.strip(), change)

    def amendments(self, state=_CURRENT):
        state = self.state if state is _CURRENT else state
        if state is None:
            return []
        label, celex, change = state
        act = self.acts.get(label, celex)
        return [
            Amendment(
                type=_CHANGE_TYPE[change],
                ref=celex,
                note=f"Text {_CHANGE_WORD[change]} by {act} (marker ▼{label})",
            )
        ]


def _amending_acts(soup):
    """"M1" -> "Directive (EU) 2018/843", from the 'Amended by' table."""
    acts = {}
    for arrow in soup.find_all("p", class_="arrow"):
        link = arrow.find("a")
        text = clean_text(link) if link else ""
        if not text.startswith("►M"):
            continue
        row = arrow.find_parent("tr")
        match = _ACT_RE.search(clean_text(row))
        if not match:
            raise ValueError(f"amending act not recognised in the 'Amended by' row for {text}")
        kind, body, number = match.groups()
        acts[text.removeprefix("►")] = f"{kind.capitalize()} ({body.upper()}) {number}"
    return acts


class _Body:
    """Accumulates one provision's lead text, points and closing text.

    Everything printed before the first point is lead text; everything after
    it is closing text (a sentence after a list reads after the list, never
    glued onto the lead). Points keep their printed key; a second list after
    intervening prose whose keys repeat an earlier list's gets a `.grpN` id
    suffix so ids stay unique while `key` stays the printed letter.
    """

    def __init__(self, owner_id, markers):
        self.owner_id = owner_id
        self.markers = markers
        self.lead, self.closing, self.points = [], [], []
        self.first_state = None
        self.started = False
        self._run = 0
        self._seg_states = []  # the ▼ marker in force where each pending closing subparagraph began
        self._cur = None  # sub_points of the list now being read, once a second list has begun
        self._keys = set()
        self._ids = set()
        self._head = None

    def _begin(self):
        if not self.started:
            self.started = True
            self.first_state = self.markers.state

    def text(self, text):
        if not text:
            return
        self._begin()
        if self.points:
            self.closing.append(text)  # a subparagraph after a list: the lead-in of the next list, or closing text
            self._seg_states.append(self.markers.state)
        else:
            self.lead.append(text)

    def _container(self):
        return self._cur if self._cur is not None else self.points

    def point(self, tag):
        self._begin()
        if self.closing:
            # Text between two lists leads the SECOND list (35a(1): "For the purposes of point (a): (a) ... (b) ...").
            # It becomes a point `grpN` holding that lead-in and the list, so the lead-in stays with its list.
            self._run += 1
            wrapper = Point(
                id=f"{self.owner_id}.grp{self._run}",
                key=f"grp{self._run}",
                text=" ".join(self.closing),
                amendments=self.markers.amendments(self._seg_states[0]),
            )
            self.closing.clear()
            self._seg_states.clear()
            self._ids.add(wrapper.id)
            self.points.append(wrapper)
            self._cur = wrapper.sub_points
        owner = self._cur_id()
        bullets = sum(1 for p in self._container() if p.key.startswith("bullet_"))
        point = _parse_point(tag, owner, bullets + 1, self.markers)
        if point.id in self._ids:
            raise ValueError(f"{owner}: duplicate point id {point.id}")
        self._ids.add(point.id)
        self._container().append(point)

    def _cur_id(self):
        return f"{self.owner_id}.grp{self._run}" if self._cur is not None else self.owner_id

    def finish(self):
        """Closing text once the node is complete. Several trailing subparagraphs are each their own point
        (`closing1`, `closing2`), so each has an id and a citation of its own; one stays the node's trailing_text."""
        if len(self.closing) > 1:
            for k, (text, state) in enumerate(zip(self.closing, self._seg_states), 1):
                self.points.append(Point(id=f"{self.owner_id}.closing{k}", key=f"closing{k}", text=text, amendments=self.markers.amendments(state)))
            self.closing.clear()
            self._seg_states.clear()
        return " ".join(self.closing)

    def block(self, tag):
        """Handle one child block the same way wherever it occurs."""
        if _is_modref(tag):
            self.markers.consume(tag)
        elif _is_grid_point(tag) or _is_dash_table(tag):
            self.point(tag)
        elif tag.name == "p" and _classes(tag) & _TEXT_P_CLASSES:
            self.text(clean_text(tag))
        elif _is_quoted_div(tag):
            self.text(clean_text(tag))
        elif tag.name == "div" and "norm" in _classes(tag) and tag.find("span", class_="no-parag", recursive=False):
            self.text(clean_text(tag))  # a numbered paragraph quoted from another act, inside a list point (PSD2 Art 111)
        elif _is_list_div(tag):
            # A bare `<div class="list">`: a line of text, or a wrapper round grid-list points (PSD2 Art 9(1)).
            text = clean_text(tag)
            cont = self._container()
            last = cont[-1] if cont else None
            if tag.find(_is_grid_point, recursive=False) is not None:
                if last is not None and last.key.startswith("bullet_"):
                    # the (a), (b) list under a "Method X" item belongs to that item
                    for child in tag.find_all(_is_grid_point, recursive=False):
                        last.sub_points.append(_parse_point(child, last.id, 1, self.markers))
                else:
                    self.walk(tag)
            elif _METHOD_HEAD_RE.match(text):
                self._head = text
            elif self._head:
                # "Method A" heading line + its text line = one bullet item, as the original text prints it
                self._begin()
                n = sum(1 for q in cont if q.key.startswith("bullet_")) + 1
                key = f"bullet_{n}"
                cont.append(Point(id=f"{self._cur_id()}.point_{key}", key=key, text=f"{self._head} {text}", amendments=self.amendments()))
                self._ids.add(cont[-1].id)
                self._head = None
            else:
                self.text(text)
        else:
            raise ValueError(
                f"{self.owner_id}: unrecognised block <{tag.name} class={tag.get('class')}>"
            )

    def walk(self, node):
        for kind, item in _blocks(node):
            if kind == "text":
                self.text(item)
            else:
                self.block(item)

    def amendments(self):
        return self.markers.amendments(self.first_state) if self.started else []


def _parse_point(tag, owner_id, dash_index, markers):
    if _is_dash_table(tag):
        cells = tag.find_all("td")
        if len(cells) != 2:
            raise ValueError(f"{owner_id}: dash-list table with {len(cells)} cells")
        key = f"bullet_{dash_index}"
        body = _Body(f"{owner_id}.point_{key}", markers)
        body.text(clean_text(cells[1]))
        return Point(
            id=f"{owner_id}.point_{key}",
            key=key,
            text=" ".join(body.lead),
            amendments=body.amendments(),
        )

    key_cell = tag.find("div", class_="list", recursive=False)
    content = tag.find("div", class_="grid-list-column-2", recursive=False)
    if key_cell is None or content is None:
        raise ValueError(f"{owner_id}: grid-list without a key column and a content column")
    key_text = clean_text(key_cell).lstrip(_QUOTE_OPENERS)  # a point quoted from another act opens with a quote mark
    if key_text in _DASH_KEYS:
        # A dash item laid out as a grid-list (PSD2 Art 3(l)) rather than a dash table.
        key = f"bullet_{dash_index}"
        body = _Body(f"{owner_id}.point_{key}", markers)
        body.text(clean_text(content))
        return Point(
            id=f"{owner_id}.point_{key}",
            key=key,
            text=" ".join(body.lead),
            amendments=body.amendments(),
        )
    match = _POINT_KEY_RE.match(key_text)
    if not match:
        raise ValueError(f"{owner_id}: unrecognised point key {key_text!r}")
    key = match.group(1) or match.group(2)
    point_id = f"{owner_id}.point_{key}"
    body = _Body(point_id, markers)
    body.walk(content)
    trailing = body.finish()
    return Point(
        id=point_id,
        key=key,
        text=" ".join(body.lead),
        sub_points=body.points,
        trailing_text=trailing,
        amendments=body.amendments(),
    )


def _paragraph(paragraph_id, number, body):
    trailing = body.finish()
    return Paragraph(
        id=paragraph_id,
        number=number,
        text=" ".join(body.lead),
        points=body.points,
        trailing_text=trailing,
        amendments=body.amendments(),
    )


def _state_at_each_start(soup, markers):
    """Marker in force where each article/annex begins, by one document-order scan."""
    states = {}
    probe = _Markers(markers.acts)

    def wanted(tag):
        if _is_modref(tag):
            return True
        return tag.name == "div" and (tag.get("id") or "").startswith(("art_", "anx_"))

    for tag in soup.find_all(wanted):
        if _is_modref(tag):
            probe.consume(tag)
        else:
            states[tag["id"]] = probe.state
    return states


def _parse_article(div, markers):
    article_id = div["id"]
    suffix = article_id.removeprefix("art_")
    title_p = div.find("p", class_="title-article-norm", recursive=False)
    heading = _ARTICLE_TITLE_RE.match(clean_text(title_p)) if title_p else None
    if not heading or heading.group(1) != suffix:
        raise ValueError(f"{article_id}: heading {clean_text(title_p) if title_p else None!r} does not match its id")
    number = suffix
    digits = re.match(r"\d+", number).group(0)
    prefix = f"{int(digits):03d}{number[len(digits):]}"

    title = ""
    paragraphs = []  # (numbered, id, _Body)
    current = None

    def new_paragraph(numbered, label_number=""):
        nonlocal current
        index = len(paragraphs) + 1
        paragraph_id = f"{prefix}.{index:03d}"
        body = _Body(paragraph_id, markers)
        current = {"numbered": numbered, "number": label_number, "id": paragraph_id, "body": body}
        paragraphs.append(current)
        return body

    for child in div.find_all(recursive=False):
        if child is title_p:
            continue
        classes = _classes(child)
        if "eli-title" in classes:
            sub = child.find("p", class_="stitle-article-norm")
            if sub is None:
                raise ValueError(f"{article_id}: eli-title without a title")
            title = clean_text(sub)
        elif _is_modref(child):
            markers.consume(child)
        elif child.name == "div" and "norm" in classes and child.find("span", class_="no-parag", recursive=False):
            no_text = clean_text(child.find("span", class_="no-parag", recursive=False))
            no_match = _PARAGRAPH_NO_RE.match(no_text)
            if not no_match and no_text[:1] in _QUOTE_OPENERS:
                # A paragraph quoted from ANOTHER act, number inside its opening quote (PSD2 Art 110).
                new_paragraph(False).text(clean_text(child))
                continue
            if not no_match:
                raise ValueError(f"{article_id}: unrecognised paragraph number {no_text!r}")
            inline = child.find("div", class_="inline-element", recursive=False)
            if inline is None:
                raise ValueError(f"{article_id}: paragraph {no_text} has no content div")
            body = new_paragraph(True, no_match.group(1))
            body.walk(inline)
        elif _is_grid_point(child) or _is_dash_table(child):
            if current is None:
                raise ValueError(f"{article_id}: list item before any paragraph")
            current["body"].point(child)
        elif (child.name == "p" and classes & _TEXT_P_CLASSES) or _is_quoted_div(child):
            text = clean_text(child)
            if current is None:
                new_paragraph(False).text(text)
            elif current["body"].points or current["numbered"]:
                # closing words after a list, or a further unnumbered
                # sub-paragraph continuing a numbered paragraph
                current["body"].text(text)
            else:
                new_paragraph(False).text(text)
        else:
            raise ValueError(f"{article_id}: unrecognised block <{child.name} class={child.get('class')}>")

    article = Article(
        type="article",
        number=number,
        id=article_id,
        title=title,
        paragraphs=[_paragraph(p["id"], p["number"], p["body"]) for p in paragraphs],
    )
    _label_article(article)
    return article


def parse_articles(soup, markers=None):
    markers = markers or _Markers(_amending_acts(soup))
    starts = _state_at_each_start(soup, markers)
    articles = []
    for position, div in enumerate(
        soup.find_all("div", class_="eli-subdivision", id=re.compile(r"^art_\d+[a-z]*$")), start=1
    ):
        markers.state = starts[div["id"]]
        article = _parse_article(div, markers)
        article.ordinal = position
        article.amendments = markers.amendments(starts[div["id"]])
        articles.append(article)
    if not articles:
        raise ValueError("consolidated text with no articles")
    return articles


def parse_annexes(soup, markers=None):
    markers = markers or _Markers(_amending_acts(soup))
    starts = _state_at_each_start(soup, markers)
    annexes = []
    for div in soup.find_all("div", id=re.compile(r"^anx_")):
        annex_id = div["id"]
        suffix = annex_id.removeprefix("anx_")
        if not re.fullmatch(r"[IVXLCDM]+|\d+", suffix):
            raise ValueError(f"unrecognised annex id {annex_id}")
        roman = "" if suffix.isdigit() else suffix
        try:
            number = suffix if suffix.isdigit() else str(roman_to_int(roman))
        except ValueError as exc:
            raise ValueError(f"unrecognised annex id {annex_id}") from exc
        markers.state = starts[annex_id]
        label = f"Annex {roman}" if roman else "Annex"

        heading = None
        title = ""
        body = _Body(f"{annex_id}.001", markers)
        data_rows = []
        part_title = None
        current_item = None
        for child in div.find_all(recursive=False):
            classes = _classes(child)
            if child.name in {"hr"} or (child.name == "p" and not clean_text(child) and not classes):
                continue
            if child.name == "p" and "title-annex-1" in classes:
                heading = clean_text(child)
            elif child.name == "div" and "centered" in classes:
                # Annex IV: a captioned literal table (a correlation table).
                for inner in child.find_all(recursive=False):
                    if inner.name == "p" and "title-table" in _classes(inner):
                        title = clean_text(inner)
                    elif inner.name == "table":
                        tbody = inner.find("tbody") or inner
                        data_rows.extend(
                            [clean_text(td) for td in tr.find_all("td", recursive=False)]
                            for tr in tbody.find_all("tr", recursive=False)
                        )
                    elif inner.name == "p" and not clean_text(inner):
                        continue
                    else:
                        raise ValueError(f"{annex_id}: unrecognised block in table container: <{inner.name}>")
            elif child.name == "p" and "title-gr-seq-level-1" in classes:
                # Annex I (PSD2): the first such line is the annex title, the next its part heading.
                if not title:
                    title = clean_text(child)
                else:
                    part_title = (part_title + " " if part_title else "") + clean_text(child)
            elif _is_quoted_div(child) and _ANNEX_ITEM_RE.match(clean_text(child)):
                # A numbered item printed as a styled div ("3.  Execution of ..."); its (a)/(b) points follow it.
                body._begin()
                number, text = _ANNEX_ITEM_RE.match(clean_text(child)).groups()
                item = Point(id=f"{body.owner_id}.point_{number}", key=number, text=text, amendments=body.amendments())
                body.points.append(item)
                current_item = item
            elif current_item is not None and (_is_grid_point(child) or _is_dash_table(child)):
                current_item.sub_points.append(
                    _parse_point(child, current_item.id, 1 + sum(1 for q in current_item.sub_points if q.key.startswith("bullet_")), markers)
                )
            else:
                current_item = None
                body.block(child)
        if heading != (f"ANNEX {roman}" if roman else "ANNEX"):
            raise ValueError(f"{annex_id}: heading {heading!r} does not match its id")

        parts = []
        if body.started:
            part = AnnexPart(
                title=part_title,
                items=body.points,
                trailing_text=" ".join(body.lead + body.closing),
                label=label,
                amendments=body.amendments(),
            )
            _label_points(part.items, label)
            parts.append(part)
        annexes.append(
            Annex(
                type="annex",
                roman=roman,
                number=number,
                id=annex_id,
                title=title,
                parts=parts,
                data_table=data_rows or None,
                label=label,
            )
        )
    return annexes
