"""The lex CLI — JSON on stdout, exit 0 on ok, 2 on partial, 1 otherwise."""

import json

import pytest

from conftest import require_output_json
from gateway import cli

ENVELOPE_KEYS = {"status", "source", "provisions", "document", "result", "error", "hint"}


def _run(capsys, argv):
    code = cli.main(argv)
    return code, json.loads(capsys.readouterr().out)


@pytest.mark.parametrize(
    "argv,check",
    [
        (["get", "mica", "--limit", "5"], lambda p: len(p["provisions"]) == 5),
        (["get", "mica", "--limit", "0"], lambda p: len(p["provisions"]) > 1000),
        (["get", "mica", "--granularity", "document", "--limit", "0"], lambda p: p["document"] is not None),
        (["search", "crypto-asset", "white paper", "--source", "eu", "--limit", "3"], lambda p: len(p["provisions"]) <= 3),
        (["define", "crypto-asset"], lambda p: p["result"]["definitions"]),
        (
            ["validate", "mica", "--quote", "no such text anywhere at all"],
            lambda p: p["result"]["quote_found"] is False,
        ),
    ],
    ids=["get-limit", "get-unlimited", "get-document", "search-multi", "define", "validate-quote"],
)
def test_success_prints_a_full_envelope_and_exits_zero(capsys, argv, check):
    require_output_json("mica")
    code, payload = _run(capsys, argv)
    assert code == 0
    assert set(payload) == ENVELOPE_KEYS
    assert check(payload)


def test_sources_subcommand_exits_zero(capsys):
    code, payload = _run(capsys, ["sources"])
    assert code == 0
    assert "eu" in payload["result"]["sources"]


def test_oversized_get_is_gated_with_a_non_zero_exit(capsys):
    # The gate must be visible to a shell caller, not just a Python one.
    require_output_json("mica")
    code, payload = _run(capsys, ["get", "mica"])
    assert code != 0
    assert payload["status"] == "too_large"
    assert "limit=0" in payload["hint"]


def test_failure_still_prints_json_but_exits_non_zero(capsys):
    code, payload = _run(capsys, ["get", "what is the meaning of life"])
    assert code != 0
    assert payload["status"] == "not_found"
    assert payload["error"]


def test_unsupported_verb_for_a_source_exits_non_zero(capsys):
    code, payload = _run(capsys, ["define", "client", "--source", "fca"])
    assert payload["status"] == "unsupported"
    assert code != 0


def _install_partial_adapters(monkeypatch):
    """One readable and one unreadable document: search hits + skipped."""
    from gateway import verbs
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

    monkeypatch.setattr(verbs.registry, "ADAPTERS", {"partial": Partial})


def test_partial_search_exits_two_warns_on_stderr_and_keeps_full_json(capsys, monkeypatch):
    _install_partial_adapters(monkeypatch)
    code = cli.main(["search", "matching"])
    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert code == 2
    assert payload["status"] == "partial"
    assert set(payload) == ENVELOPE_KEYS
    assert [hit["document_id"] for hit in payload["provisions"]] == ["good"]
    assert payload["result"]["skipped"][0]["document_id"] == "bad"
    assert payload["error"]
    assert captured.err.strip() == "partial: 1 document(s) not read, see result.skipped"
