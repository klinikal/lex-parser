"""fetch.py error-path handling, mocked — 401/404/429-with-backoff/500/503
can't be reliably reproduced live, so these are the deliberate synthetic
exception (see tests/test_guards.py's precedent for the same reasoning).
A real 200 case is covered by the fca_network-marked tests instead."""

import io
import json
import urllib.error

import pytest

from sources.fca.fetch import (
    FcaApiError,
    FcaAuthError,
    FcaInvalidRequest,
    FcaNotFound,
    FcaRateLimited,
    FcaServerError,
    post_json,
)


def _http_error(code, reason, body=b"{}", headers=None):
    return urllib.error.HTTPError(
        "https://api.handbook.fca.org.uk/x", code, reason, headers or {}, io.BytesIO(body)
    )


def test_missing_token_raises_auth_error(monkeypatch):
    monkeypatch.delenv("FCA_HANDBOOK_API_TOKEN", raising=False)
    with pytest.raises(FcaAuthError):
        post_json("/get_all_handbook_tree", {})


def test_401_becomes_auth_error(monkeypatch):
    monkeypatch.setenv("FCA_HANDBOOK_API_TOKEN", "bad-token")

    def raise_401(request, timeout):
        raise _http_error(401, "Unauthorized")

    monkeypatch.setattr("urllib.request.urlopen", raise_401)
    with pytest.raises(FcaAuthError):
        post_json("/get_all_handbook_tree", {})


def test_400_becomes_invalid_request(monkeypatch):
    monkeypatch.setenv("FCA_HANDBOOK_API_TOKEN", "token")

    def raise_400(request, timeout):
        raise _http_error(400, "Bad Request", body=b'{"detail":"Invalid chapter_id"}')

    monkeypatch.setattr("urllib.request.urlopen", raise_400)
    with pytest.raises(FcaInvalidRequest):
        post_json("/get_latest_handbook_provisions", {"chapter_id": "cobs99"})


def test_404_becomes_not_found(monkeypatch):
    monkeypatch.setenv("FCA_HANDBOOK_API_TOKEN", "token")

    def raise_404(request, timeout):
        raise _http_error(404, "Not Found")

    monkeypatch.setattr("urllib.request.urlopen", raise_404)
    with pytest.raises(FcaNotFound):
        post_json("/get_latest_handbook_provisions", {"chapter_id": "nope1"})


def test_500_becomes_server_error(monkeypatch):
    monkeypatch.setenv("FCA_HANDBOOK_API_TOKEN", "token")

    def raise_500(request, timeout):
        raise _http_error(500, "Internal Server Error")

    monkeypatch.setattr("urllib.request.urlopen", raise_500)
    with pytest.raises(FcaServerError):
        post_json("/get_all_handbook_tree", {})


def test_429_retries_then_raises_rate_limited(monkeypatch):
    monkeypatch.setenv("FCA_HANDBOOK_API_TOKEN", "token")
    sleeps = []
    monkeypatch.setattr("time.sleep", lambda s: sleeps.append(s))

    def always_429(request, timeout):
        raise _http_error(429, "Too Many Requests", headers={"Retry-After": "2"})

    monkeypatch.setattr("urllib.request.urlopen", always_429)
    with pytest.raises(FcaRateLimited) as exc_info:
        post_json("/get_all_handbook_tree", {}, retries=2)

    assert sleeps == [2.0, 2.0]  # slept once per retry before giving up
    assert exc_info.value.retry_after == 2.0


def test_429_then_success_returns_result(monkeypatch):
    monkeypatch.setenv("FCA_HANDBOOK_API_TOKEN", "token")
    monkeypatch.setattr("time.sleep", lambda s: None)

    calls = {"n": 0}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return json.dumps({"ok": True}).encode()

    def flaky(request, timeout):
        calls["n"] += 1
        if calls["n"] == 1:
            raise _http_error(429, "Too Many Requests", headers={"Retry-After": "1"})
        return FakeResponse()

    monkeypatch.setattr("urllib.request.urlopen", flaky)
    assert post_json("/get_all_handbook_tree", {}) == {"ok": True}


def test_non_json_200_response_raises_typed_error_not_json_decode_error(monkeypatch):
    monkeypatch.setenv("FCA_HANDBOOK_API_TOKEN", "token")

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b"<html>not json</html>"

    monkeypatch.setattr("urllib.request.urlopen", lambda request, timeout: FakeResponse())
    with pytest.raises(FcaApiError):
        post_json("/get_all_handbook_tree", {})
