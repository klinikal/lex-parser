"""EU (EUR-Lex) defined-terms glossary extraction.

Finds a regulation's own Definitions article and parses its `'term' means...`
entries into a `list[Definition]`. Usage tagging (matching those terms
against body text elsewhere in the document, stemming, offsets-vs-citation-id
storage) is jurisdiction-neutral and lives in `common/tagging.py`, shared with
sources.uk — see that module's docstring for the tagging design.
"""

import re

from common.schema import Definition

# Matches the start of a definitions-article point's text: one or two quoted
# terms (joined by "or" for alias pairs, e.g. "'DLT' or 'distributed ledger
# technology' means..."), optionally followed by a parenthetical alias
# ("'waste electrical and electronic equipment' ('WEEE') means..." — found
# via the generic-invariants test suite on MiCA secondary legislation, 2026;
# the alias is sometimes quoted, sometimes bare, e.g. "(STOR)"), then an
# optional qualifier clause ("'consent' OF THE DATA SUBJECT means...", or one
# set off by a comma: "'SMEs' FOR THE PURPOSES OF THIS DIRECTIVE, means...",
# "'relevant person' IN RELATION TO AN INVESTMENT FIRM, means..."), then
# either "means" (or "includes": "'family members' includes the following:"),
# or, for a term that's itself grammatically plural, "are means of"
# ("'electronic means' are means of electronic equipment...").
# Verified against MiCA/DORA/GDPR (142/142 matched, 0 false positives outside
# the Definitions article) plus all 37 MiCA secondary-legislation instruments.
_DEF_RE = re.compile(
    r"^(?P<terms>[‘'\"][^’'\"]+[’'\"](?:\s+or\s+[‘'\"][^’'\"]+[’'\"])?)"
    r"(?:\s*\((?P<alias>[‘'\"]?[^)]+?[’'\"]?)\))?"
    r"(?:\s+(?:of|for|in)\s+[^,]+)?,?"
    r"\s+(?:means\b|includes\b|are\s+means\s+of\b)"
)
_TERM_RE = re.compile(r"[‘'\"]([^’'\"]+)[’'\"]")


def find_definitions_article(articles, lead_text=None):
    """The Definitions article isn't a fixed number across regulations
    (MiCA/DORA use Art 3, GDPR uses Art 4) — found by title, not assumed.

    Returns None if there isn't one at all — legitimate for secondary
    legislation (delegated/implementing regulations), which define no terms
    of their own and inherit definitions from the parent regulation instead.
    More than one match is still an error: that's genuinely ambiguous, not
    a known document shape.

    A consolidated text prints no article titles at all, so there the
    Definitions article is found by its lead sentence instead: pass
    `lead_text` (a regex) to match the first paragraph's text.
    """
    if lead_text is not None:
        pattern = re.compile(lead_text, re.IGNORECASE)
        matches = [a for a in articles if a.paragraphs and pattern.search(a.paragraphs[0].text)]
        if len(matches) > 1:
            raise ValueError(f"expected at most 1 definitions article, found {len(matches)}")
        return matches[0] if matches else None
    matches = [a for a in articles if a.title.strip().lower() == "definitions"]
    if len(matches) > 1:
        raise ValueError(f"expected at most 1 'Definitions' article, found {len(matches)}")
    return matches[0] if matches else None


def extract_definitions(articles, lead_text=None):
    """Scan the regulation's own Definitions article for '<term> means...'
    entries. Returns a Definition per entry (with any 'or'-joined alias terms
    folded in as aliases of the same entry).

    Returns an empty list for a document with no Definitions article at all
    (see find_definitions_article) — not an error, just a document that
    defines no terms of its own.

    The definitions list isn't always the article's only paragraph — MiCA's
    Art 3 has a second paragraph (a delegated-acts clause, zero points)
    after the definitions list. Found by checking real structure rather than
    assuming: only the paragraph(s) that actually have points can be a
    definitions list; if more than one does, that's a genuinely new shape
    worth investigating, not silently merging — raise instead of guessing.
    """
    art = find_definitions_article(articles, lead_text)
    if art is None:
        return []
    list_paragraphs = [p for p in art.paragraphs if p.points]
    if len(list_paragraphs) != 1:
        raise ValueError(
            f"Definitions article {art.id}: expected exactly 1 paragraph "
            f"containing the definitions list, found {len(list_paragraphs)}"
        )
    definitions = []
    for pt in list_paragraphs[0].points:
        m = _DEF_RE.match(pt.text)
        if not m:
            raise ValueError(
                f"Definitions article {art.id}, point {pt.id}: text doesn't match "
                f"the definition pattern — {pt.text[:80]!r}"
            )
        terms = _TERM_RE.findall(m.group("terms"))
        alias = m.group("alias")
        if alias:
            alias = alias.strip("‘’\"'")
            if alias and alias not in terms:
                terms.append(alias)
        definitions.append(
            Definition(term=terms[0], aliases=terms[1:], text=pt.text, citation_id=pt.id)
        )
    return definitions


# Re-exported so existing callers and tests keep working after the move to
# common/tagging.py. New code should import from common.tagging directly.
from common.tagging import tag_usages  # noqa: E402,F401
