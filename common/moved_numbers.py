"""A paragraph number the second engine reads in another place.

poppler may print a paragraph's number before or after the bullet list that sits beside it.
That is a difference of one number deleted here and inserted there, and it is explained ONLY if
the same number reappears close by: a paragraph number that vanishes, or turns up far away, is
a lost or invented number. Used by the poppler script and by the in-repo ordered comparison.
"""

# Words between where a number is missing and where it reappears: about the longest bullet list (70 words) of a
# paragraph, with a margin. A number gone to another paragraph is not within it.
WINDOW = 100


def unpaired(missing: list[tuple[int, str]], extra: list[tuple[int, str]], window: int = WINDOW) -> list[tuple[str, int, str]]:
    """(position, number) pairs of numbers read in one place and not in the other; return those
    left without a partner with the same number within `window` positions.

    `missing`: numbers the reference has and the served text lacks, at the reference position.
    `extra`: numbers the served text has and the reference lacks, at the reference position
    they were found beside. Each partner is used once."""
    free = list(extra)
    left: list[tuple[str, int, str]] = []
    for pos, number in sorted(missing):
        match = next((e for e in free if e[1] == number and abs(e[0] - pos) <= window), None)
        if match is None:
            left.append(("missing", pos, number))
        else:
            free.remove(match)
    left += [("extra", pos, number) for pos, number in free]
    return left
