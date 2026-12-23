"""The gate for a parsed BWB toestand: `check_nl_document(root, data, units)`."""

import re
from collections import Counter


# --- Netherlands (BWB toestand XML) -------------------------------------------

_NL_NUMBERING = {"nr", "lidnr", "li.nr", "label"}
_NL_REGIONS = ("intitule", "aanhef", "body", "annex", "footnote", "closing")


_NL_INLINE = frozenset({"nadruk", "intref", "extref", "redactie", "sup", "inf"})


def _nl_words(el, out, where):
    """Append the source text of `el` to `out` (a list of (fragment, where)),
    written independently of sources/nl/bwb.py. meta-data, numbering tags and
    graphics are dropped, a footnote leaves a marker, and every element that is
    not inline text starts and ends a word (so "G."+"Zalm" are two words but
    "artikel 3:9"+"," stay one). That boundary is the sentinel "\\x00", not a space:
    a punctuation mark that directly follows it belongs to the word before it
    (`</organisatie>, <naam>` reads "Financiën," not "Financiën ,")."""
    if el.tag in ("artikel", "bijlage"):
        where = f"{el.tag} {(el.findtext('kop/nr') or '').strip()}"
    block = el.tag not in _NL_INLINE
    if block:
        out.append(("\x00", where))
    out.append((el.text or "", where))
    for child in el:
        if child.tag == "noot":
            out.append((f" [noot {(child.findtext('noot.nr') or '').strip()}]", where))
        elif child.tag not in _NL_NUMBERING and child.tag not in ("meta-data", "plaatje", "noot.al"):
            _nl_words(child, out, where)
        out.append((child.tail or "", where))
    if block:
        out.append(("\x00", where))


def _nl_tokens(pieces):
    """[(word, where)] from fragments: split the joined text, mapping each word back to its fragment."""
    text, bounds = "", []
    for fragment, where in pieces:
        text += fragment
        bounds.append((len(text), where))
    from bisect import bisect_left

    ends = [e for e, _ in bounds]
    tokens, previous_end = [], 0
    for m in re.finditer(r"[^\s\x00]+", text):
        where = bounds[min(bisect_left(ends, m.start() + 1), len(bounds) - 1)][1]
        gap = text[previous_end:m.start()]
        if tokens and gap and set(gap) == {"\x00"} and m.group()[0] in ",.;:":
            tokens[-1] = (tokens[-1][0] + m.group(), tokens[-1][1])
        else:
            tokens.append((m.group(), where))
        previous_end = m.end()
    return tokens


def _nl_numbers(el, out):
    """Printed numbers in document order: structure, article, lid, list marker, bijlage."""
    from sources.nl.bwb import point_key

    for child in el:
        if child.tag == "meta-data":
            continue
        nr = None
        if child.tag in ("titeldeel", "hoofdstuk", "afdeling", "paragraaf", "sub-paragraaf", "artikel", "bijlage"):
            nr = (child.findtext("kop/nr") or "").strip()
        elif child.tag == "lid":
            nr = (child.findtext("lidnr") or "").strip()
        elif child.tag == "li":
            nr = point_key(child.findtext("li.nr") or "")
        if nr:
            out.append(nr)
        _nl_numbers(child, out)


def _nl_served_numbers(data):
    out = []

    def points(items):
        for p in items:
            if p.get("key"):
                out.append(p["key"])
            points(p.get("sub_points", []))

    def paragraph(p):
        if p.get("number"):
            out.append(p["number"])
        points(p.get("points", []))

    arts = {a["id"]: a for a in data.get("articles", [])}

    def walk(nodes):
        for item in nodes:
            if "article" in item:
                a = arts[item["article"]]
                out.append(a["number"])
                for p in a.get("paragraphs", []):
                    paragraph(p)
            else:
                if item.get("number"):
                    out.append(item["number"])
                walk(item["children"])

    walk(data.get("structure", []))
    for annex in data.get("annexes", []):
        if annex.get("printed_number"):
            out.append(annex["printed_number"])
        for part in annex.get("parts", []):
            points(part.get("items", []))
    return out


_NL_KINDS = ("heading", "text", "table", "continuation", "entry", "footnote")


def _nl_citation_problems(units):
    """Every label the gateway serves must be a citation a caller can type back: two different labels must not fold to
    the same citation (`sources/nl/labels.py::fold`: case, `tweede lid` / `lid 2`, `onderdeel` / `onder`, quotes), else
    typing one of them selects the other. The round trip itself (through `adapter.resolve` and `get`) is tested per
    document in sources/nl/tests/test_nl_documents.py."""
    from sources.nl import labels

    folded = {}
    for u in units:
        folded.setdefault(labels.fold(u["label"]), set()).add(u["label"])
    clash = sorted(sorted(group) for group in folded.values() if len(group) > 1)
    return [f"labels {group} are the same citation once case, ordinals and quotes are folded" for group in clash[:10]]


