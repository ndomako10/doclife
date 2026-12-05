"""A type's numbered documents as a set: ids, names, titles, statuses and
indexes.

A type opts in with `id`, `name`, `statuses` or `index` in its settings, or
a `title` in its body table (ADR-001, ADR-005, ADR-009). File names start
with the id, followed by `-` or the extension, and have the form `name`
sets; the first H1 has the form `title` sets.
"""

import re
from collections import defaultdict
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from doclife.frontmatter import Document, Field, first_h1
from doclife.idpatterns import (
    TITLE_PART,
    compile_id,
    compile_status,
    matches_name,
    matches_title,
    next_id,
    reference_prefix,
    starts_with_id,
)
from doclife.names import comparable
from doclife.rules import (
    DUPLICATE_ID,
    INVALID_ID,
    INVALID_NAME,
    MISSING_REFERENCE,
    NOT_IN_INDEX,
    TITLE_ID_MISMATCH,
    TITLE_MISMATCH,
    UNKNOWN_REFERENCE,
    UNKNOWN_STATUS,
    Diagnostic,
)
from doclife.settings import TypeRules


@dataclass(frozen=True)
class _Document:
    path: str
    kind: str
    rules: TypeRules
    status: Field | None  # None also without frontmatter
    text: str
    id: str | None


def index_files(types: Mapping[str, TypeRules]) -> set[str]:
    """The index files the checks read, each once."""
    return {rules.index for rules in types.values() if rules.index}


def needs_every_document(types: Mapping[str, TypeRules]) -> bool:
    """Whether checking one document needs the rest of its type: an id must
    be unique, and an id named in a status must exist."""
    return any(rules.id for rules in types.values())


def check_ids(
    documents: Mapping[str, Document],
    types: Mapping[str, TypeRules],
    indexes: Mapping[str, str],
) -> list[Diagnostic]:
    """Documents, by path, of types with an id, a name, statuses or an index.

    `indexes` holds each index file's text; an index missing from it lists
    nothing. A document with no type is left to `check`; one with no
    frontmatter is checked by the type its place supplies (#45).
    """
    indexes = {name: comparable(text) for name, text in indexes.items()}
    found = list(_numbered(documents, types))
    owners: dict[tuple[str, str], list[str]] = defaultdict(list)
    for document in found:
        if document.id:
            owners[document.kind, document.id].append(document.path)

    return [d for document in found for d in _check(document, owners, indexes)]


def _check(
    document: _Document,
    owners: Mapping[tuple[str, str], list[str]],
    indexes: Mapping[str, str],
) -> Iterator[Diagnostic]:
    path, rules, id = Path(document.path), document.rules, document.id
    if rules.id and not id:
        yield Diagnostic(
            path, INVALID_ID, f"file name should start with an id like {rules.id}"
        )
    elif rules.name and not matches_name(rules.name, rules.id, path.name):
        message = f"file name should be like {rules.name}"
        if rules.name.endswith(TITLE_PART):
            message += ", the title part in lowercase words joined by -"
        yield Diagnostic(path, INVALID_NAME, message)
    if id:
        others = [p for p in owners[document.kind, id] if p != document.path]
        if others:
            yield Diagnostic(
                path, DUPLICATE_ID, f"{id} is also the id of {', '.join(others)}"
            )
    if rules.body.title:
        yield from _check_title(path, document.text, rules, id)

    status = document.status
    if status and rules.statuses:
        yield from _check_status(path, status, rules)
    if status and rules.id:
        for named in compile_id(rules.id).findall(status.value):
            if not owners.get((document.kind, named)):
                message = f"status names {named}, which no {document.kind} has"
                yield Diagnostic(path, UNKNOWN_REFERENCE, message, status.line)

    if rules.index:
        name = re.escape(comparable(PurePosixPath(document.path).name))
        listed = rf"(?<![\w.-]){name}(?![\w.-])"  # not inside a longer name
        if not re.search(listed, indexes.get(rules.index, "")):
            yield Diagnostic(path, NOT_IN_INDEX, f"not listed in {rules.index}")


