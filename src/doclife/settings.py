"""A repo's rules, read from the doclife.toml at its root (ADR-001)."""

import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

from doclife.frontmatter import STATUS
from doclife.globs import compile_glob
from doclife.idpatterns import (
    compile_id,
    compile_name,
    compile_section,
    compile_status,
    compile_title,
    status_entry,
)
from doclife.rules import select_rules

FILE_NAME = "doclife.toml"
# What moves date_modified (#28): any change to the file, or only to its body.
ANY_CHANGE, BODY_CHANGE = "any", "body"
IN_FILE, IN_FOLDER = "file", "folder"  # where a type's id is (ADR-005)


class SettingsError(Exception):
    """The settings file is missing, unreadable or breaks the format."""


class SettingsNotFound(SettingsError):
    """There's no settings file."""


@dataclass(frozen=True)
class Label:
    field: str
    values: tuple[str, ...]  # lowest first


@dataclass(frozen=True)
class Place:
    path: str
    types: tuple[str, ...]
    label: str | None = None  # None: each document sets its own
    # a field's value each document here must write, by field (#54)
    fields: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Body:
    """What a type reads past the frontmatter; nothing by default (ADR-008)."""

    title: str | None = None  # the H1's form, such as ADR-NNN: * (ADR-009)
    sections: tuple[str, ...] = ()  # level-2 headings each document needs
    sections_in_order: bool = False  # the sections present come as listed
    last_section: str | None = None  # a heading each document ends with
    template: str | None = None  # the file a new one's body starts from

    @property
    def reads(self) -> bool:
        """Whether the type reads past the frontmatter at all (ADR-008)."""
        return bool(self.title or self.sections or self.last_section)


@dataclass(frozen=True)
class StatusRules:
    """What a status changes for its type (ADR-010)."""

    review: bool  # overrides the type's


@dataclass(frozen=True)
class TypeRules:
    review: bool = False
    review_after_days: int | None = None  # None: the repo's period
    required: tuple[str, ...] = ()
    dates: tuple[str, ...] = ()  # a YYYY-MM-DD date whenever set
    id: str | None = None  # a pattern such as ADR-NNN that file names start with
    name: str | None = None  # the whole file name's form, such as ADR-NNN-* (ADR-005)
    id_in: str = IN_FILE  # or IN_FOLDER: the id and name are the folder's
    id_field: str | None = None  # a frontmatter field that holds the id
    statuses: tuple[str, ...] = ()  # the forms a status may take (ADR-006)
    status: Mapping[str, StatusRules] = field(default_factory=dict)  # by entry
    index: str | None = None  # the file listing every document of the type
    # the index file's name in a folder: the nearest one above lists each
    folder_index: str | None = None
    # a field naming a document, by field: the type it names (ADR-006)
    references: Mapping[str, str] = field(default_factory=dict)
    body: Body = Body()

    def id_name(self, path: str) -> str | None:
        """The name the type's id and name pattern are in (ADR-005): the
        file name less its extension, or with id-in = "folder" the name of
        the folder the document is in; None when it is in no folder."""
        found = PurePosixPath(path)
        if self.id_in == IN_FOLDER:
            return found.parent.name or None
        return found.stem

    @property
    def checked_as_a_set(self) -> bool:
        """Whether the type's documents are checked against each other, or
        against an index: it has an id, a name, statuses, an index, a
        folder index, references, or a body table with a title or
        sections."""
        return bool(
            self.id
            or self.name
            or self.statuses
            or self.index
            or self.folder_index
            or self.references
            or self.body.reads
        )

    @property
    def reviewable(self) -> bool:
        """Whether a document of the type can be reviewed, in some status."""
        return self.review or any(rules.review for rules in self.status.values())

    def reviewed(self, status: str | None) -> bool | None:
        """Whether a document of the type in this status is reviewed
        (ADR-010): its entry's table, or else the type's review. None when
        the status matches no entry, so doclife can't tell; DL504 reports
        it."""
        if not status or not self.statuses:
            return self.review
        entry = status_entry(self.statuses, self.id, status)
        if entry is None:
            return None
        rules = self.status.get(entry)
        return self.review if rules is None else rules.review


