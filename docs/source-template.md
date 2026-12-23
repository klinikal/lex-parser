# Source README template

Every `sources/<name>/README.md` starts with YAML front matter (machine-read by `scripts/gen-sources-index.py`), then the same `##` headings in the same order, so an agent can jump to a heading by name across sources. A heading that does not apply says "n/a, because ...", never omitted. The linted front-matter subset: `key: value` lines, values double-quoted strings, JSON lists, `true`/`false`, or bare words.

```markdown
---
source: ie                      # key in gateway/registry.py ADAPTERS ("guidance" for the four issuers)
issuer: eba                     # guidance only: key in gateway/schema.py GUIDANCE_JURISDICTIONS
title: "Ireland (Irish Statute Book, Law Reform Commission)"
jurisdiction_key: ie            # key in JURISDICTIONS (GUIDANCE_JURISDICTIONS for guidance)
language: en                    # authoritative text language
authority: official-as-enacted  # official | official-consolidation | official-as-enacted | third-party | publisher-guidance
fetch: urllib                   # urllib | playwright | api-key | manual-placement
licence: "Oireachtas (Open Data) PSI Licence (CC BY 4.0)"
redistributable_fixtures: true  # false: fixtures not committed, tests skip
entry_point: scripts/ingest_ie_cli.py
regen: scripts/regen_ie_outputs.py
gate: sources/ie/invariants.py::check_ie_document   # file::function, or none; the README must name the function
proves: "One sentence."
does_not_prove: "One sentence: the blind spots."
verbs: ["define", "get", "ingest", "search", "validate"]   # equals the adapter's CAPABILITIES
status: validated               # experimental | validated | partial
limits: ["short phrase", "short phrase"]
caller_traps: ["short phrase"]  # [] or ["none"] if there are none; otherwise CLAUDE.md needs a "### <source>" stub
skill: legislation-parser-loop  # a directory under .claude/skills/, or none
---

# <Source>: what it covers

## Read this first          (3 to 8 bullets: what a caller gets wrong without it; same facts as the CLAUDE.md stub)
## What the source is       (publisher, format, authority, what is official)
## Fetch and versions       (route, auth, point in time, how a version is keyed)
## Mapping to the shared schema   (class to local term, the label form of each unit kind with one real example each, extra fields)
## Verification gate        (what it checks, what a clean run does not prove; list the gate's blind spots under a "Blind spots" line, or say none)
## Documents tested against       (a table, one row per document: the index counts its rows)
## Known limits and not modelled
## Licence                  (terms, what may be committed)
## Tests                    (default / documents / slow / network tiers, fixtures, how to un-skip)
## Adding a document        (link to the skill; any source-specific step)
## Files                    (module list, one line each)
```

A new source is complete when: the README passes `python3 scripts/gen-sources-index.py --check`, the adapter is in `gateway/registry.py` and `JURISDICTIONS`, CLAUDE.md has its "Caller traps" stub, and `docs/sources.md` is regenerated.
