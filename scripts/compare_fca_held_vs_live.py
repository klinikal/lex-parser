"""Compare the held FCA Handbook chapters with the FCA's live text, per sourcebook (read-only on the held data).

    .venv/bin/python scripts/compare_fca_held_vs_live.py --report REPORT.md [--held-dir DIR] [--sourcebooks DISP,PRIN]

Held chapters are read from `--held-dir` (default output/fca) and never written. Each held chapter is fetched live once
(`get_latest_handbook_provisions`, no timeline date, paced) into memory only; nothing is cached or saved. Provisions are
matched by ProvisionName and their text compared after tag-stripping and whitespace folding. The report holds counts and
provision ids only, no Handbook text. Needs FCA_HANDBOOK_API_TOKEN (see sources/fca/README.md).
"""

import argparse
import json
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from common.paths import OUTPUT_DIR  # noqa: E402
from sources.fca.query import strip_html  # noqa: E402

PACE_SECONDS = 0.5  # the crawl's own courtesy delay between chapters


def norm(content: str) -> str:
    return re.sub(r"\s+", " ", strip_html(content or "")).strip()


def _repeats(provisions: list[dict]) -> list[str]:
    seen, out = set(), []
    for p in provisions:
        if p["ProvisionName"] in seen:
            out.append(p["ProvisionName"])
        seen.add(p["ProvisionName"])
    return out


def compare_chapter(held: list[dict], live: list[dict]) -> dict:
    """{identical, different, held_only, live_only}: counts and, for the last three, the ProvisionNames."""
    h = {p["ProvisionName"]: norm(p.get("Content")) for p in held}
    live_text = {p["ProvisionName"]: norm(p.get("Content")) for p in live}
    duplicates = sorted({n for side in (held, live) for n in _repeats(side)})
    both = h.keys() & live_text.keys()
    return {"identical": sum(1 for k in both if h[k] == live_text[k]),
            "different": sorted(k for k in both if h[k] != live_text[k]),
            "held_only": sorted(h.keys() - live_text.keys()),
            "live_only": sorted(live_text.keys() - h.keys()),
            "duplicate_names": duplicates}  # a repeated ProvisionName collapses in the dicts above: named, not hidden


def held_chapters(held_dir: Path, books: set[str] | None) -> dict[str, list[tuple[str, Path]]]:
    out = defaultdict(list)
    for path in sorted(held_dir.glob("*/*.json")):
        book = path.parent.name.upper()
        if books is None or book in books:
            out[book].append((path.stem, path))
    return out


def run(held_dir: Path, books: set[str] | None, fetch_live, pace: float = PACE_SECONDS, log=print) -> dict:
    result = {}
    for book, chapters in sorted(held_chapters(held_dir, books).items()):
        row = {"chapters": 0, "chapters_not_live": [], "identical": 0, "different": [], "held_only": [], "live_only": [], "duplicate_names": [],
               "held_dates": set()}
        for i, (chapter_id, path) in enumerate(chapters):
            doc = json.loads(path.read_text(encoding="utf-8"))
            row["held_dates"].add(str((doc.get("_meta") or {}).get("fetched_at") or (doc.get("_meta") or {}).get("timeline_date")))
            if i:
                time.sleep(pace)
            live = fetch_live(chapter_id)
            row["chapters"] += 1
            if live is None:
                row["chapters_not_live"].append(chapter_id)
                row["held_only"] += [p["ProvisionName"] for p in doc["provision"]]
                continue
            c = compare_chapter(doc["provision"], live)
            row["identical"] += c["identical"]
            for key in ("different", "held_only", "live_only", "duplicate_names"):
                row[key] += c[key]
        log(f"{book}: {row['chapters']} chapters, {len(row['different'])} different")
        result[book] = row
    return result


def live_fetcher():
    from sources.fca.fetch import FcaInvalidRequest, FcaNotFound, post_json

    def fetch(chapter_id):
        try:
            return post_json("/get_latest_handbook_provisions", {"chapter_id": chapter_id}).get("provision", [])
        except (FcaInvalidRequest, FcaNotFound):
            return None  # the API no longer lists the chapter (or has no provisions for it)
    return fetch


def render(result: dict) -> str:
    lines = ["# FCA held vs live", "",
             f"Compared on {time.strftime('%Y-%m-%d')}. Held = the cached chapters; live = one undated fetch per chapter.",
             "Counts are provisions (ProvisionName) matched by id; text is compared after tag-stripping.", "",
             "| Sourcebook | Chapters | Identical | Different | Held only | Live only | Held date(s) |", "|---|---|---|---|---|---|---|"]
    for book, r in result.items():
        lines.append(f"| {book} | {r['chapters']} | {r['identical']} | {len(r['different'])} | {len(r['held_only'])} | "
                     f"{len(r['live_only'])} | {', '.join(sorted(r['held_dates']))} |")
    for book, r in result.items():
        if r["chapters_not_live"]:
            lines += ["", f"## {book}: held chapters the API no longer serves", ", ".join(r["chapters_not_live"])]
        for key, title in (("different", "differing"), ("held_only", "held only"), ("live_only", "live only"),
                           ("duplicate_names", "ProvisionName repeated within a chapter (held or live)")):
            if r[key]:
                lines += ["", f"## {book}: {title} ({len(r[key])})", ", ".join(r[key])]
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--report", required=True, type=Path, help="where to write the Markdown report")
    ap.add_argument("--held-dir", type=Path, default=OUTPUT_DIR / "fca")
    ap.add_argument("--sourcebooks", help="comma list of codes (default: every held sourcebook)")
    args = ap.parse_args(argv)
    books = {b.strip().upper() for b in args.sourcebooks.split(",")} if args.sourcebooks else None
    result = run(args.held_dir, books, live_fetcher())
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(render(result), encoding="utf-8")
    print(f"wrote {args.report}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
