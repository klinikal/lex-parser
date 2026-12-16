"""Real-text reconstructions of the "right words, wrong unit" faults, for the tests of common/landing.py.

Each takes a served output (the dict the adapters write) and returns a mutated deep copy whose JOINED TOKEN STREAM
IS UNCHANGED: every word, in order, so the word-set and ordered checks of common/ordered.py and the fidelity gate
pass it. Only a unit boundary moves.
"""

import copy


def _paragraphs(data):
    for art in data["articles"]:
        for i, p in enumerate(art["paragraphs"]):
            yield art, i, p


def merge_into_previous(data: dict, unit_id: str) -> dict:
    """The numbered paragraph `unit_id` served on the end of the paragraph before it (FG24/6, 2.12 and Q2)."""
    data = copy.deepcopy(data)
    flat = list(_paragraphs(data))
    for k, (art, i, p) in enumerate(flat):
        if p["id"] == unit_id and k:
            prev = flat[k - 1][2]
            assert not prev.get("points") and not prev.get("trailing_text"), \
                "merge_into_previous: pick a paragraph whose predecessor has no points"
            prev["text"] = f"{prev['text']} {p['number']} {p['text']}".strip()
            for point in p.get("points") or []:  # the merged paragraph's own points follow its text
                prev.setdefault("points", []).append(point)
            prev["trailing_text"] = p.get("trailing_text") or ""
            del art["paragraphs"][i]
            return data
    raise KeyError(unit_id)


def split_inside(data: dict, unit_id: str, at_word: int) -> dict:
    """The paragraph `unit_id` cut in two at its `at_word`th word, the second half served as a unit of its own."""
    data = copy.deepcopy(data)
    for art, i, p in _paragraphs(data):
        if p["id"] == unit_id:
            words = p["text"].split()
            assert len(words) > at_word + 2, "split_inside: paragraph too short"
            half = copy.deepcopy(p)
            p["text"], half["text"] = " ".join(words[:at_word]), " ".join(words[at_word:])
            half["id"], half["number"] = f"{unit_id}.cut", ""  # the points and closing text go with the second half
            half["label"] = f"{p.get('label')} (cut)"
            p["points"], p["trailing_text"] = [], ""
            art["paragraphs"].insert(i + 1, half)
            return data
    raise KeyError(unit_id)


def section_mutations(headings: list, levels: list) -> dict:
    """Real heading lists with one top-level section dropped (first, middle, last) or renamed (first, last)."""
    top = [i for i, l in enumerate(levels) if l == min(levels)]
    out = {}

    def drop(i):
        return [h for k, h in enumerate(headings) if k != i], [l for k, l in enumerate(levels) if k != i]

    def rename(i):
        h = list(headings)
        h[i] = "Something the PDF does not say"
        return h, list(levels)

    out["drop first"], out["drop last"] = drop(top[0]), drop(top[-1])
    if len(top) > 2:
        out["drop middle"] = drop(top[len(top) // 2])
    out["rename first"], out["rename last"] = rename(top[0]), rename(top[-1])
    return out


def near_miss_titles(title: str) -> dict:
    """Titles that are ALMOST the printed one: a different section the section check must not accept."""
    words = title.split()
    out = {"plural": title + "s", "extension": title + " and related matters"}
    if len(words) > 2:
        out["truncation"] = " ".join(words[:-1])
        out["one word changed"] = " ".join(words[:-1] + [words[-1][::-1] if len(words[-1]) > 3 else words[-1] + "x"])
    return out
