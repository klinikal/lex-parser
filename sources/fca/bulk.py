"""Bulk-load the whole FCA Handbook: pull a raw snapshot, convert it, report the delta.

A *snapshot* is a folder of the API's own answers, kept apart from everything
else so it can be deleted if access is revoked (the API terms require it):

    <snapshot>/tree.json            /get_all_handbook_tree
    <snapshot>/glossary.json        /get_latest_glossary
    <snapshot>/chapters/<id>.json   /get_latest_handbook_provisions, per chapter
    <snapshot>/progress.json        {"done": {chapter_id: sourcebook}, "failed": {chapter_id: message}}

`load()` converts a snapshot into the existing cache format
(`output/fca/<sourcebook>/<chapter_id>.json`, the API's records unchanged plus
the structured fields of `units.structure`) and `output/fca/glossary/glossary.json`.
It rewrites only the files whose provisions changed, and returns a delta and a
count report; with dry_run it writes nothing.
"""

import json
import re
import time
from collections import defaultdict
from pathlib import Path

from common.atomic import write_json_atomic
from common.paths import OUTPUT_DIR
from sources.fca import glossary as glossary_module
from sources.fca.citation import UnparsableCitation, sourcebook_of
from sources.fca.crawl import FCA_CACHE_DIR, _validated
from sources.fca.units import STRUCTURED_KEYS, content_hash, structure

CONVERTER_VERSION = 1
_REPO_ROOT = Path(__file__).resolve().parents[2]


class SnapshotInsideRepo(ValueError):
    """A snapshot is raw licensed API data; it must never sit where it could be committed."""


def check_snapshot_location(snapshot: Path) -> Path:
    snapshot = Path(snapshot).resolve()
    inside = _REPO_ROOT in snapshot.parents or snapshot == _REPO_ROOT
    allowed = [p.resolve() for p in (OUTPUT_DIR, _REPO_ROOT / "source_documents")]
    if inside and not any(a == snapshot or a in snapshot.parents for a in allowed):
        raise SnapshotInsideRepo(f"{snapshot} is inside the repository; keep raw Handbook data outside it "
                                 "(or under the git-ignored output/ or source_documents/)")
    return snapshot


def _read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path: Path, data) -> None:
    write_json_atomic(path, data)


def _walk(nodes):
    for node in nodes:
        yield node
        yield from _walk(node.get("parts") or [])


def tree_chapters(tree: dict) -> dict[str, str]:
    """{chapter_id: sourcebook code} from the tree (a chapter's code is its sourcebook node's `contains`)."""
    out = {}
    for block in _walk(tree.get("tree", [])):
        if block.get("type") == "sourcebook":
            for node in _walk(block.get("parts") or []):
                if node.get("type") == "chapter":
                    out[node["entityId"]] = block["contains"]
    return out


# ---------------------------------------------------------------- pull

