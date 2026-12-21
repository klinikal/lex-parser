"""MCP stdio transport — handshake, ingest gate, envelope pass-through."""

import asyncio
import json

from mcp.shared.memory import create_connected_server_and_client_session

from gateway import verbs as gateway
from gateway.mcp import create_server

READ_ONLY = {"get", "search", "catalogue", "define", "validate"}

# Refs that resolve to an envelope without touching the network or cache.
_MISS = "what is the meaning of life"


def _names(server):
    async def run():
        async with create_connected_server_and_client_session(server) as session:
            listed = await session.list_tools()
            return {tool.name for tool in listed.tools}

    return asyncio.run(run())


def _payloads(server, calls):
    """calls: list of (tool_name, arguments, expected_envelope)."""

    async def run():
        async with create_connected_server_and_client_session(server) as session:
            out = []
            for name, arguments, expected in calls:
                result = await session.call_tool(name, arguments)
                assert result.isError is False, (name, result)
                payload = json.loads(result.content[0].text)
                out.append((name, payload, expected))
            return out

    return asyncio.run(run())


def test_tools_list_handshake_is_the_read_only_tools_by_default(monkeypatch):
    monkeypatch.delenv("LEX_MCP_ALLOW_INGEST", raising=False)
    assert _names(create_server()) == READ_ONLY


def test_ingest_is_absent_when_the_env_var_is_not_exactly_one(monkeypatch):
    monkeypatch.setenv("LEX_MCP_ALLOW_INGEST", "0")
    assert _names(create_server()) == READ_ONLY


def test_tools_list_includes_ingest_when_allow_ingest_is_one(monkeypatch):
    monkeypatch.setenv("LEX_MCP_ALLOW_INGEST", "1")
    assert _names(create_server()) == READ_ONLY | {"ingest"}


def test_each_read_only_tool_returns_the_gateway_envelope_byte_for_byte(
    monkeypatch,
):
    monkeypatch.delenv("LEX_MCP_ALLOW_INGEST", raising=False)
    calls = [
        ("get", {"ref": _MISS}, gateway.get(_MISS)),
        ("get", {"ref": _MISS, "source": "sweden"}, gateway.get(_MISS, source="sweden")),
        ("search", {"queries": ["zzzz-not-a-term"], "source": "fca", "jurisdiction": "all", "mode": "default"},
         gateway.search(["zzzz-not-a-term"], source="fca")),
        (
            "search",
            {"queries": ["a", "b"], "source": "eu", "limit": 3, "jurisdiction": "all", "mode": "default"},
            gateway.search(["a", "b"], source="eu", limit=3),
        ),
        ("define", {"term": "zzzz-not-a-term", "source": "eu"}, gateway.define("zzzz-not-a-term", source="eu")),
        ("define", {"term": "client", "source": "fca"}, gateway.define("client", source="fca")),
        ("validate", {"citation": _MISS}, gateway.validate(_MISS)),
        (
            "validate",
            {"citation": _MISS, "quote": "nope", "provision": "006.001"},
            gateway.validate(_MISS, quote="nope", provision="006.001"),
        ),
    ]
    for name, payload, expected in _payloads(create_server(), calls):
        assert payload == expected, name


def test_ingest_returns_the_gateway_envelope_byte_for_byte(monkeypatch):
    monkeypatch.setenv("LEX_MCP_ALLOW_INGEST", "1")
    calls = [
        ("ingest", {"ref": _MISS}, gateway.ingest(_MISS)),
        (
            "ingest",
            {"ref": _MISS, "force": True},
            gateway.ingest(_MISS, force=True),
        ),
    ]
    for name, payload, expected in _payloads(create_server(), calls):
        assert payload == expected, name


def test_partial_envelope_passes_through_unchanged_and_is_not_an_mcp_error(monkeypatch):
    from gateway.schema import provision

    class Partial:
        NAME = "partial"
        CAPABILITIES = {"search", "define"}
        LAYERS = ("legislation",)

        @staticmethod
        def documents():
            return ["bad", "good"]

        @staticmethod
        def provisions(document_id):
            if document_id == "bad":
                raise OSError("broken document")
            return [provision("partial", "good", "1", "Article 1", "matching text")]

    monkeypatch.delenv("LEX_MCP_ALLOW_INGEST", raising=False)
    monkeypatch.setattr(gateway.registry, "ADAPTERS", {"partial": Partial})
    expected = gateway.search(["matching"])
    assert expected["status"] == "partial"
    # _payloads asserts isError is False for every call.
    [(_, payload, _)] = _payloads(create_server(), [("search", {"queries": ["matching"], "jurisdiction": "all", "mode": "default"}, expected)])
    assert payload == expected
    assert [hit["document_id"] for hit in payload["provisions"]] == ["good"]
    assert payload["result"]["skipped"]


def test_mcp_search_needs_a_jurisdiction_unless_a_document_is_given():
    """The agent-facing tool makes the reach a choice; the verb and CLI keep their broad default (#78)."""
    [(_, refused, _)] = _payloads(create_server(), [("search", {"queries": ["x"]}, None)])
    assert refused["status"] == "error" and '"all"' in refused["error"] and "United Kingdom" in refused["error"]


def test_the_search_defaults_are_quoted_by_the_mcp_instructions_and_the_readme():
    """The defaults are written once (gateway/defaults.py); the MCP help and the README must carry that text, not a copy that drifted (#93)."""
    from pathlib import Path
    from gateway import defaults
    assert defaults.TEXT in create_server().instructions
    readme = (Path(__file__).resolve().parent.parent / "gateway" / "README.md").read_text(encoding="utf-8")
    assert f"<!-- defaults:start -->\n{defaults.TEXT}\n<!-- defaults:end -->" in readme


def test_mcp_search_defaults_to_auto_and_default_opts_out():
    [(_, auto, _), (_, plain, _)] = _payloads(create_server(), [
        ("search", {"queries": ["safeguarding"], "jurisdiction": "all", "limit": 1}, None),
        ("search", {"queries": ["safeguarding"], "jurisdiction": "all", "limit": 1, "mode": "default"}, None)])
    assert "answered_by" in auto["result"] and "answered_by" not in plain["result"]
