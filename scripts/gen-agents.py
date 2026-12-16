#!/usr/bin/env python3
"""Regenerate AGENTS.md from CLAUDE.md.

AGENTS.md is a GENERATED artifact — never hand-edit it. CLAUDE.md is the
hand-edited source, byte-for-byte identical to AGENTS.md except where a
passage is genuinely tool-specific. Those passages are marked with a
"harness block" (none exist yet in this repo — add one the first time
Claude Code and Codex genuinely need different wording somewhere):

    <!-- harness:claude -->
    ...the Claude Code wording...
    <!-- harness:codex
    ...the Codex wording...
    -->

The visible text (between the `harness:claude` marker and the
`harness:codex` marker) is what CLAUDE.md shows as-is — plain Markdown,
fully readable. The Codex alternative lives inside the HTML comment that
follows, so it renders as nothing in CLAUDE.md but is clearly labelled
when read as raw text. To generate AGENTS.md, each block is replaced by
its Codex text; everything outside a block is copied byte-for-byte. With
zero harness blocks (the common case here), AGENTS.md is simply
CLAUDE.md's content verbatim.

This is the escape hatch for tool-specific differences: if Claude Code
and Codex ever genuinely need different instructions somewhere, add a
new labelled harness block there. Do not fork the two files by hand.

Run after editing CLAUDE.md:

    python3 scripts/gen-agents.py

Check freshness without writing:

    python3 scripts/gen-agents.py --check
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLAUDE_MD = ROOT / "CLAUDE.md"
AGENTS_MD = ROOT / "AGENTS.md"
BANNER = "<!-- GENERATED FILE — do not hand-edit. Rebuild with: python3 scripts/gen-agents.py -->\n\n"

OPEN_CLAUDE = "<!-- harness:claude -->\n"
OPEN_CODEX = "<!-- harness:codex\n"
CLOSE_CODEX = "-->\n"


def render_agents(source_text):
    """Substitute each harness block's codex text for its claude text.

    Returns the rendered AGENTS.md body (banner not included) — raises
    ValueError on any malformed or unterminated block, so a broken source
    fails loudly instead of silently producing a wrong (or unchanged)
    AGENTS.md. Zero harness blocks is valid (not an error) — the source
    is copied through unchanged.
    """
    lines = source_text.splitlines(keepends=True)
    out = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if line == OPEN_CODEX:
            raise ValueError(
                f"{OPEN_CODEX.strip()!r} found outside a harness block (no "
                f"preceding {OPEN_CLAUDE.strip()!r} opener)"
            )
        if line != OPEN_CLAUDE:
            out.append(line)
            i += 1
            continue
        # Found a claude-block opener; collect claude text until the codex opener.
        i += 1
        while i < len(lines) and lines[i] != OPEN_CODEX:
            i += 1
        if i >= len(lines):
            raise ValueError(
                f"harness block opened with {OPEN_CLAUDE.strip()!r} but never "
                f"followed by {OPEN_CODEX.strip()!r} (no codex alternative)"
            )
        # lines[i] is the OPEN_CODEX marker; codex text starts after it.
        i += 1
        codex_start = i
        while i < len(lines) and lines[i] != CLOSE_CODEX:
            i += 1
        if i >= len(lines):
            raise ValueError(
                f"harness block's {OPEN_CODEX.strip()!r} comment is never "
                f"closed with {CLOSE_CODEX.strip()!r}"
            )
        out.extend(lines[codex_start:i])
        i += 1  # skip the closing "-->\n"
    return "".join(out)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Generate or check AGENTS.md from CLAUDE.md.")
    parser.add_argument("--check", action="store_true",
                        help="fail if AGENTS.md is stale; do not write")
    args = parser.parse_args(argv)

    source_text = CLAUDE_MD.read_text()
    try:
        rendered = BANNER + render_agents(source_text)
    except ValueError as exc:
        print(f"gen-agents: {exc}", file=sys.stderr)
        return 1

    if args.check:
        current = AGENTS_MD.read_text() if AGENTS_MD.exists() else ""
        if current != rendered:
            print("AGENTS.md is stale; run: python3 scripts/gen-agents.py", file=sys.stderr)
            return 1
        print("AGENTS.md is current")
        return 0

    AGENTS_MD.write_text(rendered)
    print(f"AGENTS.md regenerated ({len(rendered)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
