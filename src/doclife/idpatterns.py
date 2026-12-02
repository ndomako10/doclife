"""Id, name and status patterns (ADR-001, ADR-005, ADR-006).

An id is a prefix and a run of N, one per digit: `ADR-NNN` matches ADR-001;
`RFC-NNNN` matches RFC-0042. A name is a whole file name less its
extension: the type's id first, if it has one, then text matched as
written, `YYYY-MM-DD` for a date and `*` at the end for the title part.
A status entry is matched as written, the type's id in it standing for one
id.
"""

import re
from collections.abc import Iterable
from functools import cache
from pathlib import PurePosixPath

from doclife.frontmatter import parse_date

ID_PATTERN = re.compile(r"(.*[^N])?(N+)")  # the prefix, then a digit per N
DATE = "YYYY-MM-DD"
TITLE_PART = "*"
SLUG = r"[a-z0-9]+(?:-[a-z0-9]+)*"  # lowercase words joined by single hyphens


def _parts(pattern: str) -> tuple[str, int]:
    """The pattern's prefix and its number of digits."""
    match = ID_PATTERN.fullmatch(pattern)
    if not match:
        raise ValueError(f"{pattern!r} must end with a run of N, such as ADR-NNN")
    return match.group(1) or "", len(match.group(2))


@cache
def compile_id(pattern: str) -> re.Pattern[str]:
    """The ids a pattern matches; ValueError unless it ends with a run of N."""
    prefix, digits = _parts(pattern)
    return re.compile(rf"(?<![\w-]){re.escape(prefix)}\d{{{digits}}}(?!\d)")


def next_id(pattern: str, ids: Iterable[str]) -> str:
    """One past the highest of the pattern's ids, not the first gap: a gap
    is often a deleted or rejected document whose number shouldn't be
    reused. ValueError when the highest already fills every digit."""
    prefix, digits = _parts(pattern)
    highest = max((int(id.removeprefix(prefix)) for id in ids), default=0)
    if highest == 10**digits - 1:
        raise ValueError(f"{prefix}{highest} is the last id {pattern} allows")
    return f"{prefix}{highest + 1:0{digits}d}"


@cache
def compile_name(name: str, id: str | None) -> re.Pattern[str]:
    """The file-name stems a name pattern matches, with a group for each
    date; ValueError when the pattern can't be used."""
    if not name:
        raise ValueError("must not be empty")
    if id is not None and not name.startswith(id):
        raise ValueError(f"must start with the id {id}")
    if TITLE_PART in name[:-1]:
        raise ValueError(f"may have {TITLE_PART} only at the end")
    regex = ""
    if id is not None:
        regex, name = compile_id(id).pattern, name.removeprefix(id)
    title = name.endswith(TITLE_PART)
    texts = name.removesuffix(TITLE_PART).split(DATE)
    regex += "([0-9]{4}-[0-9]{2}-[0-9]{2})".join(map(re.escape, texts))
    return re.compile(regex + (SLUG if title else ""))


def matches_name(name: str, id: str | None, file_name: str) -> bool:
    """Whether a file name, less its extension, has the pattern's form, each
    date in it a real one."""
    match = compile_name(name, id).fullmatch(PurePosixPath(file_name).stem)
    return bool(match) and all(parse_date(text) for text in match.groups())


@cache
def compile_status(entry: str, id: str | None) -> re.Pattern[str]:
    """The statuses an entry allows, matched from the start: the entry as
    written, with the type's id pattern in it standing for one id;
    ValueError when it holds the id pattern more than once."""
    before = reference_prefix(entry, id)
    if before is None:
        return re.compile(re.escape(entry))
    after = entry[len(before) + len(id) :]
    if id in after:
        raise ValueError(f"may name the id {id} only once")
    return re.compile(re.escape(before) + compile_id(id).pattern + re.escape(after))


def reference_prefix(entry: str, id: str | None) -> str | None:
    """The text before the type's id pattern in a status entry, or None
    when the entry doesn't hold it."""
    if id is None or id not in entry:
        return None
    return entry.partition(id)[0]
