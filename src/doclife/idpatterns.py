"""Id patterns: a prefix and a run of N, one per digit (ADR-001).

`ADR-NNN` matches ADR-001; `RFC-NNNN` matches RFC-0042.
"""

import re
from functools import cache

ID_PATTERN = re.compile(r"(.*[^N])?(N+)")  # the prefix, then a digit per N


@cache
def compile_id(pattern: str) -> re.Pattern[str]:
    """The ids a pattern matches; ValueError unless it ends with a run of N."""
    match = ID_PATTERN.fullmatch(pattern)
    if not match:
        raise ValueError(f"{pattern!r} must end with a run of N, such as ADR-NNN")
    prefix, digits = match.group(1) or "", match.group(2)
    return re.compile(rf"(?<![\w-]){re.escape(prefix)}\d{{{len(digits)}}}(?!\d)")
