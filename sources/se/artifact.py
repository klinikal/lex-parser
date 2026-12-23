"""Map a lagen.nu artifact onto common/schema.py's dataclasses.

Sweden is the first source whose structure nobody publishes: statutes arrive
as an untagged text blob and FFFS regulations as PDF, so the tree here was
derived by lagen.nu's parser rather than read off the source. What that means
in practice is that this module maps a *third party's* model onto ours, and
the mapping is only as good as the cross-check in verify_pdf.py.

THE SWEDISH UNITS, AND WHAT THEY BECOME

    kapitel   grouping only, no class of its own -- it survives in `label`
    paragraf  -> Article    the citable provision ("5 §")
    stycke    -> Paragraph  an unnumbered sub-paragraph within a paragraf
    punkt     -> Point      a numbered/lettered item within a stycke
    bilaga    -> Annex
    rubrik    heading; attached as the following provisions' `title`

Two Swedish facts drive the shape of this and are easy to get wrong:

1. `paragraf` numbering restarts in each chapter, so "5 §" is only unique
   within its kapitel. Only 602 of 11,236 statutes have chapters at all,
   so BOTH forms are normal and `label` carries whichever applies
   ("5 §" or "3 kap. 5 §"). Never build a Swedish citation from `number`.

2. A `stycke` has no printed number. It is cited by ordinal word --
   "andra stycket" (the second sub-paragraph) -- so the ordinal is
   positional, and renumbering happens implicitly when one is inserted.

BINDING VS NON-BINDING. FFFS mix binding rules (`föreskrifter`) with
non-binding general guidance (`allmänna råd`) under one numbering series.
lagen.nu marks the latter `allmanna_rad`, and that distinction is legally
load-bearing, so it is preserved in `Article.type` rather than flattened
away. A consumer treating general guidance as a binding rule would be wrong
in a way that matters.

UNMAPPED TYPES FAIL LOUD. The corpus contains node types this mapper does
not handle -- parallel-language convention text (`konventionsartikel` and
friends, where a treaty is enacted with authentic English/French/Swedish
side by side), `grafik` images, historical `tabell` layouts. They cluster in
treaty and pre-modern material and none appear in the financial-services
documents this was built for. Meeting one raises rather than dropping it
silently, the same choice sources/uk makes at Body level.
"""

import re

from common.schema import Annex, AnnexPart, Article, Paragraph, Point
from sources.se.nodes import deep_text, node_text

# Positional ordinal -> the word Swedish uses to cite it. Beyond ten, the
# numeral form is used and the label falls back to it.
STYCKE_ORDINALS = (
    "första", "andra", "tredje", "fjärde", "femte",
    "sjätte", "sjunde", "åttonde", "nionde", "tionde",
)

# Types that carry meaning for a citable tree. Anything outside this set and
# SKIPPED below raises -- see the module docstring.
PROVISION_TYPES = {"paragraf", "upphavd", "allmanna_rad"}
# `ingress` is the preamble of an FFFS ("Finansinspektionen föreskriver
# följande med stöd av ..."): a container whose stycke children are text
# like any other, walked rather than skipped — 65 FFFS have NO paragraf at
# all and were reduced to nothing when the preamble was dropped.
GROUPING_TYPES = {"kapitel", "avdelning", "underavdelning", "ingress"}
TEXT_TYPES = {"stycke", "punkt", "lista", "tabell", "rad"}
ANNEX_TYPES = {"bilaga"}
# Carry no provision text of their own: headings (held as the next
# provision's title) and lagen.nu's own editorial notes.
SKIPPED = {"rubrik", "redaktionell"}
# Content this mapper cannot represent, only count. `grafik` is an image with
# no text alternative -- the same gap sources/eu records for 32024R1503's
# formula image. Counted into `graphics_omitted` and surfaced in the export so
# the loss is visible rather than silent.
CONTENT_GAP = {"grafik"}
# Parallel-language convention text: a treaty enacted with authentic
# English/French/Swedish versions side by side, carried on `versions` rather
# than `text`. Genuinely outside this schema -- a provision here has no single
# authoritative language -- so it raises rather than being flattened to one.
CONVENTION_TYPES = {
    "konventionsartikel", "konventionsstycke", "konventionsavdelning",
    "konventionsbilaga", "konventionsinstrument",
}


