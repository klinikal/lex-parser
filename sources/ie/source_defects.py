"""Registry of every known defect in the official Irish HTML/XML that this source repairs or keeps.

The Irish Statute Book publishes each instrument twice: as HTML/XML (what we parse) and as a typeset
PDF. When they disagree the PDF is the ground truth, so a defect in the HTML/XML is repaired from the
PDF, and EVERY such repair is declared here: which document, where, what the source says, what the
PDF says, and which repair rule fixes it. Nothing is repaired silently and nothing is declared that
the parser does not do:

* the parser reads this registry for the repairs that cannot be derived from the text alone
  (`table_row_split`, `image_text_from_pdf`);
* the gate (`sicheck.check_si`, `invariants.check_ie_document`) re-derives the repairs from the
  source and the PDF and fails the document unless they equal what is declared here, in both
  directions (an undeclared repair, or a declared one the source no longer needs, is a problem).
  A new instrument that needs a repair therefore cannot be ingested clean until its defect is
  written down here, with the evidence.

**Precedence rule.** The official PDF of the instrument as published is the source of truth. If a
LATER official instrument amends the text, the PDF of that later instrument wins for the amended
words: this registry records the defects of the text as made/enacted, not the law as amended
(S.I.s are served as made, see README "Read this first"). Where a typo exists in the PDF as well
(the legislation itself is wrong), it is NOT repaired: it is listed under `kept_as_printed` below
so a maintainer who notices it does not "fix" it.

Fields of an entry:

    doc         cached instrument slug ("si-2017-375", "act-2023-5")
    kind        the repair rule (see RULES)
    where       the provision or table row, as a reader cites it
    source_says what eISB's HTML/XML has (`was` of the repair)
    pdf_says    what the PDF has (`now` of the repair)
    note        optional context

`RULES` documents every kind. Rules whose trigger is mechanical (a regular expression plus the PDF
containing the corrected form) are applied by `sihtml.repair_blocks`; their entries below are the
instances the rule currently finds, kept in step by the gate.
"""

RULES = {
    "ordinal": "wrong ordinal suffix in the HTML ('25st March'); the PDF has the right one",
    "lost_letter": "an accented letter the HTML has no entity for ('vis--vis'); the PDF has 'vis-\u00e0-vis'",
    "marker_space": "a list marker glued to its word ('(i)the name'); the PDF has a space",
    "punctuation_space": "a comma/semicolon/colon glued to the next word; the PDF has a space",
    "hyphen_space": "'anti- corruption': a space after a hyphen the PDF does not have",
    "marker_case": "a roman marker whose capital the HTML lost ('(i)' for '(I)'): changes the nesting",
    "stray_gt": "a '>' glued to a heading ('PART 4>') that the PDF does not print",
    "missing_heading": "a regulation heading the HTML omits but the contents list and the PDF both print",
    "possessive_apostrophe": "'companys internal': the HTML lost the apostrophe of a possessive that the PDF has",
    "number_space": "'20working days': digits glued to a word; the PDF has a space",
    "heading_split": "the last word of a Part/Chapter title printed at the head of the next regulation's heading",
    "table_row_split": "two table rows merged into one set of cells in the HTML (declared here, PDF-verified)",
    "image_text_from_pdf": "table text the XML carries only as a picture (<graphic>); filled from the PDF text (declared here)",
}

# --------------------------------------------------------------------------- the registry
# Order inside a document follows the instrument. `was`/`now` are exactly what the parser records in
# parse_notes.source_repairs (the gate compares them).
DEFECTS: list[dict] = []
# Kinds that are declared here but are not text repairs the S.I. walker records in source_repairs.
_NOT_RECORDED = {"image_text_from_pdf", "kept_as_printed", "pdf_difference", "stray_gt_removed"}


