"""One registry-driven file for every guidance document of EBA, ESMA, FCA and JMLSG.

Each case is a registered document; a new document is covered by being registered. The checks are the production ones
(`scripts/ingest_guidance.py`): the gate, the independent poppler comparison, the top-level sections against the PDF's own
outline or contents, and the document block, plus the reference spellings, the served-paragraph count against the
registry, a gateway `get`, and (tagged PDFs) the heading tags of the PDF's own structure tree.
"""

import json
import re

import pytest

from common.tests.guidance_support import built, case_id, tiered, cases, documents, esma_served_tokens, fixtures_dir, paragraphs, tag_counts

CASES = cases()
ids = pytest.mark.parametrize("case", tiered(CASES))


def _check(name, case, **extra):
    from scripts import ingest_guidance as ig

    issuer, slug = case
    doc, data, body, pdf = built(*case)
    return {
        "gate": lambda: ig._gate(doc, data, body, issuer),
        "poppler": lambda: ig._poppler(issuer, doc, pdf, data, body),
        "sections": lambda: ig._sections(issuer, doc, pdf, body),
        "metadata": lambda: ig._metadata(doc, data, pdf),
    }[name]()


@ids
def test_the_gate_is_clean_and_the_registry_count_is_served(case):
    doc, data, _, _ = built(*case)
    check = _check("gate", case)
    assert check.detail == [], check.detail[:3]
    numbered = [p for a in data["articles"] for p in a["paragraphs"] if p["number"]]
    assert doc.numbered_paragraphs is None or len(numbered) == doc.numbered_paragraphs or case[0] == "jmlsg"


# Needs poppler, which CI does not install: runs in the document tier (-m documents).
@pytest.mark.documents
@ids
def test_every_served_word_is_poppler_s_in_order(case):
    check = _check("poppler", case)
    assert check.status == "PASS", (check.summary, check.detail[:5])


@ids
def test_top_level_sections_equal_the_pdf_s_own_list(case):
    check = _check("sections", case)
    assert check.status in ("PASS", "NOT PROVED"), (check.summary, check.detail[:5])


@ids
def test_the_document_block_is_complete_and_hashes_the_pdf(case):
    check = _check("metadata", case)
    assert check.detail == [], check.detail


# What each kind of document weighs, written out here and not read from the exporters, so an exporter that changes a mapping
# fails against this table. (EBA and ESMA: a guideline is comply-or-explain; an opinion or statement is not binding.)
LEGAL_WEIGHT = {
    "guideline": "comply_or_explain", "opinion": "non_binding", "statement": "non_binding", "supervisory_briefing": "non_binding",
    "finalised_guidance": "non_binding_guidance", "guide": "non_binding_guidance", "consultation_paper": "proposal",
    "guidance_consultation": "proposal",
    "policy_statement": "policy_statement", "industry_guidance": "industry_guidance",
    "dear_ceo_letter": "non_binding", "portfolio_letter": "non_binding", "priorities_report": "non_binding",
}


