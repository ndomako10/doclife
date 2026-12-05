"""Setting date_modified, or last_reviewed, to today, as the pre-commit
hook does."""

from collections.abc import Sequence
from datetime import date
from pathlib import Path

from doclife.frontmatter import MODIFIED, REVIEWED, Document, body
from doclife.review import becomes_reviewed
from doclife.settings import BODY_CHANGE, Settings
from doclife.writing import read_file, set_fields, write_file


def fields_to_stamp(
    before: Document | None, after: Document, settings: Settings
) -> list[str]:
    """The fields a change to a document sets to today: date_modified,
    unless only the body counts and only the frontmatter changed (#28), and
    last_reviewed when the change makes the document reviewed (ADR-010).
    before is the document at HEAD, None when it's new."""
    keys = []
    frontmatter_only = before is not None and body(before.text) == body(after.text)
    if not (settings.modified_on == BODY_CHANGE and frontmatter_only):
        keys.append(MODIFIED)
    if becomes_reviewed(before, after, settings):
        keys.append(REVIEWED)
    return keys


def stamp_text(text: str, today: date, keys: Sequence[str] = (MODIFIED,)) -> str | None:
    """The text with each field in keys set to today, in order, or None
    when there's nothing to change: no frontmatter, or already set today.
    Line endings are kept as they are."""
    return set_fields(text, dict.fromkeys(keys, today.isoformat()))


def stamp_file(path: Path, today: date, keys: Sequence[str] = (MODIFIED,)) -> bool:
    """Stamp the file in place; whether it changed. A byte order mark is
    kept if the file has one, and not added if it doesn't."""
    stamped = stamp_text(read_file(path), today, keys)
    if stamped is None:
        return False
    write_file(path, stamped)
    return True