class UnmappedNode(Exception):
    """A node type this mapper has never been shown. Never dropped silently."""


def stycke_label(provision_label, ordinal):
    """'3 kap. 5 §' + 2 -> '3 kap. 5 § andra stycket'.

    A provision with only one stycke is cited without the stycke at all --
    "5 §", not "5 § första stycket" -- so the caller omits it in that case.
    """
    if 1 <= ordinal <= len(STYCKE_ORDINALS):
        return f"{provision_label} {STYCKE_ORDINALS[ordinal - 1]} stycket"
    return f"{provision_label} {ordinal} stycket"


def provision_label(chapter, beteckning, ordinal):
    """The Swedish citation for a paragraf.

    `beteckning` is lagen.nu's printed designation ("5 §", "8 a §") and is
    preferred over the ordinal because provisions inserted by amendment carry
    a letter ("8 a §") that no integer can represent.
    """
    printed = (beteckning or "").strip()
    if not printed:
        if ordinal in (None, ""):
            raise UnmappedNode("provision with neither a beteckning nor an ordinal")
        printed = f"{ordinal} §"
    return f"{chapter} kap. {printed}" if chapter else printed


_DESIGNATION = re.compile(r"\s*(\d+)\s*([a-z]?)\s*§")
_CHAPTER_REPEAL = re.compile(r"\s*(\d+)\s*([a-z]?)\s*kap\.")


def _printed_designation(node):
    """"13 f § Har upphävts ..." -> "13 f §"; None when the text has no number."""
    text = node_text(node)
    match = _DESIGNATION.match(text)
    if match:
        number, letter = match.groups()
        return f"{number} {letter} §" if letter else f"{number} §"
    # A repealed whole chapter ("13 kap. har upphävts ...") has no § at all.
    match = _CHAPTER_REPEAL.match(text)
    if match:
        number, letter = match.groups()
        return f"{number} {letter} kap." if letter else f"{number} kap."
    return None


def _designation_number(beteckning):
    """"13 a §" -> "13 a" (the form a normal provision's number takes); "13 kap." -> "13"."""
    match = _DESIGNATION.match(beteckning or "") or _CHAPTER_REPEAL.match(beteckning or "")
    if not match:
        return None
    number, letter = match.groups()
    return f"{number} {letter}" if letter and "§" in match.group(0) else number


def _parent_point_id(point_id):
    """`P7S1N2Na` -> `P7S1N2`; a point at the top level of its list -> None."""
    match = re.fullmatch(r"(.*N[0-9]+[a-z]*)N[0-9a-z]+", point_id or "")
    return match.group(1) if match else None


def _implied_parent(points, key):
    last = points[-1] if points else None
    if last is None or not last.key.isdigit():
        return None
    if key.isalpha() and key.islower():
        return last
    if key.isdigit() and int(key) <= int(last.key):
        return last
    return None


def _points(node, parent_label, base_id):
    """`punkt` children -> Point, recursing for nested items.

    `base_id` is the id of the unit these points belong to, as emitted (never
    the raw source id: provisions with no id of their own, such as a pending
    twin, an `upphavd` provision or an `allmanna_rad` block, have `None` there,
    and every child built from it collided as `None.1`).
    """
    points = []
    by_id = {}
    used = {}
    for index, child in enumerate(node.get("children") or [], start=1):
        kind = child.get("type")
        if kind not in TEXT_TYPES:
            if kind in SKIPPED:
                continue
            raise UnmappedNode(f"{kind!r} inside {node.get('type')!r} (id={node.get('id')})")
        key = str(child.get("ordinal") or index)
        # lagen.nu flattens a point nested under another (P7S1N2Na, "a" under
        # punkt 2) into a SIBLING of its parent, but the id still names the
        # parent. Nest it back, so the citation carries the parent's number
        # ("7 § första stycket 2 a", not "7 § första stycket a") and a letter
        # list restarting under each punkt cannot repeat a key (issue #22).
        parent_id = _parent_point_id(child.get("id"))
        parent = by_id.get(parent_id) if parent_id else None
        if not child.get("id") and not parent:
            # A pending-amendment twin has no ids at all, so the nesting has
            # to be read off the numbering: a letter after a numbered point,
            # or a number that restarts (1, 2 after 12), belongs to it.
            parent = _implied_parent(points, key)
        container, container_label = (
            (parent.sub_points, parent.label) if parent else (points, parent_label)
        )
        label = f"{container_label} {key}"
        point_id = child.get("id") or f"{parent.id if parent else base_id}.{key}"
        # Two lists under one stycke that both restart at "a" (or at 1) cannot be
        # told apart by number once lagen.nu has dropped the structure between
        # them. Keep both, with distinct ids; the label is genuinely ambiguous.
        used[point_id] = used.get(point_id, 0) + 1
        if used[point_id] > 1:
            point_id = f"{point_id}#{used[point_id]}"
        point = Point(
            id=point_id,
            key=key,
            text=node_text(child),
            sub_points=_points(child, label, point_id),
            label=label,
        )
        container.append(point)
        if child.get("id"):
            by_id[child.get("id")] = point
    return points