def _nl_remark_texts(root):
    """The BWB editorial remarks (`opmerkingen-inhoud`) of a toestand, counted straight from the XML."""
    return sorted(" ".join(" ".join(o.itertext()).split()) for o in root.iter("opmerkingen-inhoud"))


def _nl_remark_problems(root, data, units):
    """Every BWB remark is served (`notes`, on the node it belongs to) or the gate says so: the served texts must equal the
    source's, and every unit of an article must carry that article's remarks."""
    served = list(data.get("notes") or [])
    for a in data.get("articles", []):
        served += a.get("notes", [])
    annexes = data.get("annexes", [])
    for a in annexes:
        served += a.get("notes", [])

    def nodes(items):
        for n in items:
            if "article" not in n:
                yield n
                yield from nodes(n["children"])

    for n in nodes(data.get("structure", [])):
        served += n.get("notes", [])
    problems = []
    wanted = _nl_remark_texts(root)
    if sorted(served) != wanted:
        problems.append(f"BWB remarks: source has {len(wanted)}, output serves {len(served)} (or their words differ)")
    for a in data.get("articles", []):
        mine = [u for u in units if u["id"] == a["id"] or u["id"].startswith(a["id"] + "/")]
        if any(list(u.get("notes") or []) != a.get("notes", []) for u in mine):
            problems.append(f"article {a['id']}: its units do not all carry the article's BWB remarks")
    # the amending acts behind the not-yet-in-force articles (the only pending-amendment flag the toestand has) are all counted
    pending = Counter((el.get("bron", ""), el.get("inwerking", "")) for el in root.iter("artikel") if el.get("status") == "nogniet")
    recorded = Counter({(p["bron"], p["in_force_from"]): p["articles"] for p in data.get("pending_amendments", [])})
    if pending != recorded:
        problems.append(f"pending amending acts: source has {dict(pending)}, output records {dict(recorded)}")
    return problems


def _nl_leaf_problems(root, data):
    """A lid / li that is only an editorial "vervallen" note is marked `status` "vervallen", counted from the source."""
    def repealed(el):
        body = [c for c in el if c.tag not in ("meta-data", "li.nr", "lidnr")]
        if len(body) != 1 or body[0].tag != "al":
            return False
        reds = [c for c in body[0] if c.tag == "redactie"]
        return (len(reds) == 1 and len(body[0]) == 1 and not (body[0].text or "").strip()
                and "vervallen" in " ".join("".join(reds[0].itertext()).split()).lower()
                and (reds[0].tail or "").strip() in ("", ".", ";", ","))

    wanted = sum(1 for el in root.iter() if el.tag in ("lid", "li") and repealed(el))

    def served(points):
        return sum((p.get("status") == "vervallen") + served(p.get("sub_points", [])) for p in points)

    got = 0
    for a in data.get("articles", []):
        for p in a["paragraphs"]:
            got += (p.get("status") == "vervallen") + served(p.get("points", []))
    for annex in data.get("annexes", []):
        for part in annex["parts"]:
            got += served(part["items"])
    return [] if wanted == got else [f"repealed leden/items: source has {wanted}, output marks {got} as vervallen"]


def _nl_definition_problems(root, data, units):
    """A definition is cited by its term and must be served whole: for each definition site in the source (a lid-less
    article's `al` led by an emphasised term, with the lists and the closing words that follow it up to the next
    definition; or a keyless list item of a lid led by one), the words of the units cited by that term equal the words of
    the whole site. Catches a closing clause orphaned from its definition (Wft 1:1 "dochteronderneming")."""
    from sources.nl import bwb, labels

    problems = []

    def words(*els):
        pieces = []
        for el in els:
            _nl_words(el, pieces, "definition")
        return [w for w, _ in _nl_tokens(pieces)]

    def served(label):
        return [w for u in units if u["label"] == label or label in u.get("ancestor_refs", ())
                for w in " ".join(str(u.get("text") or "").split("|")).split()]

    twins = Counter(a.findtext("kop/nr") for a in root.iter("artikel"))
    for art in root.iter("artikel"):
        number = (art.findtext("kop/nr") or "").strip()
        if twins[number] > 1 or any(c.tag == "lid" for c in art):
            continue
        label = labels.article_label(number)
        kids = [c for c in art if c.tag not in ("kop", "meta-data")]
        site = None
        sites = []
        for kid in kids:
            term = bwb.Walker.term_of(kid) if kid.tag == "al" else ""
            if term:
                site = [term, [kid]]
                sites.append(site)
            elif site is not None and kid.tag in ("lijst", "al", "table"):
                site[1].append(kid)
            else:
                site = None
        for term, els in sites:
            want, got = words(*els), served(labels.definition_label(label, term))
            if want != got:
                problems.append(f"definition {term!r} of {label}: the units cited by its term do not hold the whole definition "
                                f"({len(want)} source words, {len(got)} served; first source word not served: "
                                f"{next((w for w in want if w not in got), None)!r})")
    return problems[:20]