@dataclass(frozen=True)
class Settings:
    include: tuple[str, ...] = ()
    exclude: tuple[str, ...] = ()
    review_after_days: int | None = None
    modified_on: str = ANY_CHANGE
    label: Label | None = None
    places: tuple[Place, ...] = ()
    types: dict[str, TypeRules] = field(default_factory=dict)
    ignore: tuple[str, ...] = ()  # rule codes, names or groups (ADR-002)
    per_file_ignores: dict[str, tuple[str, ...]] = field(default_factory=dict)

    def review_period(self, rules: TypeRules) -> int | None:
        """The days between reviews of a type: its own, or the repo's."""
        return rules.review_after_days or self.review_after_days


# Each table's keys: the kind of value, and whether the key must be present.
# Tables nested in the top level are read by load_settings itself.
_STRING = "a string"
_STRINGS = "a list of strings"
_INTEGER = "an integer"
_BOOLEAN = "true or false"
_TABLE = "a table"
_FIELD_VALUES = "a table of field names and string values"  # at least one

_TOP = {
    "include": (_STRINGS, True),
    "exclude": (_STRINGS, False),
    "review-after-days": (_INTEGER, False),
    "modified-on": (_STRING, False),
    "ignore": (_STRINGS, False),
}
_LABEL = {"field": (_STRING, True), "values": (_STRINGS, True)}
_PLACE = {
    "path": (_STRING, True),
    "types": (_STRINGS, True),
    "label": (_STRING, False),
    "fields": (_FIELD_VALUES, False),
}
_TYPE = {
    "review": (_BOOLEAN, False),
    "review-after-days": (_INTEGER, False),
    "required": (_STRINGS, False),
    "dates": (_STRINGS, False),
    "id": (_STRING, False),
    "name": (_STRING, False),
    "id-in": (_STRING, False),
    "id-field": (_STRING, False),
    "statuses": (_STRINGS, False),
    "status": (_TABLE, False),
    "index": (_STRING, False),
    "references": (_FIELD_VALUES, False),
    "folder-index": (_STRING, False),
    "body": (_TABLE, False),
}
_BODY = {
    "title": (_STRING, False),
    "sections": (_STRINGS, False),
    "sections-in-order": (_BOOLEAN, False),
    "last-section": (_STRING, False),
    "template": (_STRING, False),
}
_STATUS = {"review": (_BOOLEAN, True)}  # required: an empty table says nothing
_TOP_TABLES = {"label", "places", "types", "per-file-ignores"}


def find_settings(start: Path) -> Path:
    """Return the nearest doclife.toml in start or a folder above it."""
    start = start.resolve()
    for folder in (start, *start.parents):
        candidate = folder / FILE_NAME
        if candidate.is_file():
            return candidate
    raise SettingsNotFound(f"no {FILE_NAME} in {start} or any folder above it")


