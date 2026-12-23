"""The EU regen must be additive apart from one known type change.

A regeneration that quietly alters existing EU text would be invisible in a
40-file diff, so this asserts the exact shape of the permitted change:
every pre-existing key identical, except `number`, which must equal
str(old_value).
"""

import json

import pytest

from common.paths import OUTPUT_DIR

# Keys added to the shared schema after these baselines were written. Each
# entry is a deliberate extension, always optional and always empty for EU:
# `label`/`amendments`/`ordinal` arrived with the UK parser, and
# `in_force_from`/`ceases` with the Swedish one (a Swedish provision awaiting
# amendment is printed twice, once per date — see common/schema.py).
NEW_KEYS = {"label", "amendments", "ordinal", "in_force_from", "ceases", "source_id"}


def _walk(node, path=""):
    if isinstance(node, dict):
        yield path, node
        for k, v in node.items():
            yield from _walk(v, f"{path}.{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from _walk(v, f"{path}[{i}]")


def compare(old, new):
    """Return a list of forbidden differences between two parsed documents."""
    problems = []
    old_nodes = list(_walk(old))
    new_nodes = list(_walk(new))
    if len(old_nodes) != len(new_nodes):
        return [f"node count changed: {len(old_nodes)} -> {len(new_nodes)}"]
    for (path, o), (_, n) in zip(old_nodes, new_nodes):
        for key, old_value in o.items():
            if key not in n:
                problems.append(f"{path}.{key} disappeared")
                continue
            # A list-of-dicts (or bare dict) value is itself walked and
            # compared node-by-node via _walk — comparing it again here by
            # bulk equality would flag every ancestor of any legitimate
            # deeper change (e.g. a paragraph gaining `label`) as "changed",
            # even though nothing at THIS level is wrong. Scalar lists (e.g.
            # Annex.data_table, a list of plain strings) have no nested
            # dicts for _walk to visit, so they still need this direct check.
            if isinstance(old_value, dict) or (
                isinstance(old_value, list) and old_value and isinstance(old_value[0], dict)
            ):
                continue
            if key == "number" and n.get("type") != "recital":
                # Article/Paragraph/Annex.number all become strings — see
                # common/schema.py. Recital.number is the sole holdout
                # (still an int), identified by type=="recital" since it's
                # the only "number"-bearing node with no `ordinal`/`roman`
                # field to key off instead.
                if n[key] != str(old_value):
                    problems.append(f"{path}.number: {old_value!r} -> {n[key]!r}, expected {str(old_value)!r}")
            elif n[key] != old_value:
                problems.append(f"{path}.{key} changed: {old_value!r} -> {n[key]!r}")
        for key in n:
            if key not in o and key not in NEW_KEYS:
                problems.append(f"{path}.{key} is an unexpected new key")
    return problems


@pytest.mark.parametrize("slug", ["mica", "dora", "gdpr", "psd2"])
def test_regen_is_additive_apart_from_number(slug, tmp_path):
    from sources.eu.export import to_json
    from common.paths import SOURCE_DIR

    src = SOURCE_DIR / f"{slug}.html"
    if not src.exists():
        pytest.skip(f"{src} not fetched")
    baseline_path = OUTPUT_DIR / f"{slug}.json"
    if not baseline_path.exists():
        pytest.skip(f"{baseline_path} not present")

    old = json.loads(baseline_path.read_text(encoding="utf-8"))
    old.pop("source_check", None)  # the ingest gate's report, written beside the parse, not part of it
    new = to_json(src)
    problems = compare(old, new)
    assert not problems, "\n".join(problems[:20])


def test_every_eu_article_has_a_label():
    path = OUTPUT_DIR / "mica.json"
    if not path.exists():
        pytest.skip("mica.json not present")
    data = json.loads(path.read_text(encoding="utf-8"))
    for art in data["articles"]:
        assert art["label"] == f"Article {art['number']}", art["id"]
        for para in art["paragraphs"]:
            assert para["label"] == f"Article {art['number']}({para['number']})", para["id"]
