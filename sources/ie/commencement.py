"""Extract explicit calendar-date commencements from Irish S.I. commencement clauses.

Only positive lists of Regulation references are interpreted. General commencement,
exceptions, conditional dates and amendments to other instruments are deliberately left
unspecified; no date is inferred from the date of making.
"""
import re
from datetime import datetime

_REF = r"Regulations?\s+\d+[A-Za-z]?(?:\(\d+[A-Za-z]?\))?"
_BARE = r"\d+[A-Za-z]?(?:\(\d+[A-Za-z]?\))?"  # "Regulations 5 and 6": only the first member repeats the word
_CLAUSE = re.compile(
    rf"^\s*(?P<refs>{_REF}(?:\s*(?:,|and)\s*(?:{_REF}|{_BARE}))*)\s+shall come into operation on\s+"
    r"(?P<date>\d{1,2}\s+[A-Za-z]+\s+\d{4})\s*\.\s*$", re.I,
)
_REFERENCE = re.compile(r"(?:Regulations?\s+|(?:,|and)\s*)(\d+[A-Za-z]?)(?:\((\d+[A-Za-z]?)\))?", re.I)


def apply_explicit_commencements(articles: list[dict]) -> None:
    """Set a date only on a uniquely identified, explicitly listed regulation or paragraph."""
    dates: dict[tuple[str, str | None], set[str]] = {}
    for article in articles:
        if not re.search(r"\bcommencement\b", article.get("title") or "", re.I):
            continue
        for paragraph in article.get("paragraphs", []):
            nodes = [paragraph, *paragraph.get("points", [])]
            for node in nodes:
                match = _CLAUSE.fullmatch(node.get("text", ""))
                if not match:
                    continue
                try:
                    date = datetime.strptime(match["date"], "%d %B %Y").date().isoformat()
                except ValueError:
                    continue
                for ref in _REFERENCE.finditer(match["refs"]):
                    dates.setdefault((ref[1], ref[2]), set()).add(date)
    for (number, subnumber), values in dates.items():
        if len(values) != 1:
            continue
        matching = [a for a in articles if a.get("number") == number]
        if len(matching) != 1:
            continue
        targets = matching if subnumber is None else [p for p in matching[0].get("paragraphs", []) if p.get("number") == subnumber]
        if len(targets) == 1:
            targets[0]["in_force_from"] = next(iter(values))
