"""A document's frontmatter: the leading `---` block of `key: value` lines.

Not YAML: only top-level pairs are read, so doclife needs no parser outside
the standard library. Indented, comment and bare lines are skipped.
"""

from dataclasses import dataclass

DELIMITER = "---"


@dataclass(frozen=True)
class Field:
    value: str
    line: int  # 1-based, in the whole document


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
