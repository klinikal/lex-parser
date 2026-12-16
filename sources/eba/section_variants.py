"""Titles an EBA guideline's contents page words differently from its printed heading (independent title -> printed title).

None declared: every EBA contents page or outline agrees with its headings. The module exists so scripts/ingest_guidance.py
reads variants for every publisher the same way; a pair goes here, with the reason, or it is a different section."""

SECTION_TITLE_VARIANTS: dict = {}
