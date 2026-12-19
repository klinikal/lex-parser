#!/usr/bin/env python3
"""Generate docs/sources.md and lint the per-source documentation.

docs/sources.md is a GENERATED index, one row per source, built from the YAML
front matter at the top of each sources/<name>/README.md plus facts read from
the code (gateway/registry.py ADAPTERS, gateway/schema.py JURISDICTIONS and
GUIDANCE_JURISDICTIONS, each adapter's CAPABILITIES). Nothing is imported from
the gateway, so this runs on a bare Python with no dependencies installed (CI
runs it on docs-only changes, which skip the install).

    python3 scripts/gen-sources-index.py            # write docs/sources.md, then lint
    python3 scripts/gen-sources-index.py --check    # no write; fail if the index is stale or the lint finds a problem

Lint (all file reads, no network):
  1. docs/sources.md equals the regenerated text.
  2. Every ADAPTERS key has a README with valid front matter and every template
     heading, in order (the guidance adapter maps to one README per issuer).
  3. jurisdiction_key exists in JURISDICTIONS (GUIDANCE_JURISDICTIONS for
     guidance); verbs equal the adapter's CAPABILITIES.
  4. The gate file exists and defines the named function, which the README names.
  5. Every source whose caller_traps is not empty has a "### <source>" stub in
     CLAUDE.md's Caller traps section.
  6. The named skill exists under .claude/skills/.
  7. CLAUDE.md stays under its word budget.

The front matter is a restricted YAML subset parsed here: `key: value` lines
where value is a JSON scalar, list or object (double-quoted strings), a bare
true/false/number, or a bare word. Anything else is an error, so no YAML
dependency is needed.
"""
import argparse
import ast
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCES = ROOT / "sources"
INDEX = ROOT / "docs" / "sources.md"
CLAUDE_MD = ROOT / "CLAUDE.md"
TEMPLATE_DOC = ROOT / "docs" / "source-template.md"
WORD_BUDGET = 2200

HEADINGS = [
    "Read this first", "What the source is", "Fetch and versions",
    "Mapping to the shared schema", "Verification gate", "Documents tested against",
    "Known limits and not modelled", "Licence", "Tests", "Adding a document", "Files",
]
REQUIRED = [
    "source", "title", "jurisdiction_key", "language", "authority", "fetch", "licence",
    "redistributable_fixtures", "entry_point", "regen", "gate", "proves", "does_not_prove",
    "verbs", "status", "limits", "caller_traps", "skill",
]
AUTHORITY = {"official", "official-consolidation", "official-as-enacted", "third-party", "publisher-guidance"}
FETCH = {"urllib", "playwright", "api-key", "manual-placement"}
STATUS = {"experimental", "validated", "partial"}
TIER_MARKERS = ("documents", "slow", "network", "fca_network")


class FrontMatterError(ValueError):
    pass


def parse_front_matter(text):
    """(dict, body) from a README, or raise FrontMatterError."""
    if not text.startswith("---\n"):
        raise FrontMatterError("no front matter (file must start with '---')")
    end = text.find("\n---\n", 4)
    if end < 0:
        raise FrontMatterError("front matter is not closed with '---'")
    data = {}
    for n, line in enumerate(text[4:end].split("\n"), start=2):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*):[ ]+(.*)$", line)
        if not m:
            raise FrontMatterError(f"line {n}: not 'key: value': {line[:60]!r}")
        key, raw = m.group(1), m.group(2).strip()
        if key in data:
            raise FrontMatterError(f"line {n}: duplicate key {key!r}")
        if raw[:1] in '"[{':
            try:
                data[key] = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise FrontMatterError(f"line {n}: {key}: invalid quoted value ({exc.msg})")
        elif raw in ("true", "false"):
            data[key] = raw == "true"
        elif re.fullmatch(r"-?\d+", raw):
            data[key] = int(raw)
        elif re.fullmatch(r"[A-Za-z0-9_./:-]+", raw):
            data[key] = raw
        else:
            raise FrontMatterError(f"line {n}: {key}: quote this value with double quotes")
    return data, text[end + 5:]


def _assigned(path, name):
    """The literal assigned to module-level `name` in a Python file (frozenset({..}) allowed)."""
    tree = ast.parse(path.read_text())
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in node.targets):
            value = node.value
            if isinstance(value, ast.Call) and getattr(value.func, "id", "") == "frozenset":
                value = value.args[0]
            return ast.literal_eval(value)
    raise LookupError(f"{name} not found in {path.relative_to(ROOT)}")


def registry():
    """(adapter keys, {key: sorted CAPABILITIES}, JURISDICTIONS, GUIDANCE_JURISDICTIONS)."""
    tree = ast.parse((ROOT / "gateway" / "registry.py").read_text())
    keys = None
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "ADAPTERS" for t in node.targets):
            keys = [k.value for k in node.value.keys]
    if keys is None:
        raise LookupError("ADAPTERS not found in gateway/registry.py")
    caps = {k: sorted(_assigned(ROOT / "gateway" / "adapters" / f"{k}.py", "CAPABILITIES")) for k in keys}
    schema = ROOT / "gateway" / "schema.py"
    return keys, caps, _assigned(schema, "JURISDICTIONS"), _assigned(schema, "GUIDANCE_JURISDICTIONS")


