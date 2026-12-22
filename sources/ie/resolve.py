"""Resolve an Irish legislation reference to what must be fetched. No network calls.

Two publishers, two shapes:

    Acts   revisedacts.lawreform.ie/eli/Y/act/N/revised/en/xml    Law Reform Commission, consolidated
           www.irishstatutebook.ie/eli/Y/act/N/enacted/en/xml     eISB, as enacted
    S.I.s  www.irishstatutebook.ie/eli/Y/si/N/made/en/html (+pdf) eISB, as made

An Act defaults to the revised (consolidated) text, which the Law Reform Commission publishes for
only some Acts: `fetch` falls back to the enacted text for an Act with no revision, and the
document says which it is (`version`). An explicit `@enacted` asks for the text as enacted and gets
its own slug (`act-2010-6@enacted`). S.I.s are only ever published as made; the Statute Book
does not consolidate them, so a request for a revised S.I. is refused rather than answered with
the text as made.

A section or other fragment in a URL is discarded: the whole instrument is always fetched.
"""

import re
from dataclasses import dataclass
from urllib.parse import urlsplit

_ALLOWED_HOSTS = {
    "irishstatutebook.ie",
    "www.irishstatutebook.ie",
    "revisedacts.lawreform.ie",
    "www.revisedacts.lawreform.ie",
}

# Short titles of the instruments in scope, for a caller who has a name and not a number.
ALIASES = {
    "criminal justice (money laundering and terrorist financing) act 2010": ("act", "2010", "6"),
    "data protection act 2018": ("act", "2018", "7"),
    "central bank (supervision and enforcement) act 2013": ("act", "2013", "26"),
    "criminal justice (money laundering and terrorist financing) (amendment) act 2021": ("act", "2021", "3"),
    "european union (payment services) regulations 2018": ("si", "2018", "6"),
    "european communities (electronic money) regulations 2011": ("si", "2011", "183"),
    "european union (markets in crypto-assets) regulations 2024": ("si", "2024", "607"),
    "european union (markets in financial instruments) regulations 2017": ("si", "2017", "375"),
    "central bank (individual accountability framework) act 2023": ("act", "2023", "5"),
}

# Short titles that also name another jurisdiction's law. A bare title still resolves here (the
# caller's model picks the source it means), but the gateway warns on every answer from these
# documents and stamps the jurisdiction on every provision. An "(Ireland)" qualifier is accepted.
AMBIGUOUS_TITLES = {"data protection act 2018": "the UK Data Protection Act 2018 (ukpga/2018/12)"}
_QUALIFIER_RE = re.compile(r"\s*\((?:ireland|ie)\)$")


class UnresolvableReference(Exception):
    """The reference does not look like Irish legislation, or asks for a version that is not served."""


@dataclass(frozen=True)
class Ref:
    kind: str                 # "act" | "si"
    year: str
    number: str
    version: str | None       # None: the default for the kind; "enacted" asked for explicitly

    @property
    def id(self) -> str:
        return f"{self.kind}/{self.year}/{self.number}"

    @property
    def slug(self) -> str:
        base = f"{self.kind}-{self.year}-{self.number}"
        return base + "@enacted" if self.version == "enacted" else base

    def urls(self) -> dict:
        """The URLs this reference can be fetched from, by cache version."""
        y, n = self.year, self.number
        if self.kind == "si":
            base = f"https://www.irishstatutebook.ie/eli/{y}/si/{n}/made/en"
            return {"made": {"html": f"{base}/html", "pdf": f"{base}/pdf"}}
        enacted = {"xml": f"https://www.irishstatutebook.ie/eli/{y}/act/{n}/enacted/en/xml"}
        if self.version == "enacted":
            return {"enacted": enacted}
        return {"revised": {"xml": f"https://revisedacts.lawreform.ie/eli/{y}/act/{n}/revised/en/xml"}, "enacted": enacted}


_BARE_RE = re.compile(r"^(?P<kind>act|si)/(?P<year>\d{4})/(?P<number>\d+)(?:@(?P<version>\w+))?$", re.I)
_ELI_RE = re.compile(
    r"^/eli/(?P<year>\d{4})/(?P<kind>act|si)/(?P<number>\d+)"
    r"(?P<rest>(?:/[A-Za-z0-9_.-]+)*)/?$"
)
_OLD_ACT_RE = re.compile(r"^/(?P<year>\d{4})/en/act/pub/(?P<number>\d{1,4})(?:/[\w.-]*)?$")
_OLD_SI_RE = re.compile(r"^/(?P<year>\d{4})/en/si/(?P<number>\d{1,4})(?:\.html?)?$")
_SI_TEXT_RE = re.compile(r"^(?:s\.?\s?i\.?)\s*(?:no\.?\s*)?(?P<a>\d+)\s*(?:of|/)\s*(?P<b>(?:19|20)\d{2})$", re.I)
_ACT_TEXT_RE = re.compile(r"^(?:act\s+|no\.?\s*)(?P<a>\d+)\s*(?:of|/)\s*(?P<b>\d{4})$", re.I)
_ACT_NUM_FIRST_RE = re.compile(r"^act\s*(?P<a>\d+)\s*(?:of|/)\s*(?P<b>\d{4})$", re.I)
_FRAGMENT_WORDS = {"section", "schedule", "part", "chapter", "regulation", "article", "paragraph", "subsection"}


