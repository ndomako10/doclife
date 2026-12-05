"""Running every check over a repo's documents (ADR-002)."""

from collections.abc import Collection, Mapping
from datetime import date
from pathlib import Path

from doclife.checks import (
    check_dates,
    check_fields,
    check_place,
    document_type,
)
from doclife.frontmatter import Document, ignore_comments, parse_frontmatter
from doclife.globs import glob_match
from doclife.ids import check_ids
from doclife.rules import UNKNOWN_RULE, Diagnostic, Rule, select_rules
from doclife.settings import Settings


def parse_documents(
    texts: Mapping[str, str], settings: Settings
) -> dict[str, Document]:
    """Each document's frontmatter, and its type: its own, or the one its
    place supplies."""
    documents = {}
    for name, text in texts.items():
        fields = parse_frontmatter(text)
        documents[name] = Document(text, fields, document_type(name, fields, settings))
    return documents


def check_documents(
    texts: Mapping[str, str],
    settings: Settings,
    today: date,
    committed: Mapping[str, date | None],
    indexes: Mapping[str, str],
    *,
    report: Collection[str] | None = None,
) -> list[Diagnostic]:
    """Problems in the documents named in `report` (all when None), by path
    then line, less the rules the settings or a document's frontmatter
    switch off. `texts` holds every document, keyed by its path from the
    repo root, since the id checks compare each one with the rest of its
    type."""
    documents = parse_documents(texts, settings)
    diagnostics = []
    ignored: dict[str, set[Rule]] = {}
    for name, document in documents.items():
        if report is not None and name not in report:
            continue
        path, fields, kind = Path(name), document.fields, document.type
        comments = ignore_comments(document.text)
        named = [(line, s) for line, selectors in comments for s in selectors]
        ignored[name] = _ignored(name, [s for _, s in named], settings)
        diagnostics += [
            Diagnostic(
                path,
                UNKNOWN_RULE,
                f"{selector!r} in doclife: ignore is not a rule code, name or group",
                line,
            )
            for line, selector in named
            if not select_rules(selector)
        ]
        diagnostics += check_fields(path, fields, kind, settings.types)
        diagnostics += check_place(path, fields, settings)
        diagnostics += check_dates(
            path,
            fields,
            kind,
            settings.types,
            today,
            committed.get(name),
            settings.modified_on,
        )
    diagnostics += [
        diagnostic
        for diagnostic in check_ids(documents, settings.types, indexes)
        if report is None or diagnostic.path.as_posix() in report
    ]
    kept = [d for d in diagnostics if d.rule not in ignored[d.path.as_posix()]]
    return sorted(kept, key=lambda d: (d.path.as_posix(), d.line, d.column))


def _ignored(name: str, in_frontmatter: list[str], settings: Settings) -> set[Rule]:
    """The rules switched off for one document: in settings for every
    document or those its path matches, and in its own frontmatter."""
    selectors = [*settings.ignore, *in_frontmatter]
    for glob, rules in settings.per_file_ignores.items():
        if glob_match(glob, name):
            selectors += rules
    return set().union(*map(select_rules, selectors))
