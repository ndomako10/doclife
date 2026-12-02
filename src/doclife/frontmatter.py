"""A document's frontmatter: the leading `---` block of `key: value` lines.

Not YAML: only top-level pairs are read, so doclife needs no parser outside
the standard library. Indented, comment and bare lines are skipped.
"""

import re
from dataclasses import dataclass
from datetime import date

DELIMITER = "---"
H1 = "# "
ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


@dataclass(frozen=True)
class Field:
    value: str
    line: int  # 1-based, in the whole document


@dataclass(frozen=True)
class Document:
    """A document's text and its frontmatter, parsed once for every check."""

    text: str
    fields: dict[str, Field] | None  # None: no frontmatter


def parse_frontmatter(text: str) -> dict[str, Field] | None:
    """The document's fields, or None when it has no closed leading block."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != DELIMITER:
        return None
    fields: dict[str, Field] = {}
    for number, line in enumerate(lines[1:], start=2):
        if line.strip() == DELIMITER:
            return fields
        key, colon, value = line.partition(":")
        if colon and key and not key.startswith((" ", "\t", "#")):
            fields[key.strip()] = Field(value.strip().strip("\"'"), number)
    return None


def parse_date(value: str) -> date | None:
    """A YYYY-MM-DD date, or None for anything else."""
    if not ISO_DATE.fullmatch(value):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:  # a day that doesn't exist, such as 2026-02-30
        return None


def first_h1(text: str) -> tuple[int, str] | None:
    """The line number and text of the first H1 after the frontmatter."""
    lines = text.splitlines()
    body = 0
    if lines and lines[0] == DELIMITER and DELIMITER in lines[1:]:
        body = lines.index(DELIMITER, 1) + 1
    for number, line in enumerate(lines[body:], start=body + 1):
        if line.startswith(H1):
            return number, line[len(H1) :]
    return None
