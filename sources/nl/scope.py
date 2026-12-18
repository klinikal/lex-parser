"""The Dutch financial-services instruments this source is validated against.

An offline table, so the gateway can recognise "Wft 3:17a" without a network
call. Anything else is reachable by BWBR id, wetten.overheid.nl URL, or (in
`ingest` only) a live SRU search on abbreviation or title.

`abbreviations` are the ones BWB's own `afkorting` index carries. "Bpr" is also
the BWB abbreviation of the Binnenvaartpolitiereglement; in a financial-services
corpus it is claimed for the Besluit prudentiële regels Wft, and a caller who
means the other one must give its BWBR id.
"""

# (bwbr id, title, abbreviations)
INSTRUMENTS = (
    ("BWBR0020368", "Wet op het financieel toezicht", ("Wft",)),
    ("BWBR0024282", "Wet ter voorkoming van witwassen en financieren van terrorisme", ("Wwft",)),
    ("BWBR0020421", "Besluit Gedragstoezicht financiële ondernemingen Wft", ("BGfo",)),
    ("BWBR0020420", "Besluit prudentiële regels Wft", ("Bpr",)),
    ("BWBR0020537", "Uitvoeringsregeling Wft", ()),
)

SCOPE = tuple(i[0] for i in INSTRUMENTS)


def lookup_name(text):
    """BWBR id for an exact abbreviation or title (case-insensitive), or None."""
    wanted = " ".join(text.split()).casefold()
    for bwbr, title, abbreviations in INSTRUMENTS:
        if wanted == title.casefold() or wanted in {a.casefold() for a in abbreviations}:
            return bwbr
    return None


def names():
    """Every offline name, longest first, for matching a name at the start of a reference."""
    out = []
    for bwbr, title, abbreviations in INSTRUMENTS:
        out.append((title, bwbr))
        out.extend((a, bwbr) for a in abbreviations)
    return sorted(out, key=lambda p: -len(p[0]))
