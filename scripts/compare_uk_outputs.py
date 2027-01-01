"""Re-parse every cached UK source file into a temporary directory and compare it with a baseline directory.

    .venv/bin/python scripts/compare_uk_outputs.py --baseline <dir of <slug>.json> [--source <dir of <slug>.xml>]

The baseline is produced the same way by the code to compare against (for example a checkout of `origin/main`
running this script with `--write <dir>`). The cached law itself (`source_documents/`) is not in the repository:
this only works where those files exist. Nothing is written to `output/`. Exit status is 1 when a document that
exists in the baseline differs byte for byte, or fails its gate; documents with no baseline are listed as new.
"""

import argparse
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from common.atomic import write_json_atomic  # noqa: E402
from common.paths import SOURCE_DIR  # noqa: E402
from sources.uk.clml import load  # noqa: E402
from sources.uk.export import to_json  # noqa: E402
from sources.uk.invariants import check_uk_document  # noqa: E402


def parse_all(source: Path, out: Path) -> dict[str, str]:
    """slug -> "ok", "gate_failed" or "error: ..."; the JSON is written whether or not the gate passes."""
    status = {}
    for xml in sorted(source.glob("*.xml")):
        try:
            data = to_json(xml)
            problems = check_uk_document(load(xml), data)
        except Exception as error:  # reported, never hidden
            status[xml.stem] = f"error: {type(error).__name__}: {str(error)[:80]}"
            continue
        write_json_atomic(out / f"{xml.stem}.json", data)
        status[xml.stem] = "gate_failed" if problems else "ok"
    return status


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--baseline", type=Path, help="directory of baseline <slug>.json files")
    parser.add_argument("--source", type=Path, default=SOURCE_DIR / "uk", help="directory of cached <slug>.xml")
    parser.add_argument("--write", type=Path, help="write the re-parse here (to make a baseline) instead of comparing")
    args = parser.parse_args()
    if bool(args.baseline) == bool(args.write):
        parser.error("give exactly one of --baseline and --write")
    with tempfile.TemporaryDirectory() as tmp:
        out = args.write or Path(tmp)
        out.mkdir(parents=True, exist_ok=True)
        status = parse_all(args.source, out)
        if args.write:
            print(f"wrote {len(status)} parse(s) to {out}")
            return 0
        failed = 0
        for slug, state in status.items():
            base, mine = args.baseline / f"{slug}.json", out / f"{slug}.json"
            if state.startswith("error") and not base.exists():
                verdict = state
            elif not base.exists():
                verdict = f"new (no baseline), {state}"
            elif not mine.exists():
                verdict, failed = state, failed + 1
            elif base.read_bytes() == mine.read_bytes():
                verdict = f"identical, {state}"
            else:
                verdict, failed = f"DIFFERENT, {state}", failed + 1
            print(f"{slug}: {verdict}")
        return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
