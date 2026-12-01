"""Checks on one document."""

from collections.abc import Mapping
from pathlib import Path

from doclife.frontmatter import Field
from doclife.globs import glob_match
from doclife.rules import (
    LABEL_SET_BY_PLACE,
    MISSING_FIELD,
    MISSING_LABEL,
    MISSING_LAST_REVIEWED,
    MISSING_TYPE,
    NO_FRONTMATTER,
    NO_PLACE,
    TYPE_NOT_ALLOWED,
    UNKNOWN_LABEL,
    Diagnostic,
)
from doclife.settings import Settings, TypeRules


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


def check_place(
    path: Path, fields: dict[str, Field] | None, settings: Settings
) -> list[Diagnostic]:
    """The document's type and label against the first place that matches
    its path, relative to the repo root. Missing frontmatter or type is
    check_fields' to report."""
    if fields is None:
        return []
    place = next(
        (p for p in settings.places if glob_match(p.path, path.as_posix())), None
    )
    if place is None:
        return [Diagnostic(path, NO_PLACE, "matches no place in doclife.toml")]

    diagnostics = []
    kind = fields.get("type")
    if kind and kind.value and kind.value not in place.types:
        allowed = ", ".join(sorted(place.types))
        diagnostics.append(
            Diagnostic(
                path,
                TYPE_NOT_ALLOWED,
                f"type {kind.value!r} doesn't belong in {place.path}"
                f" (allowed: {allowed})",
                kind.line,
            )
        )

    label = settings.label
    if label is None:
        return diagnostics
    field = fields.get(label.field)
    values = ", ".join(label.values)
    if place.label is not None:
        if field is not None:
            diagnostics.append(
                Diagnostic(
                    path,
                    LABEL_SET_BY_PLACE,
                    f"{label.field!r} is set by {place.path} ({place.label});"
                    " remove the field",
                    field.line,
                )
            )
    elif field is None or not field.value:
        diagnostics.append(
            Diagnostic(
                path,
                MISSING_LABEL,
                f"{label.field!r} missing (one of: {values})",
                field.line if field else 1,
            )
        )
    elif field.value not in label.values:
        diagnostics.append(
            Diagnostic(
                path,
                UNKNOWN_LABEL,
                f"{label.field} {field.value!r} is not one of: {values}",
                field.line,
            )
        )
    return diagnostics
