"""MCP stdio transport over the gateway verbs.

A transport, not a query layer: every tool returns gateway.verbs's
seven-key envelope unchanged and never raises on its own. ingest is
side-effecting and is registered only when LEX_MCP_ALLOW_INGEST=1.
"""

import os

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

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
            "Gateway to primary legal text and regulator guidance: EU "
            "legislation, UK legislation, the FCA Handbook, Swedish law "
            "(statutes and Finansinspektionen regulations) and guidance "
            "from the EBA, ESMA, the FCA and JMLSG. Every tool returns the "
            "same seven-key envelope: status, source, provisions, "
            "document, result, error, hint. "
            "search is broad by default and you choose its reach: give jurisdiction "
            "(one, several, or \"all\"; not needed when document is given), e.g. "
            "jurisdiction=\"uk\" or [\"uk\", \"eu\"]. Narrow further, only if you want to, with "
            "layer (legislation, rules, guidance), issuer (eba, esma, fca, jmlsg) or document "
            "(a reference such as \"gdpr\"). Every provision carries its jurisdiction and layer. "
            "FCA Handbook rules, guidance and evidential provisions are all returned, each "
            "labelled in provision_type; none is filtered out. "
            "Every search answer also counts the whole matched set, not just the page: "
            "result.total, result.capped and result.facets (by layer, jurisdiction, issuer, "
            "and the ten documents with most hits), e.g. facets.layer = {\"guidance\": 292, "
            "\"rules\": 191}; use them to see where the hits are and narrow with layer, "
            "issuer or document. "
            "Each hit also carries heading (the provision's own heading, null if the source gives none) and "
            "within (the divisions it stands in, outermost first, [] if none); result.not_searched lists what "
            "the search was asked to cover but does not hold (FCA Handbook chapters not cached), so an empty "
            "answer is not proof that no rule exists. "
            "search takes mode=\"auto\" to let the cascade choose: a query that is a citation (\"COBS 4.12A.1\") is answered as one, "
            "the provision and what sits beneath it; else the exact phrase; only if nothing holds it, every word in any order; only "
            "if nothing holds those, the prefix match where a source has it. result.answered_by names the leg, result.legs lists "
            "each {name, ran, matched}, and each hit carries match_kind (citation, phrase, all_words or prefix). "
            "Without mode, search is as it always was. "
            "A query made only of common words (the, and, of, to, a, in, or, for, is, with: \"the\", \"of the\") "
            "is not run: status not_run, with result.ignored_terms and result.ignored_queries, and the hint says to add a distinctive "
            "word or quote an exact phrase of two or more words. \"duty of care\" is searched exactly; \"\\\"shall not\\\"\" "
            "(in quotes) is searched as written."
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
    ) -> dict:
        """Cache-only read of a citation. Never fetches.

        A miss returns status not_cached with the ingest call to make.
        Oversized documents return status too_large unless limit=0 (all).
        An act and a provision side by side ("MiCA Article 59", "Article 6
        GDPR") return that provision; a tail the act lacks is not_found, never
        the whole act. An explicit provision wins.
        """
        return gateway.get(
            ref,
            source=source,
            granularity=granularity,
            limit=limit,
            offset=offset,
            provision=provision,
        )

    @server.tool(annotations=_READ_ONLY, structured_output=False)
    def search(
        queries: list[str],
        source: str | list[str] | None = None,
        limit: int = 20,
        document: str | list[str] | None = None,
        jurisdiction: str | list[str] | None = None,
        issuer: str | list[str] | None = None,
        layer: str | list[str] | None = None,
        mode: str | None = None,
    ) -> dict:
        """Full-text search across the cached sources.

        queries are ORed; query expansion is the caller's job. jurisdiction is
        required unless document is given: one name or code (uk, eu, se, nl,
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

        mode="auto" lets the search choose how to read the queries; without it
        search is unchanged. The first leg that matches anything answers: (1) if
        every query is a citation to a provision inside the filters ("COBS
        4.12A.1", "Wft 3:17a", or an act and provision such as "MiCA Article 59"), the provision and what sits beneath it, in
        document order; (2) the queries as exact phrases; (3) only if no phrase
        is held, each query's words all present, in any order; (4) only then the
        prefix match, where a source has it (Dutch). result.answered_by names the
        leg (null if none matched), result.legs lists {name, ran, matched} for
        citation, phrase, all_words, prefix, each hit carries match_kind, and
        total, capped and facets describe the answering leg. Filters apply inside
        every leg: a citation outside them is not answered as one. Example:
        queries=["COBS 4.12A.1"], mode="auto", jurisdiction="uk" gives
        answered_by "citation"; queries=["money client"], mode="auto" gives
        "all_words" where no provision holds the exact phrase.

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
        if document is None and not scoping.as_list(jurisdiction):
            return response(
                "error",
                error="search needs a jurisdiction (or a document): choose one, several, or \"all\" to search "
                      f"everything. Held: {', '.join(scoping.known_jurisdictions())} "
                      f"(codes: {', '.join(scoping.CODES)})",
                hint='for example jurisdiction="uk", jurisdiction=["uk", "eu"] or jurisdiction="all"')
        return gateway.search(
            queries, source=source, limit=limit,
            document=document, jurisdiction=jurisdiction, issuer=issuer, layer=layer, mode=mode,
        )

    @server.tool(annotations=_READ_ONLY, structured_output=False)
    def define(term: str, source: str | None = None, jurisdiction: str | list[str] | None = None,
               document: str | list[str] | None = None) -> dict:
        """Exact glossary lookup — canonical term or any alias. Not fuzzy.

        A source with no glossary (currently FCA) returns status unsupported.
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
    ) -> dict:
        """Does this citation exist, and is this quote genuine?

        Name a provision (id or printed label) or the quote is checked
        against the whole document; result.scope says which ran.
        """
        return gateway.validate(
            citation, quote=quote, source=source, provision=provision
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
