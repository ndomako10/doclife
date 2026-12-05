"""Markdown links: writing one, and finding the paths those in a file lead
to (ADR-001: doclife reads an index's links only to find what it lists)."""

import posixpath
import re
from urllib.parse import quote, unquote

# Link text, where a bracket or backslash would end or escape it.
_TEXT_ESCAPES = str.maketrans({c: "\\" + c for c in "\\[]"})
# An inline link's target, [text](target "title"), and a reference
# definition's, [name]: target; either may be in <angle brackets>.
_INLINE = re.compile(r"\]\(\s*(<[^>\n]*>|[^)\s]+)")
_DEFINITION = re.compile(r"^ {0,3}\[[^\]\n]+\]:[ \t]*(<[^>\n]*>|\S+)", re.MULTILINE)


def markdown_link(text: str, target: str) -> str:
    """A link to a path, its text escaped and its target URL-quoted."""
    return f"[{text.translate(_TEXT_ESCAPES)}]({quote(target)})"


def linked_paths(text: str, folder: str) -> set[str]:
    """The path each link in a file in the folder leads to, less any
    #anchor and with % escapes decoded; a folder's without a trailing /."""
    paths = set()
    for pattern in (_INLINE, _DEFINITION):
        for match in pattern.finditer(text):
            target = match.group(1).removeprefix("<").removesuffix(">")
            target = unquote(target.partition("#")[0])
            paths.add(posixpath.normpath(posixpath.join(folder, target)))
    return paths
