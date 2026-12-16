# EU fixture oracles

Each HTML slice has a sibling `.expected.json` oracle. The oracle records the
complete parsed result for the structural shape exercised by that slice; it is
not a count-only check. These tests must stay green in a fresh clone.

When a parser bug is fixed, add a compact fixture and its expected JSON here so
the regression remains covered permanently.
