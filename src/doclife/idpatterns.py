"""Id, name, title and status patterns (ADR-001, ADR-005, ADR-006, ADR-009).

An id is a prefix and a run of N, one per digit: `ADR-NNN` matches ADR-001;
`RFC-NNNN` matches RFC-0042. A name is a whole file name less its
extension: the type's id first, if it has one, then text matched as
written, `YYYY-MM-DD` for a date and `*` at the end for the title part.
A title is an H1 in the same language, its `*` any text, and the id
optional. A status entry is one too, matched whole, its `*` any text and
the type's id anywhere in it standing for one id.
"""

import re
import unicodedata
from collections.abc import Iterable
from datetime import date
from functools import cache

from doclife.frontmatter import parse_date

ID_PATTERN = re.compile(r"(.*[^N])?(N+)")  # the prefix, then a digit per N
DATE = "YYYY-MM-DD"
TITLE_PART = "*"
SLUG = r"[a-z0-9]+(?:-[a-z0-9]+)*"  # lowercase words joined by single hyphens
ANY_TEXT = ".*"  # a title's `*`: an H1 is prose (ADR-009)


@cache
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


def id_key(pattern: str | None, value: str) -> str | None:
    """The form a value is compared to ids in (ADR-005). With no prefix an
    id is a number, so 14 and 014 are one, and a value that isn't one names
    none (None); with a prefix, or no id pattern at all, the value as written."""
    if pattern is None or _parts(pattern)[0]:
        return value
    return str(int(value)) if value.isascii() and value.isdigit() else None


def same_id(pattern: str, value: str, id: str) -> bool:
    """Whether a field's value is the id."""
    return id_key(pattern, value) == id_key(pattern, id)


def next_id(pattern: str, ids: Iterable[str]) -> str:
    """One past the highest of the pattern's ids, not the first gap: a gap
    is often a deleted or rejected document whose number shouldn't be
    reused. ValueError when the highest already fills every digit."""
    prefix, digits = _parts(pattern)
    highest = max((int(id.removeprefix(prefix)) for id in ids), default=0)
    if highest == 10**digits - 1:
        raise ValueError(f"{prefix}{highest} is the last id {pattern} allows")
    return f"{prefix}{highest + 1:0{digits}d}"


def ids_in(pattern: str | None, text: str) -> list[str]:
    """Each of the pattern's ids the text names; none without a pattern."""
    return compile_id(pattern).findall(text) if pattern else []


def slug(title: str) -> str:
    """The title as a name's `*`: lowercase words joined by hyphens,
    without accents; empty when nothing is left."""
    plain = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode()
    return "-".join(re.findall(r"[a-z0-9]+", plain.lower()))


def fill(
    pattern: str, id_pattern: str | None, id: str | None, today: date, rest: str = ""
) -> str:
    """Text of the pattern's form: the id and today's date where they go,
    and `rest` for a final `*`."""
    if id_pattern and id:
        pattern = pattern.replace(id_pattern, id, 1)
    text = pattern.replace(DATE, today.isoformat())
    if text.endswith(TITLE_PART):
        text = text.removesuffix(TITLE_PART) + rest
    return text


def _compile(
    pattern: str, id: str | None, rest: str, flags: int = 0
) -> re.Pattern[str]:
    """A pattern as a regex, with a group for each date: one id where the
    pattern first holds the type's id, and `rest` for a final `*`;
    ValueError when the pattern can't be used."""
    if not pattern:
        raise ValueError("must not be empty")
    if TITLE_PART in pattern[:-1]:
        raise ValueError(f"may have {TITLE_PART} only at the end")
    ends_open = pattern.endswith(TITLE_PART)
    pattern = pattern.removesuffix(TITLE_PART)
    before, named, after = pattern.partition(id) if id else (pattern, "", "")
    regex = _text(before) + (compile_id(id).pattern if named else "") + _text(after)
    return re.compile(regex + (rest if ends_open else ""), flags)


def _text(pattern: str) -> str:
    """Text matched as written, with a group for each date."""
    return "([0-9]{4}-[0-9]{2}-[0-9]{2})".join(map(re.escape, pattern.split(DATE)))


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


def matches_name(name: str, id: str | None, stem: str) -> bool:
    """Whether a file name less its extension, or a folder's name, has the
    pattern's form."""
    return _matches(compile_name(name, id), stem)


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
def compile_section(section: str) -> re.Pattern[str]:
    """The level-2 headings a required section matches (ADR-009): as a
    title with no id, ignoring case and trailing spaces; ValueError when
    the pattern can't be used."""
    return _compile(section.rstrip(), None, ANY_TEXT, re.IGNORECASE)


def matches_section(section: str, heading: str) -> bool:
    """Whether a level-2 heading's text, less trailing spaces, as
    `section_headings` gives it, matches a required section."""
    return _matches(compile_section(section), heading)


@cache
def compile_status(entry: str, id: str | None) -> re.Pattern[str]:
    """The statuses an entry allows, matched whole: `*` any text, and the
    type's id pattern, anywhere in it, one id (ADR-006); ValueError when
    the entry can't be used."""
    if id is not None and entry.count(id) > 1:
        raise ValueError(f"may name the id {id} only once")
    return _compile(entry, id, ANY_TEXT)


def status_entry(statuses: Iterable[str], id: str | None, status: str) -> str | None:
    """The entry a status belongs to: the one it matches with the most
    fixed text, the text other than a final `*`, so the order of the
    entries doesn't matter (#53); None when it matches none. Two entries
    with as much fixed text can both match only if they differ just in
    placeholders, and then the first wins."""
    matching = [
        entry for entry in statuses if _matches(compile_status(entry, id), status)
    ]
    return max(
        matching, key=lambda entry: len(entry.removesuffix(TITLE_PART)), default=None
    )


def missing_reference(
    statuses: Iterable[str], id: str | None, status: str
) -> str | None:
    """The entry a status would match if it named an id: the status has
    the entry's text before the type's id, but no id there (ADR-006);
    None when there's no such entry."""
    if id is None:
        return None
    for entry in statuses:
        before, named, _ = entry.partition(id)
        if (
            named
            and status.startswith(before)
            and not compile_id(id).match(status, len(before))
        ):
            return entry
    return None