def pull(snapshot: Path, chapters: list[str] | None = None, pace: float = 0.5, retry_failed: bool = False,
         attempts: int = 4, max_consecutive_errors: int = 5, log=print) -> dict:
    """Fetch the tree, Glossary and every chapter into `snapshot`. Resumable: a chapter already in
    progress.json is skipped; a chapter the API says has no provisions is recorded as `failed` (and tried again
    only with retry_failed). A chapter that still errors after the client's retries (timeout, reset, 429, 5xx)
    is recorded under `errors` and the run carries on; `errors` are always tried again on the next run and are
    listed in the result, so the caller can exit non-zero. A rejected token stops the run at once, and so do
    `max_consecutive_errors` transient failures in a row (the API is down): the chapters not attempted are listed
    under `not_attempted` and the next run resumes with them. Worst case before the breaker trips: about 127 s per
    failing chapter (3 retries, 30 s timeout each, 1+2+4 s backoff) times `max_consecutive_errors`."""
    from sources.fca.fetch import FcaApiError, FcaAuthError, FcaInvalidRequest, FcaNotFound, post_json

    snapshot = check_snapshot_location(snapshot)
    (snapshot / "chapters").mkdir(parents=True, exist_ok=True)
    progress_path = snapshot / "progress.json"
    progress = _read(progress_path) if progress_path.exists() else {}
    for key in ("done", "failed", "errors"):
        progress.setdefault(key, {})

    def call(path, body):
        return post_json(path, body, retries=attempts - 1)

    if not (snapshot / "tree.json").exists():
        tree = call("/get_all_handbook_tree", {})
        _write(snapshot / "tree.json", {"generated_at": time.strftime("%Y-%m-%d"), "tree": tree["tree"]})
    if not (snapshot / "glossary.json").exists():
        _write(snapshot / "glossary.json", call("/get_latest_glossary", {}))
    by_chapter = tree_chapters(_read(snapshot / "tree.json"))
    wanted = [c for c in by_chapter if chapters is None or c in chapters]
    fetched = 0
    this_run_errors = {}
    streak = 0
    not_attempted = []
    for chapter_id in wanted:
        _validated(chapter_id)
        if chapter_id in progress["done"] or (chapter_id in progress["failed"] and not retry_failed):
            continue
        if streak >= max_consecutive_errors:
            not_attempted.append(chapter_id)
            continue
        if fetched:
            time.sleep(pace)
        try:
            result = call("/get_latest_handbook_provisions", {"chapter_id": chapter_id})
        except (FcaInvalidRequest, FcaNotFound) as error:
            progress["failed"][chapter_id] = str(error)
            progress["errors"].pop(chapter_id, None)
            streak = 0
            log(f"no provisions: {chapter_id}")
        except FcaAuthError:
            raise
        except FcaApiError as error:
            progress["errors"][chapter_id] = this_run_errors[chapter_id] = str(error)
            streak += 1
            log(f"error (will retry next run): {chapter_id}: {error}")
        else:
            # the day THIS chapter was fetched: a pull resumed on a later day must not stamp it with the tree's day
            _write(snapshot / "chapters" / f"{chapter_id}.json",
                   {"provision": result.get("provision", []), "fetched_on": time.strftime("%Y-%m-%d")})
            progress["done"][chapter_id] = by_chapter[chapter_id]
            progress["failed"].pop(chapter_id, None)
            progress["errors"].pop(chapter_id, None)
            streak = 0
            fetched += 1
        _write(progress_path, progress)
    return {"fetched": fetched, "done": len(progress["done"]), "failed": len(progress["failed"]),
            "errors": this_run_errors, "not_attempted": not_attempted, "aborted": bool(not_attempted),
            "tree": len(by_chapter)}


# ---------------------------------------------------------------- convert

def current_versions(chapter_id: str, raw_provisions: list[dict], as_of: str | None) -> tuple[list[dict], list[dict]]:
    """(provisions with one per ProvisionName, [{"name", "kept", "dropped"}]).

    The API can answer with two versions of one provision (DISC 2A.2.1 on 2027-01-01: same ProvisionId, dated
    2026-04-06 and 2026-12-11). The later one is the current text. Any repeat that is not plainly that is refused:
    the refresh keys on the name, so guessing could hold the wrong text.
    """
    by_name = defaultdict(list)
    for p in raw_provisions:
        by_name[p["ProvisionName"]].append(p)
    dropped, superseded = set(), []
    for name, versions in by_name.items():
        if len(versions) == 1:
            continue
        dates = [str(p.get("ProvisionDate") or "") for p in versions]
        newest = max(dates)
        if (len({p.get("ProvisionId") for p in versions}) != 1 or not versions[0].get("ProvisionId")
                or not all(re.fullmatch(r"\d{4}-\d{2}-\d{2}", d) for d in dates) or len(set(dates)) != len(dates)
                or not as_of or newest > as_of):
            raise ValueError(f"{chapter_id}: ProvisionName {name} repeats within the chapter and the copies are not "
                             f"dated versions of one provision in force by {as_of}; the refresh keys on the name")
        dropped |= {id(p) for p, d in zip(versions, dates) if d != newest}
        superseded.append({"name": name, "kept": newest, "dropped": sorted(d for d in dates if d != newest)})
    return [p for p in raw_provisions if id(p) not in dropped], superseded