def _d(doc, kind, where, was, now, source_says="", pdf_says="", **extra):
    """Declare one defect. `was`/`now` are exactly what the parser records in source_repairs."""
    DEFECTS.append({"doc": doc, "kind": kind, "where": where, "was": was, "now": now,
                    "source_says": source_says or was, "pdf_says": pdf_says or now, **extra})


def defects_of(doc: str, kind: str | None = None) -> list[dict]:
    """The declared defects of one document (optionally one kind), as copies."""
    return [dict(d) for d in DEFECTS if d["doc"] == doc and (kind is None or d["kind"] == kind)]


def declared_repairs(doc: str) -> list[tuple]:
    """(rule, was, now) of every declared defect the S.I. walker records in source_repairs."""
    return [(d["kind"], d["was"], d["now"]) for d in DEFECTS if d["doc"] == doc and d["kind"] not in _NOT_RECORDED]


def recorded_repairs(repairs: list[dict]) -> list[tuple]:
    return [(r["rule"], r["was"], r["now"]) for r in repairs]


def image_fills(doc: str) -> dict[str, dict]:
    """href -> defect, for the pictures of `doc` whose text is filled from the PDF."""
    return {d["href"]: d for d in DEFECTS if d["doc"] == doc and d["kind"] == "image_text_from_pdf"}


# --------------------------------------------------------------------------- pictures with text
_d(
    "act-2023-5", "image_text_from_pdf",
    "section 79(a): substitution for item 3 of Part 1 of Schedule 2 to the Act of 1942",
    "en.act.2023.0005.0001.jpg", "3 | No. 22 of 1942 | Central Bank Act 1942 | Sections 5C, 33AU, 33AZA and 33AZB",
    "<graphic href=\"en.act.2023.0005.0001.jpg\"/>: the quoted replacement table row is a picture, no text",
    "the row, as printed on PDF page 71",
    href="en.act.2023.0005.0001.jpg", text="3 | No. 22 of 1942 | Central Bank Act 1942 | Sections 5C, 33AU, 33AZA and 33AZB",
    pdf_page=71,
)
_d(
    "act-2023-5", "image_text_from_pdf",
    "section 79(b): substitution for item 38 of Part 1 of Schedule 2 to the Act of 1942",
    "en.act.2023.0005.0002.jpg", "38 | No. 23 of 2010 | Central Bank Reform Act 2010 | Parts 2A, 3, 3A and 4",
    "<graphic href=\"en.act.2023.0005.0002.jpg\"/>: the quoted replacement table row is a picture, no text",
    "the row, as printed on PDF page 72",
    href="en.act.2023.0005.0002.jpg", text="38 | No. 23 of 2010 | Central Bank Reform Act 2010 | Parts 2A, 3, 3A and 4",
    pdf_page=72,
)

# Enacted Act XML has a lost cross-reference tag represented by a stray ">".
# Each context is recorded separately, including repeated contexts.
_ACT_STRAY_GT_CONTEXTS = [
    "to amend the >Criminal Justice (Money Laundering",
    "means the >Criminal Justice (Money Laundering",
    "means the >Criminal Justice (Money Laundering",
    "Regulations 2019 ( >S.I. No. 578 of",
    "meaning of the >Property Services (Regulation) Act",
    "Regulations 2012 ( >S.I. No. 549 of",
    "Regulations 2019 ( >S.I. No. 16 of",
    "Regulations 2019 ( >S.I. No. 110 of",
    "Regulations 2020) ( >S.I. No. 233 of",
    "60 (amended by >section 15 of the",
    "15 of the >Central Bank Reform Act",
    "(da) (inserted by >section 214 of the",
    "214 of the >Legal Services Regulation Act",
    "Schedule to the >European Parliament Elections Act",
    "means the >Central Bank Act 1942;",
    "4 of the >Central Bank Reform Act",
    "9 of the >Central Bank (Supervision and",
    "provision of the >Partnership Act 1890 or",
    "provision of the >Partnership Act 1890 or",
    ", under >section 3 of the",
    "3 of the >European Communities Act 1972,",
    "means the >Taxes Consolidation Act 1997;",
    "Regulations 2020 ( >S.I. No. 233 of",
    "Regulations 2019 ( >S.I. No. 110 of",
    "the meaning of >section 2 of the",
    "2 of the >Charities Act 2009, means",
    "33AK of the >Central Bank Act 1942",
]
for _context in _ACT_STRAY_GT_CONTEXTS:
    _d("act-2021-3", "stray_gt_removed", _context, _context, _context.replace(">", ""))