def _paragraphs(provision, label, base_id):
    """`stycke` children -> Paragraph, plus nested provisions to emit after.

    Returns (paragraphs, nested) because a paragraf can CONTAIN a guidance
    block: 366 of the 383 `allmanna_rad` nodes in the FFFS corpus sit inside a
    paragraf rather than beside one. Filtering children to TEXT_TYPES and
    moving on silently dropped every one of them -- 247,825 characters across
    36 regulations -- which is the exact class of silent content loss this
    repo exists to refuse. They now come back as provisions of their own,
    keeping the binding/non-binding distinction `Article.type` carries.

    Anything that is neither text, a nested provision, nor explicitly skipped
    RAISES. A quiet filter here is what hid the guidance loss in the first
    place.
    """
    styckes, nested = [], []
    for child in provision.get("children") or []:
        kind = child.get("type")
        if kind in TEXT_TYPES:
            styckes.append(child)
        elif kind in PROVISION_TYPES:
            nested.append(child)
        elif kind in CONVENTION_TYPES:
            raise UnmappedNode(
                f"{kind!r} (id={child.get('id')}) inside a provision — parallel-language "
                "convention text cannot be mapped"
            )
        elif kind not in SKIPPED and kind not in CONTENT_GAP:
            raise UnmappedNode(
                f"{kind!r} (id={child.get('id')}) inside {provision.get('type')!r} "
                f"(id={provision.get('id')}) — see sources/se/artifact.py"
            )

    own_text = node_text(provision)
    paragraphs = []

    if own_text and not styckes:
        paragraph = Paragraph(
            id=provision.get("id") or base_id, number="1", text=own_text, label=label, ordinal=1
        )
        return [paragraph], nested

    single = len(styckes) == 1
    for index, stycke in enumerate(styckes, start=1):
        # A lone stycke is cited as the provision itself, not "första stycket".
        this_label = label if single else stycke_label(label, index)
        text = node_text(stycke)
        if index == 1 and own_text:
            # A provision's own text alongside styckes is its marker line
            # ("Allmänna råd" heading a guidance block). It has no unit of its
            # own — a Paragraph "0" would renumber every stycke citation — so
            # it leads the first stycke, which is where the printed page has it.
            text = " ".join(t for t in (own_text, text) if t)
        paragraph_id = stycke.get("id") or f"{base_id}S{index}"
        paragraphs.append(
            Paragraph(
                id=paragraph_id,
                number=str(index),
                text=text,
                points=_points(stycke, this_label, paragraph_id),
                label=this_label,
                ordinal=index,
            )
        )
    return paragraphs, nested


def _flush_tail_to(articles, state):
    """Buffered text that turned out to sit BETWEEN two provisions.

    Attaches to the provision it followed, as Article.trailing_text — the
    original stray-table case. Before any provision it is the document's
    preliminary text instead (2,380 statutes open this way). A trailing
    rubrik is dropped either way: it titles the provision about to be
    emitted and is carried as `pending_title`.
    """
    tail = state["tail"]
    state["tail"] = []
    # Every rubrik here is already in `pending_title` (the walker pushes it to
    # both), so none may stay in the text: a heading ahead of a stray table was
    # served twice, as the previous provision's trailing_text and as the next
    # provision's title.
    tail = [item for item in tail if item[0] != "rubrik"]
    # deep_text, not node_text: a buffered `lista` keeps its text in `punkt`
    # children and a `tabell` in `rad` children — reading the container alone
    # dropped 8,502 characters across 7 FFFS.
    text = " ".join(t for t in (deep_text(n) for _kind, n in tail) if t)
    if not text:
        return
    if articles:
        articles[-1].trailing_text = " ".join(t for t in (articles[-1].trailing_text, text) if t)
    else:
        state["preliminary"].append(text)


