# UK fixture oracles

Each `*.xml` file here is a hand-cut slice of real CLML, one structural
shape per file, with a sibling `*.expected.json`.

These are oracles: correct by construction, and they must stay green.
A failing oracle is a parser regression, not a stale snapshot to update
casually. Every future parser bug fix adds a fixture for the shape it
caught.
