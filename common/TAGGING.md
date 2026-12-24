# Tagging guidance documents

Every guidance document in `sources/{fca_guidance,eba,esma,jmlsg}/documents/` may declare `tags=GuidanceTags(...)` (class in `common/guidance_tags.py`, vocabulary in `common/guidance_vocabulary.json`). Examples to copy: `sources/fca_guidance/documents/fca_payments_approach.py` and `fca_ps25_12.py`.

```python
tags=GuidanceTags(
    instruments=("uk-psrs-2017", "uk-emrs-2011"),   # the laws the guidance is ON
    firm_types=("payment-institution",),            # who it is FOR
    topics=("safeguarding", "reporting"),           # what it is ABOUT
    source_note="Title and chapter 1 ('Who this affects'); 'What we are changing'.",
    about="One plain line: what it covers and who it is for.",
)
```

## How to pick

1. Read the document itself, in this order: title page and summary or scope chapter, then the contents list. Not the filename, not memory.
2. `instruments`: only laws the document actually applies, interprets or amends. An id whose vocabulary entry has a `document_id` links to the law lex-parser holds.
3. `firm_types`: who the scope text says it applies to. Use `all-regulated-firms` only when it says so.
4. `topics`: the two to six main subjects, from chapter headings. Not every word that appears once.
5. Need a word that is not in the vocabulary? Add it to the JSON first (lower case, hyphenated; for an instrument, the `name` and `document_id` or `null`), then use it. A tag outside the vocabulary fails `common/tests/test_guidance_tags.py`.
6. `source_note`: which part you read the tags from (contents, scope chapter, title page). Required with any tag.
7. `about`: one line, plain words, what it covers and who it is for. Required with any tag; shown by `catalogue`.

## Check

- `.venv/bin/python -m common.guidance_tags untagged` lists documents still untagged; a test fails if any is left.
- `pytest common/tests/test_guidance_tags.py`.
- Regenerate the output (`scripts/regen_guidance_outputs.py`) so `document.tags` reaches the gateway; then `gateway.cli catalogue --topic <t>`.

## Two rules learned from the first spot-check

1. **`firm_types` names the firms the guidance governs**, not only who it is addressed to. EBA and ESMA guidelines addressed to competent authorities that set expectations for banks, payment institutions, EMIs, investment firms or CASPs carry those firm types **and** `competent-authority`. Use `competent-authority` alone only when the document governs supervisors and no firm.
2. **Topics come from the whole contents list**, not the first pages. Every topic the vocabulary has that a chapter or section heading plainly names is tagged (for example, FCG's insider-dealing chapter gives `market-abuse`). The `about` line and the tags must agree: if `about` names a firm type or topic, the tags carry it.