def _nl_defect_problems(root, data, structure_tags):
    """The known defects of the BWB text (sources/nl/source_defects.py) equal the ones found in the toestand, both ways,
    for the current consolidation of a document (a dated toestand has the defects of its own date, not claimed)."""
    from sources.nl import bwb, source_defects

    doc = data["document"]["id"]
    if (data["document"].get("toestand") or {}).get("dated_request"):
        return []
    wetgeving = root.find("wetgeving")
    body = next((c for c in wetgeving if c.tag in ("wet-besluit", "regeling")), None)
    numbers = {(a.findtext("kop/nr") or "").strip().lower() for a in root.iter("artikel")}
    found = set()
    for annex in body.iter("bijlage"):
        nr = (annex.findtext("kop/nr") or "").strip() or bwb.Walker.derived_number(annex)
        name = f"bijlage {nr}" if nr else "bijlage"
        for al in annex.iter("al"):
            match = bwb._ENTRY.match(" ".join("".join(al.itertext()).split()))
            if match:
                number = re.sub(r"^artikel\s+", "", match.group(0), flags=re.I).strip().lower()
                if number not in numbers:
                    found.add(("bijlage_names_missing_article", f"{name}: {number}"))

    def empty(el):
        for child in el:
            if child.tag in structure_tags:
                if child.get("status", "goed") == "goed" and not any(True for _ in child.iter("artikel")):
                    kop = child.find("kop")
                    yield f"{bwb.HEADING_LABEL[child.tag]} {(kop.findtext('nr') or '').strip()}".strip()
                yield from empty(child)

    for part in body:
        if part.tag in ("wettekst", "regeling-tekst"):
            found |= {("empty_heading", s) for s in empty(part)}
    declared = source_defects.declared(doc)
    problems = [f"source defect not declared in sources/nl/source_defects.py: {kind} {subject!r}" for kind, subject in sorted(found - declared)]
    # a document with no recorded toestand (an in-memory slice in a test) is not a whole consolidation: it cannot be missing a defect
    if (data["document"].get("toestand") or {}).get("toestand_id"):
        problems += [f"declared source defect no longer in the source (delete it): {kind} {subject!r}" for kind, subject in sorted(declared - found)]
    return problems