# --------------------------------------------------------------------------- text defects
# Each is found by a mechanical rule (RULES) AND must have the PDF printing the corrected form: the
# gate re-derives this list from the HTML and the PDF and compares it with what is declared here.
# The 'where' is the provision as a reader cites it; it is documentation, the gate compares kind/was/now.
_d('si-2017-375', 'possessive_apostrophe', 'Regulation 3(1), definition of “qualifying money market fund”, (ii)', 'companys internal', 'company’s internal')
_d('si-2017-375', 'possessive_apostrophe', 'Regulation 3(2)(c)', 'firms annual', 'firm’s annual')
_d('si-2017-375', 'possessive_apostrophe', 'Regulation 3(2)(d)', 'firms cessation', 'firm’s cessation')
_d('si-2017-375', 'possessive_apostrophe', 'Regulation 4(4)(b)', 'persons approved', 'person’s approved')
_d('si-2017-375', 'possessive_apostrophe', 'Regulation 9(1)(h)(i)', 'firms business', 'firm’s business')
_d('si-2017-375', 'number_space', 'Regulation 21(7)(b)', '20working', '20 working')
_d('si-2017-375', 'stray_gt', 'PART 4', 'PART 4>', 'PART 4')
_d('si-2017-375', 'possessive_apostrophe', 'Regulation 63(2)(g)', 'operators obligations', 'operator’s obligations')
_d('si-2017-375', 'possessive_apostrophe', 'Regulation 100(3)', 'agents possession', 'agent’s possession')
_d('si-2017-375', 'possessive_apostrophe', 'Regulation 101(3)', 'persons damages', 'person’s damages')
_d('si-2017-375', 'possessive_apostrophe', 'Regulation 101(4)', 'inspectors investigation', 'inspector’s investigation')
_d('si-2017-375', 'missing_heading', 'Regulation 119', '', 'Sanctions for contraventions')
_d('si-2017-391', 'possessive_apostrophe', 'Regulation 2, definition of “regulated firm”, (c)', 'providers home', 'provider’s home')
_d('si-2018-6', 'marker_space', 'list marker line "(I) in..."', '(I)in', '(I) in')
_d('si-2018-6', 'marker_space', 'list marker line "(II) through..."', '(II)through', '(II) through')
_d('si-2018-6', 'lost_letter', 'Regulation 7(7)', 'vis--vis', 'vis-à-vis')
_d('si-2018-6', 'punctuation_space', 'Regulation 15(a)', '0.5,where', '0.5, where')
_d('si-2018-6', 'punctuation_space', 'Regulation 15(b)', '1,where', '1, where')
_d('si-2018-6', 'marker_space', 'list marker line "(i) where..."', '(i)where', '(i) where')
_d('si-2018-6', 'marker_space', 'list marker line "(II) has..."', '(II)has', '(II) has')
_d('si-2018-6', 'marker_space', 'list marker line "(III) does..."', '(III)does', '(III) does')
_d('si-2018-6', 'marker_space', 'list marker line "(i) is..."', '(i)is', '(i) is')
_d('si-2018-6', 'lost_letter', 'Regulation 142(d)(iii), inserted (2D)', 'vis--vis', 'vis-à-vis')
_d('si-2018-6', 'marker_space', 'Regulation 142(k), substituted regulation 26', '(i)the', '(i) the')
_d('si-2018-6', 'marker_space', 'Regulation 142(k), substituted regulation 26', '(ii)the', '(ii) the')
_d('si-2018-6', 'marker_space', 'Regulation 142(k), substituted regulation 26', '(iii)the', '(iii) the')
_d('si-2018-6', 'marker_space', 'Regulation 142(k), substituted regulation 26', '(iv)where', '(iv) where')
_d('si-2018-6', 'marker_space', 'Regulation 142(k), substituted regulation 26', '(v)where', '(v) where')
_d('si-2018-6', 'marker_space', 'Regulation 142(k), substituted regulation 26', '(vi)where', '(vi) where')
_d('si-2018-6', 'marker_space', 'Regulation 142(k), substituted regulation 26', '(2)Where', '(2) Where')
_d('si-2018-6', 'possessive_apostrophe', 'Regulation 144(b), inserted (5C)', 'Ministers functions', 'Minister’s functions')
_d('si-2023-10', 'marker_case', 'Regulation 8(7)(b)(ii)(II)', '(i)', '(I)')
_d('si-2023-10', 'hyphen_space', 'Regulation 76(1)(f)', 'non- compliance', 'non-compliance')
_d('si-2023-10', 'heading_split', 'Part 7 Chapter 3 title and the heading of Regulation 90', 'Outsourcing, Record-keeping and Reporting // Requirements Outsourcing requirements', 'Outsourcing, Record-keeping and Reporting Requirements // Outsourcing requirements')
_d('si-2025-80', 'ordinal', 'preliminary (notice of the making: "25st March")', '25st', '25th')
_d('si-2025-81', 'hyphen_space', 'Regulation 77(3)', 'anti- corruption', 'anti-corruption')
_d('si-2025-81', 'hyphen_space', 'Regulation 77(3)', 'anti- bribery', 'anti-bribery')

