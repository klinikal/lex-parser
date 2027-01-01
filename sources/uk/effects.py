"""The publisher's unapplied effects: amendments it has recorded in the document's metadata
(`ukm:UnappliedEffects`) but not yet folded into the revised text it serves.

Each effect is attached to the unit it affects as `unapplied_effects` (the unit dict only gains the
key when it has an effect), so a caller reading a unit sees "this wording has an amendment not yet
in the words served". `status` stays what CLML marks; this is a separate fact, never a guess.

Per effect: `status` is `in_force` (the earliest date the publisher gives is on or before `as_at`),
`pending` (every date is after `as_at`: future-dated, not missing) or `undated` (the publisher gives
no commencement date: reported as such, never inferred). Effects that cannot sit on one unit are
listed at document level, never dropped: `unplaced` (the target is not in the text, e.g. a provision
not yet inserted) and `document_wide` (no provision is named). A target that is not a unit of its own
but sits inside one (words, or a sub-point not split out) is carried by the nearest enclosing unit with
`exact: false` and `target_ref`.

An effect the publisher marks `RequiresApplied="false"` will never be put into the text (usually because the
amending provision was itself revoked before it took effect; its `Notes` say why), so the text is not behind on its
account: it is on no unit and in none of the counts, and is listed at document level in `not_to_be_applied`. Only
that explicit mark counts: an effect without the attribute is treated as still to be applied.
"""

import datetime
import xml.etree.ElementTree as ET

UKM = "{http://www.legislation.gov.uk/namespaces/metadata}"
_SKIP = ("amendments", "terms_used")


def _instrument(uri):
    """`http://www.legislation.gov.uk/id/uksi/2019/632` -> `uksi/2019/632`."""
    return uri.split("/id/", 1)[1] if "/id/" in (uri or "") else (uri or "")


def _in_force(effect, as_at):
    """Status from the dates the publisher gives. When an effect has several in-force dates (it commenced in
    stages, or for specified purposes) the EARLIEST decides: `in_force` as soon as any part is in force, with
    `in_force_dates` and `qualification` saying it may be partial."""
    forces = [f for f in effect.iter(f"{UKM}InForce")]
    dates = sorted({f.get("Date") for f in forces if f.get("Date")})
    out = {"status": "undated", "in_force_from": None}
    if dates:
        out["status"] = "in_force" if dates[0] <= as_at else "pending"
        out["in_force_from"] = dates[0]
    if len(dates) > 1:
        out["in_force_dates"] = dates
    qualifications = sorted({f.get("Qualification") for f in forces if f.get("Qualification")} - {"wholly in force"})
    if qualifications:
        out["qualification"] = qualifications  # in force for specified purposes only, or similar
    if any(f.get("Prospective") == "true" for f in forces):
        out["prospective"] = True  # the publisher also flags part of it as not yet commenced
    return out


def _targets(effect):
    """(refs, missing): the finest provision(s) named. The publisher lists a path (Sch. 5, then
    para. 1(13)) as nested sections: an entry whose ref is a path prefix of the next is context."""
    node = effect.find(f"{UKM}AffectedProvisions")
    sections = [] if node is None else list(node.iter(f"{UKM}Section"))
    refs = [(s.get("Ref"), s.get("Missing") == "true") for s in sections if s.get("Ref")]
    keep = [r for i, r in enumerate(refs) if not (i + 1 < len(refs) and refs[i + 1][0].startswith(r[0] + "-"))]
    return keep


def read_effects(root, as_at):
    """(effects, not_to_be_applied), each a list of (record, targets) with targets [(ref, missing)]."""
    out, never = [], []
    for e in root.iter(f"{UKM}UnappliedEffect"):
        record = {
            "effect_id": e.get("EffectId") or e.get("URI", ""),
            "type": e.get("Type", ""),
            "affecting_instrument": _instrument(e.get("AffectingURI")),
            "affecting_provision": (e.get("AffectingProvisions") or "").strip(),
            **_in_force(e, as_at),
        }
        if e.get("RequiresApplied") == "false":
            never.append(({**record, "note": (e.get("Notes") or "").strip()}, _targets(e)))
        else:
            out.append((record, _targets(e)))
    return out, never


def _units(data):
    """First unit per id, in document order, over articles and annexes."""
    found = {}

    def visit(node):
        if isinstance(node, dict):
            if isinstance(node.get("id"), str):
                found.setdefault(node["id"], node)
            for key, value in node.items():
                if key not in _SKIP:
                    visit(value)
        elif isinstance(node, list):
            for value in node:
                visit(value)

    visit(data["articles"])
    visit(data["annexes"])
    return found


def _nearest(ref, units):
    parts = ref.split("-")
    while len(parts) > 1:
        parts.pop()
        if "-".join(parts) in units:
            return "-".join(parts)
    return None


PARSE_DATE = "parse date: the day this output was generated, not the date the XML was fetched"
VERSION_DATE = "version date: the date of the dated version requested, not the day this output was generated"


def attach_effects(data, root, as_at=None, version_date=None):
    """Put each effect on its unit and add the document-level `unapplied_effects` summary to `data`.
    A dated version's effects are judged on its own date (`version_date`), everything else on `as_at` (today)."""
    basis = VERSION_DATE if version_date else PARSE_DATE
    as_at = version_date or as_at or datetime.date.today().isoformat()
    units = _units(data)
    unplaced, wide = [], []
    effects, never = read_effects(root, as_at)
    for record, targets in effects:
        if not targets:
            wide.append(record)
            continue
        for ref, missing in targets:
            unit = units.get(ref)
            if unit is not None and not missing:
                unit.setdefault("unapplied_effects", []).append(record)
                continue
            near = _nearest(ref, units)
            if near is not None and not missing:
                # the unit named is not modelled on its own (words inside, or a sub-point we do not split out):
                # the enclosing unit carries it, flagged inexact
                units[near].setdefault("unapplied_effects", []).append({**record, "target_ref": ref, "exact": False})
            else:
                unplaced.append({**record, "target_ref": ref, "nearest_unit": near,
                                 "reason": "not yet in the text" if missing else "no such unit in the text"})
    everything = [r for r, _ in effects]
    data["unapplied_effects"] = {
        "as_at": as_at,
        "as_at_basis": basis,
        "count": len(everything),
        "in_force": sum(r["status"] == "in_force" for r in everything),
        "pending": sum(r["status"] == "pending" for r in everything),
        "undated": sum(r["status"] == "undated" for r in everything),
        "document_wide": wide,
        "unplaced": unplaced,
        "not_to_be_applied": [{**record, "target_refs": [ref for ref, _ in targets]} for record, targets in never],
    }
