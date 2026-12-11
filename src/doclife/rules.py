"""The rules doclife checks, and the diagnostics they produce (ADR-002).

Codes and names are public interface: a code is never reused, and a removed
rule leaves a gap. Groups by hundreds: DL1xx frontmatter fields, DL2xx places
and labels, DL3xx dates, DL4xx review, DL5xx ids and indexes.
"""

import re
from dataclasses import dataclass
from functools import cache
from pathlib import Path


@dataclass(frozen=True)
class Rule:
    code: str
    name: str


@dataclass(frozen=True)
class Fix:
    """A line `check --fix` adds to a file, below its marker (ADR-002)."""

    file: str  # from the repo root; in either Unicode form, as git or settings spell it
    line: str


@dataclass(frozen=True)
class Diagnostic:
    path: Path
    rule: Rule
    message: str
    line: int = 1  # a problem with no line of its own points at the opening ---
    column: int = 1
    fix: Fix | None = None  # None: a person fixes it


NO_FRONTMATTER = Rule("DL101", "no-frontmatter")
MISSING_FIELD = Rule("DL102", "missing-field")
MISSING_TYPE = Rule("DL103", "missing-type")
UNKNOWN_RULE = Rule("DL104", "unknown-rule")
LIST_VALUE = Rule("DL105", "list-value")
NO_PLACE = Rule("DL201", "no-place")
TYPE_NOT_ALLOWED = Rule("DL202", "type-not-allowed")
MISSING_LABEL = Rule("DL203", "missing-label")
UNKNOWN_LABEL = Rule("DL204", "unknown-label")
LABEL_SET_BY_PLACE = Rule("DL205", "label-set-by-place")
PLACE_VALUE_MISMATCH = Rule("DL206", "place-value-mismatch")
MISSING_DATE = Rule("DL301", "missing-date")
INVALID_DATE = Rule("DL302", "invalid-date")
CREATED_AFTER_MODIFIED = Rule("DL303", "created-after-modified")
MODIFIED_BEFORE_COMMIT = Rule("DL304", "modified-before-commit")
MISSING_LAST_REVIEWED = Rule("DL401", "missing-last-reviewed")
INVALID_LAST_REVIEWED = Rule("DL402", "invalid-last-reviewed")
REVIEWED_IN_FUTURE = Rule("DL403", "reviewed-in-future")
INVALID_ID = Rule("DL501", "invalid-id")
DUPLICATE_ID = Rule("DL502", "duplicate-id")
TITLE_ID_MISMATCH = Rule("DL503", "title-id-mismatch")
UNKNOWN_STATUS = Rule("DL504", "unknown-status")
UNKNOWN_REFERENCE = Rule("DL505", "unknown-reference")
NOT_IN_INDEX = Rule("DL506", "not-in-index")
INVALID_NAME = Rule("DL507", "invalid-name")
MISSING_REFERENCE = Rule("DL508", "missing-reference")
TITLE_MISMATCH = Rule("DL509", "title-mismatch")
ID_FIELD_MISMATCH = Rule("DL510", "id-field-mismatch")
SELF_REFERENCE = Rule("DL511", "self-reference")
MISSING_SECTION = Rule("DL512", "missing-section")
SECTION_OUT_OF_ORDER = Rule("DL513", "section-out-of-order")
STATUS_CYCLE = Rule("DL514", "status-cycle")

RULES = (
    NO_FRONTMATTER,
    MISSING_FIELD,
    MISSING_TYPE,
    UNKNOWN_RULE,
    LIST_VALUE,
    NO_PLACE,
    TYPE_NOT_ALLOWED,
    MISSING_LABEL,
    UNKNOWN_LABEL,
    LABEL_SET_BY_PLACE,
    PLACE_VALUE_MISMATCH,
    MISSING_DATE,
    INVALID_DATE,
    CREATED_AFTER_MODIFIED,
    MODIFIED_BEFORE_COMMIT,
    MISSING_LAST_REVIEWED,
    INVALID_LAST_REVIEWED,
    REVIEWED_IN_FUTURE,
    INVALID_ID,
    DUPLICATE_ID,
    TITLE_ID_MISMATCH,
    UNKNOWN_STATUS,
    UNKNOWN_REFERENCE,
    NOT_IN_INDEX,
    INVALID_NAME,
    MISSING_REFERENCE,
    TITLE_MISMATCH,
    ID_FIELD_MISMATCH,
    SELF_REFERENCE,
    MISSING_SECTION,
    SECTION_OUT_OF_ORDER,
    STATUS_CYCLE,
)

GROUP = re.compile(r"DL\d")  # DL4: every DL4xx rule


@cache
def select_rules(selector: str) -> frozenset[Rule]:
    """The rules a selector names: a code (DL401), a name
    (missing-last-reviewed) or a group (DL4). Empty for anything else."""
    if GROUP.fullmatch(selector):
        return frozenset(rule for rule in RULES if rule.code.startswith(selector))
    rule = find_rule(selector)
    return frozenset({rule} if rule else ())


def find_rule(selector: str) -> Rule | None:
    """The one rule a code (DL401) or name (missing-last-reviewed) names."""
    return next((rule for rule in RULES if selector in (rule.code, rule.name)), None)