# --------------------------------------------------------------------------- merged table row
_d(
    "si-2023-10", "table_row_split",
    "Schedule, Part 4, reporting table: PRISM Impact Metric Data Report / Monthly Metrics Report",
    "PRISM Impact Metric Data Report Monthly Metrics Report | Quarterly Monthly | "
    "20 working days after calendar month end 20 working days after calendar month end",
    "PRISM Impact Metric Data Report | Quarterly | 20 working days after calendar month end // "
    "Monthly Metrics Report | Monthly | 20 working days after calendar month end",
    "one row holding two rows' cells",
    "two rows (PDF pages 100-101; Parts 3 and 5 of the same Schedule print them as two rows)",
    rows=[
        "PRISM Impact Metric Data Report | Quarterly | 20 working days after calendar month end",
        "Monthly Metrics Report | Monthly | 20 working days after calendar month end",
    ],
)


# PDF retains a placeholder where the HTML links to this instrument's final number.
_d("si-2018-6", "pdf_difference", "Regulation 142(a)(iii), definition of Payment Services Regulations",
   "S.I. No. 6 of 2018", "S.I. No. XX of 2018",
   source_evidence="(Payment Services) Regulations 2018 ( S.I. No. 6 of 2018",
   pdf_evidence="(Payment Services) Regulations 2018 (S.I. No. XX of 2018")

# --------------------------------------------------------------------------- kept as printed
# The legislation itself is wrong or odd and the PDF prints it the same way. We do NOT repair these:
# the text is reproduced as printed so that it matches the official PDF. Listed so nobody "fixes" them.
_d("si-2024-607", "kept_as_printed", "Regulation 21(d), inserted subsection (21)", "of May 2023", "of May 2023",
   source_says="day of the month missing", pdf_says="the PDF prints the same gap")
_d("si-2024-607", "kept_as_printed", "Regulation 21(a), inserted paragraph (bg)", "Council of 20 June 2019", "Council of 20 June 2019",
   source_says="as printed", pdf_says="as printed (the Regulation is dated 20 June 2019)")
