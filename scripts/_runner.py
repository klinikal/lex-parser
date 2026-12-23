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

Outputs are written by the sources' own gate-first writers (`common.atomic.write_gated_json`), the same
path as ingest: a failing parse lands in `<out>/_failed/` and the served file is left as it was.
"""

import argparse
import json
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


def gate_outcome(path, problems) -> Outcome:
    """The Outcome for a parse written by `common.atomic.write_gated_json`: `path` is where it went (the served
    file, or `_failed/` when `problems` is not empty)."""
    if not problems:
        return Outcome(OK, str(path))
    shown = "; ".join(str(problem)[:300] for problem in list(problems)[:5])
    more = f" (+{len(problems) - 5} more)" if len(problems) > 5 else ""
    return Outcome("gate_failed", str(path), f"{len(problems)} problem(s): {shown}{more}")


def result_outcome(result: dict) -> Outcome:
    """The Outcome for the result dict an ingest entry point returns."""
    return Outcome(result["status"], result.get("path"), result.get("error"))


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
            where = f" [parse kept at {outcome.path}]" if outcome.path else ""
            print(f"{'FAILED':<11} {key}: {outcome.status}: {outcome.error}{where}", file=sys.stderr)


def finish(summary: Summary) -> int:
    """Print the summary, refresh the index when something was written, return the exit code."""
    print(f"\n{summary.ok} regenerated, {summary.skipped} skipped, {len(summary.failed)} failed")
    if summary.failed:
        print("failed: " + ", ".join(summary.failed), file=sys.stderr)
    code = 1 if summary.failed else 0
    if summary.ok == 0 and not summary.failed:
        print("NOTHING REGENERATED: no source is present, so this run proved nothing.", file=sys.stderr)
        code = 1
    if summary.ok:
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
    """The documents named by `--only` (an id, or its last path component), in registry order. An unknown id,
    or a bare name that fits two ids, is an error."""
    if not only:
        return list(documents.items())
    chosen = set()
    for wanted in only:
        hits = [wanted] if wanted in documents else [k for k in documents if k.rsplit("/", 1)[-1] == wanted]
        if not hits:
            raise SystemExit(f"unknown document id: {wanted} (see --dry-run for the list)")
        if len(hits) > 1:
            raise SystemExit(f"ambiguous document id: {wanted} matches {' and '.join(hits)}; give the full id")
        chosen.add(hits[0])
    return [(k, documents[k]) for k in documents if k in chosen]


def regen_main(prog, doc, documents: dict, regen_one, argv=None) -> int:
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
        code = finish(summary)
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
