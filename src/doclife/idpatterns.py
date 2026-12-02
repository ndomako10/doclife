"""Id patterns: a prefix and a run of N, one per digit (ADR-001).

`ADR-NNN` matches ADR-001; `RFC-NNNN` matches RFC-0042.
"""

import re
from collections.abc import Iterable
from functools import cache

ID_PATTERN = re.compile(r"(.*[^N])?(N+)")  # the prefix, then a digit per N


def _parts(pattern: str) -> tuple[str, int]:
    """The pattern's prefix and its number of digits."""
    match = ID_PATTERN.fullmatch(pattern)
    if not match:
        raise ValueError(f"{pattern!r} must end with a run of N, such as ADR-NNN")
    return match.group(1) or "", len(match.group(2))


@cache
def compile_id(pattern: str) -> re.Pattern[str]:
    """The ids a pattern matches; ValueError unless it ends with a run of N."""
    prefix, digits = _parts(pattern)
    return re.compile(rf"(?<![\w-]){re.escape(prefix)}\d{{{digits}}}(?!\d)")


def next_id(pattern: str, ids: Iterable[str]) -> str:
    """One past the highest of the pattern's ids, not the first gap: a gap
    is often a deleted or rejected document whose number shouldn't be
    reused. ValueError when the highest already fills every digit."""
    prefix, digits = _parts(pattern)
    highest = max((int(id.removeprefix(prefix)) for id in ids), default=0)
    if highest == 10**digits - 1:
        raise ValueError(f"{prefix}{highest} is the last id {pattern} allows")
    return f"{prefix}{highest + 1:0{digits}d}"
