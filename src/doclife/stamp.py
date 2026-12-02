"""Setting date_modified to today, as the pre-commit hook does."""

import codecs
from datetime import date
from pathlib import Path

from doclife.frontmatter import DELIMITER, parse_frontmatter

MODIFIED = "date_modified"
CREATED = "date_created"  # a new date_modified goes after it


def stamp_text(text: str, today: date) -> str | None:
    """The text with date_modified set to today, or None when there's
    nothing to change: no frontmatter, or already stamped today. Line
    endings are kept as they are."""
    fields = parse_frontmatter(text)
    if fields is None:
        return None
    modified = fields.get(MODIFIED)
    if modified is not None and modified.value == today.isoformat():
        return None

    lines = text.splitlines(keepends=True)
    entry = f"{MODIFIED}: {today.isoformat()}"
    if modified is not None:
        index = modified.line - 1
        lines[index] = entry + _ending(lines[index])
    else:
        newline = _ending(lines[0])  # the opening --- always has one
        created = fields.get(CREATED)
        if created is not None:
            index = created.line
        else:
            index = next(
                i for i, line in enumerate(lines[1:], 1) if line.strip() == DELIMITER
            )
        lines.insert(index, entry + newline)
    return "".join(lines)


def _ending(line: str) -> str:
    """The line's own ending: \\n, \\r\\n, or none on a last line."""
    return line[len(line.rstrip("\r\n")) :]


def stamp_file(path: Path, today: date) -> bool:
    """Stamp the file in place; whether it changed. A byte order mark is
    kept if the file has one, and not added if it doesn't."""
    raw = path.read_bytes()
    encoding = "utf-8-sig" if raw.startswith(codecs.BOM_UTF8) else "utf-8"
    stamped = stamp_text(raw.decode(encoding), today)
    if stamped is None:
        return False
    path.write_bytes(stamped.encode(encoding))
    return True