def _close_tail(annexes, state, body=False):
    """Everything after the LAST provision becomes an annex.

    FFFS emit **no `bilaga` nodes at all** (0 across 171 regulations). Their
    form annexes are a long run of top-level stycke/tabell/rubrik after the
    final paragraf — 1,013,575 characters corpus-wide, 35% of all FFFS text,
    and 93% of some regulations. Gluing that onto the last provision's
    trailing_text mis-attributed it to a § it does not belong to AND hid it
    from the gateway, whose flat provision list never read trailing_text.

    Each rubrik opens a new AnnexPart, so the form's own section headings
    survive as structure rather than being discarded.

    With `body=True` (no provision anywhere — 65 FFFS, mostly whole
    regulations of allmänna råd, are shaped this way) the same structure is
    the document itself rather than an annex to it, and is labelled so: a
    caller citing "Bilaga 1" of a document that has no bilaga would be
    misled. It used to be classed as preamble and served nowhere.
    """
    tail = state["tail"]
    state["tail"] = []
    if not any(deep_text(n) for _kind, n in tail):
        return

    parts, items, title = [], [], None
    first_heading = None
    for kind, node in tail:
        text = deep_text(node)
        if kind == "rubrik":
            if items or title:
                parts.append(AnnexPart(title=title, items=items, label=title or ""))
            title, items = text, []
            if first_heading is None:
                first_heading = text
            continue
        if text:
            key = str(len(items) + 1)
            # Parts before the first heading, or between headings, have no
            # title of their own; numbering them keeps two items in different
            # parts from citing identically.
            heading = title or f"{'Text' if body else 'Bilaga'} del {len(parts) + 1}"
            items.append(
                Point(
                    id=node.get("id") or f"tail_{len(parts)}_{key}",
                    key=key,
                    # Numbered within its heading so two items under one form
                    # section do not cite identically.
                    text=text,
                    label=f"{heading} {key}",
                )
            )
    if items or title:
        parts.append(AnnexPart(title=title, items=items, label=title or ""))

    label = first_heading or ("Text" if body else "Bilaga")
    annexes.append(
        Annex(
            type="text" if body else "bilaga",
            roman=None,
            number=str(len(annexes) + 1),
            id="text" if body else f"bilaga_{len(annexes) + 1}",
            title=label,
            parts=parts,
            label=label,
        )
    )


def _emit_provision(node, chapter, articles, title, state, parent_label=None):
    """One provision, then anything nested inside it, in reading order."""
    beteckning, ordinal = node.get("beteckning"), node.get("ordinal")
    if not parent_label and not beteckning and not ordinal:
        # A repealed stub ("13 f § Har upphävts ...") has no designation field;
        # the printed number is the first thing in its text.
        beteckning = _printed_designation(node)
    if not parent_label and not beteckning and not ordinal and node.get("type") == "allmanna_rad":
        # A bare "Allmänna råd" block after a provision, with no § of its own:
        # it is cited through the provision it follows.
        followed = next((a.label for a in reversed(articles) if not a.label.startswith("Allmänna råd")), None)
        parent_label = followed or ""
        label = f"Allmänna råd till {followed}" if followed else "Allmänna råd"
    elif parent_label:
        # Guidance attached to a provision is cited through it — "Allmänna råd
        # till 5 §". It is not a paragraf and carries no § number of its own.
        label = f"Allmänna råd till {parent_label}"
    elif beteckning and beteckning.endswith("kap.") and not ordinal:
        label = beteckning
    else:
        label = provision_label(chapter, beteckning, ordinal)

    in_force_from = node.get("ikrafttrader") or ""
    # The pending-amendment twin has no id of its own in the source, and
    # falling back to the label would collide with the in-force version it
    # duplicates. Keying it by the date it takes effect keeps the pair
    # distinguishable. Any other id-less provision (`upphavd`, or a second
    # `allmanna_rad` block under the same provision) that would still collide
    # gets an ordinal suffix, so ids stay unique within the document.
    article_id = node.get("id") or (f"{label}@{in_force_from}" if in_force_from else label)
    seen = state.setdefault("article_ids", {})
    seen[article_id] = seen.get(article_id, 0) + 1
    if seen[article_id] > 1:
        article_id = f"{article_id}#{seen[article_id]}"
    # Children are keyed by the id emitted here, never the raw source id,
    # which is None for exactly these provisions (issue #19).
    paragraphs, nested = _paragraphs(node, label, article_id)
    articles.append(
        Article(
            # Preserves the binding/non-binding distinction: a consumer can
            # tell a föreskrift from an allmänt råd without reparsing.
            type=node.get("type"),
            number=str(ordinal or _designation_number(beteckning) or len(articles) + 1),
            id=article_id,
            title=title or "",
            paragraphs=paragraphs,
            label=label,
            ordinal=len(articles) + 1,
            in_force_from=in_force_from,
            ceases=node.get("upphor") or "",
        )
    )
    for child in nested:
        _emit_provision(child, chapter, articles, "", state, parent_label=label)


