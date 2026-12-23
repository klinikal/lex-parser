"""Batch-verify mirrored lagen.nu FFFS artifacts against FI's own PDFs.

Pulls named FFFS out of the local foreskrift dump, fetches the matching PDF
from fi.se, and runs sources.se.verify_pdf over each. One line per regulation,
non-zero exit if anything is flagged.

Usage:
    python -m sources.se.scripts.spotcheck "FFFS 2017:2" "FFFS 2017:11"
    python -m sources.se.scripts.spotcheck --key    # the in-scope set

PDF urls are SCRAPED, never constructed: fi.se serves them from
/contentassets/<32-hex-guid>/ and the English variants alternate between
`_eng` and `-eng` suffixes, so there is no reliable pattern to build from.
"""

import gzip
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

from common.atomic import write_bytes_atomic
from common.fetching import check_pdf, validate_cached
from common.paths import SOURCE_DIR
from sources.se.verify_pdf import check

SE_DIR = SOURCE_DIR / "se"
DUMP = SE_DIR / "foreskrift.ndjson.gz"
PDF_DIR = SE_DIR / "fffs"

# The regulations in scope for the Swedish financial-services work. Not a
# complete list of what matters -- the set this check has actually been run
# against, which is a different and more honest claim.
KEY_REGULATIONS = [
    "FFFS 2017:11",  # money laundering / terrorist financing
    "FFFS 2017:2",   # investment services (värdepappersrörelse)
    "FFFS 2018:4",   # payment service providers
    "FFFS 2011:49",  # electronic money institutions
    "FFFS 2014:1",   # governance, risk management and control
    "FFFS 2023:12",  # ownership and management assessment
]

UA = {"User-Agent": "Mozilla/5.0 (lex-parser spot-check; contact via repo)"}
PDF_HREF_RE = re.compile(r"/contentassets/[a-f0-9]{32}/([a-zA-Z0-9_.-]+\.pdf)")


def load_artifacts(identifiers):
    """One pass over the dump; returns {identifier: artifact}."""
    wanted = set(identifiers)
    found = {}
    with gzip.open(DUMP, "rt", encoding="utf-8") as handle:
        for line in handle:
            if '"fffs"' not in line:
                continue
            doc = json.loads(line)
            if doc.get("identifier") in wanted:
                found[doc["identifier"]] = doc
                if len(found) == len(wanted):
                    break
    return found


def pdf_stem(identifier):
    """'FFFS 2017:2' -> 'fs1702'. Used to PICK from scraped hrefs, not to build a url."""
    year, number = identifier.split()[-1].split(":")
    return f"fs{year[2:]}{int(number):02d}"


def fetch_pdf(identifier, source_url):
    """Scrape the regulation's fi.se page for its base PDF and cache it."""
    PDF_DIR.mkdir(parents=True, exist_ok=True)
    stem = pdf_stem(identifier)
    target = PDF_DIR / f"{stem}.pdf"
    if target.exists():
        validate_cached(target, check_pdf, ValueError)
        return target

    request = urllib.request.Request(source_url, headers=UA)
    with urllib.request.urlopen(request, timeout=60) as response:
        html = response.read().decode("utf-8", "replace")

    # The base text, not a consolidated ('k') or English ('_eng'/'-eng') variant:
    # those have different pagination and the artifact's `page` refers to the base.
    for href in PDF_HREF_RE.finditer(html):
        if href.group(1) == f"{stem}.pdf":
            url = "https://www.fi.se" + href.group(0)
            request = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(request, timeout=120) as response:
                payload = response.read()
            check_pdf(payload, url)  # an error page or a cut-off body must not be cached under the .pdf name
            write_bytes_atomic(target, payload)
            return target
    return None


def main(argv):
    identifiers = KEY_REGULATIONS if (not argv or argv[0] == "--key") else argv
    if not DUMP.exists():
        print(f"missing {DUMP} — see sources/se/README.md for the mirror step", file=sys.stderr)
        return 2

    report = spotcheck(identifiers)
    for line in report["lines"]:
        print(line)
    print(
        f"\nattempted {report['attempted']}, checked {report['checked']}, "
        f"skipped {len(report['skipped'])}, flagged {report['flagged']}"
    )
    for identifier, reason in report["skipped"]:
        print(f"NOT CHECKED {identifier}: {reason}", file=sys.stderr)
    return 0 if report["ok"] else 1


def spotcheck(identifiers):
    """Check each regulation, reporting what could NOT be checked as a failure.

    A regulation that is missing from the mirror, whose PDF fetch fails, or
    whose base PDF cannot be found is **not** a pass. Before this returned a
    report, each of those printed a line and continued, so `--key` could print
    "total flagged: 0" and exit 0 having verified nothing at all — a
    verification tool reporting success for work it never did, which is the
    precise failure this tool exists to catch in someone else's data.

    `ok` is true only when every requested regulation was actually checked and
    nothing was flagged.
    """
    report = {
        "attempted": len(identifiers),
        "checked": 0,
        "flagged": 0,
        "skipped": [],   # (identifier, reason) — each one is a verification failure
        "lines": [],
        "ok": False,
    }
    artifacts = load_artifacts(identifiers)

    for identifier in identifiers:
        doc = artifacts.get(identifier)
        if doc is None:
            report["skipped"].append((identifier, "not in the local mirror"))
            continue
        try:
            pdf = fetch_pdf(identifier, doc["source_url"])
        except Exception as error:  # network/page-shape problems are data, not crashes
            report["skipped"].append((identifier, f"pdf fetch failed: {type(error).__name__}: {error}"))
            continue
        if pdf is None:
            report["skipped"].append((identifier, f"no base PDF found on {doc['source_url']}"))
            continue

        findings, stats = check(doc, pdf)
        report["checked"] += 1
        report["flagged"] += len(findings)
        status = "OK" if not findings else f"{len(findings)} FLAGGED"
        report["lines"].append(
            f"{identifier:<14} {stats['checked']:>4} provisions / {stats['pages']:>3}p  {status}"
        )
        for finding in findings[:5]:
            report["lines"].append(
                f"     {finding['score']:.2f} p{finding['page']} {finding['type']}: {finding['note'][:70]}"
            )
            report["lines"].append(f"          {finding['text'][:100]}")
        time.sleep(1)  # be a polite guest on fi.se

    report["ok"] = not report["skipped"] and report["flagged"] == 0
    return report


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
