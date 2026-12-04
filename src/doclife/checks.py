"""Checks on one document."""

from collections.abc import Mapping
from datetime import date
from pathlib import Path

from doclife.frontmatter import Field, parse_date
from doclife.globs import glob_match
from doclife.rules import (
    CREATED_AFTER_MODIFIED,
    INVALID_DATE,
    INVALID_LAST_REVIEWED,
    LABEL_SET_BY_PLACE,
    MISSING_DATE,
    MISSING_FIELD,
    MISSING_LABEL,
    MISSING_LAST_REVIEWED,
    MISSING_TYPE,
    MODIFIED_BEFORE_COMMIT,
    NO_FRONTMATTER,
    NO_PLACE,
    REVIEWED_IN_FUTURE,
    TYPE_NOT_ALLOWED,
    UNKNOWN_LABEL,
    Diagnostic,
    Rule,
)
from doclife.settings import ANY_CHANGE, BODY_CHANGE, Place, Settings, TypeRules

FIXED_DATES = ("date_created", "date_modified")  # every document has both
REVIEW_NEVER = "never"  # last_reviewed for a document not yet reviewed
# date.fromisoformat alone also takes 20260105 and, from 3.11, more forms.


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


def find_place(path: str, settings: Settings) -> Place | None:
    """The first place whose glob matches the path, from the repo root."""
    return next((p for p in settings.places if glob_match(p.path, path)), None)


def with_supplied_type(
    path: str, fields: dict[str, Field] | None, settings: Settings
) -> dict[str, Field] | None:
    """The fields, with the type its place supplies when the document sets
    none and the place allows only one (ADR-001)."""
    if fields is None or ("type" in fields and fields["type"].value):
        return fields
    supplied = supplied_type(find_place(path, settings))
    if supplied is None:
        return fields
    line = fields["type"].line if "type" in fields else 1
    return {**fields, "type": Field(supplied, line)}


def supplied_type(place: Place | None) -> str | None:
    """The type a place supplies: its only type, if it has one."""
    return place.types[0] if place and len(place.types) == 1 else None


def check_place(
    path: Path, fields: dict[str, Field] | None, settings: Settings
) -> list[Diagnostic]:
    """The document's type and label against the first place that matches
    its path, relative to the repo root. Places are opt-in: with none, only
    the label is checked, and each document sets its own. Missing
    frontmatter or type is check_fields' to report."""
    if fields is None:
        return []
    place = find_place(path.as_posix(), settings)
    if place is None and settings.places:
        return [Diagnostic(path, NO_PLACE, "matches no place in doclife.toml")]

    diagnostics = []
    kind = fields.get("type")
    if place and kind and kind.value and kind.value not in place.types:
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
    if place and place.label is not None:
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


def check_dates(
    path: Path,
    fields: dict[str, Field] | None,
    types: Mapping[str, TypeRules],
    today: date,
    committed: date | None,
    modified_on: str = ANY_CHANGE,
) -> list[Diagnostic]:
    """The fixed dates, the dates the type declares, last_reviewed, and
    date_modified against the file's last commit, or the last that changed
    its body with modified-on = "body" (None: uncommitted, or a shallow
    clone can't date it)."""
    if fields is None:
        return []
    diagnostics = []

    def add(rule: Rule, message: str, line: int = 1) -> None:
        diagnostics.append(Diagnostic(path, rule, message, line))

    kind = fields.get("type")
    declared = types.get(kind.value, TypeRules()).dates if kind else ()
    dates: dict[str, date | None] = {}
    for key in dict.fromkeys((*FIXED_DATES, *declared)):
        field = fields.get(key)
        if field is None or not field.value:
            if key in FIXED_DATES:
                add(MISSING_DATE, f"{key!r} missing", field.line if field else 1)
            continue
        dates[key] = parse_date(field.value)
        if dates[key] is None:
            add(INVALID_DATE, f"{key} {field.value!r} is not YYYY-MM-DD", field.line)

    created, modified = dates.get("date_created"), dates.get("date_modified")
    if created and modified and created > modified:
        add(
            CREATED_AFTER_MODIFIED,
            f"date_created {created} is after date_modified {modified}",
            fields["date_created"].line,
        )
    if modified and committed and modified < committed:
        commit = (
            "commit that changed its body" if modified_on == BODY_CHANGE else "commit"
        )
        add(
            MODIFIED_BEFORE_COMMIT,
            f"date_modified {modified} is older than the last {commit} ({committed});"
            " run doclife stamp",
            fields["date_modified"].line,
        )

    reviewed = fields.get("last_reviewed")
    if reviewed and reviewed.value and reviewed.value != REVIEW_NEVER:
        reviewed_on = parse_date(reviewed.value)
        if reviewed_on is None:
            add(
                INVALID_LAST_REVIEWED,
                f"last_reviewed {reviewed.value!r} is not YYYY-MM-DD or never",
                reviewed.line,
            )
        elif reviewed_on > today:
            add(
                REVIEWED_IN_FUTURE,
                f"last_reviewed {reviewed_on} is after today",
                reviewed.line,
            )
    return diagnostics
