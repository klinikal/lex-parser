"""Fetch Canadian federal law XML from the Justice Canada GitHub repository.

Plain stdlib, no browser, no WAF. The repository is resolved to one commit
(`git ls-remote`, falling back to the GitHub API) and the file is read from
raw.githubusercontent.com at that commit, so the SHA recorded beside the
cached XML is exactly the revision the bytes came from. The XML is Crown
copyright reproduced under the Open Government Licence - Canada.
"""

import hashlib
import json
import re
import subprocess
import urllib.error
import urllib.parse
import http.client
import urllib.request
from pathlib import Path

from common.atomic import write_bytes_atomic, write_json_atomic
from common.fetching import BadPayload, check_xml, validate_cached
from common.paths import SOURCE_DIR
from sources.ca.resolve import REPO, REPO_URL, resolve, stem

CA_SOURCE_DIR = SOURCE_DIR / "ca"
_TIMEOUT = 120
_USER_AGENT = "lex-parser/0.2 (+https://github.com/klinikal/lex-parser)"
_SHA_RE = re.compile(r"^[0-9a-f]{40}$")


class FetchNotFound(Exception):
    """No such file in the repository (HTTP 404)."""


class FetchFailed(Exception):
    """The fetch failed, or returned something that is not Justice Canada XML."""


def _download(url):
    request = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    with urllib.request.urlopen(request, timeout=_TIMEOUT) as response:
        return response.read()


def head_commit():
    """SHA of the repository's default branch tip."""
    try:
        out = subprocess.run(
            ["git", "ls-remote", REPO_URL, "HEAD"], capture_output=True, text=True, timeout=_TIMEOUT, check=True
        ).stdout
        sha = out.split()[0] if out.strip() else ""
        if _SHA_RE.match(sha):
            return sha
    except (OSError, subprocess.SubprocessError, IndexError):
        pass
    try:
        payload = json.loads(_download(f"https://api.github.com/repos/{REPO}/commits/HEAD"))
        sha = payload["sha"]
    except (urllib.error.URLError, http.client.HTTPException, ConnectionError, TimeoutError, KeyError, ValueError) as error:
        raise FetchFailed(f"could not resolve the {REPO} head commit: {error}") from error
    if not _SHA_RE.match(sha):
        raise FetchFailed(f"unexpected commit id {sha!r}")
    return sha


def raw_url(commit, repo_path):
    return f"https://raw.githubusercontent.com/{REPO}/{commit}/{urllib.parse.quote(repo_path)}"


def meta_path(xml_path):
    return xml_path.with_suffix(".meta.json")


def read_meta(xml_path):
    path = meta_path(Path(xml_path))
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def fetch(reference, force=False):
    """Download (or reuse) the XML for `reference`; return its cached path."""
    _kind, document_id, repo_path, _pin = resolve(reference)
    target = CA_SOURCE_DIR / f"{stem(document_id)}.xml"
    if target.exists() and meta_path(target).exists() and not force:
        validate_cached(target, check_xml, FetchFailed)
        return target

    commit = head_commit()
    url = raw_url(commit, repo_path)
    try:
        payload = _download(url)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            raise FetchNotFound(f"{repo_path} is not in {REPO} at {commit[:10]}") from error
        raise FetchFailed(f"{url} returned HTTP {error.code}: {error.reason}") from error
    except urllib.error.URLError as error:
        raise FetchFailed(f"{url} could not be reached: {error.reason}") from error
    except (http.client.HTTPException, ConnectionError, TimeoutError) as error:
        # a connection dropped mid-body (IncompleteRead) or a read timeout: not a URLError
        raise FetchFailed(f"{url} could not be read: {error!r}") from error

    head = payload[:2000].decode("utf-8-sig", "replace")
    if "<Statute" not in head and "<Regulation" not in head:
        raise FetchFailed(f"{url} returned {len(payload)} bytes that are not a Statute/Regulation document")

    try:
        check_xml(payload, url)  # whole and well formed, not a download cut short
    except BadPayload as error:
        raise FetchFailed(str(error)) from error

    write_bytes_atomic(target, payload)
    write_json_atomic(
        meta_path(target),
        {
            "repository": REPO_URL,
            "commit": commit,
            "path": repo_path,
            "raw_url": url,
            "sha256": hashlib.sha256(payload).hexdigest(),
        },
    )
    return target
