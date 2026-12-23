"""Convert the in-scope slice of the mirror into output/se/.

One pass per dump, rather than the per-document scan `ingest()` does: an
on-demand ingest re-reads a 44-83 MB gzip to find one line, which is fine for
one document and absurd for hundreds.

Scope is declared in sources/se/scope.py, not here — see that module for why
the whole corpus is not converted.

    python -m sources.se.scripts.convert              # the declared scope
    python -m sources.se.scripts.convert 2015:1016    # plus named extras
    python -m sources.se.scripts.convert --list       # what would be converted

Unconditional, like scripts/regen_eu_outputs.py: every in-scope file is
rewritten every run. A stable output across runs is the reproducibility proof;
skipping existing files would make "no change" indistinguishable from "did not
run" — CLAUDE.md records two occasions where outputs silently drifted.
"""

import gzip
import json
import sys
import time

from common.atomic import write_gated_json
from sources.se.invariants import check_se_document
from common.paths import OUTPUT_DIR, SOURCE_DIR
from gateway.adapters import se as se_adapter
from sources.se.artifact import UnmappedNode
from sources.se.export import to_json
from sources.se.resolve import slug
from sources.se.scope import SEED_STATUTES, empowering_statutes, is_in_scope_agency

SE_SOURCE_DIR = SOURCE_DIR / "se"
SE_OUTPUT_DIR = OUTPUT_DIR / "se"
AGENCY_DUMP = SE_SOURCE_DIR / "foreskrift.ndjson.gz"
SFS_DUMP = SE_SOURCE_DIR / "sfs.ndjson.gz"


def _document_id(artifact):
    return (artifact.get("uri") or "").replace("https://lagen.nu/", "")


def _write(artifact, document_id, report):
    try:
        data = to_json(artifact, document_id)
    except UnmappedNode as error:
        # A deliberate refusal (parallel-language convention text), not a
        # failure. Counted and named so the gap stays visible.
        report["refused"].append((document_id, str(error).split(" — ")[0]))
        return False
    # The gate: build what the gateway adapter would serve from the JSON as it will be written and prove every
    # source text node reaches it. Checking the export instead would miss the export->served gap, which is
    # where two of three content losses lived. A failing parse goes to output/se/_failed/, never to the served
    # directory, and an existing good file stays.
    problems = check_se_document(artifact, se_adapter.build_provisions(json.loads(json.dumps(data)), document_id))
    write_gated_json(SE_OUTPUT_DIR, slug(document_id), data, problems)
    if problems:
        report["unserved"].append((document_id, problems))
    report["graphics_omitted"] += data["graphics_omitted"]
    # What this run actually wrote. Callers must not infer it by listing the
    # output directory afterwards: the directory also holds documents ingested
    # on demand outside the scope, so a listing cannot distinguish the two.
    report["converted"].add(document_id)
    return True


def convert(extra_ids=(), list_only=False):
    report = {"agency": 0, "statutes": 0, "refused": [], "graphics_omitted": 0,
              "missing": [], "converted": set(), "unserved": []}
    if not AGENCY_DUMP.exists() or not SFS_DUMP.exists():
        print(
            f"mirror not found under {SE_SOURCE_DIR} — see sources/se/README.md",
            file=sys.stderr,
        )
        return None

    # Pass 1: agency regulations. Collects the statutes they are made under,
    # which is why this runs before the SFS pass.
    wanted_statutes = set(SEED_STATUTES) | set(extra_ids)
    with gzip.open(AGENCY_DUMP, "rt", encoding="utf-8") as handle:
        for line in handle:
            artifact = json.loads(line)
            if not is_in_scope_agency(artifact.get("fs")):
                continue
            wanted_statutes |= empowering_statutes(artifact)
            if list_only:
                report["agency"] += 1
                continue
            if _write(artifact, _document_id(artifact), report):
                report["agency"] += 1

    if list_only:
        print(f"{report['agency']} agency regulations")
        print(f"{len(wanted_statutes)} statutes:")
        for document_id in sorted(wanted_statutes):
            print(f"  {document_id:<12} {SEED_STATUTES.get(document_id, '(empowering statute)')}")
        return report

    # Pass 2: the statutes, in one sweep.
    seen = set()
    with gzip.open(SFS_DUMP, "rt", encoding="utf-8") as handle:
        for line in handle:
            artifact = json.loads(line)
            document_id = _document_id(artifact)
            if document_id not in wanted_statutes:
                continue
            seen.add(document_id)
            if _write(artifact, document_id, report):
                report["statutes"] += 1
    report["missing"] = sorted(wanted_statutes - seen)
    return report


def main(argv):
    list_only = "--list" in argv
    extras = [a for a in argv if not a.startswith("--")]
    started = time.time()
    report = convert(extras, list_only=list_only)
    if report is None:
        return 2
    if list_only:
        return 0

    print(f"{report['agency']} agency regulations + {report['statutes']} statutes "
          f"-> {SE_OUTPUT_DIR} in {time.time() - started:.1f}s")
    if report["graphics_omitted"]:
        print(f"{report['graphics_omitted']} graphics omitted (no text alternative)")
    for document_id, reason in report["refused"]:
        print(f"refused {document_id}: {reason}")
    for document_id in report["missing"]:
        print(f"not in mirror: {document_id}")
    for document_id, problems in report["unserved"]:
        print(f"UNSERVED {document_id}: {len(problems)} source text node(s) missing from the gateway")
        for problem in problems[:5]:
            print(f"    {problem}")
    if report["unserved"]:
        print(f"FAIL: {len(report['unserved'])} document(s) with unserved source text", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
