"""Writing diagnostics in each output format (ADR-002)."""

import json
import os
from collections.abc import Sequence
from pathlib import Path

from doclife.rules import Diagnostic

FORMATS = ("text", "json", "github")  # the first is the default

# GitHub's workflow commands: a message escapes %, CR and LF; a property
# such as file= or title= escapes : and , as well.
_MESSAGE = {"%": "%25", "\r": "%0D", "\n": "%0A"}
_MESSAGE_ESCAPES = str.maketrans(_MESSAGE)
_PROPERTY_ESCAPES = str.maketrans({**_MESSAGE, ":": "%3A", ",": "%2C"})


def render(
    diagnostics: Sequence[Diagnostic],
    output_format: str,
    root: Path,
    *,
    prefix: str = "",
) -> str:
    """The diagnostics as stdout should show them. text and json show
    paths from the current folder; github from the repo's top folder, since
    GitHub places an annotation by its path in the repository. prefix is
    root's folder from the top one, as git gives it ("cfg/", or "")."""
    if output_format == "json":
        entries = [
            {
                "path": shown(root, d.path.as_posix()),
                "line": d.line,
                "column": d.column,
                "code": d.rule.code,
                "name": d.rule.name,
                "message": d.message,
            }
            for d in diagnostics
        ]
        return json.dumps(entries, indent=2, ensure_ascii=False) + "\n"
    if output_format == "github":
        return "".join(
            f"::error file={(prefix + d.path.as_posix()).translate(_PROPERTY_ESCAPES)},"
            f"line={d.line},col={d.column},title={d.rule.code}::"
            f"{d.message.translate(_MESSAGE_ESCAPES)}\n"
            for d in diagnostics
        )
    return "".join(
        f"{shown(root, d.path.as_posix())}:{d.line}:{d.column}:"
        f" {d.rule.code} {d.message}\n"
        for d in diagnostics
    )


def shown(root: Path, name: str) -> str:
    """A path from the root, shown from the current folder as git shows it."""
    return Path(os.path.relpath(root / name)).as_posix()