@ids
def test_the_document_block_carries_the_registry_s_declared_values(case):
    """The registry is where a person declares a document's weight, status and dates; the written block, the gateway and the
    freshness check read it. Every declared value must reach the block, and what a document IS must agree with how it is
    weighed and whether it is reported in force (the facts the per-document tests used to pin one by one)."""
    issuer, slug = case
    doc, data, _, _ = built(*case)
    d, life = data["document"], data["document"]["lifecycle"]
    assert d["issuer"] == issuer.upper() and d["reference"] == doc.reference and d["title"] == doc.title
    assert d["version"] == doc.version and d["source_url"] == doc.pdf_url and d["landing_url"] == doc.landing_url
    for field in ("status", "status_as_of", "published", "published_precision", "applies_from", "applies_note", "compliance_deadline",
                  "dates_basis", "responses_close", "published_source", "updated", "under_review"):
        if hasattr(doc, field):
            declared = getattr(doc, field)
            assert life.get(field) == declared or (declared in (None, "", False) and not life.get(field)), (field, declared, life.get(field))
    for field in ("supersedes", "superseded_by", "amends"):
        if hasattr(doc, field):
            assert life.get(field, []) == list(getattr(doc, field)), field
    if hasattr(doc, "doc_type"):
        assert d["doc_type"] == doc.doc_type and d["legal_weight"] == LEGAL_WEIGHT[doc.doc_type], (d["doc_type"], d["legal_weight"])
    if hasattr(doc, "not_modelled"):
        assert data["extraction"]["region"]["not_modelled"] == list(doc.not_modelled)
    # a proposal is not reported as guidance in force; a rule that has not yet applied is not in force; and a document whose
    # operative text (made rules) is not served is "published", never "in_force"
    if d["doc_type"] in ("consultation_paper", "guidance_consultation"):
        assert life["status"] in ("consultation_open", "consultation_closed"), life["status"]
        if life.get("responses_close"):  # open until the closing date, closed from it
            assert (life["status"] == "consultation_closed") == (life["responses_close"] <= life["status_as_of"]), life
    if life.get("applies_from") and life["applies_from"] > life["status_as_of"]:
        assert life["status"] != "in_force", (life["applies_from"], life["status_as_of"])
    if any(("Made rules" in x or "legal instrument" in x) for x in getattr(doc, "not_modelled", ())):
        assert life["status"] != "in_force"


@ids
def test_the_reference_resolves_in_any_spelling(case):
    issuer, slug = case
    mod = documents(issuer)
    doc = mod.DOCUMENTS[slug]
    spaced = doc.reference.replace("/", " ")
    # the separators a person types: slashes, hyphens or spaces ("ESMA35 36 1952", "PS 26 6"), in any case
    spellings = {doc.reference, doc.reference.lower(), doc.reference.replace("/", "-"), spaced, slug,
                 doc.reference.replace("-", " ").replace("/", " ")}
    if issuer == "fca":  # "PS 26 6": FCA numbers are a letter prefix and two numbers
        spellings.add(re.sub(r"(?<=[A-Za-z])(?=\d)", " ", spaced))
    for ref in spellings:
        assert mod.resolve(ref) is doc, ref


@ids
def test_the_gateway_serves_the_first_numbered_paragraph(case, tmp_path, monkeypatch):
    from gateway import verbs
    from gateway.adapters import guidance

    issuer, slug = case
    doc, data, _, _ = built(*case)
    numbered = paragraphs(data)
    if not numbered:
        pytest.skip("no numbered paragraph")
    number = next(iter(numbered))
    (tmp_path / issuer).mkdir()
    (tmp_path / issuer / f"{slug}.json").write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(guidance, "GUIDANCE_DIR", tmp_path)
    got = verbs.get(f"{doc.reference}, paragraph {number}")
    assert got["status"] == "ok" and got["provisions"], got
    assert got["provisions"][0]["label"].endswith(number) or number in got["provisions"][0]["label"]
    # the document's weight and status travel with every unit it serves, never only the first (a consultation is never
    # reported as guidance in force anywhere it is served)
    block = data["document"]
    want = (block["doc_type"], block["legal_weight"], block["lifecycle"]["status"], block["lifecycle"].get("responses_close"))
    every = verbs.get(doc.reference, limit=0)["provisions"]
    assert every and {(u["doc_type"], u["legal_weight"], u["lifecycle_status"], u.get("responses_close")) for u in every} == {want}


FCA_CASES = [c for c in CASES if c[0] == "fca"]
# FCA PDFs whose own structure tree tags exactly the headings the parse reads (every heading line is one tag, in the layout's
# page range). The others (H1/H2-tagged templates, figure pages, documents with a tagged cover) keep a per-document test.
TAG_TREE_EXACT = ("fca-cp26-36", "fca-cp26-37", "fca-cp26-38", "fca-fg22-5", "fca-ps25-12", "fca-ps26-10", "fca-ps26-11",
                  "fca-ps26-12", "fca-ps26-13", "fca-ps26-18", "fca-ps26-2", "fca-ps26-6")


