"""Rewrite every Dutch output from its cached toestand XML (no network).

Same contract as regen_uk_outputs.py: unconditional, no skip-if-exists, and the
invariant runs on each. Exit status is non-zero if any document fails it.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from common.paths import SOURCE_DIR  # noqa: E402
from sources.nl.ingest import verify, write  # noqa: E402


def main():
    failures = 0
    for xml in sorted((SOURCE_DIR / "nl").glob("*.xml")):
        try:
            path, data = write(xml, xml.stem)
        except NotImplementedError as error:
            failures += 1
            print(f"FAILED {xml.stem}: {error}", file=sys.stderr)
            continue
        problems = verify(xml, data)
        print(f"wrote {path}" + (f"  INCOMPLETE: {problems}" if problems else ""))
        failures += bool(problems)
    return 1 if failures else 0


if __name__ == "__main__":
    from gateway import index

    status = main()
    index.refresh()  # the gateway's index follows the files just written
    sys.exit(status)
