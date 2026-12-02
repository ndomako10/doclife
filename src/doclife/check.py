"""Running every check over a repo's documents (ADR-002)."""

from collections.abc import Collection, Mapping
from datetime import date
from pathlib import Path

from doclife.checks import check_dates, check_fields, check_place
from doclife.frontmatter import Document, parse_frontmatter
from doclife.ids import check_ids
from doclife.rules import Diagnostic
from doclife.settings import Settings


def check_documents(
    texts: Mapping[str, str],
    settings: Settings,
    today: date,
    committed: Mapping[str, date],
    indexes: Mapping[str, str],
    *,
    report: Collection[str] | None = None,
) -> list[Diagnostic]:
    """Problems in the documents named in `report` (all when None), by path
    then line. `texts` holds every document, keyed by its path from the repo
    root, since the id checks compare each one with the rest of its type."""
    documents = {
        name: Document(text, parse_frontmatter(text)) for name, text in texts.items()
    }
    diagnostics = []
    for name, document in documents.items():
        if report is not None and name not in report:
            continue
        path, fields = Path(name), document.fields
        diagnostics += check_fields(path, fields, settings.types)
        diagnostics += check_place(path, fields, settings)
        diagnostics += check_dates(
            path, fields, settings.types, today, committed.get(name)
        )
    diagnostics += [
        diagnostic
        for diagnostic in check_ids(documents, settings.types, indexes)
        if report is None or diagnostic.path.as_posix() in report
    ]
    return sorted(diagnostics, key=lambda d: (d.path.as_posix(), d.line, d.column))
