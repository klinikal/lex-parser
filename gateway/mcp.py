"""MCP stdio transport over the gateway verbs.

A transport, not a query layer: every tool returns gateway.verbs's
seven-key envelope unchanged and never raises on its own. ingest is
side-effecting and is registered only when LEX_MCP_ALLOW_INGEST=1.
"""

import os

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from gateway import verbs as gateway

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
            "document, result, error, hint."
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
        Oversized documents return status too_large unless limit=0.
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
    ) -> dict:
        """Full-text search across every cached source at once.

        queries are ORed; query expansion is the caller's job. document
        (references, as get takes them), jurisdiction (name or code such as
        uk, eu) and issuer (eba, esma, fca, jmlsg) narrow the search before
        limit applies; they combine by intersection and result.scope says
        what was searched.
        """
        return gateway.search(
            queries, source=source, limit=limit,
            document=document, jurisdiction=jurisdiction, issuer=issuer,
        )

    @server.tool(annotations=_READ_ONLY, structured_output=False)
    def define(term: str, source: str | None = None) -> dict:
        """Exact glossary lookup — canonical term or any alias. Not fuzzy.

        A source with no glossary (currently FCA) returns status unsupported.
        """
        return gateway.define(term, source=source)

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