def _check_title(
    path: Path, text: str, rules: TypeRules, id: str | None
) -> Iterator[Diagnostic]:
    """The first H1 against the type's title (ADR-009). A wrong id, or a
    missing one the title requires, is DL503; any other difference DL509.
    A file whose name has no valid id is left to DL501."""
    title = rules.body.title
    if rules.id and not id:
        return
    h1 = first_h1(text)
    if not h1:
        message = f"no H1; it should be like {title}"
        yield Diagnostic(path, TITLE_MISMATCH, message, 1)
        return
    line, heading = h1
    named = compile_id(rules.id).match(heading) if rules.id else None
    if named and named.group() != id:
        message = f"H1 names {named.group()}, not {id}, the file's id"
        yield Diagnostic(path, TITLE_ID_MISMATCH, message, line)
    elif not named and starts_with_id(title, rules.id):
        message = f"H1 should start with {id}, the file's id"
        yield Diagnostic(path, TITLE_ID_MISMATCH, message, line)
    elif not matches_title(title, rules.id, heading):
        message = f"H1 should be like {title}"
        yield Diagnostic(path, TITLE_MISMATCH, message, line)


def _check_status(path: Path, status: Field, rules: TypeRules) -> Iterator[Diagnostic]:
    """A status needs one of the type's forms. One whose entry has the
    id pattern, and that has the entry's text before it but no id there,
    is a missing reference rather than an unknown status (ADR-006)."""
    value = status.value
    if any(compile_status(entry, rules.id).match(value) for entry in rules.statuses):
        return
    naming = [
        entry
        for entry in rules.statuses
        if (before := reference_prefix(entry, rules.id)) is not None
        and value.startswith(before)
    ]
    if naming:
        message = f"status {value!r} should name an id: {naming[0]}"
        yield Diagnostic(path, MISSING_REFERENCE, message, status.line)
    else:
        allowed = ", ".join(rules.statuses)
        message = f"status {value!r} should start with one of: {allowed}"
        yield Diagnostic(path, UNKNOWN_STATUS, message, status.line)


def file_id(path: str, rules: TypeRules) -> str | None:
    """The id a file name starts with, followed by - or the extension."""
    if not rules.id:
        return None
    name = PurePosixPath(path).name
    match = compile_id(rules.id).match(name)
    if match and name[match.end() :][:1] in ("-", "."):
        return match.group()
    return None


def next_free_id(
    kind: str,
    rules: TypeRules,
    here: Mapping[str, Document],
    index: str,
    branches: Mapping[str, Mapping[str, Document]],
) -> tuple[str, tuple[str, str] | None]:
    """One past the highest id the type uses here, in its index or on any
    branch, and, when that highest id is taken only on a branch, the id and
    the branch. ValueError when every id the pattern allows is taken."""
    types = {kind: rules}
    in_use = {document.id for document in _numbered(here, types) if document.id}
    in_use |= set(compile_id(rules.id).findall(index))
    elsewhere: dict[str, str] = {}  # an id taken on a branch, and the branch
    for branch, documents in branches.items():
        for document in _numbered(documents, types):
            if document.id:
                elsewhere.setdefault(document.id, branch)
    every = in_use | elsewhere.keys()
    found = next_id(rules.id, every)
    highest = max(every, default="")  # one prefix and width: text order is numeric
    if highest and highest not in in_use:
        return found, (highest, elsewhere[highest])
    return found, None


def _numbered(
    documents: Mapping[str, Document], types: Mapping[str, TypeRules]
) -> Iterator[_Document]:
    """The documents of types with an id, a name, statuses, an index or a
    title."""
    for path, document in documents.items():
        kind = document.type
        rules = types.get(kind) if kind else None
        if rules and (
            rules.id or rules.name or rules.statuses or rules.index or rules.body.title
        ):
            status = document.fields.get("status") if document.fields else None
            id = file_id(path, rules)
            yield _Document(path, kind, rules, status, document.text, id)
