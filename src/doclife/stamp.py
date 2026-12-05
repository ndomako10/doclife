"""Setting date_modified, or last_reviewed, to today, as the pre-commit
hook does."""

import codecs
from collections.abc import Sequence
from datetime import date
from pathlib import Path

from doclife.frontmatter import (
    CREATED,
    DELIMITER,
    MODIFIED,
    REVIEWED,
    Document,
    body,
    parse_frontmatter,
)
from doclife.review import becomes_reviewed
from doclife.settings import BODY_CHANGE, Settings

# A new field goes after this one, if the document has it, or else last.
_GOES_AFTER = {MODIFIED: CREATED, REVIEWED: MODIFIED}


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
    stamped = text
    for key in keys:
        stamped = _set(stamped, key, today.isoformat()) or stamped
    return None if stamped == text else stamped


def _set(text: str, key: str, value: str) -> str | None:
    fields = parse_frontmatter(text)
    if fields is None:
        return None
    current = fields.get(key)
    if current is not None and current.value == value:
        return None

    lines = text.splitlines(keepends=True)
    entry = f"{key}: {value}"
    if current is not None:
        index = current.line - 1
        lines[index] = entry + _ending(lines[index])
    else:
        newline = _ending(lines[0])  # the opening --- always has one
        before = fields.get(_GOES_AFTER[key])
        if before is not None:
            index = before.line
        else:
            index = next(
                i for i, line in enumerate(lines[1:], 1) if line.strip() == DELIMITER
            )
        lines.insert(index, entry + newline)
    return "".join(lines)


def _ending(line: str) -> str:
    """The line's own ending: \\n, \\r\\n, or none on a last line."""
    return line[len(line.rstrip("\r\n")) :]


def stamp_file(path: Path, today: date, keys: Sequence[str] = (MODIFIED,)) -> bool:
    """Stamp the file in place; whether it changed. A byte order mark is
    kept if the file has one, and not added if it doesn't."""
    raw = path.read_bytes()
    encoding = "utf-8-sig" if raw.startswith(codecs.BOM_UTF8) else "utf-8"
    stamped = stamp_text(raw.decode(encoding), today, keys)
    if stamped is None:
        return False
    path.write_bytes(stamped.encode(encoding))
    return True
