"""Writing date fields into a document, for stamp and backfill, and
entries into an index, for check --fix, keeping each file's line endings
and any byte order mark (ADR-008)."""

import codecs
import re
from collections.abc import Mapping
from pathlib import Path

from doclife.frontmatter import (
    CREATED,
    DELIMITER,
    MODIFIED,
    REVIEWED,
    parse_frontmatter,
)

# The order date fields go in: a new one goes after the nearest earlier one
# the document has, else before the nearest later one, else last.
DATE_ORDER = (CREATED, MODIFIED, REVIEWED)
# The line in an index below which check --fix may add entries (ADR-002).
INDEX_MARKER = "<!-- doclife:index -->"
LIST_ITEM = re.compile(r"\s*(?:[-*+]|\d+[.)])\s")


def set_fields(text: str, values: Mapping[str, str]) -> str | None:
    """The text with each date field in values set, in order, or None when
    there's nothing to change: no frontmatter, or already those values."""
    changed = text
    for key, value in values.items():
        changed = _set_field(changed, key, value) or changed
    return None if changed == text else changed


def _set_field(text: str, key: str, value: str) -> str | None:
    """The text with one date field, a DATE_ORDER key, set in place or
    inserted, or None when there's nothing to change."""
    fields = parse_frontmatter(text)
    if fields is None:
        return None
    current = fields.get(key)
    if current is not None and current.value == value:
        return None

    lines = text.splitlines(keepends=True)
    entry = f"{key}: {value}"
    if current is not None:  # a block list's items go with it (ADR-011)
        first, last = current.line - 1, current.last_line - 1
        lines[first : last + 1] = [entry + _ending(lines[last])]
    else:
        lines.insert(_insert_at(lines, fields, key), entry + _ending(lines[0]))
    return "".join(lines)


def _insert_at(lines: list[str], fields: Mapping, key: str) -> int:
    """The index of the line a new date field goes before."""
    at = DATE_ORDER.index(key)
    for earlier in reversed(DATE_ORDER[:at]):
        if earlier in fields:
            return fields[earlier].last_line  # the line after it, from 0
    for later in DATE_ORDER[at + 1 :]:
        if later in fields:
            return fields[later].line - 1
    return next(i for i, line in enumerate(lines[1:], 1) if line.strip() == DELIMITER)


def set_fields_in_file(path: Path, values: Mapping[str, str]) -> bool:
    """set_fields for a file, in place; whether it changed."""
    text = set_fields(read_file(path), values)
    if text is None:
        return False
    write_file(path, text)
    return True


def add_index_entries(text: str, entries: list[str]) -> str | None:
    """The index's text with each entry added after the list that follows
    its first marker, or None when it has no marker. The list runs past
    blank lines and an item's indented lines, and ends at other text."""
    lines = text.splitlines(keepends=True)
    marker = next(
        (i for i, line in enumerate(lines) if line.strip() == INDEX_MARKER), None
    )
    if marker is None:
        return None
    end, in_list = marker, False
    for i, line in enumerate(lines[marker + 1 :], start=marker + 1):
        if not line.strip():
            continue
        if LIST_ITEM.match(line):
            end, in_list = i, True
        elif in_list and line[:1].isspace():  # an item running on
            end = i
        else:
            break
    newline = _ending(lines[marker]) or "\n"
    lines[end] += "" if _ending(lines[end]) else newline
    lines[end + 1 : end + 1] = [entry + newline for entry in entries]
    return "".join(lines)


def new_block(text: str, values: Mapping[str, str]) -> str:
    """The text with a frontmatter block holding values put before it, in
    the text's own line endings."""
    lines = text.splitlines(keepends=True)
    newline = (_ending(lines[0]) if lines else "") or "\n"
    entries = "".join(f"{key}: {value}{newline}" for key, value in values.items())
    return f"{DELIMITER}{newline}{entries}{DELIMITER}{newline}{text}"


def _ending(line: str) -> str:
    """The line's own ending: \\n, \\r\\n, or none on a last line."""
    return line[len(line.rstrip("\r\n")) :]


def read_file(path: Path) -> str:
    """The file's text, less any byte order mark, with its line endings as
    they are."""
    return path.read_bytes().decode("utf-8-sig")


def write_file(path: Path, text: str) -> None:
    """Write the text over the file, keeping a byte order mark if the file
    has one, and not adding one if it doesn't."""
    path.write_bytes(encoded(text, path.read_bytes()))


def encoded(text: str, original: bytes) -> bytes:
    """The text as bytes, with a byte order mark if the original has one."""
    bom = original.startswith(codecs.BOM_UTF8)
    return text.encode("utf-8-sig" if bom else "utf-8")
