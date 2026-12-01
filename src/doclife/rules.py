"""The rules doclife checks, and the diagnostics they produce (ADR-002).

Codes and names are public interface: a code is never reused, and a removed
rule leaves a gap. Groups by hundreds: DL1xx frontmatter fields, DL2xx places
and labels, DL3xx dates, DL4xx review, DL5xx ADRs.
"""

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Rule:
    code: str
    name: str


@dataclass(frozen=True)
class Diagnostic:
    path: Path
    rule: Rule
    message: str
    line: int = 1  # a problem with no line of its own points at the opening ---
    column: int = 1


NO_FRONTMATTER = Rule("DL101", "no-frontmatter")
MISSING_FIELD = Rule("DL102", "missing-field")
MISSING_TYPE = Rule("DL103", "missing-type")
NO_PLACE = Rule("DL201", "no-place")
TYPE_NOT_ALLOWED = Rule("DL202", "type-not-allowed")
MISSING_LABEL = Rule("DL203", "missing-label")
UNKNOWN_LABEL = Rule("DL204", "unknown-label")
LABEL_SET_BY_PLACE = Rule("DL205", "label-set-by-place")
MISSING_LAST_REVIEWED = Rule("DL401", "missing-last-reviewed")

RULES = (
    NO_FRONTMATTER,
    MISSING_FIELD,
    MISSING_TYPE,
    NO_PLACE,
    TYPE_NOT_ALLOWED,
    MISSING_LABEL,
    UNKNOWN_LABEL,
    LABEL_SET_BY_PLACE,
    MISSING_LAST_REVIEWED,
)
