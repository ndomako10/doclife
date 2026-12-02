"""Glob patterns as git's pathspec `glob` magic reads them (gitglossary).

Anchored at the repo root. `*`, `?` and `[...]` don't match `/`. `**` is
only a whole folder: a leading `**/` matches in all folders, a trailing
`/**` matches everything inside, and `/**/` matches zero or more folders.
Python 3.11 has no `glob.translate`, so patterns are translated here.
"""

import re
from functools import cache

from doclife.names import comparable

ANY_FOLDERS = "**"


@cache
def compile_glob(pattern: str) -> re.Pattern[str]:
    """The pattern as a regex; ValueError when `**` isn't a whole folder."""
    parts = comparable(pattern).split("/")
    if any(ANY_FOLDERS in part and part != ANY_FOLDERS for part in parts):
        raise ValueError(
            f"{pattern!r}: '**' must be a whole folder, as in docs/**/a.md"
        )
    regex = ""
    last = len(parts) - 1
    for index, part in enumerate(parts):
        if part != ANY_FOLDERS:
            regex += _segment(part) + ("/" if index < last else "")
        elif index == last:
            regex += ".+"  # everything inside, at any depth
        else:
            regex += "(?:[^/]+/)*"  # zero or more whole folders
    return re.compile(regex)


def glob_match(pattern: str, path: str) -> bool:
    """Whether a /-separated path relative to the repo root matches."""
    return compile_glob(pattern).fullmatch(comparable(path)) is not None


def _segment(part: str) -> str:
    regex, index = "", 0
    while index < len(part):
        char = part[index]
        index += 1
        if char == "*":
            regex += "[^/]*"
        elif char == "?":
            regex += "[^/]"
        elif char == "[" and (end := part.find("]", index + 1)) != -1:
            members = part[index:end].replace("\\", "\\\\")
            if members.startswith("!"):
                members = "^" + members[1:]
            regex += f"(?!/)[{members}]"
            index = end + 1
        else:
            regex += re.escape(char)
    return regex