def check_nl_document(root, data, units) -> list[str]:
    """Every word of a BWB toestand must be served, in order, and nothing else.

    `root` is the parsed toestand XML, `data` the output JSON, `units` what
    `gateway.adapters.nl.provisions()` serves for it. Per region (intitule,
    aanhef, body, annex, footnotes, closing) the ordered word sequence of the
    source is compared with the ordered words of the served units: stronger than
    containment, it also sees dropped, invented, duplicated and reordered words.
    The numbers (articles, leden, list markers, headings, bijlagen) are compared
    as a second ordered sequence, and the counts of articles, leden, headings,
    repealed / not-yet-in-force articles and graphics are reconciled. Ids must be
    unique, every unit labelled, and every label (citation) borne by one node only.

    Does NOT prove: that the structure (which lid a list belongs to) is the
    source's rather than a plausible one with the same words in the same order;
    that divisie numbers (carried only in labels) are right; that BWB's own
    consolidation is correct. Whitespace and non-breaking spaces are ignored.
    """
    problems = []
    ids = [u["id"] for u in units]
    if not units:
        problems.append("document serves NO units at all")
    problems += [f"duplicate unit id {i!r}" for i in sorted({i for i in ids if ids.count(i) > 1})]
    problems += [f"unit {u['id']!r} has no label" for u in units if not u.get("label")]
    # A label is a citation: one label, one node. A node served in pieces (lead text, then its
    # closing words) and an article's own heading unit share the node's label by design.
    article_ids = {a["id"] for a in data.get("articles", [])}
    # Two categories of unit may carry the label of the node they belong to, and no others: the closing words of a node
    # served in pieces (`kind` "continuation"), and an article's own heading unit (id == article id). Both are declared
    # by `kind`; any other repeated label is two citations for two nodes.
    problems += [f"unit {u['id']!r} has no known kind ({u.get('kind')!r})" for u in units if u.get("kind") not in _NL_KINDS]
    labelled = Counter(u["label"] for u in units if u.get("label") and u.get("kind") != "continuation" and u["id"] not in article_ids)
    problems += [f"label {label!r} is shared by {n} units" for label, n in sorted(labelled.items()) if n > 1]
    problems += [f"unit {u['id']!r} is a closing piece but not a /closing unit" for u in units if (u.get("kind") == "continuation") != u["id"].endswith("/closing")]
    problems += _nl_citation_problems(units)
    problems += [f"unit without id: {u.get('label')!r}" for u in units if not u.get("id")]

    wetgeving = root.find("wetgeving")
    body = next((c for c in wetgeving if c.tag in ("wet-besluit", "regeling")), None)
    if body is None:
        return problems + ["source has no wet-besluit/regeling"]

    def region_of(tag):
        return {"aanhef": "aanhef", "wettekst": "body", "regeling-tekst": "body", "bijlage": "annex",
                "wetsluiting": "closing", "regeling-sluiting": "closing"}.get(tag)

    pieces = {r: [] for r in _NL_REGIONS}
    _nl_words(wetgeving.find("intitule"), pieces["intitule"], "intitule")
    for child in body:
        region = region_of(child.tag)
        if region:
            _nl_words(child, pieces[region], child.tag)
    for note in root.iter("noot"):
        for al in note.findall("noot.al"):
            _nl_words(al, pieces["footnote"], f"noot {(note.findtext('noot.nr') or '').strip()}")
    source = {r: _nl_tokens(p) for r, p in pieces.items()}

    for region in _NL_REGIONS:
        served = [w for u in units if u.get("region") == region for w in " ".join(str(u.get("text") or "").split("|")).split()]
        wanted = source[region]
        if [w for w, _ in wanted] == served:
            continue
        n = next((i for i, (w, _) in enumerate(wanted) if i >= len(served) or served[i] != w), len(wanted))
        near = wanted[n][1] if n < len(wanted) else (wanted[-1][1] if wanted else "start")
        problems.append(
            f"{region}: served words differ from the source at word {n} (near {near}): "
            f"source {[w for w, _ in wanted[max(n - 3, 0):n + 5]]} vs served {served[max(n - 3, 0):n + 5]} "
            f"({len(wanted)} source words, {len(served)} served)"
        )

    wanted_numbers, served_numbers = [], _nl_served_numbers(data)
    _nl_numbers(body, wanted_numbers)
    if wanted_numbers != served_numbers:
        n = next((i for i, w in enumerate(wanted_numbers) if i >= len(served_numbers) or served_numbers[i] != w), len(wanted_numbers))
        problems.append(
            f"numbering differs at item {n}: source {wanted_numbers[max(n - 2, 0):n + 3]} "
            f"vs served {served_numbers[max(n - 2, 0):n + 3]}"
        )

    structure_tags = ("titeldeel", "hoofdstuk", "afdeling", "paragraaf", "sub-paragraaf")

    def count_nodes(nodes):
        return sum(1 + count_nodes(n["children"]) for n in nodes if "article" not in n)

    articles = data.get("articles", [])
    checks = {
        "artikel": (sum(1 for _ in body.iter("artikel")), len(articles)),
        "lid": (sum(1 for _ in body.iter("lid")), sum(1 for a in articles for p in a["paragraphs"] if p["number"])),
        "structure headings": (sum(1 for t in structure_tags for _ in body.iter(t)), count_nodes(data.get("structure", []))),
        "bijlage": (sum(1 for _ in body.iter("bijlage")), len(data.get("annexes", []))),
        "vervallen artikel": (
            sum(1 for a in body.iter("artikel") if a.get("status") == "vervallen"),
            sum(1 for a in articles if a["type"] == "vervallen"),
        ),
        "nog niet in werking artikel": (
            sum(1 for a in body.iter("artikel") if a.get("status") == "nogniet"),
            sum(1 for a in articles if a["type"] == "nog_niet_in_werking"),
        ),
        "graphics": (sum(1 for _ in root.iter("plaatje")), len(data.get("graphics_omitted", []))),
    }
    problems += [f"{what}: source has {a}, output has {b}" for what, (a, b) in checks.items() if a != b]
    problems += _nl_remark_problems(root, data, units)
    problems += _nl_leaf_problems(root, data)
    problems += _nl_definition_problems(root, data, units)
    problems += _nl_defect_problems(root, data, structure_tags)
    return problems
