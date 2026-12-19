# UK fixture oracles

Each `*.xml` file here is a hand-cut slice of real CLML, one structural
shape per file, with a sibling `*.expected.json`.

These are oracles: correct by construction, and they must stay green.
A failing oracle is a parser regression, not a stale snapshot to update
casually. Every future parser bug fix adds a fixture for the shape it
caught.

`mlr-status-scope.xml` is the exception: a slice of the Money Laundering
Regulations 2017 (reg 3(1) cut to six definitions, regs 10(3), 22, 30(4)-(5),
45A, 45ZA(2), 54(1)-(1A), Schedule 3ZA, Schedule 7 paragraphs 1 and 18) with
no `*.expected.json`. `test_mlr_status_scope.py` asserts it directly, so it is
not in the oracle list.