def load_settings(path: Path) -> Settings:
    try:
        with path.open("rb") as file:
            data = tomllib.load(file)
    except FileNotFoundError as error:
        raise SettingsNotFound(f"{path}: {error}") from error
    except (OSError, tomllib.TOMLDecodeError) as error:
        raise SettingsError(f"{path}: {error}") from error

    def read(table: Any, spec: dict, where: str) -> dict[str, Any]:
        prefix = f"{where}." if where else ""
        if not isinstance(table, dict):
            raise SettingsError(f"{path}: {where!r} must be a table")
        unknown = sorted(table.keys() - spec.keys())
        if unknown:
            raise SettingsError(f"{path}: unknown key {prefix + unknown[0]!r}")
        values = {}
        for key, (kind, required) in spec.items():
            name = prefix + key
            if key not in table:
                if required:
                    raise SettingsError(f"{path}: missing key {name!r}")
                continue
            value = table[key]
            if not _is_kind(value, kind):
                raise SettingsError(f"{path}: {name!r} must be {kind}")
            field_name = key.replace("-", "_")  # keys are kebab-case, as ruff's
            values[field_name] = tuple(value) if kind == _STRINGS else value
        return values

    def read_type(name: str, table: Any) -> TypeRules:
        values = read(table, _TYPE, f"types.{name}")
        where = f"types.{name}"
        body = read(values.pop("body", {}), _BODY, f"{where}.body")
        if body.get("sections") == ():
            raise SettingsError(f"{path}: '{where}.body.sections' must not be empty")
        status = {
            entry: StatusRules(**read(table, _STATUS, f'{where}.status."{entry}"'))
            for entry, table in values.pop("status", {}).items()
        }
        return TypeRules(**values, status=status, body=Body(**body))

    top = read(
        {key: value for key, value in data.items() if key not in _TOP_TABLES},
        _TOP,
        "",
    )

    places = data.get("places", [])
    if not isinstance(places, list):
        raise SettingsError(f"{path}: 'places' must be a list of tables")

    types = data.get("types", {})
    if not isinstance(types, dict):
        raise SettingsError(f"{path}: 'types' must be a table")

    per_file_ignores = data.get("per-file-ignores", {})
    if not isinstance(per_file_ignores, dict):
        raise SettingsError(f"{path}: 'per-file-ignores' must be a table")
    for glob, rules in per_file_ignores.items():
        if not _is_kind(rules, _STRINGS):
            key = _per_file_key(glob)
            raise SettingsError(f"{path}: {key!r} must be {_STRINGS}")

    settings = Settings(
        **top,
        label=Label(**read(data["label"], _LABEL, "label"))
        if "label" in data
        else None,
        places=tuple(
            Place(**read(place, _PLACE, f"places[{index}]"))
            for index, place in enumerate(places)
        ),
        types={name: read_type(name, rules) for name, rules in types.items()},
        per_file_ignores={
            glob: tuple(rules) for glob, rules in per_file_ignores.items()
        },
    )

    globs = [("include", pattern) for pattern in settings.include]
    globs += [("exclude", pattern) for pattern in settings.exclude]
    globs += [(f"places[{i}].path", p.path) for i, p in enumerate(settings.places)]
    globs += [(_per_file_key(glob), glob) for glob in settings.per_file_ignores]
    for key, pattern in globs:
        try:
            compile_glob(pattern)
        except ValueError as error:
            raise SettingsError(f"{path}: {key!r}: {error}") from error

    for index, place in enumerate(settings.places):
        where = f"places[{index}]"
        if "type" in place.fields:
            raise SettingsError(
                f"{path}: '{where}.fields.type' is set by '{where}.types'"
            )
        if settings.label and settings.label.field in place.fields:
            raise SettingsError(
                f"{path}: '{where}.fields.{settings.label.field}' is the label's"
                f" field; use '{where}.label'"
            )
        key = f"{where}.label"
        if place.label is None:
            continue
        if settings.label is None:
            raise SettingsError(f"{path}: {key!r} is set but there's no [label] table")
        if place.label not in settings.label.values:
            values = ", ".join(settings.label.values)
            raise SettingsError(
                f"{path}: {key!r} {place.label!r} is not one of the label values"
                f" ({values})"
            )

    for name, rules in settings.types.items():
        for field_name, target in rules.references.items():
            key = f"types.{name}.references.{field_name}"
            if field_name == STATUS:
                raise SettingsError(
                    f"{path}: {key!r} is set by 'types.{name}.statuses'"
                )
            if target not in settings.types:
                raise SettingsError(
                    f"{path}: {key!r} names {target!r}, which isn't a type"
                )
        if rules.index is not None and rules.id is None:
            raise SettingsError(
                f"{path}: 'types.{name}.index' needs an id, to know each file's entry"
            )
        if rules.index is not None and rules.folder_index is not None:
            raise SettingsError(
                f"{path}: 'types.{name}.folder-index' can't be set with"
                f" 'types.{name}.index'"
            )
        if rules.folder_index is not None and (
            rules.folder_index in ("", ".", "..")
            or any(c in rules.folder_index for c in "/\\")
        ):
            raise SettingsError(
                f"{path}: 'types.{name}.folder-index' must be a file name,"
                " such as README.md"
            )
        if rules.id_field is not None and rules.id is None:
            raise SettingsError(
                f"{path}: 'types.{name}.id-field' needs an id, to know what it holds"
            )
        if rules.id_in not in (IN_FILE, IN_FOLDER):
            raise SettingsError(
                f"{path}: 'types.{name}.id-in' must be {IN_FILE!r} or {IN_FOLDER!r}"
            )
        try:
            if rules.id is not None:
                compile_id(rules.id)
        except ValueError as error:
            raise SettingsError(f"{path}: 'types.{name}.id' {error}") from error
        try:
            if rules.name is not None:
                compile_name(rules.name, rules.id)
        except ValueError as error:
            raise SettingsError(f"{path}: 'types.{name}.name' {error}") from error
        try:
            if rules.body.title is not None:
                compile_title(rules.body.title, rules.id)
        except ValueError as error:
            key = f"'types.{name}.body.title'"
            raise SettingsError(f"{path}: {key} {error}") from error
        _check_sections(path, f"types.{name}.body", rules.body)
        for entry in rules.statuses:
            try:
                compile_status(entry, rules.id)
            except ValueError as error:
                key = f"'types.{name}.statuses' {entry!r}"
                raise SettingsError(f"{path}: {key} {error}") from error
        for entry in rules.status:
            if entry not in rules.statuses:  # exactly, so a typo can't hide
                raise SettingsError(
                    f"{path}: 'types.{name}.status.\"{entry}\"' is not in"
                    f" 'types.{name}.statuses'"
                )

    selectors = [("ignore", selector) for selector in settings.ignore]
    selectors += [
        (_per_file_key(glob), selector)
        for glob, rules in settings.per_file_ignores.items()
        for selector in rules
    ]
    for key, selector in selectors:
        if not select_rules(selector):
            raise SettingsError(
                f"{path}: {key!r} {selector!r} is not a rule code, name or group"
            )

    if settings.modified_on not in (ANY_CHANGE, BODY_CHANGE):
        raise SettingsError(
            f"{path}: 'modified-on' must be {ANY_CHANGE!r} or {BODY_CHANGE!r}"
        )

    periods = [("review-after-days", settings.review_after_days)]
    periods += [
        (f"types.{name}.review-after-days", rules.review_after_days)
        for name, rules in settings.types.items()
    ]
    for key, days in periods:
        if days is not None and days < 1:
            raise SettingsError(f"{path}: {key!r} must be at least 1")
    for name, rules in settings.types.items():
        if settings.review_period(rules):
            continue
        reviewed = [f"types.{name}.review"] if rules.review else []
        reviewed += [
            f'types.{name}.status."{entry}".review'
            for entry, status in rules.status.items()
            if status.review
        ]
        if reviewed:
            raise SettingsError(
                f"{path}: {reviewed[0]!r} is true but 'review-after-days' is not set"
            )
    return settings


