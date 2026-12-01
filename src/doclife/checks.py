"""Checks on one document."""

from collections.abc import Mapping
from pathlib import Path

from doclife.frontmatter import Field
from doclife.rules import (
    MISSING_FIELD,
    MISSING_LAST_REVIEWED,
    MISSING_TYPE,
    NO_FRONTMATTER,
    Diagnostic,
)
from doclife.settings import TypeRules


def check_fields(
    path: Path, fields: dict[str, Field] | None, types: Mapping[str, TypeRules]
) -> list[Diagnostic]:
    """The fields the document's type needs: its type, the type's required
    fields, and last_reviewed when the type is reviewed."""
    if fields is None:
        return [Diagnostic(path, NO_FRONTMATTER, "no frontmatter")]

    def missing(key: str) -> bool:
        return key not in fields or not fields[key].value

    def line(key: str) -> int:
        return fields[key].line if key in fields else 1

    if missing("type"):
        return [Diagnostic(path, MISSING_TYPE, "'type' missing", line("type"))]
    kind = fields["type"].value
    rules = types.get(kind, TypeRules())

    diagnostics = [
        Diagnostic(
            path,
            MISSING_FIELD,
            f"{key!r} missing (required for type {kind})",
            line(key),
        )
        for key in rules.required
        if missing(key)
    ]
    if rules.review and missing("last_reviewed"):
        diagnostics.append(
            Diagnostic(
                path,
                MISSING_LAST_REVIEWED,
                f"'last_reviewed' missing (type {kind} is reviewed; a date, or never)",
                line("last_reviewed"),
            )
        )
    return diagnostics
