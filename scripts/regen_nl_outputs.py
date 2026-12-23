"""Rewrite every Dutch output from its cached toestand XML (no network).

Same contract as regen_uk_outputs.py: unconditional, no skip-if-exists, and the invariant runs on
each before anything is written; a failing document keeps its previous output (its parse goes to output/nl/_failed/) and the exit
status is non-zero. `--only <slug>` regenerates one document, `--dry-run` lists them.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from common.paths import SOURCE_DIR  # noqa: E402
from scripts._runner import Outcome, gate_outcome, regen_main  # noqa: E402
from sources.nl.ingest import write_checked  # noqa: E402


def regenerate(slug, xml):
    try:
        path, _data, problems = write_checked(xml, slug)  # the ingest path: gate, then write
    except NotImplementedError as error:
        return Outcome("unsupported", None, str(error))
    return gate_outcome(path, problems)


def main(argv=None):
    return regen_main("regen_nl_outputs.py", __doc__,
                      {xml.stem: xml for xml in sorted((SOURCE_DIR / "nl").glob("*.xml"))}, regenerate, argv)


if __name__ == "__main__":
    sys.exit(main())
