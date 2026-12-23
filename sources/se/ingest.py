"""Public entry point: resolve a Swedish reference, read the mirror, write JSON.

Mirrors sources/uk/ingest.py, including its convention of returning a status
dict rather than raising.

Unlike the other three sources this performs NO network call. Sweden is served
from the local lagen.nu mirror under source_documents/se/ (see
sources/se/README.md for the two curl commands that create it), so an ingest
is a read, a map and a write. A missing mirror is reported as a status, not a
crash, because the caller is usually an agent that has to explain itself.
"""

import gzip
import json
import logging

from common.atomic import kept_existing, write_gated_json
from sources.se.invariants import check_se_document
from common.paths import OUTPUT_DIR, SOURCE_DIR
from gateway.adapters import se as se_adapter
from sources.se.artifact import UnmappedNode
from sources.se.export import to_json
from sources.se.resolve import UnresolvableReference, resolve, slug

SE_SOURCE_DIR = SOURCE_DIR / "se"
SE_OUTPUT_DIR = OUTPUT_DIR / "se"
log = logging.getLogger(__name__)
DUMPS = {"sfs": "sfs.ndjson.gz", "agency": "foreskrift.ndjson.gz"}


def _error(status, message, doc_id=None, path=None):
    return {"status": status, "id": doc_id, "path": path, "error": str(message)}


def find_in_mirror(document_id, uri):
    """Stream the relevant dump for one document. Returns the artifact or None.

    Which dump is decided by the id shape: a bare "year:number" is a statute,
    anything with a series prefix is an agency regulation.
    """
    dump = SE_SOURCE_DIR / (DUMPS["sfs"] if "/" not in document_id else DUMPS["agency"])
    if not dump.exists():
        raise FileNotFoundError(dump)
    # Cheap pre-filter: the uri appears verbatim in its own line, and a plain
    # substring test over 44-83 MB is far quicker than parsing every line.
    needle = f'"{uri}"'
    with gzip.open(dump, "rt", encoding="utf-8") as handle:
        for line in handle:
            if needle not in line:
                continue
            doc = json.loads(line)
            if doc.get("uri") == uri:
                return doc
    return None


def ingest(reference: str, force: bool = False) -> dict:
    try:
        document_id, uri = resolve(reference)
    except UnresolvableReference as error:
        return _error("error", error)

    out_path = SE_OUTPUT_DIR / f"{slug(document_id)}.json"
    if out_path.exists() and not force:
        return {"status": "ok", "id": document_id, "path": str(out_path), "error": None}

    try:
        artifact = find_in_mirror(document_id, uri)
    except FileNotFoundError as missing:
        return _error(
            "error",
            f"mirror not found at {missing} — see sources/se/README.md for the two curl commands",
            document_id,
        )

    if artifact is None:
        return _error("not_found", f"{document_id} is not in the local mirror", document_id)

    try:
        data = to_json(artifact, document_id)
    except UnmappedNode as error:
        # A deliberate refusal, not a crash: the document contains something
        # this mapper will not silently flatten. Distinct status so a caller
        # can tell it apart from a genuine failure.
        return _error("unsupported", error, document_id)
    except Exception as error:
        log.exception("se ingest: mapping %s failed", document_id)
        return _error("error", f"{type(error).__name__}: {error}", document_id)

    # Same gate as the bulk converter: the output must serve every text node of the source. It runs on the
    # provisions the adapter builds from `data`, before anything is written. A failing parse goes to
    # output/se/_failed/ (not served) and an existing good file is left as it was.
    try:
        problems = check_se_document(artifact, se_adapter.build_provisions(json.loads(json.dumps(data)), document_id))
    except Exception as error:
        log.exception("se ingest: gate on %s raised", document_id)
        return _error("error", f"{type(error).__name__}: {error}", document_id)
    out_path = write_gated_json(SE_OUTPUT_DIR, slug(document_id), data, problems)
    if problems:
        return {
            **_error(
                "gate_failed",
                f"{len(problems)} source text node(s) unserved by the gateway; first: {problems[0]}",
                document_id,
                str(out_path),
            ),
            **kept_existing(SE_OUTPUT_DIR, slug(document_id)),
        }
    return {"status": "ok", "id": document_id, "path": str(out_path), "error": None}