def _first_text(node):
    for child in node.get("children") or []:
        if child.get("type") in TEXT_TYPES:
            return node_text(child).strip()
    return ""


def _is_list_continuation(node, chapter, articles):
    """A lagen.nu misparse: the items of a list were read as a new paragraf.

    "Följande bestämmelser ... ska tillämpas:" is followed by items such as
    "första stycket och 2 § om ...". lagen.nu starts a fresh `paragraf` for
    them with no id, repeating a number already used (so `get "4 kap. 1 §"`
    returned the real provision plus a fragment per item). The tell is that a
    provision never opens with a lowercase letter, and the node has no id,
    no repeal marker, and takes effect on the same date as the provision it
    follows. Anything else that merely repeats a number (a real provision
    with a wrong ordinal, a pending alternative) is NOT folded: it is
    reported by check_se_document instead.
    """
    if node.get("type") != "paragraf" or node.get("id") is not None or node.get("upphor"):
        return False
    if not articles or articles[-1].type != "paragraf" or not articles[-1].paragraphs:
        return False
    if (node.get("ikrafttrader") or "") != (articles[-1].in_force_from or ""):
        return False
    # It must repeat a number already used in THIS chapter; a lowercase first
    # line under a number not yet seen is left alone.
    beteckning = node.get("beteckning")
    if not beteckning and not node.get("ordinal"):
        beteckning = _printed_designation(node)
    label = provision_label(chapter, beteckning, node.get("ordinal"))
    if not any(a.label == label for a in articles):
        return False
    first = _first_text(node)
    return bool(first) and first[0].islower()


def _fold_list_items(node, articles):
    """Serve the misparsed list's items as points of the preceding provision."""
    paragraph = articles[-1].paragraphs[-1]
    for stycke in node.get("children") or []:
        kind = stycke.get("type")
        if kind not in TEXT_TYPES:
            if kind in SKIPPED:
                continue
            raise UnmappedNode(f"{kind!r} inside folded list (id={stycke.get('id')})")
        key = str(len(paragraph.points) + 1)
        point_id = f"{paragraph.id}.{key}"
        label = f"{paragraph.label} {key}"
        paragraph.points.append(
            Point(
                id=point_id,
                key=key,
                text=node_text(stycke),
                sub_points=_points(stycke, label, point_id),
                label=label,
            )
        )


