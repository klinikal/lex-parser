"""Configured FCA Handbook chapters to mirror.

Each entry is ``(sourcebook, chapters)``.  ``chapters`` is either a tuple
of chapter numbers (including any letter suffix) or ``"all"``.
"""

from typing import Literal, TypeAlias

Chapters: TypeAlias = tuple[str, ...] | Literal["all"]

# Default crawl scope. Any other chapter can be looked up or ingested on
# demand with an API key; widen this to mirror more by default.
SCOPE: tuple[tuple[str, Chapters], ...] = (
    ("COBS", ("4",)),
    ("CASS", "all"),
)
