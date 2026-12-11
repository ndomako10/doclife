"""Adding the date fields a document is missing, from git history (#44,
ADR-002)."""

from collections.abc import Mapping
from datetime import date

from doclife.frontmatter import (
    CREATED,
    DELIMITER,
    MODIFIED,
    REVIEW_NEVER,
    REVIEWED,
    Document,
    field_value,
)
from doclife.review import reviewed
from doclife.settings import Settings
from doclife.writing import new_block, set_fields


def fields_to_add(
    document: Document,
    settings: Settings,
    created: date | None,
    modified: date | None,
) -> dict[str, str] | None:
    """The date fields the document is missing or has empty, with the
    values to give them: last_reviewed only where it's reviewed (ADR-010).
    None when it's missing a date given as None, one a shallow clone can't
    know. A value that isn't a date, or is a list, is left for check to
    report."""

    def absent(key: str) -> bool:
        return key not in document.lists and field_value(document.fields, key) is None

    values = {}
    for key, day in ((CREATED, created), (MODIFIED, modified)):
        if absent(key):
            if day is None:
                return None
            values[key] = day.isoformat()
    if reviewed(document, settings) and absent(REVIEWED):
        values[REVIEWED] = REVIEW_NEVER
    return values


def backfill_text(text: str, values: Mapping[str, str]) -> str | None:
    """The text with each field in values added, in a new block when it
    has no frontmatter, or None when there's nothing to add. A block with
    no closing line is left for check to report."""
    if not values:
        return None
    lines = text.splitlines()
    if not lines or lines[0].strip() != DELIMITER:
        return new_block(text, values)
    return set_fields(text, values)
