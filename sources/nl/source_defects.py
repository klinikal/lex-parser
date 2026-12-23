"""Registry of the known defects in the BWB text of the Dutch instruments, kept as printed and declared.

The law text is never altered: a defect here is something the BWB toestand itself contains that a reader would
otherwise take for a bug in this parser. Each is declared once, with where it sits, what the source says and why it
is a defect, and `sources/nl/invariants.py::check_nl_document` re-derives the same list from the toestand XML and fails
the current consolidation of a document if the two differ, in either direction: an undeclared defect, or a declared one
the source no longer has (BWB corrected it: delete the entry). A dated toestand (`BWBR…@YYYY-MM-DD`) is not held to
the list, because the defects are those of the current consolidation (a dated one lists others: in 2018 the Wft's
bijlagen named 2:121f, an article that did not exist yet).

Kinds (`RULES`), with the key the gate compares in `subject`:

    bijlage_names_missing_article   an entry of a bijlage (`Wft` bijlagen 2 and 3, the fines per provision) cites an
                                    article number that is in no `<artikel>` of the toestand. subject = "<bijlage label>: <number>"
    empty_heading                   a structure node in force (status goed) with no article beneath it.
                                    subject = the heading label ("§ 3.3.7.4")
"""

RULES = {
    "bijlage_names_missing_article": "a bijlage entry cites an article number that no article of the toestand has",
    "empty_heading": "a live heading with no article beneath it",
}

DEFECTS: list[dict] = []


def _d(doc, kind, where, subject, source_says, note=""):
    DEFECTS.append({"doc": doc, "kind": kind, "where": where, "subject": subject, "source_says": source_says, "note": note})


_WFT = "BWBR0020368"

# bijlagen 2 (bij artikel 1:79) and 3 (bij artikel 1:80) are printed twice with the same entries, so each defect twice.
for _annex in ("bijlage 2", "bijlage 3"):
    _d(_WFT, "bijlage_names_missing_article", f"{_annex}, Deel Markttoegang financiële ondernemingen", f"{_annex}: 2:121g",
       "<al><intref doc=\"\">2:121g</intref></al>: an intref with no target document",
       "There is no artikel 2:121g in the toestand (the last of that series is 2:121f): a dead reference in the official text.")
    _d(_WFT, "bijlage_names_missing_article", f"{_annex}, Deel Markttoegang financiële ondernemingen", f"{_annex}: 2:121h",
       "<al><intref doc=\"\">2:121h</intref></al>: an intref with no target document",
       "There is no artikel 2:121h in the toestand: a dead reference in the official text.")
    _d(_WFT, "bijlage_names_missing_article", f"{_annex}, Deel Gedragstoezicht financiële markten", f"{_annex}: 5:30ab",
       "<al>5:30ab</al>: plain text, no reference",
       "There is no artikel 5:30ab in the toestand (the series ends at 5:30f): not a reference BWB could link.")
    _d(_WFT, "bijlage_names_missing_article", f"{_annex}, Deel Gedragstoezicht financiële markten", f"{_annex}: 5:30ac",
       "<al>5:30ac</al>: plain text, no reference",
       "There is no artikel 5:30ac in the toestand: not a reference BWB could link.")

_d(_WFT, "empty_heading", "§ 3.3.7.4 Financiële ondernemingen met zetel in een niet-aangewezen staat", "§ 3.3.7.4",
   "<paragraaf status=\"goed\"> with a kop and no artikel",
   "The heading is in force and nothing is printed beneath it; served as a heading unit flagged in `caveats`.")


def declared(doc):
    """The (kind, subject) pairs declared for one document."""
    return {(d["kind"], d["subject"]) for d in DEFECTS if d["doc"] == doc}


def defects_of(doc, kind=None):
    return [dict(d) for d in DEFECTS if d["doc"] == doc and (kind is None or d["kind"] == kind)]
