"""Checks on one document."""

from collections.abc import Collection, Mapping
from datetime import date
from pathlib import Path

from doclife.frontmatter import (
    CREATED,
    MODIFIED,
    REVIEW_NEVER,
    REVIEWED,
    STATUS,
    Field,
    field_value,
    parse_date,
)
from doclife.globs import glob_match
from doclife.rules import (
    CREATED_AFTER_MODIFIED,
    INVALID_DATE,
    INVALID_LAST_REVIEWED,
    LABEL_SET_BY_PLACE,
    LIST_VALUE,
    MISSING_DATE,
    MISSING_FIELD,
    MISSING_LABEL,
    MISSING_LAST_REVIEWED,
    MISSING_TYPE,
    MODIFIED_BEFORE_COMMIT,
    NO_FRONTMATTER,
    NO_PLACE,
    PLACE_VALUE_MISMATCH,
    REVIEWED_IN_FUTURE,
    TYPE_NOT_ALLOWED,
    UNKNOWN_LABEL,
    Diagnostic,
    Rule,
)
from doclife.settings import ANY_CHANGE, BODY_CHANGE, Place, Settings, TypeRules

FIXED_DATES = (CREATED, MODIFIED)  # every document has both
# date.fromisoformat alone also takes 20260105 and, from 3.11, more forms.


def check_fields(
    path: Path,
    fields: dict[str, Field] | None,
    kind: str | None,
    types: Mapping[str, TypeRules],
    listed: Collection[str] = (),
) -> list[Diagnostic]:
    """The fields the document's type needs: its type, the type's required
    fields, and last_reviewed when the document is reviewed (ADR-010). A
    field in `listed` holds a list where it takes one value: present, and
    DL105's to report (ADR-011)."""
    if fields is None:
        return [Diagnostic(path, NO_FRONTMATTER, "no frontmatter")]

    def missing(key: str) -> bool:
        return key not in listed and (key not in fields or fields[key].empty)

    def line(key: str) -> int:
        return fields[key].line if key in fields else 1

    if kind is None:  # a list type is DL105's
        missing_type = Diagnostic(path, MISSING_TYPE, "'type' missing", line("type"))
        return [missing_type] if missing("type") else []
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
    # None, a status matching no entry, needs nothing: DL504 reports it.
    if rules.reviewed(field_value(fields, STATUS)) and missing(REVIEWED):
        diagnostics.append(
            Diagnostic(
                path,
                MISSING_LAST_REVIEWED,
                f"'last_reviewed' missing (type {kind} is reviewed; a date, or never)",
                line(REVIEWED),
            )
        )
    return diagnostics


def single_value_fields(path: str, kind: str | None, settings: Settings) -> set[str]:
    """The fields a document at the path takes one value in (ADR-011): its
    type and status, its dates, the label, its type's id field, and the
    fields its place fixes."""
    rules = settings.types.get(kind, TypeRules()) if kind else TypeRules()
    place = find_place(path, settings)
    label = settings.label.field if settings.label else None
    return {
        "type",
        STATUS,
        *FIXED_DATES,
        REVIEWED,
        *rules.dates,
        *(place.fields if place else ()),
        label,
        rules.id_field,
    } - {None}


def check_lists(path: Path, lists: Mapping[str, Field]) -> list[Diagnostic]:
    """DL105 for each field that takes one value but holds a list (ADR-011)."""
    return [
        Diagnostic(path, LIST_VALUE, f"{key!r} is a list; it takes one value", f.line)
        for key, f in lists.items()
    ]


def find_place(path: str, settings: Settings) -> Place | None:
    """The first place whose glob matches the path, from the repo root."""
    return next((p for p in settings.places if glob_match(p.path, path)), None)


def document_type(
    path: str, fields: dict[str, Field] | None, settings: Settings
) -> str | None:
    """The type the document writes, or else the one its place supplies
    when the place allows only one (ADR-001), with or without frontmatter
    (#45)."""
    written = fields.get("type") if fields else None
    if written and written.value:
        return written.value
    place = find_place(path, settings)
    return place.types[0] if place and len(place.types) == 1 else None


def check_place(
    path: Path,
    fields: dict[str, Field] | None,
    settings: Settings,
    listed: Collection[str] = (),
) -> list[Diagnostic]:
    """The document's type, label and fixed fields against the first place
    that matches its path, relative to the repo root. Places are opt-in:
    with none, only the label is checked, and each document sets its own.
    Missing frontmatter or type is check_fields' to report, so without
    frontmatter only the place is checked (#45). A field in `listed` is
    DL105's (ADR-011)."""
    place = find_place(path.as_posix(), settings)
    if place is None and settings.places:
        return [Diagnostic(path, NO_PLACE, "matches no place in doclife.toml")]
    if fields is None:
        return []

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

    if place:
        for name, value in place.fields.items():
            written = fields.get(name)
            if written and written.value and written.value != value:
                message = f"{name} is {written.value}, but {place.path} sets {value}"
                diagnostics.append(
                    Diagnostic(path, PLACE_VALUE_MISMATCH, message, written.line)
                )

    label = settings.label
    if label is None or label.field in listed:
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
    kind: str | None,
    types: Mapping[str, TypeRules],
    today: date,
    committed: date | None,
    modified_on: str = ANY_CHANGE,
    listed: Collection[str] = (),
) -> list[Diagnostic]:
    """The fixed dates, the dates the type declares, last_reviewed, and
    date_modified against the file's last commit, or the last that changed
    its body with modified-on = "body" (None: uncommitted, or a shallow
    clone can't date it). A field in `listed` is DL105's (ADR-011)."""
    if fields is None:
        return []
    diagnostics = []

    def add(rule: Rule, message: str, line: int = 1) -> None:
        diagnostics.append(Diagnostic(path, rule, message, line))

    declared = types.get(kind, TypeRules()).dates if kind else ()
    dates: dict[str, date | None] = {}
    for key in dict.fromkeys((*FIXED_DATES, *declared)):
        if key in listed:
            continue
        field = fields.get(key)
        if field is None or not field.value:
            if key in FIXED_DATES:
                add(MISSING_DATE, f"{key!r} missing", field.line if field else 1)
            continue
        dates[key] = parse_date(field.value)
        if dates[key] is None:
            add(INVALID_DATE, f"{key} {field.value!r} is not YYYY-MM-DD", field.line)

    created, modified = dates.get(CREATED), dates.get(MODIFIED)
    if created and modified and created > modified:
        add(
            CREATED_AFTER_MODIFIED,
            f"date_created {created} is after date_modified {modified}",
            fields[CREATED].line,
        )
    if modified and committed and modified < committed:
        commit = (
            "commit that changed its body" if modified_on == BODY_CHANGE else "commit"
        )
        add(
            MODIFIED_BEFORE_COMMIT,
            f"date_modified {modified} is older than the last {commit} ({committed});"
            " run doclife stamp",
            fields[MODIFIED].line,
        )

    reviewed = fields.get(REVIEWED)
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
