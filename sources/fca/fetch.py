"""Low-level HTTP client for the FCA Handbook API.

Deliberately plain urllib, no third-party HTTP client — same discipline
as sources/uk/fetch.py. One real wrinkle this API has that legislation.gov.uk
doesn't: Cloudflare returns a disguised 403 (body `error code: 1010`) to
bare urllib requests because of its default User-Agent string. A normal
UA (curl's) clears it — confirmed 2026-09-08. If you find yourself getting
403s with a body that isn't `{"detail": "..."}`, re-read this.
"""

import json
import os
import time
import urllib.error
import urllib.request

import common.paths  # noqa: F401  (imported for its .env side effect)

BASE_URL = "https://api.handbook.fca.org.uk"
_TIMEOUT = 30
_USER_AGENT = "curl/8.7.1"  # Cloudflare blocks urllib's default UA (error 1010)


class FcaApiError(Exception):
    """Base class for FCA Handbook API errors."""


class FcaAuthError(FcaApiError):
    """401 — missing or invalid token."""


class FcaInvalidRequest(FcaApiError):
    """400 — invalid request (includes an unknown/malformed chapter_id;
    the API uses 400 for this, not 404 — see README.md's Known API
    quirks)."""


class FcaNotFound(FcaApiError):
    """404 — no data for the given chapter/date."""


class FcaRateLimited(FcaApiError):
    """429 — rate limit exceeded."""

    def __init__(self, message, retry_after: float):
        super().__init__(message)
        self.retry_after = retry_after


class FcaServerError(FcaApiError):
    """500/503 — server-side failure."""


def _token() -> str:
    token = os.environ.get("FCA_HANDBOOK_API_TOKEN")
    if not token:
        raise FcaAuthError(
            "FCA_HANDBOOK_API_TOKEN not set — copy .env.example to .env and add it"
        )
    return token


def post_json(path: str, body: dict, retries: int = 3) -> dict:
    """POST to one FCA Handbook API endpoint, return the parsed JSON body.

    Retries once (by default up to `retries` times) on 429, sleeping for
    the server's own Retry-After header — the single choke point both
    sources.fca.lookup and sources.fca.crawl go through, so every caller
    gets rate-limit handling for free.
    """
    request = urllib.request.Request(
        BASE_URL + path,
        data=json.dumps(body).encode(),
        headers={
            "Authorization": f"Bearer {_token()}",
            "Content-Type": "application/json",
            "User-Agent": _USER_AGENT,
        },
        method="POST",
    )
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(request, timeout=_TIMEOUT) as response:
                raw = response.read()
                try:
                    return json.loads(raw)
                except json.JSONDecodeError as error:
                    raise FcaApiError(
                        f"{path}: response was not valid JSON ({len(raw)} bytes)"
                    ) from error
        except urllib.error.HTTPError as error:
            payload = error.read().decode(errors="replace")
            if error.code == 400:
                raise FcaInvalidRequest(f"{path}: {payload}") from error
            if error.code == 401:
                raise FcaAuthError(f"{path}: invalid or expired token") from error
            if error.code == 404:
                raise FcaNotFound(f"{path}: {payload}") from error
            if error.code == 429:
                retry_after = float(error.headers.get("Retry-After", 1))
                if attempt < retries:
                    time.sleep(retry_after)
                    continue
                raise FcaRateLimited(f"{path}: rate limited", retry_after) from error
            if error.code in (500, 503):
                raise FcaServerError(f"{path}: HTTP {error.code}: {payload}") from error
            raise FcaApiError(f"{path}: HTTP {error.code}: {payload}") from error
        except urllib.error.URLError as error:
            raise FcaApiError(f"{path}: could not be reached: {error.reason}") from error
    raise FcaApiError(f"{path}: exhausted retries")
