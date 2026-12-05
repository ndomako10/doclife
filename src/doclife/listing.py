"""What doclife resolves about each document, for other tools (ADR-007)."""

from collections.abc import Mapping
from dataclasses import dataclass

from doclife.checks import find_place
from doclife.frontmatter import STATUS, Document, field_value
from doclife.ids import file_id
from doclife.settings import Settings


@dataclass(frozen=True)
class Entry:
    path: str  # from the repo root
    type: str | None
    label: str | None
    id: str | None
    status: str | None
    reviewed: bool | None  # None: no type, or a status matching no entry


def list_documents(
    documents: Mapping[str, Document], settings: Settings
) -> list[Entry]:
    """Each document's type, label, id, status and whether it's reviewed,
    by path. A document with no frontmatter still gets the type and label
    its place supplies."""
    entries = []
    for path in sorted(documents):
        document = documents[path]
        fields = document.fields
        place = find_place(path, settings)
        kind = document.type
        label = None
        if place and place.label is not None:
            label = place.label
        elif settings.label is not None:
            label = field_value(fields, settings.label.field)
        rules = settings.types.get(kind) if kind else None
        doc_id = file_id(path, rules) if rules else None
        status = field_value(fields, STATUS)
        reviewed = rules.reviewed(status) if rules else None
        entries.append(Entry(path, kind, label, doc_id, status, reviewed))
    return entries