# PS21/3 prints a table page pypdf reads in another order (its own per-page poppler-words test covers it)
LETTERS_EXEMPT = {"fca-ps21-3"}


# Exact, documented differences between pypdf and poppler on a page, as letters only pypdf reads. Anything else on
# that page, or any other difference, still fails.
# PS26/13 p72: a margin label "Relevant concepts in the application provisions" sits mostly off the page; poppler (and
# so the served text) sees only "Releva" and "appli", pypdf sees the rest plus a lone "1" (see test_ps26_13.py).
KNOWN_PYPDF_ONLY = {("fca-ps26-13", 72): ("Relevant concepts in the application provisions 1", "Releva appli")}


@pytest.mark.parametrize("case", tiered([c for c in FCA_CASES if c[1] not in LETTERS_EXEMPT]))
def test_every_page_has_exactly_the_letters_pypdf_reads(case):
    """pypdf is a different engine from the extractor (poppler): on every page the served lines plus the page's own
    furniture and footnote text hold the same letters and digits, in both directions."""
    import collections
    import importlib

    import pypdf

    from common.tests.guidance_support import letters

    doc, _, body, pdf = built(*case)
    reader = pypdf.PdfReader(str(pdf))
    by_page = collections.defaultdict(list)
    for line, page in zip(body.lines, body.pages):
        by_page[page].append(line)
    bad = {}
    for page in range(doc.layout.first_page, doc.layout.last_page + 1):
        # furniture pypdf cannot see, declared by the document (PS19/3's "Search" button is a form field: poppler reads it,
        # pypdf does not); every other furniture line still counts
        blind = getattr(importlib.import_module(f"sources.fca_guidance.documents.{case[1].replace('-', '_')}"),
                        "FURNITURE_NOT_IN_PYPDF", ())
        extra = " ".join(t for t in body.furniture.get(page, []) if t not in blind)
        for n, pg in body.footnote_pages.items():
            if pg == page:
                extra += " " + body.footnotes[n] + f" {n} {n}"
        served = letters(" ".join(by_page[page]) + " " + extra)
        read = letters(reader.pages[page - 1].extract_text())
        only_pypdf = read - served
        known = KNOWN_PYPDF_ONLY.get((case[1], page))
        if known and only_pypdf == letters(known[0]) - letters(known[1]):
            only_pypdf = collections.Counter()  # exactly the documented difference, nothing more
        # letters the document restores that the PDF does not map to Unicode (a "fi" or "ff" ligature glyph with no text):
        # pypdf cannot read them, so they are served and not read; declared per page by the document, exact letters only
        served_only = served - read
        restored = getattr(importlib.import_module(f"sources.fca_guidance.documents.{case[1].replace('-', '_')}"),
                           "RESTORED_LETTERS", {}).get(page)
        if restored and served_only == letters(restored):
            served_only = collections.Counter()
        diff = served_only + only_pypdf
        if diff:
            bad[page] = dict(diff.most_common(6))
    assert bad == {}, f"{len(bad)} pages differ, first: {dict(list(bad.items())[:3])}"


# the FCA template's heading tags, by the level the layout reads them at (`body.heading_levels`)
TAG_LEVEL = {"/FCA_Heading_1__chapter_title_": 1, "/FCA_Heading_1__foreword_title_": 1, "/FCA_Heading_2": 3, "/FCA_Heading_3": 4,
             "/FCA_Heading_4": 5, "/Consultation_Response_Heading": 5, "/FCA_Heading_5": 6}
# FG22/5 numbers its levels 1, 2, 3, 4 from an older template
TAG_LEVEL_OVERRIDE = {"fca-fg22-5": {"/FCA_Heading_1_Chapte": 1, "/FCA_Heading_2": 2, "/FCA_Heading_3": 3, "/FCA_Heading_4": 4}}