def h2_sections(body):
    """[(heading, [lines])] for each '## ' heading outside code fences."""
    out, fence = [], False
    for line in body.split("\n"):
        if line.lstrip().startswith("```"):
            fence = not fence
        if not fence and line.startswith("## "):
            out.append((line[3:].strip(), []))
        elif out:
            out[-1][1].append(line)
    return out


def table_rows(lines):
    """Number of data rows in the first markdown table, or None."""
    rows, seen = 0, False
    for line in lines:
        if line.startswith("|"):
            seen = True
            rows += 1
        elif seen:
            break
    return max(rows - 2, 0) if seen else None


def tiers(folder):
    found = {"default"}
    for path in (SOURCES / folder / "tests").rglob("*.py") if (SOURCES / folder / "tests").is_dir() else []:
        text = path.read_text()
        for marker in TIER_MARKERS:
            if re.search(rf"pytest\.mark\.{marker}\b", text):
                found.add(marker)
    return ["default"] + sorted(found - {"default"})


def load_sources(problems):
    """[{folder, fm, body, sections}] for every sources/*/README.md; problems gets any parse error."""
    out = []
    for readme in sorted(SOURCES.glob("*/README.md")):
        folder = readme.parent.name
        try:
            fm, body = parse_front_matter(readme.read_text())
        except FrontMatterError as exc:
            problems.append(f"sources/{folder}/README.md: {exc}")
            continue
        out.append({"folder": folder, "fm": fm, "body": body, "sections": h2_sections(body)})
    return out


def lint(items, keys, caps, jurisdictions, guidance_jurisdictions):
    problems = []
    claude = CLAUDE_MD.read_text()
    trap_section = claude.split("## Caller traps", 1)[1] if "## Caller traps" in claude else ""
    if not trap_section:
        problems.append("CLAUDE.md has no '## Caller traps' section")
    seen_adapters, seen_issuers = set(), set()
    for it in items:
        fm, folder = it["fm"], it["folder"]
        where = f"sources/{folder}/README.md"
        for key in REQUIRED:
            if key not in fm:
                problems.append(f"{where}: front matter lacks '{key}'")
        if any(k not in fm for k in REQUIRED):
            continue
        src = fm["source"]
        if src not in keys:
            problems.append(f"{where}: source '{src}' is not a key of gateway/registry.py ADAPTERS")
            continue
        seen_adapters.add(src)
        if src == "guidance":
            issuer = fm.get("issuer")
            if issuer not in guidance_jurisdictions:
                problems.append(f"{where}: issuer {issuer!r} is not in GUIDANCE_JURISDICTIONS")
            seen_issuers.add(issuer)
            if fm["jurisdiction_key"] != issuer:
                problems.append(f"{where}: guidance jurisdiction_key must equal issuer")
        elif fm["jurisdiction_key"] not in jurisdictions:
            problems.append(f"{where}: jurisdiction_key '{fm['jurisdiction_key']}' is not in JURISDICTIONS")
        if sorted(fm["verbs"]) != caps[src]:
            problems.append(f"{where}: verbs {sorted(fm['verbs'])} != CAPABILITIES {caps[src]}")
        for field, allowed in (("authority", AUTHORITY), ("fetch", FETCH), ("status", STATUS)):
            if fm[field] not in allowed:
                problems.append(f"{where}: {field} '{fm[field]}' not one of {sorted(allowed)}")
        for field in ("limits", "caller_traps"):
            if not isinstance(fm[field], list):
                problems.append(f"{where}: {field} must be a list")
        # headings, in template order
        have = [h for h, _ in it["sections"]]
        pos = -1
        for heading in HEADINGS:
            if heading not in have:
                problems.append(f"{where}: missing '## {heading}' (write 'n/a, because ...' if it does not apply)")
            elif have.index(heading) < pos:
                problems.append(f"{where}: '## {heading}' is out of template order")
            else:
                pos = have.index(heading)
        # files named in the front matter
        for field in ("entry_point", "regen"):
            if not (ROOT / fm[field]).exists():
                problems.append(f"{where}: {field} '{fm[field]}' does not exist")
        gate = fm["gate"]
        if gate != "none":
            path, _, func = gate.partition("::")
            gate_file = ROOT / path
            if not func or not gate_file.is_file():
                problems.append(f"{where}: gate '{gate}' must be <existing file>::<function>")
            else:
                defined = {n.name for n in ast.walk(ast.parse(gate_file.read_text())) if isinstance(n, ast.FunctionDef)}
                if func not in defined:
                    problems.append(f"{where}: gate function '{func}' is not defined in {path}")
                if func not in it["body"]:
                    problems.append(f"{where}: the README never names its gate '{func}'")
        skill = fm["skill"]
        if skill != "none" and not (ROOT / ".claude" / "skills" / skill / "SKILL.md").is_file():
            problems.append(f"{where}: skill '{skill}' does not exist under .claude/skills/")
        traps = fm["caller_traps"]
        if isinstance(traps, list) and traps and traps != ["none"]:
            if not re.search(rf"(?m)^### {re.escape(src)}\b", trap_section):
                problems.append(f"{where}: caller_traps declared but CLAUDE.md has no '### {src}' stub under Caller traps")
    for key in keys:
        if key not in seen_adapters:
            problems.append(f"adapter '{key}' has no sources/<name>/README.md with 'source: {key}'")
    for issuer in guidance_jurisdictions:
        if issuer not in seen_issuers:
            problems.append(f"guidance issuer '{issuer}' has no README with 'issuer: {issuer}'")
    words = len(claude.split())
    if words > WORD_BUDGET:
        problems.append(f"CLAUDE.md is {words} words, over the {WORD_BUDGET} budget: move detail to the source README")
    if not TEMPLATE_DOC.is_file():
        problems.append("docs/source-template.md is missing")
    else:
        template = TEMPLATE_DOC.read_text()
        for heading in HEADINGS:
            if f"## {heading}" not in template:
                problems.append(f"docs/source-template.md lacks '## {heading}'")
    return problems