_d("si-2023-10", "kept_as_printed", "Regulation 106(a)", "Section 48(1))", "Section 48(1))",
   source_says="unbalanced closing bracket", pdf_says="printed the same way")
_d("si-2023-10", "kept_as_printed", "Regulation 76(1)(a)", "57(4) 57(5)", "57(4) 57(5)",
   source_says="no separator between the two references", pdf_says="printed the same way")
_d("act-2023-5", "kept_as_printed", "section 79(b): end of the quoted substitution", "<odq/>", "”",
   source_says="the XML closes the quote with an empty <odq/> element, which carries no character",
   pdf_says="a closing quotation mark; only the quote character differs, no word is affected")


def check_documented_text(doc: str, source_text: str, pdf_text: str | None) -> list[str]:
    """Check documented unchanged text and differences against both publisher renderings.

    Whitespace may vary across typesetting, but punctuation and characters are significant.
    """
    import re
    from bs4 import BeautifulSoup

    entries = [d for d in defects_of(doc) if d["kind"] in {"kept_as_printed", "pdf_difference"}]
    if not entries:
        return []
    if not pdf_text:
        return [f"defects: no PDF text to verify documented text for {doc}"]
    rendered = BeautifulSoup(source_text, "html.parser").get_text(" ") if doc.startswith("si-") else source_text

    def contains(haystack, needle):
        pattern = r"\s+".join(re.escape(part) for part in needle.split())
        return bool(re.search(pattern, haystack, re.IGNORECASE))

    problems = []
    for d in entries:
        if d["was"] == "<odq/>":
            # The empty closing marker immediately follows the second table picture.
            found_source = bool(re.search(r'en\.act\.2023\.0005\.0002\.jpg[^>]*>\s*</p>\s*<p[^>]*>\s*<odq\s*/>', source_text))
            found_pdf = bool(re.search(r'Parts\s+2A,\s*3,\s*3A\s+and\s+4\s*[”"].', pdf_text))
        else:
            found_source = contains(rendered, d.get("source_evidence", d["was"]))
            found_pdf = contains(pdf_text, d.get("pdf_evidence", d["now"]))
        if not found_source or not found_pdf:
            problems.append(f"defects: {d['where']} not found in {'source' if not found_source else 'PDF'} as declared")
    return problems


def check_act_stray_gt(root, doc: str, pdf_text: str | None) -> list[str]:
    """Compare the XML artefacts with the registry and check their contexts in the PDF."""
    import re
    from collections import Counter
    from sources.ie.sicheck import plain
    from sources.ie.text import STRAY_GT_RE

    found = []
    for element in root.iter():
        for text in (element.text, element.tail):
            if not text:
                continue
            for match in STRAY_GT_RE.finditer(text):
                before = " ".join(text[:match.start()].split()[-3:])
                after = " ".join(text[match.end():].split()[:4])
                found.append(before + " >" + after)
    declared = defects_of(doc, "stray_gt_removed")
    if Counter(found) != Counter(d["was"] for d in declared):
        return ["defects: Act stray > repairs differ from the registry"]
    if declared and not pdf_text:
        return ["defects: no PDF to verify Act stray > repairs"]
    body = plain(pdf_text or "")
    def evidenced(d):
        # Keep the punctuation adjacent to the removed marker significant. The broader
        # alphanumeric context tolerates line wraps and extraction quirks elsewhere.
        left, right = d["was"].split(">", 1)
        preceding = left.split()[-1] if left.split() else ""
        following = right.split()[0]
        adjacent = re.escape(preceding) + r"\s*" + re.escape(following)
        return plain(d["now"]) in body and bool(re.search(adjacent, pdf_text, re.I))

    missing = [d["where"] for d in declared if not evidenced(d)]
    return [f"defects: Act repaired context not found in PDF: {missing[:3]}"] if missing else []
