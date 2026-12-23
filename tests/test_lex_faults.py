"""Read faults, bad input and paging errors are errors, never a false absence, a raise or a partial answer."""

import pytest

from gateway import names, registry, verbs

ENVELOPE_KEYS = {"status", "source", "provisions", "document", "result", "error", "hint"}


@pytest.fixture
def stub_act(monkeypatch):
    """One tiny act, "Stub Act" (`stub/1`, Articles 1 and 2), served by the EU adapter, and no other source: no fetched data."""
    from gateway.adapters import eu

    units = [eu.provision("eu", "stub/1", f"00{n}.000", f"Article {n}", f"Article {n} governs the safeguarding of client funds.", None)
             for n in (1, 2)]
    state = {"error": None}

    def provisions(document_id):
        if state["error"]:
            raise state["error"]
        return [dict(u) for u in units] if document_id == "stub/1" else None

    monkeypatch.setattr(registry, "ADAPTERS", {"eu": eu})
    monkeypatch.setattr(eu, "documents", lambda: ["stub/1"])
    monkeypatch.setattr(eu, "cache_paths", lambda: {})
    monkeypatch.setattr(eu, "cache_files", lambda: [])
    monkeypatch.setattr(eu, "resolve", lambda ref: ("stub/1", None) if ref.strip().lower() == "stub act" else None)
    monkeypatch.setattr(eu, "provisions", provisions)
    monkeypatch.setenv("LEX_INDEX", "off")
    return state


def _unreadable(stub_act):
    stub_act["error"] = OSError("disk read failed")


@pytest.mark.parametrize("verb", ["get", "validate"])
def test_a_read_fault_is_an_error_not_not_found(stub_act, verb):
    assert getattr(verbs, verb)("Stub Act Article 1", source="eu")["status"] == "ok"
    _unreadable(stub_act)
    result = getattr(verbs, verb)("Stub Act Article 1", source="eu")
    assert result["status"] == "error"
    assert "OSError: disk read failed" in result["error"]


def test_a_read_fault_in_the_citation_leg_leaves_the_text_legs(stub_act):
    _unreadable(stub_act)
    result = verbs.search(["Stub Act Article 1", "safeguarding"], source="eu", mode="auto")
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
    lambda: verbs.validate("Stub Act", quote=5),
    lambda: verbs.search([None]),
    lambda: verbs.search(7),
    lambda: verbs.search(["stub"], limit="3"),
])
def test_bad_input_is_an_error_envelope(call):
    result = call()
    assert set(result) == ENVELOPE_KEYS
    assert result["status"] == "error"


def test_an_escaped_exception_becomes_an_error_envelope(stub_act, monkeypatch):
    def boom(*_args, **_kwargs):
        raise KeyError("status")

    monkeypatch.setattr(verbs, "_jurisdictions", boom)
    result = verbs.get("Stub Act", source="eu")
    assert result["status"] == "error"
    assert result["source"] == "eu"
    assert "KeyError" in result["error"]
    assert set(result) == ENVELOPE_KEYS


@pytest.mark.parametrize("verb,name,value", [
    (verb, "limit", value) for verb in ("get", "search") for value in (-1, "3", 1.5, True)
] + [("get", "offset", -5)])
def test_bad_paging_is_an_error_not_a_partial_answer(stub_act, verb, name, value):
    call = (lambda **kw: verbs.get("Stub Act", source="eu", **kw)) if verb == "get" else (lambda **kw: verbs.search(["safeguarding"], source="eu", **kw))
    result = call(**{name: value})
    assert result["status"] == "error"
    assert result["source"] == "eu"


def test_limit_none_is_the_default_for_get_only_and_zero_is_valid(stub_act):
    assert verbs.search(["safeguarding"], limit=None)["status"] == "error"
    assert verbs.search(["safeguarding"], limit=0)["status"] == "ok"
    assert verbs.get("Stub Act", source="eu", limit=None)["status"] == "ok"
    assert verbs.get("Stub Act", source="eu", limit=0)["result"]["returned"] == 2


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


def test_the_name_table_is_read_once_per_call(stub_act, monkeypatch):
    reads = []
    real = names._read_recorded_titles
    monkeypatch.setattr(names, "_read_recorded_titles", lambda: reads.append(1) or real())
    with names.frozen():
        names.named("Stub Act")
        names.known_keys()
        with names.frozen():
            names.named("Other Act")
    assert len(reads) == 1
    names.named("Stub Act")
    assert len(reads) == 2  # outside a call nothing is kept: a changed cache is seen at once
