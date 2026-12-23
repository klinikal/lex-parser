"""Bulk-load the whole FCA Handbook.

    .venv/bin/python sources/fca/scripts/bulk.py pull --snapshot DIR [--chapters cobs4,prin1] [--retry-failed]
    .venv/bin/python sources/fca/scripts/bulk.py load --snapshot DIR [--out DIR] [--dry-run] [--prune] [--json]

`pull` needs the network and FCA_HANDBOOK_API_TOKEN; `load` works from the snapshot alone and
prints the delta against what is already in the output folder.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # repo root

from sources.fca import bulk  # noqa: E402


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    pull = sub.add_parser("pull")
    pull.add_argument("--snapshot", required=True, type=Path)
    pull.add_argument("--chapters", help="comma-separated chapter ids (default: every chapter in the tree)")
    pull.add_argument("--pace", type=float, default=0.5)
    pull.add_argument("--retry-failed", action="store_true")
    pull.add_argument("--max-consecutive-errors", type=int, default=5,
                      help="stop the run after this many chapters in a row fail (the API is down); the next run resumes")
    load = sub.add_parser("load")
    load.add_argument("--snapshot", required=True, type=Path)
    load.add_argument("--out", type=Path, help="default: output/fca")
    load.add_argument("--dry-run", action="store_true")
    load.add_argument("--prune", action="store_true", help="delete cached chapters the API tree no longer lists")
    load.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "pull":
        chapters = args.chapters.split(",") if args.chapters else None
        result = bulk.pull(args.snapshot, chapters, args.pace, args.retry_failed,
                           max_consecutive_errors=args.max_consecutive_errors)
        print(json.dumps(result))
        if result.get("aborted"):
            print(f"ABORTED: {args.max_consecutive_errors} chapters in a row failed, so the API looks down; "
                  f"{len(result['not_attempted'])} chapter(s) were not attempted. Run pull again to resume.", file=sys.stderr)
        if result["errors"]:
            print(f"{len(result['errors'])} chapter(s) failed and will be retried by the next pull: "
                  + ", ".join(sorted(result["errors"])), file=sys.stderr)
            return 1
        return 0
    result = bulk.load(args.snapshot, args.out, args.dry_run, args.prune)
    print(json.dumps(result, indent=1) if args.json else bulk.format_report(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
