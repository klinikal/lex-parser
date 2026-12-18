"""Turn a Canadian federal-law reference into a repo path and a document id.

Source: https://github.com/justicecanada/laws-lois-xml (Open Government
Licence - Canada). English files live under eng/acts/ and eng/regulations/.

document_id is the citation a caller holds, with the characters a filename
cannot carry replaced only in the file stem:

    "B-1.01"            Act (consolidated number, R.S.C. 1985 or later chapters)
    "SOR/2002-184"      Statutory Regulations
    "SI/2000-100"       Statutory Instruments
    "C.R.C., c. 870"    Consolidated Regulations of Canada

File stem: "B-1.01", "SOR-2002-184", "SI-2000-100", "C.R.C.,_c._870".
"""

import re
import urllib.parse

REPO = "justicecanada/laws-lois-xml"
REPO_URL = f"https://github.com/{REPO}"
LAWS_SITE = "https://laws-lois.justice.gc.ca"

_ACT_RE = re.compile(r"^[A-Z]{1,3}-\d+(?:\.\d+)*$")
_REG_RE = re.compile(r"^(SOR|SI)[/\- ](\d{2,4})-(\d+)$")
_CRC_RE = re.compile(r"^C\.?R\.?C\.?,?\s*(?:c\.|chapter)?\s*_?(\d+)$", re.I)
_PINPOINT_RE = re.compile(r"^(?P<doc>.+?)\s*,?\s+(?:s\.?|ss\.?|section)\s*(?P<pin>\d[\w.]*(?:\([\w.]+\))*)$", re.I)


class UnresolvableReference(ValueError):
    """The reference is not a recognisable Canadian federal Act or regulation."""


def _strip(reference):
    ref = reference.strip()
    if "://" in ref:
        path = urllib.parse.unquote(urllib.parse.urlparse(ref).path)
        found = re.search(r"/(?:eng|fra)/(?:acts|regulations|lois|reglements)/([^/]+?)(?:\.xml)?(?:/|$)", path)
        if not found:
            found = re.search(r"/(?:acts|regulations)/([^/]+?)\.xml$", path)
        if not found:
            raise UnresolvableReference(f"{reference!r}: not a laws-lois or laws-lois-xml URL")
        ref = found.group(1)
    return ref.replace("_", " ").strip()


def _canonical(core):
    """(kind, document_id) for a bare reference, or None."""
    upper = core.upper()
    if _ACT_RE.match(upper):
        return "act", upper
    found = _REG_RE.match(upper)
    if found:
        return "regulation", f"{found.group(1)}/{found.group(2)}-{found.group(3)}"
    found = _CRC_RE.match(core)
    if found:
        return "regulation", f"C.R.C., c. {found.group(1)}"
    return None


def parse_reference(reference):
    """(kind, document_id, pinpoint-or-None). Raises UnresolvableReference."""
    ref = _strip(reference)
    pinpoint = None
    found = _canonical(ref)
    if found is None:
        match = _PINPOINT_RE.match(ref)
        if match:
            found = _canonical(match.group("doc").strip())
            pinpoint = match.group("pin")
    if found is None:
        raise UnresolvableReference(
            f"{reference!r}: expected an Act number like B-1.01, SOR/2002-184, SI/2000-100 or C.R.C., c. 870"
        )
    return found[0], found[1], pinpoint


def stem(document_id):
    return document_id.replace("/", "-").replace(" ", "_")


def document_id_for_stem(file_stem):
    """Inverse of stem()."""
    if file_stem.startswith("C.R.C."):
        return file_stem.replace("_", " ")
    for prefix in ("SOR-", "SI-"):
        if file_stem.startswith(prefix):
            return prefix[:-1] + "/" + file_stem[len(prefix):]
    return file_stem


def resolve(reference):
    """(kind, document_id, repo_path, pinpoint). repo_path e.g. 'eng/acts/B-1.01.xml'."""
    kind, document_id, pinpoint = parse_reference(reference)
    folder = "acts" if kind == "act" else "regulations"
    return kind, document_id, f"eng/{folder}/{stem(document_id)}.xml", pinpoint


def pinpoint_label(pinpoint):
    """'5(1)(a)' -> 'section 5(1)(a)' (Canadian regulations and Acts both say section)."""
    return f"section {pinpoint}" if pinpoint else None


def laws_url(kind, document_id):
    folder = "acts" if kind == "act" else "regulations"
    return f"{LAWS_SITE}/eng/{folder}/{urllib.parse.quote(stem(document_id))}/index.html"
