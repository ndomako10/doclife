"""A document's frontmatter: the leading `---` block of `key: value` lines.

Not YAML: only top-level pairs are read, so doclife needs no parser outside
the standard library, and a value is a single scalar or a list of them
(ADR-011). Other indented, comment and bare lines are skipped.
"""

import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field, replace
from datetime import date

DELIMITER = "---"
H1 = "# "
H2 = "## "  # a section heading (ADR-009)
CODE_FENCE = re.compile(r" {0,3}(`{3,}|~{3,})")  # opens or closes a fenced block
ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
IGNORE_COMMENT = re.compile(r"#\s*doclife:\s*ignore\s+(.+)")  # ADR-002
SELECTOR_SEPARATOR = re.compile(r"[,\s]+")
FLOW_ITEM = re.compile(r"\"[^\"]*\"|'[^']*'|[^,]+")  # quoted, or up to a comma
BLOCK_ITEM = re.compile(r"\s*-(?:\s+(.*))?")  # a `- item` line under its key
# The fields doclife reads and writes, named here only (ADR-010).
CREATED, MODIFIED = "date_created", "date_modified"
REVIEWED = "last_reviewed"
REVIEW_NEVER = "never"  # last_reviewed for a document not yet reviewed
STATUS = "status"


@dataclass(frozen=True)
class Field:
    value: str  # the text after the colon, for a list as well
    line: int  # 1-based, in the whole document
    items: tuple["Field", ...] | None = None  # None: a single value (ADR-011)

    @property
    def empty(self) -> bool:
        """Whether the field holds nothing: no text, or a list of no items."""
        return not self.items if self.items is not None else not self.value

    @property
    def values(self) -> tuple["Field", ...]:
        """Its items, or for a single value the field itself."""
        return self.items if self.items is not None else (self,)

    @property
    def last_line(self) -> int:
        """The field's last line: its last item's, for a block list."""
        return self.items[-1].line if self.items else self.line


@dataclass(frozen=True)
class Document:
    """A document's text, its frontmatter and its type, read once for every
    check."""

    text: str
    fields: dict[str, Field] | None  # None: no frontmatter
    type: str | None  # its own, or the one its place supplies (ADR-001)
    # fields that take one value but hold a list, set aside from fields so
    # only DL105 reads them (ADR-011)
    lists: Mapping[str, Field] = field(default_factory=dict)


def field_value(fields: Mapping[str, Field] | None, key: str) -> str | None:
    """A field's value, or None when it's missing or empty."""
    field = fields.get(key) if fields else None
    return field.value or None if field else None


def parse_frontmatter(text: str) -> dict[str, Field] | None:
    """The document's fields, or None when it has no closed leading block."""
    block = _block(text)
    if block is None:
        return None
    fields: dict[str, Field] = {}
    blocks: dict[str, list[Field]] = {}  # each block list's items, by key
    open_block = None  # the items of the block list being read
    for number, line in block:
        if open_block is not None and (item := BLOCK_ITEM.fullmatch(line)):
            if item[1]:
                open_block.append(Field(_unquoted(item[1]), number))
            continue
        open_block = None
        key, colon, value = line.partition(":")
        if colon and key and not key.startswith((" ", "\t", "#", "-")):
            key, value = key.strip(), value.strip()
            fields[key] = Field(_unquoted(value), number, _flow_items(value, number))
            blocks.pop(key, None)  # a key written twice keeps its last
            if not value:
                open_block = blocks[key] = []
    for key, items in blocks.items():
        if items:
            fields[key] = replace(fields[key], items=tuple(items))
    return fields


def _flow_items(value: str, line: int) -> tuple[Field, ...] | None:
    """A `[a, b]` value's items, each at the key's line; None for any other
    value."""
    if not (value.startswith("[") and value.endswith("]")):
        return None
    found = (_unquoted(item) for item in FLOW_ITEM.findall(value[1:-1]))
    return tuple(Field(item, line) for item in found if item)


def _unquoted(value: str) -> str:
    return value.strip().strip("\"'")


def ignore_comments(text: str) -> list[tuple[int, tuple[str, ...]]]:
    """Each `# doclife: ignore RULE...` line in the frontmatter: its line
    number and the rules it names, as written."""
    found = []
    for number, line in _block(text) or []:
        match = IGNORE_COMMENT.fullmatch(line.strip())
        if match:
            found.append((number, tuple(SELECTOR_SEPARATOR.split(match[1].strip()))))
    return found


def body(text: str) -> str:
    """What the document says: the text after its frontmatter, or all of
    it when there's none, with \\r\\n read as \\n (#28)."""
    block = _block(text)
    if block is not None:  # its lines, then the opening and closing ---
        text = "".join(text.splitlines(keepends=True)[len(block) + 2 :])
    return text.replace("\r\n", "\n")


def _block(text: str) -> list[tuple[int, str]] | None:
    """The numbered lines inside a closed leading --- block, or None."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != DELIMITER:
        return None
    for end, line in enumerate(lines[1:], start=1):
        if line.strip() == DELIMITER:
            return list(enumerate(lines[1:end], start=2))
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
    for number, line in _prose_lines(text):
        if line.startswith(H1):
            return number, line[len(H1) :]
    return None


def section_headings(text: str) -> list[tuple[int, str]]:
    """The line number and text, less trailing spaces, of each level-2
    heading after the frontmatter."""
    return [
        (number, line[len(H2) :].rstrip())
        for number, line in _prose_lines(text)
        if line.startswith(H2)
    ]


def _prose_lines(text: str) -> Iterator[tuple[int, str]]:
    """Each line after the frontmatter, with its number, outside fenced code
    blocks, where a line starting with # is code, not a heading. A block
    closes at a fence of its own character at least as long as its opening
    one, with nothing after it, as CommonMark has it."""
    lines = text.splitlines()
    start = 0
    if lines and lines[0] == DELIMITER and DELIMITER in lines[1:]:
        start = lines.index(DELIMITER, 1) + 1
    opening = None  # the open block's fence
    for number, line in enumerate(lines[start:], start=start + 1):
        fence = CODE_FENCE.match(line)
        if opening is None:
            if fence:
                opening = fence[1]
            else:
                yield number, line
        elif (
            fence
            and fence[1][0] == opening[0]
            and len(fence[1]) >= len(opening)
            and not line[fence.end() :].strip()
        ):
            opening = None
