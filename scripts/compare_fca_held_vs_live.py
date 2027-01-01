"""Compare the held FCA Handbook chapters with the FCA's live text, per sourcebook (read-only on the held data).

    .venv/bin/python scripts/compare_fca_held_vs_live.py --report REPORT.md [--held-dir DIR] [--sourcebooks DISP,PRIN]

Held chapters are read from `--held-dir` (default output/fca) and never written. Each held chapter is fetched live once
(`get_latest_handbook_provisions`, no timeline date, paced) into memory only; nothing is cached or saved. Provisions are
matched by ProvisionName and their text compared after tag-stripping and whitespace folding. The report holds counts and
provision ids only, no Handbook text. Needs FCA_HANDBOOK_API_TOKEN (see sources/fca/README.md).

Resumable: the report and `<report>.progress.json` (ids and counts only) are rewritten after every chapter, so a stopped
run keeps what it has, and the same command carries on from there. A chapter that errors is recorded, the run continues,
and the next run tries it again; five errors in a row stop the run. Until every chapter is compared the report says
INCOMPLETE and the exit code is 1; then those chapters leave the progress file (deleted once empty), so the next run of
them starts afresh. A chapter whose
held file has changed since it was compared is compared again. `--fresh` ignores earlier progress.

A chapter the API answers 400 or 404 for is listed on its own and its provisions are not counted as held only: the answer
does not prove the chapter was removed.
"""

import argparse
import hashlib
import json
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from common.atomic import write_json_atomic, write_text_atomic  # noqa: E402
from common.paths import OUTPUT_DIR  # noqa: E402
from sources.fca.query import strip_html  # noqa: E402

PACE_SECONDS = 0.5  # the crawl's own courtesy delay between chapters
MAX_CONSECUTIVE_ERRORS = 5  # the API is down: stop, and let the next run resume
_LISTS = ("different", "held_only", "live_only", "duplicate_names")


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


def _asked_for(folder: str, books: set[str]) -> set[str]:
    """Which of the codes asked for cover this held folder: a sourcebook's appendices, schedules and transitional
    provisions are held beside it (DISP: dispapp, dispsch, disptp). DISPSCH on its own asks for the schedules only."""
    return books & {folder, re.sub(r"(?<=.)(APP|SCH|TP)$", "", folder)}


def held_chapters(held_dir: Path, books: set[str] | None) -> dict[str, list[tuple[str, Path]]]:
    """{held folder: chapters}. A code that matches nothing held is an error, not an empty (clean-looking) report."""
    out, matched = defaultdict(list), set()
    for path in sorted(held_dir.glob("*/*.json")):
        book = path.parent.name.upper()
        if book == "GLOSSARY":  # not a chapter
            continue
        asked = _asked_for(book, books) if books is not None else set()
        matched |= asked
        if books is None or asked:
            out[book].append((path.stem, path))
    if books is not None and books - matched:
        raise SystemExit(f"no held chapters for: {', '.join(sorted(books - matched))}")
    return out


def _compare_held(chapter_id: str, doc: dict, fetch_live) -> dict:
    """One chapter's result, as stored in the progress file."""
    meta = doc.get("_meta") or {}
    live = fetch_live(chapter_id)
    # no answer to compare with: nothing is counted, or a refused request would read as removed provisions
    counted = compare_chapter([], []) if live is None else compare_chapter(doc["provision"], live)
    return {**counted, "not_live": live is None,
            "held_date": str(meta.get("fetched_at") or meta.get("timeline_date")),
            "compared_on": time.strftime("%Y-%m-%d")}


def summarise(wanted: dict[str, list[tuple[str, Path]]], done: dict, errors: dict) -> dict:
    """{sourcebook: row} from the per-chapter results; a chapter with no result is named in `not_compared`."""
    result = {}
    for book, chapters in sorted(wanted.items()):
        ids = [chapter_id for chapter_id, _ in chapters]
        have = [done[i] for i in ids if i in done]
        result[book] = {"chapters": len(have), "chapters_not_live": [i for i in ids if i in done and done[i]["not_live"]],
                        "identical": sum(c["identical"] for c in have),
                        **{key: [name for c in have for name in c[key]] for key in _LISTS},
                        "held_dates": {c["held_date"] for c in have}, "compared_dates": {c["compared_on"] for c in have},
                        "not_compared": {i: errors.get(i, "not reached") for i in ids if i not in done}}
    return result


def _read_progress(path: Path) -> dict:
    needed = {"identical", *_LISTS, "not_live", "held_date", "compared_on", "held_sha256"}
    try:
        progress = json.loads(path.read_text(encoding="utf-8"))
        if all(needed <= entry.keys() for entry in progress.values()):
            return progress
    except (ValueError, AttributeError):
        pass
    raise SystemExit(f"cannot read the earlier progress in {path}: run again with --fresh to start over")