def cell(value):
    return str(value).replace("|", "\\|").replace("\n", " ")


def render(items, caps, jurisdictions, guidance_jurisdictions):
    def sort_key(it):
        return (it["fm"]["source"] == "guidance", it["fm"]["source"], it["fm"].get("issuer", ""))
    items = sorted((i for i in items if "source" in i["fm"]), key=sort_key)
    lines = [
        "<!-- GENERATED FILE: do not hand-edit. Rebuild with: python3 scripts/gen-sources-index.py -->",
        "",
        "# Sources",
        "",
        "One row per source, built from the front matter of each `sources/<name>/README.md` and from the gateway code. "
        "Caller traps are in `CLAUDE.md` (\"Caller traps\") and in each README's \"Read this first\"; this index carries none. "
        "To add a source, copy [`source-template.md`](source-template.md).",
        "",
        "| Source | Jurisdiction | Covers | Lang | Authority | Fetch | Verbs | README rows | Tests | Status | Fixtures committed |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for it in items:
        fm = it["fm"]
        src = fm["source"]
        name = f"{src}/{fm['issuer']}" if src == "guidance" else src
        jur = (guidance_jurisdictions if src == "guidance" else jurisdictions)[fm["jurisdiction_key"]]
        docs = next((table_rows(lines_) for h, lines_ in it["sections"] if h == "Documents tested against"), None)
        lines.append("| " + " | ".join(cell(x) for x in (
            f"[`{name}`](../sources/{it['folder']}/README.md)", jur, fm["title"], fm["language"], fm["authority"],
            fm["fetch"], ", ".join(caps[src]), "n/a" if docs is None else docs, ", ".join(tiers(it["folder"])),
            fm["status"], "yes" if fm["redistributable_fixtures"] else "no")) + " |")
    lines += ["", "## Gates", "",
              "What each source's automatic check proves, and what a clean run does not.", "",
              "| Source | Gate | Proves | Does not prove |", "|---|---|---|---|"]
    for it in items:
        fm = it["fm"]
        name = f"{fm['source']}/{fm['issuer']}" if fm["source"] == "guidance" else fm["source"]
        lines.append("| " + " | ".join(cell(x) for x in (f"`{name}`", f"`{fm['gate']}`" if fm["gate"] != "none" else "none", fm["proves"], fm["does_not_prove"])) + " |")
    lines += ["", "## Entry points and limits", "",
              "| Source | Ingest | Regenerate | Licence | Skill | Limits |", "|---|---|---|---|---|---|"]
    for it in items:
        fm = it["fm"]
        name = f"{fm['source']}/{fm['issuer']}" if fm["source"] == "guidance" else fm["source"]
        lines.append("| " + " | ".join(cell(x) for x in (
            f"`{name}`", f"`{fm['entry_point']}`", f"`{fm['regen']}`", fm["licence"],
            "none" if fm["skill"] == "none" else f"`{fm['skill']}`", "; ".join(fm["limits"]))) + " |")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="verify without writing")
    args = parser.parse_args()
    problems = []
    keys, caps, jurisdictions, guidance_jurisdictions = registry()
    items = load_sources(problems)
    problems += lint(items, keys, caps, jurisdictions, guidance_jurisdictions)
    if not problems:
        text = render(items, caps, jurisdictions, guidance_jurisdictions)
        if args.check:
            if not INDEX.is_file() or INDEX.read_text() != text:
                problems.append("docs/sources.md is stale: run python3 scripts/gen-sources-index.py")
        else:
            INDEX.write_text(text)
            print(f"wrote {INDEX.relative_to(ROOT)} ({len(items)} sources)")
    if problems:
        print("source documentation problems:")
        for p in problems:
            print(f"  - {p}")
        return 1
    if args.check:
        print("docs/sources.md is current and every source README passes the lint")
    return 0


if __name__ == "__main__":
    sys.exit(main())
