"""MCP stdio transport over the gateway verbs.

A transport, not a query layer: every tool returns gateway.verbs's
seven-key envelope unchanged and never raises on its own. ingest is
side-effecting and is registered only when LEX_MCP_ALLOW_INGEST=1.
"""

import os

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from gateway import defaults
from gateway import scope as scoping
from gateway import verbs as gateway
from gateway.schema import response

_ALLOW_INGEST = "LEX_MCP_ALLOW_INGEST"
_READ_ONLY = ToolAnnotations(readOnlyHint=True)


def create_server():
    """Build a FastMCP server exposing the gateway verbs.

    Reads LEX_MCP_ALLOW_INGEST at construction time. A running server
    does not notice later changes to the variable; start a new process
    (or call create_server() again) after flipping it.
    """
    server = FastMCP(
        "lex",
        instructions=(
            "Gateway to primary legal text and regulator guidance: EU and UK legislation, the FCA Handbook, Swedish law, "
            "and guidance from the EBA, ESMA, the FCA and JMLSG. Every tool returns one envelope: status, source, "
            "provisions, document, result, error, hint. Research path: "
            "(1) DISCOVER which law and guidance apply: catalogue lists the guidance held (reference, title, about, tags) and "
            "the tag vocabulary (instrument = the law it is on, firm_type = who it is for, topic = subject), filterable by any; "
            "or run search with limit=0 and read result.facets (layer, jurisdiction, issuer, topic, firm_type, instrument, top documents). "
            "(2) SEARCH narrowly: search needs jurisdiction (one, several or \"all\"; not when document, topic, firm_type or instrument is given) and narrows, by "
            "intersection, with layer (legislation, rules, guidance), issuer (eba, esma, fca, jmlsg), document, and the guidance tags "
            "topic, firm_type, instrument. Queries are ORed and expansion is yours; mode defaults to \"auto\" over MCP (mode=\"plain\" is the plain search): it forgives (a citation, the exact "
            "phrase, all words, a spelling correction, then a ranked looser match, each labelled). result.total counts the whole match, not the page; result.not_searched lists what is not held, so an empty "
            "answer is not proof that no rule exists. "
            "(3) READ the provision: get by citation or document reference, never rely on a hit's excerpt. A title or abbreviation "
            "(MLR 2017, PSRs, FSMA 2000, UK GDPR; sources lists them) can name more than one cached act (the UK and Irish Data Protection Act 2018): "
            "the status is then ambiguous, with result.candidates and a hint; repeat the call with jurisdiction or source, or the id. Never assume a pick. "
            "(4) CHECK quotes with validate before you cite. "
            "Example, UK e-money institution safeguarding: catalogue(topic=\"safeguarding\", firm_type=\"e-money-institution\") finds "
            "the payments Approach Document and PS25/12; search([\"safeguarding\"], jurisdiction=\"uk\", layer=[\"legislation\", \"guidance\"], topic=\"safeguarding\") "
            "returns the hits; get(\"Electronic Money Regulations 2011 regulation 20\") reads the rule; validate checks the quote. "
            "FCA Handbook hits carry provision_type (rules, guidance, evidential): none is filtered. A query of only common words "
            "(the, of, and) is not run; quote an exact phrase of two or more words. "
            "A search never ends bare: a not_found or not_run answer carries result.reason (a code) and a hint naming the next call. "
            + defaults.TEXT
        ),
        log_level="WARNING",
    )

    @server.tool(annotations=_READ_ONLY, structured_output=False)
    def get(
        ref: str,
        source: str | None = None,
        granularity: str = "provision",
        limit: int | None = None,
        offset: int = 0,
        provision: str | None = None,
        jurisdiction: str | list[str] | None = None,
    ) -> dict:
        """Cache-only read of a citation. Never fetches.

        A miss returns status not_cached with the ingest call to make.
        Oversized documents return status too_large unless limit=0 (all).
        An act and a provision side by side ("MiCA Article 59", "Article 6
        GDPR") return that provision; a tail the act lacks is not_found, never
        the whole act. An explicit provision wins.

        A title or abbreviation can name the act of more than one country
        ("Data Protection Act 2018", "DPA 2018": a UK and an Irish Act; `sources`
        lists the abbreviations held). When more than one cached document
        carries the name the status is ambiguous: nothing is returned,
        result.candidates lists each (id, title, jurisdiction, year) and hint
        says how to choose. Choose with jurisdiction (a name or code: uk, ie, ...)
        or source, or cite by id (ukpga/2018/12). A reference by id is never
        ambiguous.
        """
        return gateway.get(
            ref,
            source=source,
            granularity=granularity,
            limit=limit,
            offset=offset,
            provision=provision,
            jurisdiction=jurisdiction,
        )

    @server.tool(annotations=_READ_ONLY, structured_output=False)
    def search(
        queries: list[str],
        source: str | list[str] | None = None,
        limit: int = defaults.LIMIT,
        document: str | list[str] | None = None,
        jurisdiction: str | list[str] | None = None,
        issuer: str | list[str] | None = None,
        layer: str | list[str] | None = None,
        mode: str | None = "auto",
        instrument: str | list[str] | None = None,
        firm_type: str | list[str] | None = None,
        topic: str | list[str] | None = None,
    ) -> dict:
        """Full-text search across the cached sources.

        queries are ORed; query expansion is the caller's job. jurisdiction is
        required unless document, topic, firm_type or instrument is given: one name or code (uk, eu, se, nl,
        ie, ca, au), a list, or "all" to search everything. layer
        (legislation, rules, guidance), issuer (eba, esma, fca, jmlsg) and
        document (references, as get takes them) are optional; all narrow
        before limit, combine by intersection, and result.scope says what was
        searched. Examples: jurisdiction="uk", layer="rules";
        jurisdiction="all", layer="guidance", issuer="eba";
        document="gdpr". FCA Handbook hits carry provision_type (Rules,
        Guidance, Evidential Provisions): all are returned, none filtered.

        limit=0 lists no hits and still answers ok with total and facets when
        anything matches (how many, and where). document also takes an FCA
        chapter (cass13, COBS 4); an uncached one is not_cached.

        The answer counts the whole matched set, whatever limit is:
        result.total, result.capped (true only if an internal cap cut the
        count, then facets is null) and result.facets: layer, jurisdiction and
        issuer (value -> count) and documents (the ten with most hits).
        Example: facets.layer = {"guidance": 292, "rules": 191,
        "legislation": 55} says narrow with layer="rules".

        Over MCP the default is mode="auto" (the verb and CLI default is the plain search, unchanged since 1.3.0);
        pass mode="plain" for the plain search. mode="auto" lets the search choose how to read the queries. The first leg that matches anything answers: (1) if
        every query is a citation to a provision inside the filters ("COBS
        4.12A.1", "Wft 3:17a", or an act and provision such as "MiCA Article 59"), the provision and what sits beneath it, in
        document order; (2) the queries as exact phrases; (3) only if no phrase
        is held, each query's words all present, in any order; (4) only then the
        prefix match, where a source has it (Dutch). result.answered_by names the
        leg (null if none matched), result.legs lists {name, ran, matched} for
        citation, phrase, all_words, prefix, embedded, corrected, any_words, each hit carries match_kind, and
        total, capped and facets describe the answering leg. Filters apply inside
        every leg: a citation outside them is not answered as one. Example:
        queries=["COBS 4.12A.1"], mode="auto", jurisdiction="uk" gives
        answered_by "citation"; queries=["money client"], mode="auto" gives
        "all_words" where no provision holds the exact phrase. A citation or document
        named by a title or abbreviation ("MLR 2017 regulation 28") resolves; a name
        more than one cached document carries answers status ambiguous with
        result.candidates (jurisdiction or source choose). A query that cites a
        provision whose act is not recognised says so in result.legs[0].unplaced and
        the hint. document takes a title or abbreviation too, with the same ambiguous answer.

        Auto forgives, and says so. After prefix: (5) embedded: a citation written inside a longer question ("is MiCA
        Article 143 in force") answers as that citation (result.cited_within); (6) corrected: a word held nowhere
        is read as the nearest held word (result.corrections lists each); (7) any_words: provisions holding at least
        two of the rarer words, ranked best first (result.matched_on lists the words), within the act the question
        names if it names one (result.named_documents). The last three are looser than asked: the hint says so.
        A double-quoted phrase inside a query is searched as that phrase. result.unmatched_terms lists words held nowhere.

        Nothing found is never bare. status not_found or not_run carries result.reason, one of only_common_words,
        filtered_out (the filters excluded matches that exist: result.unfiltered), not_held, provision_not_found,
        no_act_named, one_distinctive_word, no_token_match, and a hint with the next call. Defaults: gateway/README.md "Search defaults".

        A query made only of common words (the, and, of, to, a, in, or, for, is, with) is not run.
        status is then not_run, result.ignored_terms and result.ignored_queries
        name what was left out, and hint says what to do. Examples: queries=["the"] is refused (add a
        distinctive word); ["duty of care"] is searched exactly; ["\"shall not\""] (quoted, two or more
        words) is always searched as written. In a list, a usable query runs and the other is listed in
        result.ignored_queries; in mode="auto" the all-words leg leaves common words out and lists them.

        Each hit carries heading (the provision's own heading, null where the
        source gives none) and within (labels of the divisions it stands in,
        outermost first, [] where none), e.g. heading "Wholesale client money",
        within ["Chapter 7", "Part 7.8", "Division 2"]. result.not_searched is a
        list of {source, document_id, reason, detail} for what the search was
        asked to cover but does not hold: "reason": "not_cached" for the FCA
        Handbook (only some chapters are cached). Not the same as
        result.skipped (documents held but unreadable); an empty list means no
        known gap. An empty answer is not proof that no rule exists.
        """
        if document is None and not scoping.as_list(jurisdiction) and not (instrument or firm_type or topic):
            return response(
                "error",
                error="search needs a jurisdiction (or a document, topic, firm_type or instrument): choose one, several, or \"all\" to search "
                      f"everything. Held: {', '.join(scoping.known_jurisdictions())} "
                      f"(codes: {', '.join(scoping.CODES)})",
                hint='for example jurisdiction="uk", jurisdiction=["uk", "eu"] or jurisdiction="all"')
        return gateway.search(
            queries, source=source, limit=limit,
            document=document, jurisdiction=jurisdiction, issuer=issuer, layer=layer, mode=mode,
            instrument=instrument, firm_type=firm_type, topic=topic,
        )

    @server.tool(annotations=_READ_ONLY, structured_output=False)
    def catalogue(
        instrument: str | list[str] | None = None,
        firm_type: str | list[str] | None = None,
        topic: str | list[str] | None = None,
    ) -> dict:
        """What regulator guidance is held, and what each document is about.

        Lists every cached guidance document (EBA, ESMA, FCA, JMLSG) with
        reference, title, issuer, a one-line about and its tags, and returns
        the tag vocabulary in result.vocabulary: instruments (the laws the
        guidance is on), firm_types (who it is for) and topics (subject areas).
        Filter by any facet: topic="safeguarding", firm_type="e-money-institution".
        Then get a document by its reference, or pass the same tags to search.
        """
        return gateway.catalogue(instrument=instrument, firm_type=firm_type, topic=topic)

    @server.tool(annotations=_READ_ONLY, structured_output=False)
    def define(term: str, source: str | None = None, jurisdiction: str | list[str] | None = None,
               document: str | list[str] | None = None) -> dict:
        """Glossary lookup: the exact term or any alias; failing that, a forgiving read.

        An exact term always wins. Otherwise hyphen, space and case variants (e-money, emoney), short and
        long forms (EMI = electronic money institution; pairs in common/term_abbreviations.json) and a small
        typo (emonye) are found, and result.matched says which reading answered (reason, what was asked, what
        it matched). Several plausible terms are status ambiguous with result.candidates, never a pick. No
        match is not_found with result.reason no_term_match, result.nearest and a hint. A source with no
        glossary returns status unsupported.
        jurisdiction and document accept one value or a list, intersect with source,
        and follow search's naming rules. Distinct definition sites are all returned;
        duplicate cache identities for the same EU act/version are shown only once.
        """
        return gateway.define(term, source=source, jurisdiction=jurisdiction, document=document)

    @server.tool(annotations=_READ_ONLY, structured_output=False)
    def validate(
        citation: str,
        quote: str | None = None,
        source: str | None = None,
        provision: str | None = None,
        jurisdiction: str | list[str] | None = None,
    ) -> dict:
        """Does this citation exist, and is this quote genuine?

        Name a provision (id or printed label) or the quote is checked
        against the whole document; result.scope says which ran. A name that
        more than one cached document carries ("Data Protection Act 2018") is
        status ambiguous, with result.candidates: a quote is never checked
        against a document you did not choose. jurisdiction or source choose.
        """
        return gateway.validate(
            citation, quote=quote, source=source, provision=provision, jurisdiction=jurisdiction
        )

    if os.environ.get(_ALLOW_INGEST) == "1":

        @server.tool(structured_output=False)
        def ingest(
            ref: str,
            source: str | None = None,
            force: bool = False,
        ) -> dict:
            """Fetch, parse and cache. The only verb with side effects.

            Touches the network, may drive a browser, writes under output/.
            Exposed only when LEX_MCP_ALLOW_INGEST=1.
            """
            return gateway.ingest(ref, source=source, force=force)

    return server


if __name__ == "__main__":
    create_server().run(transport="stdio")