@pytest.mark.parametrize("slug", tiered(TAG_TREE_EXACT, key=str))
def test_the_headings_are_the_pdf_s_own_heading_tags_level_by_level(slug):
    """The headings the layout reads by font equal the tagged PDF's own heading tags, level by level: a heading read one level
    too deep or too shallow keeps the total and fails here."""
    import collections

    import pypdf

    doc, _, body, pdf = built("fca", slug)
    tags = tag_counts(pypdf.PdfReader(str(pdf)), doc.layout.first_page, doc.layout.last_page,
                      names=("/FCA_Heading", "/Consultation_Response_Heading"))
    mapping = TAG_LEVEL_OVERRIDE.get(slug, TAG_LEVEL)
    assert not set(tags) - set(mapping), f"a heading tag no level is declared for: {sorted(set(tags) - set(mapping))}"
    expected = collections.Counter()
    for name, n in tags.items():
        expected[mapping[name]] += n
    read = collections.Counter(body.heading_levels.values())
    for level in set(expected) | set(read):
        assert read[level] == expected[level], (level, dict(read), dict(expected))


# ---- the committed poppler reading (EBA and ESMA): an independent engine, no poppler needed at test time -------------

COMMITTED = [c for c in CASES if c[0] in ("eba", "esma")]
# words poppler itself prints differently from the PDF (its plain mode drops the hyphen of a word wrapped at one, and splits
# "achieves"), each read by eye against the PDF; everything else served must be a word poppler reads
POPPLER_VOCABULARY_EXCEPTIONS = {
    "eba-gl-2019-02": {"ad", "hoc", "contracted"},
    "eba-gl-2021-05": {"climate", "achieves"},
    "eba-gl-2024-15": {"format"},
    "eba-gl-2021-02": {"campaign", "ruled"},
    # poppler prints a footnote's number glued to the number before it ("2019/19372", "20175")
    "esma35-1872330276-2031": {"1937"}, "esma35-24871704-2922": {"1937", "849"}, "esma35-1872330276-2032": {"1937", "849"},
    "esma75-453128700-1048": {"2017"},
}


def _words(text):
    import re

    return {w.lower() for w in re.findall(r"[^\W\d_]+|\d+", text)}


def _served_words(data):
    out = set()

    def walk(node):
        out.update(_words(f"{node.get('text', '')} {node.get('trailing_text', '')}"))
        for child in (node.get("points") or []) + (node.get("sub_points") or []):
            walk(child)

    for art in data["articles"]:
        out.update(_words(art.get("title") or ""))
        for p in art["paragraphs"]:
            walk(p)
    for d in data.get("definitions", []):
        out.update(_words(d["term"] + " " + d["text"]))
    return out


def _reference_stem(case):
    return {"eba": lambda: __import__("sources.eba.poppler_cases", fromlist=["CASES"]).CASES[case[1]]["fixture"],
            "esma": lambda: built(*case)[3].stem}[case[0]]()


@pytest.mark.parametrize("case", tiered(COMMITTED))
def test_every_served_word_is_a_word_an_independent_engine_reads(case):
    """A vocabulary check, NOT an independent verification of order (that is the sequence check): set membership against the
    words of the same poppler reading. It is the only independent look at heading words, and it catches a kerning fragment
    ("est" + "ablishing") that the extraction's own gate, which compares pypdf with pypdf, cannot see."""
    from common.tests.guidance_support import fixtures_dir

    _, data, _, _ = built(*case)
    reference = set((fixtures_dir(case[0]) / f"{_reference_stem(case)}.poppler-words.txt").read_text(encoding="utf-8").split())
    stray = _served_words(data) - reference - POPPLER_VOCABULARY_EXCEPTIONS.get(case[1], set())
    assert not stray, f"served words no second engine reads (a split word left in the text?): {sorted(stray)}"


