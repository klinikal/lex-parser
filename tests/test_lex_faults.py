"""Read faults, bad input and paging errors are errors, never a false absence, a raise or a partial answer."""

import pytest

from gateway import names, registry, verbs

ENVELOPE_KEYS = {"status", "source", "provisions", "document", "result", "error", "hint"}


@pytest.fixture
def mica():
    if verbs.get("MiCA Article 59", source="eu")["status"] != "ok":
        pytest.skip("MiCA is not cached")


def _unreadable(monkeypatch):
    from gateway.adapters import eu

    def boom(_document_id):
        raise OSError("disk read failed")

    monkeypatch.setattr(eu, "provisions", boom)
    monkeypatch.setenv("LEX_INDEX", "off")


@pytest.mark.parametrize("verb", ["get", "validate"])
def test_a_read_fault_is_an_error_not_not_found(mica, monkeypatch, verb):
    _unreadable(monkeypatch)
    result = getattr(verbs, verb)("MiCA Article 59", source="eu")
    assert result["status"] == "error"
    assert "OSError: disk read failed" in result["error"]


def test_a_read_fault_in_the_citation_leg_leaves_the_text_legs(mica, monkeypatch):
    _unreadable(monkeypatch)
    result = verbs.search(["MiCA Article 59", "safeguarding"], source="eu", mode="auto")
    assert result["status"] in ("partial", "error")
    assert any("OSError" in entry["error"] for entry in result["result"]["skipped"])
    legs = {leg["name"]: leg for leg in result["result"]["legs"]}
    assert not legs["citation"]["matched"] and legs["phrase"]["ran"]


def test_a_read_fault_on_one_candidate_does_not_hide_a_healthy_one(monkeypatch):
    from gateway.adapters import eu

    monkeypatch.setattr(verbs, "_act_and_provision", lambda *a, **k: iter([(eu, "bad", "Article 1"), (eu, "good", "Article 1")]))
    monkeypatch.setattr(verbs, "_in_scope", lambda *a: True)
    monkeypatch.setattr(verbs.registry, "detect", lambda *a: None)

    def cited(adapter, document_id, wanted):
        if document_id == "bad":
            raise verbs._ReadFault(adapter, document_id, OSError("x"))
        return [{"id": "1"}]

    monkeypatch.setattr(verbs, "_cited_units", cited)
    assert verbs._resolve_citation("a b 1", None, None) == [{"id": "1"}]


@pytest.mark.parametrize("call", [
    lambda: verbs.get(None),
    lambda: verbs.get(123),
    lambda: verbs.define(None),
    lambda: verbs.validate(None),
    lambda: verbs.validate("MiCA", quote=5),
    lambda: verbs.search([None]),
    lambda: verbs.search(7),
    lambda: verbs.search(["mica"], limit="3"),
])
def test_bad_input_is_an_error_envelope(call):
    result = call()
    assert set(result) == ENVELOPE_KEYS
    assert result["status"] == "error"


def test_an_escaped_exception_becomes_an_error_envelope(monkeypatch):
    def boom(*_args, **_kwargs):
        raise KeyError("status")

    monkeypatch.setattr(verbs, "_jurisdictions", boom)
    result = verbs.get("MiCA", source="eu")
    assert result["status"] == "error"
    assert result["source"] == "eu"
    assert "KeyError" in result["error"]
    assert set(result) == ENVELOPE_KEYS


@pytest.mark.parametrize("verb,name,value", [
    (verb, "limit", value) for verb in ("get", "search") for value in (-1, "3", 1.5, True)
] + [("get", "offset", -5)])
def test_bad_paging_is_an_error_not_a_partial_answer(verb, name, value):
    call = (lambda **kw: verbs.get("MiCA", source="eu", **kw)) if verb == "get" else (lambda **kw: verbs.search(["safeguarding"], source="eu", **kw))
    result = call(**{name: value})
    assert result["status"] == "error"
    assert result["source"] == "eu"


def test_limit_none_is_the_default_for_get_only_and_zero_is_valid():
    assert verbs.search(["safeguarding"], limit=None)["status"] == "error"
    assert verbs.search(["safeguarding"], limit=0)["status"] in ("ok", "not_found")
    assert verbs.get("MiCA", source="eu", limit=None)["status"] in ("ok", "too_large")


def test_detect_honours_sources(monkeypatch):
    asked = []

    class Adapter:
        def __init__(self, name):
            self.name = name

        def resolve(self, ref):
            asked.append(self.name)

    monkeypatch.setattr(registry, "ADAPTERS", {"a": Adapter("a"), "b": Adapter("b")})
    monkeypatch.setattr(registry, "resolve_named", lambda *args: None)
    assert registry.detect("anything", {"b"}) is None
    assert asked == ["b"]


def test_the_name_table_is_read_once_per_call(monkeypatch):
    reads = []
    real = names._read_recorded_titles
    monkeypatch.setattr(names, "_read_recorded_titles", lambda: reads.append(1) or real())
    with names.frozen():
        names.named("MiCA")
        names.known_keys()
        with names.frozen():
            names.named("GDPR")
    assert len(reads) == 1
    names.named("MiCA")
    assert len(reads) == 2  # outside a call nothing is kept: a changed cache is seen at once