def run(held_dir: Path, books: set[str] | None, fetch_live, pace: float = PACE_SECONDS, log=print,
        report: Path | None = None, fresh: bool = False) -> dict:
    from sources.fca.fetch import FcaApiError, FcaAuthError

    wanted = held_chapters(held_dir, books)
    progress_path = report.with_name(report.name + ".progress.json") if report else None
    earlier = {}
    if progress_path and progress_path.exists() and not fresh:
        earlier = _read_progress(progress_path)
    done, errors, streak, fetched = {}, {}, 0, False

    def save():
        if report:
            write_json_atomic(progress_path, {**earlier, **done})
            write_text_atomic(report, render(summarise(wanted, done, errors)))

    todo = []
    for _, chapters in sorted(wanted.items()):
        for chapter_id, path in chapters:
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            if earlier.get(chapter_id, {}).get("held_sha256") == digest:
                done[chapter_id] = earlier[chapter_id]
            else:
                todo.append((chapter_id, path))
    if done:
        log(f"resuming: {len(done)} chapters already compared, {len(todo)} to go")
    save()
    for chapter_id, path in todo:
        if streak >= MAX_CONSECUTIVE_ERRORS:
            log(f"stopped: {streak} errors in a row")
            break
        if fetched:
            time.sleep(pace)
        fetched = True
        raw = path.read_bytes()
        try:
            done[chapter_id] = {**_compare_held(chapter_id, json.loads(raw), fetch_live),
                                "held_sha256": hashlib.sha256(raw).hexdigest()}
            streak = 0
        except FcaAuthError:
            raise  # a rejected token fails every chapter
        except FcaApiError as error:
            errors[chapter_id] = str(error)
            streak += 1
            log(f"error (will retry next run): {chapter_id}: {error}")
        save()
    result = summarise(wanted, done, errors)
    for book, row in result.items():
        log(f"{book}: {row['chapters']} chapters, {len(row['different'])} different")
    if progress_path and not any(row["not_compared"] for row in result.values()):
        others = {i: entry for i, entry in earlier.items() if i not in done}  # an unfinished run of other sourcebooks
        if others:
            write_json_atomic(progress_path, others)
        else:
            progress_path.unlink(missing_ok=True)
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
    missing = sum(len(r["not_compared"]) for r in result.values())
    compared = sum(r["chapters"] for r in result.values())
    days = sorted(set().union(*(r["compared_dates"] for r in result.values())))
    lines = ["# FCA held vs live", "",
             *([f"**INCOMPLETE: {compared} of {compared + missing} chapters compared.** Run the same command again to carry on.", ""]
               if missing else []),
             f"Compared on {', '.join(days) or 'no day yet'}. Held = the cached chapters; live = one undated fetch per chapter.",
             "Counts are provisions (ProvisionName) matched by id; text is compared after tag-stripping.", "",
             "| Sourcebook | Chapters | Identical | Different | Held only | Live only | Chapters with no live answer | Held date(s) |",
             "|---|---|---|---|---|---|---|---|"]
    for book, r in result.items():
        lines.append(f"| {book} | {r['chapters']} | {r['identical']} | {len(r['different'])} | {len(r['held_only'])} | "
                     f"{len(r['live_only'])} | {len(r['chapters_not_live'])} | {', '.join(sorted(r['held_dates']))} |")
    for book, r in result.items():
        if r["not_compared"]:
            lines += ["", f"## {book}: chapters not compared ({len(r['not_compared'])})",
                      ", ".join(f"{i} ({why})" for i, why in r["not_compared"].items())]
        if r["chapters_not_live"]:
            lines += ["", f"## {book}: held chapters the API gives no provisions for (not counted above)", ", ".join(r["chapters_not_live"])]
        for key, title in (("different", "differing"), ("held_only", "held only"), ("live_only", "live only"),
                           ("duplicate_names", "ProvisionName repeated within a chapter (held or live)")):
            if r[key]:
                lines += ["", f"## {book}: {title} ({len(r[key])})", ", ".join(r[key])]
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--report", required=True, type=Path, help="where to write the Markdown report")
    ap.add_argument("--held-dir", type=Path, default=OUTPUT_DIR / "fca")
    ap.add_argument("--sourcebooks", help="comma list of codes, each with its appendices, schedules and transitional provisions "
                                          "(default: every held sourcebook)")
    ap.add_argument("--fresh", action="store_true", help="ignore the progress of an earlier, unfinished run")
    args = ap.parse_args(argv)
    books = {b.strip().upper() for b in args.sourcebooks.split(",")} if args.sourcebooks else None
    args.report.parent.mkdir(parents=True, exist_ok=True)
    result = run(args.held_dir, books, live_fetcher(), report=args.report, fresh=args.fresh)
    missing = sum(len(r["not_compared"]) for r in result.values())
    print(f"wrote {args.report}" + (f" (INCOMPLETE: {missing} chapters not compared; run again to carry on)" if missing else ""))
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
