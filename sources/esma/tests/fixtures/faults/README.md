# Real pre-fix outputs (the "right words, wrong unit" faults)

Each file is `build()`'s output, `json.dumps(..., sort_keys=True)`, from the code before the fix, on the
fixture PDF of the same name in `..`. They exist so `common/landing.py` is shown RED on the real fault, not on a
synthetic one (tests: `../../test_landing.py`).

| file | the fault |
|---|---|
| `esma-2922-closing-block.json` | closing paragraphs after a list of points served as the last point's text |
| `esma-1039-closing-block.json` | lettered lists (`a)`, `b)`, `c)`) and the paragraphs of chapters 1-3 not split into units |
| `esma-6132-pre-roman.json` | paragraph 17's roman points `i.`-`vi.` served inside the paragraph |