def convert_chapter(chapter_id: str, raw_provisions: list[dict], snapshot_date: str | None,
                    fetched_on: str | None = None) -> dict:
    raw_provisions, superseded = current_versions(chapter_id, raw_provisions, fetched_on or snapshot_date)
    provisions = []
    for raw in raw_provisions:
        provisions.append({**{k: v for k, v in raw.items() if k not in STRUCTURED_KEYS}, **structure(raw)})
    return {
        "chapter_id": chapter_id,
        "provision": provisions,
        "_meta": {
            "provision_count": len(provisions),
            "unit_count": sum(len(p["units"]) for p in provisions),
            "timeline_date": snapshot_date,
            **({"fetched_at": fetched_on} if fetched_on else {}),
            "converter_version": CONVERTER_VERSION,
            **({"superseded_versions": superseded} if superseded else {}),
        },
    }


def resolve_targets(docs: dict[str, dict]) -> None:
    """Give each Handbook cross-reference that names a ProvisionId the ProvisionName it points at (`target`, or `targets`)."""
    names = defaultdict(list)
    for doc in docs.values():
        for p in doc["provision"]:
            names[p["ProvisionId"]].append(p["ProvisionName"])

    def fix(links):
        for link in links:
            found = names.get(link.get("provision_id"))
            if link["kind"] == "handbook" and found:
                # a ProvisionId can be shared by several provisions (365 are): then every one is a candidate
                link["target" if len(found) == 1 else "targets"] = found[0] if len(found) == 1 else found

    for doc in docs.values():
        for p in doc["provision"]:
            fix(p["links"])
            for unit in p["units"]:
                fix(unit["links"])


def _chapter_file(out: Path, chapter_id: str, book: str | None = None) -> Path:
    """Where a chapter lives: the folder `sourcebook_of` names. A chapter id with no digit (nine of them)
    goes under its sourcebook's code from the tree, so a refresh finds it again."""
    _validated(chapter_id)
    try:
        folder = sourcebook_of(chapter_id)
    except UnparsableCitation:
        found = next(iter(sorted(out.glob(f"*/{chapter_id}.json"))), None)
        if found is not None:
            return found
        folder = re.sub(r"[^a-z0-9]", "", (book or "other").lower())
    return out / folder / f"{chapter_id}.json"


def _hashes(doc: dict | None, key="ProvisionName") -> dict[str, tuple[str, str]]:
    if not doc:
        return {}
    return {p[key]: (p.get("content_hash") or content_hash(p), p.get("ProvisionName", "")) for p in doc["provision"]}


def _structured(doc: dict) -> dict:
    return {p["ProvisionName"]: {key: p.get(key) for key in STRUCTURED_KEYS} for p in doc["provision"]}


