"""Find the cached chapter that holds a citation, by what the cache says rather than by rule.

`citation.derive_chapter_id` is a rule, and a few chapter ids cannot be derived by one: `MAR 5-A.1.1` is in
`mar5a2` (the rule says `mar5a`, a different chapter), `EMPS Ann 1` is in `emps2`, `COMP INTRO 1.1` in
`compintroa`. `locate` takes the rule's answer when that chapter holds the citation and otherwise looks through
the cached chapters of the same sourcebook for one that does. Reads the cache only; never fetches.
"""

import json
import re

from sources.fca import crawl
from sources.fca.citation import UnparsableCitation, derive_chapter_id

_SOURCEBOOK_RE = re.compile(r"^\s*([A-Za-z]+(?:-[A-Za-z]+)?)")
_names_cache: dict = {}  # path -> (mtime_ns, size, casefolded ProvisionNames, real ProvisionNames)


def _fold(text: str) -> str:
    return " ".join(text.casefold().split())


def _names(path) -> tuple[list[str], list[str]]:
    stat = path.stat()
    hit = _names_cache.get(path)
    if hit and hit[:2] == (stat.st_mtime_ns, stat.st_size):
        return hit[2], hit[3]
    data = json.loads(path.read_text(encoding="utf-8"))
    real = [p["ProvisionName"] for p in data.get("provision", []) if p.get("ProvisionName")]
    folded = [_fold(n) for n in real]
    _names_cache[path] = (stat.st_mtime_ns, stat.st_size, folded, real)
    return folded, real


def _match(path, wanted: str) -> str | None:
    """The citation spelled as the chapter spells it, if some provision in it is, or sits under, `wanted`."""
    folded, real = _names(path)
    for key, name in zip(folded, real):
        if key == wanted or key.startswith((wanted + ".", wanted + " ")):
            return name[:len(wanted)] if len(name) >= len(wanted) else name
    return None


def locate(citation: str) -> tuple[str, str] | None:
    """(chapter_id, provision_name) of the cached chapter holding `citation`, or None when no cached chapter does.

    The name is as the chapter spells it (`App`, `Sch`, `TP`, `Annex` keep the Handbook's casing)."""
    try:
        derived_id, derived_name = derive_chapter_id(citation)
        wanted = _fold(derived_name)
    except UnparsableCitation:
        derived_id, wanted = None, _fold(citation)
    root = crawl.FCA_CACHE_DIR
    if not root.exists():
        return None
    if derived_id:
        for path in sorted(root.glob(f"*/{derived_id}.json")):
            name = _match(path, wanted)
            if name:
                return derived_id, name
    code = _SOURCEBOOK_RE.match(citation)
    if not code:
        return None
    prefix = code[1].lower().replace("-", "")
    for folder in sorted(root.glob(f"{prefix}*")):
        if not folder.is_dir():
            continue
        for path in sorted(folder.glob("*.json")):
            if path.stem == derived_id:
                continue
            name = _match(path, wanted)
            if name:
                return path.stem, name
    return None
