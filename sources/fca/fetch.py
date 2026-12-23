"""Low-level HTTP client for the FCA Handbook API.

Deliberately plain urllib, no third-party HTTP client — same discipline
as sources/uk/fetch.py. One real wrinkle this API has that legislation.gov.uk
doesn't: Cloudflare returns a disguised 403 (body `error code: 1010`) to
bare urllib requests because of its default User-Agent string. A normal
UA (curl's) clears it — confirmed 2026-09-08. If you find yourself getting
403s with a body that isn't `{"detail": "..."}`, re-read this.
"""

import email.utils
import http.client
import json
import os
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

import common.paths  # noqa: F401  (imported for its .env side effect)

BASE_URL = "https://api.handbook.fca.org.uk"
_TIMEOUT = 30
_USER_AGENT = "curl/8.7.1"  # Cloudflare blocks urllib's default UA (error 1010)
_MAX_WAIT = 120.0  # longest single sleep: a server asking for more is reported, not obeyed for an hour
_BACKOFF_CAP = 30.0
_RETRYABLE_STATUS = (500, 502, 503, 504)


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


class FcaTransientError(FcaApiError):
    """A failure that may pass (timeout, dropped connection, 429, 5xx) and was still failing after every retry.

    Callers that run unattended (bulk pull, sync) catch this one type, record the unit and carry on."""


class FcaRateLimited(FcaTransientError):
    """429 — rate limit exceeded."""

    def __init__(self, message, retry_after: float):
        super().__init__(message)
        self.retry_after = retry_after


class FcaServerError(FcaTransientError):
    """500/502/503/504 — server-side failure."""


def _token() -> str:
    token = os.environ.get("FCA_HANDBOOK_API_TOKEN")
    if not token:
        raise FcaAuthError(
            "FCA_HANDBOOK_API_TOKEN not set — copy .env.example to .env and add it"
        )
    return token


def parse_retry_after(value, default: float = 1.0) -> float:
    """Seconds from a Retry-After header: delta-seconds or an HTTP-date, capped at _MAX_WAIT; `default` if unreadable."""
    try:
        seconds = float(value)
    except (TypeError, ValueError):
        try:
            when = email.utils.parsedate_to_datetime(value)
            if when.tzinfo is None:
                when = when.replace(tzinfo=timezone.utc)
            seconds = (when - datetime.now(timezone.utc)).total_seconds()
        except (TypeError, ValueError, IndexError):
            seconds = default
    if seconds != seconds:  # NaN
        seconds = default
    return min(max(seconds, 0.0), _MAX_WAIT)


def post_json(path: str, body: dict, retries: int = 3) -> dict:
    """POST to one FCA Handbook API endpoint, return the parsed JSON body.

    The single choke point both sources.fca.lookup and sources.fca.crawl go through. A transient failure
    (429, 500/502/503/504, a timeout, a reset or truncated connection) is retried up to `retries` times: a 429
    waits its own Retry-After (either form, capped), the rest back off 1, 2, 4... seconds. Once the retries are
    spent it raises a FcaTransientError (FcaRateLimited or FcaServerError for an HTTP answer), never a bare
    OSError. 400/401/404 are answers, not failures, and are never retried.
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
        last = attempt == retries
        try:
            with urllib.request.urlopen(request, timeout=_TIMEOUT) as response:
                raw = response.read()
            try:
                return json.loads(raw)
            except json.JSONDecodeError as error:
                raise FcaApiError(f"{path}: response was not valid JSON ({len(raw)} bytes)") from error
        except urllib.error.HTTPError as error:
            payload = error.read().decode(errors="replace")
            if error.code == 400:
                raise FcaInvalidRequest(f"{path}: {payload}") from error
            if error.code == 401:
                raise FcaAuthError(f"{path}: invalid or expired token") from error
            if error.code == 404:
                raise FcaNotFound(f"{path}: {payload}") from error
            if error.code == 429:
                retry_after = parse_retry_after(error.headers.get("Retry-After"))
                if last:
                    raise FcaRateLimited(f"{path}: rate limited after {retries + 1} attempts", retry_after) from error
                time.sleep(retry_after)
                continue
            if error.code in _RETRYABLE_STATUS:
                if last:
                    raise FcaServerError(f"{path}: HTTP {error.code} after {retries + 1} attempts: {payload}") from error
                time.sleep(min(2.0**attempt, _BACKOFF_CAP))
                continue
            raise FcaApiError(f"{path}: HTTP {error.code}: {payload}") from error
        except (OSError, http.client.HTTPException) as error:
            # URLError (connect), TimeoutError and ConnectionError (read), IncompleteRead and friends
            if last:
                reason = getattr(error, "reason", None) or error
                raise FcaTransientError(
                    f"{path}: could not be reached after {retries + 1} attempts: {type(error).__name__}: {reason}"
                ) from error
            time.sleep(min(2.0**attempt, _BACKOFF_CAP))
    raise FcaTransientError(f"{path}: exhausted retries")
