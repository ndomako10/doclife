"""Writing diagnostics (ADR-002) and the document list (ADR-007) in each
output format."""

import json
import os
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from urllib.parse import quote

from doclife.listing import Entry
from doclife.review import Due
from doclife.rules import Diagnostic

FORMATS = ("text", "json", "github")  # the first is the default
LIST_FORMATS = ("text", "json")
DUE_FORMATS = ("text", "json", "markdown")
NOT_SET = "-"  # a value a document doesn't set, in the text list

# GitHub's workflow commands: a message escapes %, CR and LF; a property
# such as file= or title= escapes : and , as well.
_MESSAGE = {"%": "%25", "\r": "%0D", "\n": "%0A"}
_MESSAGE_ESCAPES = str.maketrans(_MESSAGE)
_PROPERTY_ESCAPES = str.maketrans({**_MESSAGE, ":": "%3A", ",": "%2C"})
# Markdown link text, where a bracket or backslash would end or escape it.
_LINK_TEXT_ESCAPES = str.maketrans({c: "\\" + c for c in "\\[]"})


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


def render_list(
    entries: Sequence[Entry],
    labels: Sequence[str] | None,
    output_format: str,
    root: Path,
) -> str:
    """The document list as stdout should show it, with paths from the
    current folder. json holds the label values, lowest first, beside the
    documents; text is a tab-separated line per document."""
    rows = [
        {
            "path": shown(root, e.path),
            "type": e.type,
            "label": e.label,
            "id": e.id,
            "status": e.status,
            "reviewed": e.reviewed,
        }
        for e in entries
    ]
    if output_format == "json":
        listing = {"labels": list(labels) if labels else None, "documents": rows}
        return json.dumps(listing, indent=2, ensure_ascii=False) + "\n"
    return "".join("\t".join(map(_cell, row.values())) + "\n" for row in rows)


def _cell(value: str | bool | None) -> str:
    """A value in the text list, with yes or no for whether it's reviewed."""
    if value is None:
        return NOT_SET
    if isinstance(value, bool):
        return "yes" if value else "no"
    return value


def render_due(
    due: Sequence[Due], output_format: str, root: Path, today: date, *, prefix: str = ""
) -> str:
    """The documents due for review as stdout should show them (#32). text
    and json show paths from the current folder; markdown, a checklist for
    an issue, from the repo's top folder, where its links are read. prefix
    is root's folder from the top one, as for render."""
    if output_format == "json":
        entries = [
            {
                "path": shown(root, d.path),
                "last_reviewed": d.last_reviewed and d.last_reviewed.isoformat(),
                "days": d.days(today),
                "reason": d.reason,
            }
            for d in due
        ]
        return json.dumps(entries, indent=2, ensure_ascii=False) + "\n"
    if output_format == "markdown":
        lines = []
        for d in due:
            path = prefix + d.path
            link = f"[{path.translate(_LINK_TEXT_ESCAPES)}]({quote(path)})"
            when = f"last reviewed: {d.last_reviewed}" if d.last_reviewed else None
            lines.append(f"- [ ] {link} ({when or 'never reviewed'})\n")
        return "".join(lines)
    return "".join(
        f"{shown(root, d.path)}: "
        + (
            f"last reviewed {d.last_reviewed}, {d.days(today)} days ago"
            if d.last_reviewed
            else "never reviewed"
        )
        + "\n"
        for d in due
    )
