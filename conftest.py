"""Suite-wide test configuration: a disk cache for poppler output.

The guidance tests ask `pdftotext` / `pdftohtml` for the same pages of the same PDFs hundreds
of times, in every xdist worker and on every run, and those subprocesses were most of the
suite's time. A call that only reads a PDF and prints to stdout is a pure function of the PDF's
bytes, the arguments and the poppler build, so its output is kept under `.pytest_cache/poppler/`
and reused. Nothing else is cached: a call that writes a file, fails, or is not in text mode
runs as before. Set LEXPARSER_NO_POPPLER_CACHE=1 to run poppler every time.

The gateway's index (gateway/index.py) is kept apart too: every process of a run (each xdist worker
has its own) gets a throwaway index file and checks it before every call, because tests point the
adapters at temporary folders and expect the next read to see them. A test of the start-up
behaviour sets LEX_INDEX_CHECK itself.
"""

import atexit
import functools
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

_CACHE = Path(__file__).resolve().parent / ".pytest_cache" / "poppler"
_TOOLS = {"pdftotext", "pdftohtml"}
_real_run = subprocess.run


@functools.cache
def _build() -> str:
    try:
        return _real_run(["pdftotext", "-v"], capture_output=True, text=True).stderr
    except FileNotFoundError:
        return ""


@functools.cache
def _digest(path: str, size: int, mtime_ns: int) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _key(cmd, kwargs):
    """A cache key, or None when this call is not a pure read-and-print of existing PDFs."""
    if not isinstance(cmd, (list, tuple)) or not cmd or cmd[0] not in _TOOLS:
        return None
    if shutil.which(cmd[0]) is None:
        return None  # poppler is not installed (or a test hid it): let the real call fail
    if not (kwargs.get("capture_output") and kwargs.get("text")) or kwargs.get("input") is not None:
        return None
    if set(kwargs) - {"capture_output", "text", "check", "encoding", "errors"}:
        return None
    args = [str(a) for a in cmd]
    if args[-1] != "-" and "-stdout" not in args:
        return None  # it writes a file: run it
    parts, pdfs = [], 0
    for arg in args:
        if arg.lower().endswith(".pdf"):
            try:
                stat = os.stat(arg)
            except OSError:
                return None
            parts.append("pdf:" + _digest(arg, stat.st_size, stat.st_mtime_ns))
            pdfs += 1
        else:
            parts.append(arg)
    if not pdfs or not _build():
        return None
    blob = json.dumps([_build(), parts, kwargs.get("encoding"), kwargs.get("errors")])
    return hashlib.sha256(blob.encode()).hexdigest()


def _cached_run(cmd, *args, **kwargs):
    key = None if args else _key(cmd, kwargs)
    if key is None:
        return _real_run(cmd, *args, **kwargs)
    path = _CACHE / key[:2] / key
    try:
        return subprocess.CompletedProcess(cmd, 0, path.read_text(encoding="utf-8"), "")
    except (OSError, UnicodeDecodeError):
        pass
    done = _real_run(cmd, **kwargs)
    if done.returncode == 0 and not done.stderr:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as handle:
                handle.write(done.stdout)
            os.replace(handle.name, path)  # atomic: workers race for the same key
        except OSError:
            pass
    return done


_INDEX_DIR = tempfile.mkdtemp(prefix="lex-index-")
atexit.register(shutil.rmtree, _INDEX_DIR, ignore_errors=True)
os.environ["LEX_INDEX_PATH"] = str(Path(_INDEX_DIR) / "lex.sqlite")
os.environ["LEX_INDEX_CHECK"] = "always"


def pytest_configure(config):
    if not os.environ.get("LEXPARSER_NO_POPPLER_CACHE"):
        subprocess.run = _cached_run
