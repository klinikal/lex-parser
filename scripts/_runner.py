"""Shared skeleton for scripts/regen_*_outputs.py and scripts/ingest_*_cli.py.

A regen script says only how to list its documents and how to regenerate one; this module
holds everything else, so every script behaves the same way:

* arguments are parsed BEFORE any work (`--help` prints usage and exits, an unknown argument
  is an error), `--only <id>` limits a run, `--dry-run` lists what would be regenerated and
  writes nothing;
* one document failing (an exception, or the invariant gate rejecting it) never stops the
  run, never replaces a good output with a failing one, and is logged with its traceback;
* a per-document line and a final summary are printed; the exit code is non-zero if any
  document failed, if nothing was regenerated, or if the gateway index could not be refreshed.

Outputs are written with `gated_write` (gate first, then write to a temporary file and rename),
so a crash or a failing parse leaves the previous file intact.
"""

import argparse
import json
import os
import sys
import traceback
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

OK, SKIP = "ok", "skip"


class Outcome(NamedTuple):
    """What regenerating one document did. `status` is "ok", "skip" (source not cached: not a
    failure) or anything else (a failure, `error` says why)."""

    status: str
    path: str | None = None
    error: str | None = None


def write_json_atomic(path, data) -> None:
    """Write `data` as indented UTF-8 JSON via a temporary file and `os.replace`."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def gated_write(path, data, problems=()) -> Outcome:
    """Write `data` to `path` only when the invariant gate found no `problems`; otherwise leave
    any existing file untouched and report "incomplete"."""
    if problems:
        shown = "; ".join(str(problem)[:300] for problem in list(problems)[:5])
        more = f" (+{len(problems) - 5} more)" if len(problems) > 5 else ""
        return Outcome("incomplete", None, f"{len(problems)} problem(s): {shown}{more}")
    write_json_atomic(path, data)
    return Outcome(OK, str(path))


def refresh_index():
    """Refresh the gateway index; returns (ok, message). Never raises."""
    try:
        from gateway import index

        result = index.refresh()
    except Exception as error:  # the index is a cache: its failure must be reported, not fatal here
        return False, f"{type(error).__name__}: {error}"
    if result:
        return True, f"index refreshed ({result.changed} source(s) changed)"
    return False, result.message() or "index not refreshed"


class Summary:
    """Counts outcomes and prints one line per document."""

    def __init__(self):
        self.ok, self.skipped, self.failed = 0, 0, []

    def add(self, key, outcome: Outcome) -> None:
        if outcome.status == OK:
            self.ok += 1
            print(f"{'ok':<11} {key}  {outcome.path or ''}".rstrip())
        elif outcome.status == SKIP:
            self.skipped += 1
            print(f"{'skip':<11} {key}: {outcome.error or 'source not fetched'}")
        else:
            self.failed.append(key)
            print(f"{'FAILED':<11} {key}: {outcome.status}: {outcome.error}", file=sys.stderr)


def finish(summary: Summary, *, refresh=True) -> int:
    """Print the summary, refresh the index when something was written, return the exit code."""
    print(f"\n{summary.ok} regenerated, {summary.skipped} skipped, {len(summary.failed)} failed")
    if summary.failed:
        print("failed: " + ", ".join(summary.failed), file=sys.stderr)
    code = 1 if summary.failed else 0
    if summary.ok == 0 and not summary.failed:
        print("NOTHING REGENERATED: no source is present, so this run proved nothing.", file=sys.stderr)
        code = 1
    if refresh and summary.ok:
        refreshed, message = refresh_index()  # the gateway's index follows the files just written
        print(message, file=sys.stdout if refreshed else sys.stderr)
        code = code or (0 if refreshed else 1)
    return code


def parse_args(parser, argv):
    try:
        return parser.parse_args(argv)
    except SystemExit as stop:  # --help (0) or a usage error (2): return the code, do no work
        return stop.code if isinstance(stop.code, int) else 2


def plain_parser(prog, doc) -> argparse.ArgumentParser:
    """A parser that accepts no arguments but `--help`."""
    return argparse.ArgumentParser(prog=prog, description=doc, formatter_class=argparse.RawDescriptionHelpFormatter)


def regen_parser(prog, doc) -> argparse.ArgumentParser:
    parser = plain_parser(prog, doc)
    parser.add_argument("--only", action="append", metavar="ID", help="regenerate only this document id (repeatable)")
    parser.add_argument("--dry-run", action="store_true", help="list what would be regenerated; write nothing")
    return parser


def select(documents: dict, only):
    """The documents named by `--only` (an id, or its last path component), in registry order."""
    if not only:
        return list(documents.items())
    chosen, unknown = [], []
    for wanted in only:
        hits = [k for k in documents if k == wanted or k.rsplit("/", 1)[-1] == wanted]
        (chosen if hits else unknown).append(hits[0] if hits else wanted)
    if unknown:
        raise SystemExit(f"unknown document id: {', '.join(unknown)} (see --dry-run for the list)")
    return [(k, documents[k]) for k in documents if k in chosen]


def regen_main(prog, doc, documents: dict, regen_one, argv=None, *, refresh=True) -> int:
    """Regenerate each of `documents` (id -> whatever `regen_one` needs) with `regen_one(id, item)
    -> Outcome`. An exception from `regen_one` is that document's failure, with its traceback."""
    parser = regen_parser(prog, doc)
    args = parse_args(parser, sys.argv[1:] if argv is None else argv)
    if isinstance(args, int):
        return args
    try:
        chosen = select(documents, args.only)
    except SystemExit as stop:
        print(f"{prog}: error: {stop.code}", file=sys.stderr)
        return 2
    if args.dry_run:
        for key, _item in chosen:
            print(f"would regenerate {key}")
        print(f"\n{len(chosen)} document(s); nothing written")
        return 0
    summary = Summary()
    try:
        for key, item in chosen:
            try:
                outcome = regen_one(key, item)
            except Exception as error:
                traceback.print_exc()
                outcome = Outcome("error", None, f"{type(error).__name__}: {error}")
            summary.add(key, outcome)
    finally:
        code = finish(summary, refresh=refresh)
    return code


def ingest_main(prog, doc, ingest_fn, reference_help, *, dated=False, argv=None, show=None) -> int:
    """The shared ingest CLI: `<reference> [--date YYYY-MM-DD] [--force]`; prints the result as JSON
    (or via `show(result)`) and exits 0 only when its status is "ok"."""
    parser = argparse.ArgumentParser(prog=prog, description=doc, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("reference", help=reference_help)
    if dated:
        parser.add_argument("--date", metavar="YYYY-MM-DD", help="the version in force on this date")
    parser.add_argument("--force", action="store_true", help="re-fetch and re-parse even if cached")
    args = parse_args(parser, sys.argv[1:] if argv is None else argv)
    if isinstance(args, int):
        return args
    kwargs = {"force": args.force}
    if dated:
        kwargs["date"] = args.date
    result = ingest_fn(args.reference, **kwargs)
    if show is None:
        print(json.dumps(result, indent=2, default=str))
    else:
        show(result)
    return 0 if result["status"] == "ok" else 1
