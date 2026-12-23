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


def test_a_read_fault_aborts_the_citation_leg_of_search(mica, monkeypatch):
    _unreadable(monkeypatch)
    result = verbs.search(["MiCA Article 59"], source="eu", mode="auto")
    assert result["status"] == "error"
    assert "OSError" in result["error"]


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
    result = verbs.get("MiCA")
    assert result["status"] == "error"
    assert "KeyError" in result["error"]
    assert set(result) == ENVELOPE_KEYS


@pytest.mark.parametrize("kwargs", [{"limit": -1}, {"limit": 2, "offset": -5}])
def test_negative_paging_is_an_error_not_a_partial_answer(kwargs):
    result = verbs.get("MiCA", source="eu", **kwargs)
    assert result["status"] == "error"
    assert "0 or more" in result["error"]


def test_negative_search_limit_is_an_error():
    assert verbs.search(["safeguarding"], limit=-1)["status"] == "error"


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