@pytest.mark.parametrize("case", tiered([c for c in CASES if c[0] == "eba"]))
def test_served_text_equals_the_committed_poppler_sequence_in_order(case):
    """Every served token aligned, in order, to the EBA guideline's `*.poppler-sequence.txt` with only the declared classes of
    difference (`sources/eba/poppler_cases.py`)."""
    from common.ordered import served_tokens, unexplained
    from common.tests.guidance_support import fixtures_dir
    from sources.eba.poppler_cases import CASES as DECLARED

    _, data, body, _ = built(*case)
    c = DECLARED[case[1]]
    reference = (fixtures_dir("eba") / f"{c['fixture']}.poppler-sequence.txt").read_text(encoding="utf-8").split()
    found = unexplained(reference, served_tokens(data), set(body.footnotes), c["tables"],
                        list(c["artefacts"]) + list(c.get("fixture_artefacts", ())), c.get("on_headings", ()),
                        compounds=c.get("compounds", ()))
    assert found == [], found[:3]


ESMA_CASES = [c for c in CASES if c[0] == "esma"]


# Tables poppler reads column by column that the document does not declare as `poppler_table_blocks` (its live comparison reads
# them from the registry; these are the ones the committed-sequence test used to carry per document).
ESMA_SEQUENCE_TABLES = {
    "esma75453128700-1323": [("AIFMD", "types of crypto-assets.", False)],
    "esma35-43-3172": [("ESMA Regulation", "operating conditions for investment firms.", False)],
    "esma75-223375936-6132": [("network and information", "these guidelines.", False)],
    "esma35-43-3448": [("ESMA Regulation", "to a client.", False)],
}


def _wrapped_joined(tokens):
    out = []
    for t in tokens:
        if out and len(out[-1]) > 1 and out[-1].endswith("-") and t[:1].isalpha():
            out[-1] += t
        else:
            out.append(t)
    return out


def esma_sequence_problems(case, data):
    """The served words of an ESMA document against its committed poppler -layout reading, in order, with only the declared
    classes of difference (moved paragraph numbers within the layout's own measured window, declared table blocks)."""
    from common.ordered import unexplained

    doc, _, body, pdf = built(*case)
    glyphs = set(doc.layout.glyph_bullets)
    ref = [t for t in (fixtures_dir("esma") / f"{pdf.stem}.poppler-sequence.txt").read_text(encoding="utf-8").split() if t not in glyphs]
    served = _wrapped_joined([t for t in esma_served_tokens(data) if t not in glyphs])
    tables = list(getattr(doc, "poppler_table_blocks", ())) + ESMA_SEQUENCE_TABLES.get(case[1], [])
    return unexplained(ref, served, set(), tables, [], moved_numbers=True, moved_window=doc.layout.moved_number_window,
                       moved_runs=doc.layout.moved_number_runs)


@pytest.mark.parametrize("case", tiered([c for c in CASES if c[0] == "esma"]))
def test_served_text_equals_the_committed_poppler_sequence_in_order_esma(case):
    """The ESMA counterpart of the EBA test above: poppler's committed `-layout` reading, so no poppler is needed at test time
    (the live comparison depends on the installed poppler version)."""
    _, data, _, _ = built(*case)
    found = esma_sequence_problems(case, data)
    assert found == [], found[:3]


@pytest.mark.parametrize("case", tiered([c for c in CASES if c[0] == "esma"]))
def test_a_widened_moved_number_window_is_needed_not_generous(case):
    """poppler prints a paragraph number up to a few hundred words from where it sits (beside long lists). A document declares
    a window above the default only because the default fails it: a leniency that is not needed cannot grow unnoticed."""
    import dataclasses

    from common.moved_numbers import WINDOW

    doc, data, _, _ = built(*case)
    if doc.layout.moved_number_window == WINDOW:
        return
    assert doc.layout.moved_number_window > WINDOW
    narrow = dataclasses.replace(doc, layout=dataclasses.replace(doc.layout, moved_number_window=WINDOW))
    import common.tests.guidance_support as gs

    saved = gs._BUILT[case]
    gs._BUILT[case] = (narrow,) + saved[1:]
    try:
        assert esma_sequence_problems(case, data), f"the default window ({WINDOW}) already passes: declare no wider one"
    finally:
        gs._BUILT[case] = saved