def load(snapshot: Path, out: Path | None = None, dry_run: bool = False, prune: bool = False) -> dict:
    """Convert `snapshot` into `out` (default output/fca). Returns {"delta", "counts", "written", ...}."""
    snapshot = check_snapshot_location(snapshot)
    out = Path(out) if out is not None else FCA_CACHE_DIR
    tree = _read(snapshot / "tree.json")
    progress = _read(snapshot / "progress.json")
    by_chapter = tree_chapters(tree)
    snapshot_date = tree.get("generated_at")

    docs, raw_counts = {}, {}
    for path in sorted((snapshot / "chapters").glob("*.json")):
        if path.stem not in by_chapter:  # a file for a chapter the tree no longer lists is not part of this snapshot
            continue
        snap = _read(path)
        raw = snap["provision"]
        raw_counts[path.stem] = len(raw)
        docs[path.stem] = convert_chapter(path.stem, raw, snapshot_date, snap.get("fetched_on"))
    resolve_targets(docs)

    delta = defaultdict(lambda: {"added": [], "removed": [], "changed": [], "chapters_added": 0,
                                 "chapters_removed": 0, "chapters_rewritten": 0})
    to_write = []
    for chapter_id, doc in docs.items():
        book = by_chapter.get(chapter_id) or doc["provision"][0]["SourcebookName"].split()[0]
        path = _chapter_file(out, chapter_id, book)
        old = _read(path) if path.exists() else None
        before, after = _hashes(old), _hashes(doc)
        row = delta[book]
        row["added"] += [after[k][1] for k in after.keys() - before.keys()]
        row["removed"] += [before[k][1] for k in before.keys() - after.keys()]
        row["changed"] += [after[k][1] for k in after.keys() & before.keys() if after[k][0] != before[k][0]]
        # the content hashes ignore the structured fields, which include the resolved link targets: compare those
        # too, so a chapter whose text is unchanged is still rewritten when a provision it links to was renamed
        same = (old is not None and before == after and _structured(old) == _structured(doc)
                and old.get("_meta", {}).get("converter_version") == CONVERTER_VERSION
                and old.get("_meta", {}).get("fetched_at") == doc["_meta"].get("fetched_at"))
        if old is None:
            row["chapters_added"] += 1
        if not same:
            row["chapters_rewritten"] += 1
            to_write.append((path, doc))
    absent = sorted(p.stem for p in out.glob("*/*.json") if p.stem != glossary_module.GLOSSARY_ID and p.stem not in docs)
    # Only a chapter the tree no longer lists is gone. One the tree lists but the snapshot lacks (the API answered
    # 400/404 "no provisions", or the pull errored) is unconfirmed: it is reported and kept, never pruned.
    gone = [c for c in absent if c not in by_chapter]
    unconfirmed = [c for c in absent if c in by_chapter]
    for chapter_id in gone:
        book = by_chapter.get(chapter_id) or _chapter_file(out, chapter_id).parent.name.upper()
        delta[book]["chapters_removed"] += 1
        delta[book]["removed"] += [name for _h, name in _hashes(_read(_chapter_file(out, chapter_id))).values()]

    # Glossary
    raw_glossary = _read(snapshot / "glossary.json")["glossary"]
    entries = glossary_module.definitions(raw_glossary)
    gpath = out / glossary_module.GLOSSARY_ID / f"{glossary_module.GLOSSARY_ID}.json"
    old_g = _read(gpath) if gpath.exists() else None
    before_g = {e["term_id"]: e["content_hash"] for e in (old_g or {}).get("definitions", [])}
    after_g = {e["term_id"]: e["content_hash"] for e in entries}
    glossary_delta = {
        "added": sorted(after_g.keys() - before_g.keys()),
        "removed": sorted(before_g.keys() - after_g.keys()),
        "changed": sorted(k for k in after_g.keys() & before_g.keys() if after_g[k] != before_g[k]),
    }
    gdoc = {"chapter_id": glossary_module.GLOSSARY_ID, "provision": [], "definitions": entries,
            "_meta": {"term_count": len(entries), "timeline_date": snapshot_date, "converter_version": CONVERTER_VERSION}}
    if old_g is None or before_g != after_g or old_g.get("_meta", {}).get("converter_version") != CONVERTER_VERSION:
        to_write.append((gpath, gdoc))

    # a snapshot that does not cover the tree cannot say what was removed: report it, never prune on it
    partial = len(docs) + len(progress.get("failed", {})) < len(by_chapter)
    if prune and partial:
        raise ValueError("--prune needs a full snapshot: this one covers only part of the Handbook tree")
    written = []
    if not dry_run:
        for path, doc in to_write:
            _write(path, doc)
            written.append(str(path))
        if prune:
            for chapter_id in gone:
                _chapter_file(out, chapter_id).unlink()
    return {
        "delta": {book: dict(row) for book, row in sorted(delta.items())},
        "glossary_delta": glossary_delta,
        "counts": count_report(docs, raw_counts, by_chapter, progress, entries, raw_glossary),
        "would_write": [str(p) for p, _ in to_write],
        "written": written,
        "dry_run": dry_run,
        "partial_snapshot": partial,
        "pruned": gone if prune and not dry_run else [],
        "kept_unconfirmed": unconfirmed,
    }


