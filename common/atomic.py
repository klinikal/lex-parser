"""Write a file so a reader never sees half of it.

Every output document and every fetched source is written through here: the bytes go to a temp file in the
same directory, are flushed and fsync'd, then `os.replace` swaps them in. A crash, a full disk or an
exception leaves the previous file (if any) untouched and no temp file behind.
"""

import json
import os
from pathlib import Path


def write_bytes_atomic(path, data: bytes) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    try:
        with open(tmp, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
    return path


def write_text_atomic(path, text: str, encoding: str = "utf-8") -> Path:
    return write_bytes_atomic(path, text.encode(encoding))


def write_json_atomic(path, data, *, sort_keys: bool = False, trailing_newline: bool = False) -> Path:
    """The repo's JSON layout: indent 2, non-ASCII kept."""
    text = json.dumps(data, indent=2, ensure_ascii=False, sort_keys=sort_keys)
    return write_text_atomic(path, text + "\n" if trailing_newline else text)


FAILED_DIRNAME = "_failed"


def write_gated_json(out_dir, slug: str, data, problems, *, trailing_newline: bool = False) -> Path:
    """Write a parsed document where the gate's verdict says it belongs; return the path written.

    No problems: `<out_dir>/<slug>.json` (the directory the gateway reads), and any earlier failing parse of
    the same document under `_failed/` is removed. Problems: `<out_dir>/_failed/<slug>.json` for inspection;
    the served file, if there is one, is left exactly as it was. The gateway globs `<out_dir>/*.json` only,
    so `_failed/` is never served."""
    out_dir = Path(out_dir)
    failed = out_dir / FAILED_DIRNAME / f"{slug}.json"
    if problems:
        return write_json_atomic(failed, data, trailing_newline=trailing_newline)
    served = write_json_atomic(out_dir / f"{slug}.json", data, trailing_newline=trailing_newline)
    failed.unlink(missing_ok=True)
    return served


def kept_existing(out_dir, slug: str) -> dict:
    """For a gate-failed ingest result: is a previously served file still being served, and from when."""
    from datetime import datetime, timezone

    served = Path(out_dir) / f"{slug}.json"
    if not served.exists():
        return {"kept_existing": False}
    modified = datetime.fromtimestamp(served.stat().st_mtime, timezone.utc).date().isoformat()
    return {"kept_existing": True, "kept_existing_modified": modified}


def failed_parse_note(served_path) -> str | None:
    """Words for a not-cached answer when the document was ingested but its parse failed the gate."""
    served = Path(served_path)
    failed = served.parent / FAILED_DIRNAME / served.name
    if failed.exists():
        return (f"this document was ingested but its parse failed the gate, so it is not served; the parse is "
                f"kept at {FAILED_DIRNAME}/{served.name} for inspection (ingest again with force once the cause is fixed)")
    return None