def _check_sections(path: Path, where: str, body: Body) -> None:
    """A body table's sections and last section, as patterns (ADR-009)."""
    if body.sections_in_order and not body.sections:
        raise SettingsError(f"{path}: '{where}.sections-in-order' needs 'sections'")
    seen = set()
    for entry in body.sections:
        key = f"'{where}.sections' {entry!r}"
        try:
            compile_section(entry)
        except ValueError as error:
            raise SettingsError(f"{path}: {key} {error}") from error
        heading = entry.rstrip().casefold()  # as headings are compared
        if heading in seen:
            raise SettingsError(f"{path}: {key} is listed twice")
        seen.add(heading)
    try:
        if body.last_section is not None:
            compile_section(body.last_section)
    except ValueError as error:
        raise SettingsError(f"{path}: '{where}.last-section' {error}") from error


def _is_kind(value: Any, kind: str) -> bool:
    if kind == _STRING:
        return isinstance(value, str)
    if kind == _STRINGS:
        return isinstance(value, list) and all(isinstance(item, str) for item in value)
    if kind == _INTEGER:
        # bool is a subclass of int; `review-after-days = true` is a mistake.
        return isinstance(value, int) and not isinstance(value, bool)
    if kind == _TABLE:
        return isinstance(value, dict)
    if kind == _FIELD_VALUES:
        return (
            isinstance(value, dict)
            and bool(value)
            and all(isinstance(item, str) for item in value.values())
        )
    return isinstance(value, bool)


def _per_file_key(glob: str) -> str:
    """How an error names one glob's entry in [per-file-ignores]."""
    return f'per-file-ignores."{glob}"'
