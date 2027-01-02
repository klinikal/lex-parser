"""Per-guideline declarations the EBA ordered comparison needs (read by the shared tests and by
scripts/diff_guidance_vs_poppler.py): table blocks poppler reads column by column, footnote numbers printed on a heading,
and the exact places where poppler itself is wrong, each read by eye against the PDF."""

# per fixture: table blocks poppler reads column by column (first words, last words
# [, False if the block has no footnote numbers]), footnote numbers printed on a heading
# (headings are not in the sequence), and the exact places where poppler itself is wrong
# (each read by eye against the PDF): its splits, and footnote text it prints mid-paragraph
CASES = {
    "eba-gl-2022-15": dict(
        fixture="EBA-GL-2022-15",
        tables=[],
        artefacts=[],
    ),
    "eba-gl-2019-02": dict(
        fixture="EBA-GL-2019-02",
        tables=[("the following definitions apply:", "of the payment institution.")],
        artefacts=[],
    ),
    "eba-gl-2021-05": dict(
        fixture="EBA-GL-2021-05",
        tables=[("documenting internal governance policies and arrangements:", "approval by the management body.", False)],
        on_headings=[20, 36, 43, 46],
        artefacts=[
            (("13",), ()),  # footnote 13's own number, printed beside its text mid-paragraph
            (("EBA", "guidelines", "on", "sound", "remuneration", "policies"), ()),  # that footnote's text
            (("achieve", "s"), ("achieves",)), (("the", "ir"), ("their",)), (("documente", "d"), ("documented",)),
            (("fu", "nction,"), ("function,",)),  # p49: poppler splits "function"
        ],
    ),
    "eba-gl-2017-11": dict(
        fixture="EBA-GL-2017-11",
        tables=[("documenting internal governance policies and arrangements:", "approval by the management body.", False)],
        on_headings=[14],
        artefacts=[],
    ),
    "eba-gl-2021-02": dict(
        fixture="EBA-GL-2021-02",
        tables=[],
        # words the PDF prints with a hyphen that poppler prints spaced (reviewed one by one)
        compounds=["non-cooperative", "risk-sensitive", "principal-to-principal", "on-chip", "e-money",
                   "medium-to", "low-risk"],
        artefacts=[
            (("actions", "7"), ("actions.",), 7),
            (("Article", "46(1)", "of", "Directive", "(EU)", "2015/849"), (), -12),  # footnote 12's text, mid-paragraph
            (("11",), (), 11),  # footnote 11: its marker and, again, its number beside the text
        ],
    ),
    "eba-gl-2024-11": dict(
        fixture="EBA-GL-2024-11",
        # the definitions table: poppler reads the term cells together, before their definitions
        tables=[("the following definitions apply:", "payee or beneficiary.", False)],
        artefacts=[
            (("AML/", "CFT"), ("AML/CFT",)),  # the PDF itself prints a space after the slash; pypdf's join is reviewed
        ],
        # only the committed sequence fixture needs this: it holds heading 4.7's words as poppler prints them (no dot
        # after "4.7"), so the heading is not found and taken out there; the live reading takes it out
        fixture_artefacts=[
            (tuple("4.7 Repeatedly failing PSPs, CASPs, IPSPs or ICASPs in accordance with Articles 8 (2), "
                   "12 (2), 17 (2) and 21(2) of Regulation (EU) 2023/1113".split()), ()),
        ],
        # only the live poppler reading (scripts/ingest_guidance.py) needs this: the committed sequence fixture
        # already has the heading's words where the served text has them
        live_artefacts=[
            # heading 4.6 and its first sub-section run together on one line ("2023/1113Risk-based procedures ..."), so
            # poppler's text has a glued word and neither printed heading (cut between them, layout.line_splits) is
            # found in it: the sub-section heading's words are left in the reference
            (tuple("2023/1113Risk-based procedures for determining whether to execute, reject or suspend a "
                   "transfer in accordance with Articles 8(1), 12, 17(1) and 21(1) of Regulation (EU)".split()), ()),
        ],
    ),
    "eba-gl-2024-14": dict(
        fixture="EBA-GL-2024-14",
        # paragraph 23(e): lists three deep, whose markers poppler prints in columns apart from their items
        tables=[("identify and assess:", "limiting the visibility the financial institution has on the parties involved;", False)],
        artefacts=[],
    ),
    "eba-gl-2024-15": dict(
        fixture="EBA-GL-2024-15",
        # the definitions table: poppler prints the terms together, apart from their definitions
        tables=[("the following definitions apply:", "such as banking services).", False)],
        artefacts=[],
    ),
    "eba-gl-2019-04": dict(fixture="EBA-GL-2019-04", tables=[], artefacts=[]),
    "eba-gl-2024-01": dict(
        fixture="EBA-GL-2024-01",
        tables=[],
        # the sequence fixture still has the printed heading "(xii) ‘Guideline 21: ... (CASPs)" in its text: since the heading
        # is a heading of the parse (its words are the title, not served text) the live reading removes it, the fixture does not
        fixture_artefacts=[(("xii", "‘Guideline", "21:", "Sectoral", "Guideline", "for", "cryptoasset", "services", "providers", "(CASPs)"), ())],
        artefacts=[
            # footnote 4's text and number, which poppler prints in the middle of the paragraph (its marker is 'currency4')
            (("Article", "3,", "point", "(8)", "of", "Regulation", "(EU)", "2023/1114", "defines", "official",
              "currency", "as", "an", "official", "currency", "of", "a", "country", "that", "is", "issued", "by",
              "a", "central", "bank", "or", "other", "monetary", "authority.", "4"), (), -4),
            (("‘", "i)."), ("‘i).",)),  # poppler keeps the space after the opening quote
            # a list whose numerals poppler reads out of order: "ix" printed after footnote 7
            (("2023/11147.",), ("2023/1114.", "ix"), 7), (("ix",), ()),
            # lettered items b)..g) that poppler reads as one run
            (("b", "c", "d", "e", "f", "g"), ()),
            ((), ("b",)), ((), ("c",)), ((), ("d",)), ((), ("e",)), ((), ("f",)), ((), ("g",)),
            (("activ27", "ities"), ("activities",), 27),  # footnote 27 inside a kerned word
            # note numbers 28-32 in the quoted Guideline 21 (superscripts of the document it quotes: no note
            # text on any page of this one, and pypdf does not print them)
            (("28",), ()), (("29",), ()), (("30",), ()), (("31",), ()), (("32",), ()),
        ],
    ),
}