def _walk(nodes, chapter, articles, annexes, pending_title, state):
    for node in nodes:
        kind = node.get("type")

        if kind in SKIPPED:
            # A rubrik titles whatever follows it, so hold it for the next
            # provision rather than discarding it. Once the provisions have
            # run out it is a form/annex heading instead, and goes to the tail
            # so it survives — 85 of FFFS 2023:12's 88 post-provision headings
            # were being discarded here. Consecutive headings (a chapter
            # heading over a section heading) are joined, not overwritten:
            # 35,540 characters of headings had no home at all.
            if kind == "rubrik":
                pending_title = " ".join(t for t in (pending_title, node_text(node)) if t)
                state["tail"].append(("rubrik", node))
            continue

        if kind in GROUPING_TYPES:
            inner = node.get("ordinal") if kind == "kapitel" else chapter
            # The pending title crosses the boundary: a heading just before
            # a kapitel node titles that chapter's first provision.
            pending_title = _walk(
                node.get("children") or [], inner, articles, annexes, pending_title, state
            )
            continue

        if kind in ANNEX_TYPES:
            annexes.append(_annex(node, len(annexes) + 1, state))
            continue

        if kind in PROVISION_TYPES:
            # Text buffered since the previous provision turned out to sit
            # BETWEEN provisions, not after the last one — a genuine stray
            # table. Attach it to the provision it followed, dropping the
            # heading that titles this one (it is already `pending_title`).
            _flush_tail_to(articles, state)
            if _is_list_continuation(node, chapter, articles):
                _fold_list_items(node, articles)
                continue
            _emit_provision(node, chapter, articles, pending_title, state)
            pending_title = None
            continue

        if kind in CONTENT_GAP:
            state["graphics_omitted"] += 1
            continue

        if kind in CONVENTION_TYPES:
            raise UnmappedNode(
                f"{kind!r} (id={node.get('id')}) — parallel-language convention text, "
                "which has no single authoritative language and cannot be mapped"
            )

        if kind in TEXT_TYPES:
            # Buffered, not attached. Where it lands depends on what comes
            # next: a provision means it was preamble (before the first) or a
            # stray table (between two); nothing means it is the document's
            # form/annex section — or, when there is no provision at all, the
            # whole document. See _flush_tail_to and _close_tail.
            state["tail"].append(("text", node))
            continue

        raise UnmappedNode(f"{kind!r} (id={node.get('id')}) — see sources/se/artifact.py")

    return pending_title


def _annex(node, ordinal, state):
    """A `bilaga` and everything under it.

    An annex can contain its own chapters and provisions -- a whole
    sub-document. That internal structure is flattened into a flat item list
    rather than modelled, the same scope-limiting choice sources/uk makes for
    schedule tables. The text survives; its nesting does not.
    """
    title = node_text(node) or f"Bilaga {ordinal}"
    # Items are keyed off the annex id as emitted: an id-less bilaga once gave
    # every one of its items "bilaga.<n>", colliding with any other id-less
    # bilaga in the document (the same flaw as issue #19).
    annex_id = node.get("id") or f"bilaga_{ordinal}"
    items = []
    for child, _page in _iter_annex(node, state):
        text = node_text(child)
        if not text:
            continue
        key = str(child.get("beteckning") or child.get("ordinal") or len(items) + 1)
        items.append(
            Point(
                id=child.get("id") or f"{annex_id}.{len(items) + 1}",
                key=key,
                text=text,
                label=f"{title} {key}".strip(),
            )
        )
    return Annex(
        type="bilaga",
        roman=None,
        number=str(node.get("ordinal") or ordinal),
        id=annex_id,
        title=title,
        parts=[AnnexPart(title=None, items=items, label=title)],
        label=title,
    )


def _iter_annex(node, state):
    """Depth-first over an annex's descendants, counting what is skipped."""
    for child in node.get("children") or []:
        kind = child.get("type")
        if kind in CONVENTION_TYPES:
            raise UnmappedNode(
                f"{kind!r} (id={child.get('id')}) inside an annex — parallel-language "
                "convention text cannot be mapped"
            )
        if kind in CONTENT_GAP:
            state["graphics_omitted"] += 1
            continue
        # Headings included: inside an annex a rubrik is an item in reading
        # order, and skipping it lost the annex's own section headings.
        yield child, None
        yield from _iter_annex(child, state)


def parse(artifact):
    """(articles, annexes, extras) for one lagen.nu artifact.

    `extras` carries what did not fit a provision: `preliminary` text before
    the first provision, and a count of graphics omitted for want of a text
    alternative.
    """
    articles, annexes = [], []
    state = {"preliminary": [], "graphics_omitted": 0, "tail": []}
    _walk(artifact.get("structure") or [], None, articles, annexes, None, state)
    # Whatever is still buffered came after the last provision in the
    # document — or IS the document, if it has no provisions.
    _close_tail(annexes, state, body=not articles)
    return articles, annexes, state