def count_report(docs, raw_counts, by_chapter, progress, entries, raw_glossary) -> dict:
    """Snapshot provisions vs units loaded, per sourcebook, with every difference named."""
    books = defaultdict(lambda: {"chapters_in_tree": 0, "chapters_loaded": 0, "chapters_without_provisions": [],
                                 "snapshot_provisions": 0, "loaded_provisions": 0, "sub_paragraph_units": 0,
                                 "untyped": 0, "empty_content": 0, "superseded": [], "differences": []})
    for chapter_id, book in by_chapter.items():
        books[book]["chapters_in_tree"] += 1
        if chapter_id not in docs:
            books[book]["chapters_without_provisions"].append(chapter_id)
    for chapter_id, doc in docs.items():
        row = books[by_chapter.get(chapter_id, "(not in tree)")]
        row["chapters_loaded"] += 1
        row["snapshot_provisions"] += raw_counts[chapter_id]
        row["loaded_provisions"] += len(doc["provision"])
        row["sub_paragraph_units"] += doc["_meta"]["unit_count"]
        row["superseded"] += doc["_meta"].get("superseded_versions", [])
        row["untyped"] += sum(1 for p in doc["provision"] if not p["type_code"])
        row["empty_content"] += sum(1 for p in doc["provision"] if not (p.get("Content") or "").strip())
    for row in books.values():
        older = sum(len(s["dropped"]) for s in row["superseded"])
        gap = row["snapshot_provisions"] - row["loaded_provisions"] - older
        if gap:
            row["differences"].append(f"{gap} provision(s) in the snapshot not loaded: UNEXPLAINED")
        for s in row["superseded"]:
            row["differences"].append(f"{s['name']}: the API sent more than one version; kept {s['kept']}, "
                                      f"not loaded {', '.join(s['dropped'])}")
        if row["chapters_without_provisions"]:
            row["differences"].append(
                "chapter(s) the API lists but answers 'No provisions available' for: "
                + ", ".join(row["chapters_without_provisions"]))
        if row["untyped"]:
            row["differences"].append(f"{row['untyped']} provision(s) have no ProvisionType: loaded, type_code null")
        if row["empty_content"]:
            row["differences"].append(f"{row['empty_content']} provision(s) have empty Content: loaded as empty text")
    return {
        "sourcebooks": dict(sorted(books.items())),
        "totals": {k: sum(r[k] for r in books.values()) for k in
                   ("chapters_in_tree", "chapters_loaded", "snapshot_provisions", "loaded_provisions",
                    "sub_paragraph_units", "untyped", "empty_content")},
        "glossary": {"snapshot_terms": len(raw_glossary), "loaded_terms": len(entries),
                     "links_to_unknown_terms": len(glossary_module.unresolved_links(entries))},
        "failed_in_progress": sorted(progress.get("failed", {})),
    }


def format_report(result: dict) -> str:
    note = ["WARNING: partial snapshot: 'removed' counts only mean something for a full one", ""] if result["partial_snapshot"] else []
    lines = note + [("DRY RUN: nothing written" if result["dry_run"] else f"wrote {len(result['written'])} file(s)"),
             "", "delta by sourcebook (added / removed / changed provisions; chapters added / removed):"]
    for book, row in result["delta"].items():
        if any(row[k] for k in ("added", "removed", "changed", "chapters_added", "chapters_removed")):
            lines.append(f"  {book}: +{len(row['added'])} -{len(row['removed'])} ~{len(row['changed'])}"
                         f"  chapters +{row['chapters_added']} -{row['chapters_removed']}")
    g = result["glossary_delta"]
    if result.get("kept_unconfirmed"):
        lines.append("  kept, not confirmed gone (the tree lists them, the snapshot has no provisions): "
                     + ", ".join(result["kept_unconfirmed"]))
    lines.append(f"  Glossary: +{len(g['added'])} -{len(g['removed'])} ~{len(g['changed'])}")
    lines += ["", f"files that would be written: {len(result['would_write'])}", "", "counts by sourcebook "
              "(snapshot provisions / loaded / sub-paragraph units):"]
    for book, row in result["counts"]["sourcebooks"].items():
        lines.append(f"  {book}: {row['snapshot_provisions']} / {row['loaded_provisions']} / {row['sub_paragraph_units']}")
        lines += [f"      - {d}" for d in row["differences"]]
    lines.append(f"totals: {result['counts']['totals']}")
    lines.append(f"glossary: {result['counts']['glossary']}")
    return "\n".join(lines)