# Needs poppler, which CI does not install: runs in the document tier (-m documents).
@pytest.mark.documents
@pytest.mark.parametrize("case", tiered(ESMA_CASES))
def test_only_the_declared_headings_are_taken_out_of_poppler_as_a_bag_of_words(case):
    """The bag fallback ignores the order of a heading's words, so it is a declared exception
    (`PdfLayout.poppler_bagged_headings`), not a convenience: every other ESMA document uses none."""
    import contextlib
    import io

    from scripts import diff_guidance_vs_poppler as diff

    doc, data, _, pdf = built(*case)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rc = diff.compare(doc, "esma", pdf, data)
    assert rc == 0 and "SUMMARY: 0 unexplained" in out.getvalue()
    assert out.getvalue().count("taken out as a bag of words") == len(doc.layout.poppler_bagged_headings)


def test_an_undeclared_bag_heading_fails_the_comparison():
    """The same ESMA 2031 heading list, with the declaration removed: the comparison reports it."""
    import importlib.util

    from common.tests.guidance_support import ROOT

    spec = importlib.util.spec_from_file_location("poppler_script", ROOT / "scripts" / "diff_guidance_vs_poppler.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    doc = documents("esma").DOCUMENTS["esma35-1872330276-2031"]
    assert len(doc.layout.poppler_bagged_headings) == 3

    class Body:
        footnotes: dict = {}

    class Narrative:
        title_lines: list = []
        headings = list(doc.layout.poppler_bagged_headings)

    # poppler's words with the heading's words in another order: only a bag can take it out
    heading = Narrative.headings[2].split()
    heading[1], heading[2] = heading[2], heading[1]
    words = ["x"] + heading + ["y"]
    _, problems, _ = script._drop_headings(words, 0, Body, Narrative, declared=())
    assert problems >= 1  # not declared
    _, problems2, _ = script._drop_headings(words, 0, Body, type("N", (), {"title_lines": [], "headings": [Narrative.headings[2]]}),
                                            declared=(Narrative.headings[2],))
    assert problems2 == 0


# FCG numbers its paragraphs "1.1.1" (its own regex is in its per-document test)
# FG26/10 prints chapters 4-6 as "4.3." (with a stop), indented further than the shared regex allows (its own is in test_fg26_10.py); FG21/1's appendices number "1." again with no chapter scope (its own is in test_fg21_1.py)
# The "1." paragraphs an appendix restarts at are not "1.1"-shaped; PS19/22's own test checks them
RESTARTED_NUMBERS_CHECKED_IN_OWN_TEST = {"fca-ps19-22"}
PRINTED_NUMBER_EXEMPT = {"fca-fcg", "fca-fg26-10", "fca-fg21-1"}


@pytest.mark.parametrize("case", tiered([c for c in FCA_CASES if c[1] not in PRINTED_NUMBER_EXEMPT]))
def test_the_numbers_are_the_ones_poppler_prints_independently(case):
    """Every paragraph number `pdftotext -layout` lists at a line start is served, and nothing else is, without going through
    the splitter. The only printed numbers not served are a declared wrapped cross-reference ("6.45 to 6.50)", `prose_line_starts`)
    and the field ids of a landscape template table (`row_ids_inert`: "1.01")."""
    import re
    import subprocess

    doc, data, _, pdf = built(*case)
    raw = subprocess.run(["pdftotext", "-layout", "-f", str(doc.layout.first_page), "-l", str(doc.layout.last_page), str(pdf), "-"],
                         capture_output=True, text=True, check=True).stdout
    printed = {m.group(1) for ln in raw.split("\n") if (m := re.match(r"\s{0,12}(\d{1,2}\.\d{1,3})\s+\S", ln))}
    served = {n for n in paragraphs(data) if "." in n or case[1] not in RESTARTED_NUMBERS_CHECKED_IN_OWN_TEST}
    declared = {s.split()[0] for s in doc.scheme.prose_line_starts}
    assert served <= printed, sorted(served - printed)[:5]
    extra = printed - served - declared
    assert not extra or doc.layout.row_ids_inert, sorted(extra)[:5]