def _version_from(reference: str, kind: str, words: list[str]) -> str | None:
    """The version a URL tail asks for. `revised` is the Act default; anything the source
    does not serve is refused (it would otherwise be recorded as something else)."""
    for word in words:
        low = word.lower()
        if low == "revised":
            if kind == "si":
                raise UnresolvableReference(
                    f"{reference!r}: the Statute Book publishes statutory instruments only as made; "
                    "there is no revised text to fetch"
                )
        elif low in ("enacted", "made"):
            if low == "enacted" and kind == "si":
                raise UnresolvableReference(f"{reference!r}: a statutory instrument is 'made', not 'enacted'")
            if low == "made" and kind == "act":
                raise UnresolvableReference(f"{reference!r}: an Act is 'enacted', not 'made'")
            if low == "enacted":
                return "enacted"
        elif re.fullmatch(r"\d{4}-\d{2}-\d{2}", word) or re.fullmatch(r"\d{8}", word):
            raise UnresolvableReference(
                f"{reference!r}: point-in-time versions are not supported (the Law Reform Commission "
                "serves only its current revision)"
            )
    return None


def resolve(reference: str) -> Ref:
    """Return the `Ref` for an Irish reference: a URL, "act/2010/6", "si/2018/6", "S.I. No. 6 of
    2018", "Act 6 of 2010", or the short title of an instrument in scope."""
    if not reference or not reference.strip():
        raise UnresolvableReference("empty reference")
    ref = reference.strip()

    title = re.sub(r"\s+", " ", ref.lower()).rstrip(".")
    title = _QUALIFIER_RE.sub("", title)
    alias = ALIASES.get(title)
    if alias:
        return Ref(alias[0], alias[1], alias[2], None)

    bare = _BARE_RE.match(ref)
    if bare:
        kind = bare.group("kind").lower()
        version = (bare.group("version") or "").lower()
        if version and version not in ("enacted", "revised", "made"):
            raise UnresolvableReference(f"{reference!r}: unknown version {version!r}")
        return Ref(kind, bare.group("year"), bare.group("number"), _version_from(reference, kind, [version] if version else []))

    text = _SI_TEXT_RE.match(ref)
    if text:
        return Ref("si", text.group("b"), text.group("a"), None)
    text = _ACT_NUM_FIRST_RE.match(ref) or _ACT_TEXT_RE.match(ref)
    if text:
        return Ref("act", text.group("b"), text.group("a"), None)

    if ref.startswith("//"):
        candidate = f"https:{ref}"
    elif re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", ref):
        candidate = ref
    else:
        candidate = f"https://{ref}"
    try:
        parsed = urlsplit(candidate)
        host = parsed.hostname
        _ = parsed.port
    except ValueError:
        raise UnresolvableReference(f"{reference!r} is a malformed URL") from None
    if host == "eur-lex.europa.eu":
        raise UnresolvableReference(f"{reference!r} is a EUR-Lex reference: use sources.eu.resolve instead")
    if host in ("legislation.gov.uk", "www.legislation.gov.uk"):
        raise UnresolvableReference(f"{reference!r} is a UK reference: use sources.uk.resolve instead")
    if parsed.scheme.lower() not in ("http", "https") or host not in _ALLOWED_HOSTS:
        raise UnresolvableReference(f"{reference!r} is not an irishstatutebook.ie or revisedacts.lawreform.ie URL")
    if parsed.query:
        raise UnresolvableReference(f"{reference!r} has a query string, which selects a text this parser does not model")

    eli = _ELI_RE.match(parsed.path)
    if eli:
        kind = eli.group("kind")
        tail = [w for w in eli.group("rest").split("/") if w]
        known = {"revised", "enacted", "made", "en", "xml", "html", "pdf", "gle", "ga"}
        for word in tail:
            low = word.lower()
            if low in known or low in _FRAGMENT_WORDS or re.fullmatch(r"[\w.-]{1,12}", word):
                continue
            raise UnresolvableReference(f"{reference!r}: unrecognised path segment {word!r}")
        if "ga" in (w.lower() for w in tail) or "gle" in (w.lower() for w in tail):
            raise UnresolvableReference(f"{reference!r}: only the English text is supported")
        return Ref(kind, eli.group("year"), eli.group("number"), _version_from(reference, kind, tail))
    old = _OLD_ACT_RE.match(parsed.path)
    if old:
        return Ref("act", old.group("year"), str(int(old.group("number"))), None)
    old = _OLD_SI_RE.match(parsed.path)
    if old:
        return Ref("si", old.group("year"), str(int(old.group("number"))), None)
    raise UnresolvableReference(
        f"{reference!r} is not a recognised Irish legislation reference "
        "(expected e.g. 'act/2010/6', 'si/2018/6', 'S.I. No. 6 of 2018' or an irishstatutebook.ie URL)"
    )
