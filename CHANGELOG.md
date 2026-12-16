# Changelog

All notable changes to this project are documented here.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).

## [1.0.0] - initial release

### Supported

- **EU legislation** from EUR-Lex: regulations and directives (ELI HTML), including consolidated texts, parsed to article, paragraph and sub-point level with annexes, recitals and defined-term tagging.
- **UK legislation** from legislation.gov.uk (CLML XML): statutory instruments and Acts, with amendment provenance, glossary extraction and point-in-time versions (`--date YYYY-MM-DD`).
- **FCA Handbook** through the FCA's own API (your own token needed): citation lookup, search over cached chapters, and citation and quote validation.
- **Sweden**: SFS statutes and Finansinspektionen's FFFS regulations, mapped from a mirrored third-party corpus (lagen.nu) and cross-checked against the regulator's PDFs.
- **Regulator guidance** read from PDFs: EBA, ESMA, FCA non-Handbook guidance and JMLSG. The FCA and JMLSG PDFs are not included; you fetch them yourself under the publishers' terms.
- **Gateway** (`gateway.cli`): `get`, `search`, `define`, `validate` and `ingest` over every source, with one response envelope and source auto-detection.
- **MCP server** (`gateway.mcp`): the same verbs over MCP stdio. `ingest` is only registered when `LEX_MCP_ALLOW_INGEST=1`.
- Mechanical completeness checks on every parsed document, so a clean run means no invented text and no silently dropped text within what each check looks for.
