"""What doclife resolves about each document, for other tools (ADR-007)."""

from collections.abc import Mapping
from dataclasses import dataclass

from doclife.checks import find_place, supplied_type
from doclife.frontmatter import Document, Field
from doclife.ids import file_id
from doclife.settings import Settings


@dataclass(frozen=True)
class Entry:
    path: str  # from the repo root
    type: str | None
    label: str | None
    id: str | None


def list_documents(
    documents: Mapping[str, Document], settings: Settings
) -> list[Entry]:
    """Each document's type, label and id, by path. A document with no
    frontmatter still gets the type and label its place supplies."""
    entries = []
    for path in sorted(documents):
        fields = documents[path].fields or {}
        place = find_place(path, settings)
        kind = _value(fields.get("type")) or supplied_type(place)
        label = None
        if place and place.label is not None:
            label = place.label
        elif settings.label is not None:
            label = _value(fields.get(settings.label.field))
        rules = settings.types.get(kind) if kind else None
        doc_id = file_id(path, rules) if rules else None
        entries.append(Entry(path, kind, label, doc_id))
    return entries


def _value(field: Field | None) -> str | None:
    return field.value or None if field else None
