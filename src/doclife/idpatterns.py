"""Id, name, title and status patterns (ADR-001, ADR-005, ADR-006, ADR-009).

An id is a prefix and a run of N, one per digit: `ADR-NNN` matches ADR-001;
`RFC-NNNN` matches RFC-0042. A name is a whole file name less its
extension: the type's id first, if it has one, then text matched as
written, `YYYY-MM-DD` for a date and `*` at the end for the title part.
A title is an H1 in the same language, its `*` any text, and the id
optional. A status entry is matched as written, the type's id in it
standing for one id.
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
ANY_TEXT = ".*"  # a title's `*`: an H1 is prose (ADR-009)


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


def _compile(pattern: str, id: str | None, rest: str) -> re.Pattern[str]:
    """A name or title pattern as a regex, with a group for each date: the
    id first if the pattern starts with it, and `rest` for a final `*`;
    ValueError when the pattern can't be used."""
    if not pattern:
        raise ValueError("must not be empty")
    if TITLE_PART in pattern[:-1]:
        raise ValueError(f"may have {TITLE_PART} only at the end")
    regex = ""
    if starts_with_id(pattern, id):
        regex, pattern = compile_id(id).pattern, pattern.removeprefix(id)
    ends_open = pattern.endswith(TITLE_PART)
    texts = pattern.removesuffix(TITLE_PART).split(DATE)
    regex += "([0-9]{4}-[0-9]{2}-[0-9]{2})".join(map(re.escape, texts))
    return re.compile(regex + (rest if ends_open else ""))


def starts_with_id(pattern: str, id: str | None) -> bool:
    """Whether a name or title pattern starts with the type's id, so a
    match needs the file's id there."""
    return id is not None and pattern.startswith(id)


def _matches(pattern: re.Pattern[str], text: str) -> bool:
    """Whether text has the pattern's form, each date in it a real one."""
    match = pattern.fullmatch(text)
    return bool(match) and all(parse_date(date) for date in match.groups())


@cache
def compile_name(name: str, id: str | None) -> re.Pattern[str]:
    """The file-name stems a name pattern matches, `*` a slug; ValueError
    when the pattern can't be used."""
    regex = _compile(name, id, SLUG)
    if id is not None and not starts_with_id(name, id):
        raise ValueError(f"must start with the id {id}")
    return regex


def matches_name(name: str, id: str | None, file_name: str) -> bool:
    """Whether a file name, less its extension, has the pattern's form."""
    return _matches(compile_name(name, id), PurePosixPath(file_name).stem)


@cache
def compile_title(title: str, id: str | None) -> re.Pattern[str]:
    """The H1s a title pattern matches, `*` any text, since an H1 is prose
    (ADR-009); ValueError when the pattern can't be used."""
    if id is not None and id in title.removeprefix(id):
        raise ValueError(f"may name the id {id} only at the start")
    return _compile(title, id, ANY_TEXT)


def matches_title(title: str, id: str | None, h1: str) -> bool:
    """Whether an H1's text, less trailing spaces, has the pattern's form."""
    return _matches(compile_title(title, id), h1.rstrip())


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
