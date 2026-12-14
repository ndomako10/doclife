"""A type's numbered documents as a set: ids, names, titles, statuses and
indexes.

A type opts in with `id`, `name`, `statuses`, `index`, `folder-index` or
`references` in its settings, or a `title` or sections in its body table
(ADR-001, ADR-005, ADR-006, ADR-009). File names start with the id, followed
by `-` or the extension, and have the form `name` sets; the first H1 has the
form `title` sets, and the level-2 headings include the sections.
"""

import posixpath
import re
from collections import defaultdict, deque
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from doclife.frontmatter import (
    STATUS,
    Document,
    Field,
    field_value,
    first_h1,
    section_headings,
)
from doclife.idpatterns import (
    TITLE_PART,
    compile_id,
    id_key,
    ids_in,
    matches_name,
    matches_section,
    matches_title,
    missing_reference,
    next_id,
    same_id,
    starts_with_id,
    status_entry,
)
from doclife.links import linked_paths, markdown_link
from doclife.names import comparable
from doclife.rules import (
    DUPLICATE_ID,
    ID_FIELD_MISMATCH,
    INVALID_ID,
    INVALID_NAME,
    MISSING_REFERENCE,
    MISSING_SECTION,
    NOT_IN_INDEX,
    SECTION_OUT_OF_ORDER,
    SELF_REFERENCE,
    STATUS_CYCLE,
    TITLE_ID_MISMATCH,
    TITLE_MISMATCH,
    UNKNOWN_REFERENCE,
    UNKNOWN_STATUS,
    Diagnostic,
    Fix,
)
from doclife.settings import IN_FILE, Body, TypeRules

# What may follow an id in its name: the title part, more of a file's
# name, or nothing.
_AFTER_ID = ("-", ".", "")


@dataclass(frozen=True)
class _Document:
    path: str
    kind: str
    rules: TypeRules
    fields: Mapping[str, Field]  # empty without frontmatter
    text: str
    id: str | None


def index_files(types: Mapping[str, TypeRules], tracked: Sequence[str]) -> set[str]:
    """The index files the checks read, each once: each type's index, and
    each tracked file with a folder index's name."""
    named = {comparable(r.folder_index) for r in types.values() if r.folder_index}
    in_folders = {n for n in tracked if comparable(posixpath.basename(n)) in named}
    return {rules.index for rules in types.values() if rules.index} | in_folders


def reads_folder_indexes(types: Mapping[str, TypeRules]) -> bool:
    """Whether the checks read the index files in folders, found among the
    tracked files."""
    return any(rules.folder_index for rules in types.values())


def needs_every_document(types: Mapping[str, TypeRules]) -> bool:
    """Whether checking one document needs the rest: an id must be unique,
    and a document a status or reference field names must exist."""
    return any(rules.id or rules.references for rules in types.values())


def check_ids(
    documents: Mapping[str, Document],
    types: Mapping[str, TypeRules],
    indexes: Mapping[str, str],
) -> list[Diagnostic]:
    """Documents, by path, of types with an id, a name, statuses or an index.

    `indexes` holds each index file's text, by its path; an index missing
    from it lists nothing. A document with no type is left to `check`; one
    with no frontmatter is checked by the type its place supplies (#45).
    """
    indexes = {comparable(name): comparable(text) for name, text in indexes.items()}
    found = list(_numbered(documents, types))
    owners: dict[tuple[str, str], list[str]] = defaultdict(list)
    for document in found:
        if document.id:
            owners[document.kind, document.id].append(document.path)
    known = {  # (type, reference key) for each document a reference can name
        (document.type, _reference_key(path, types[document.type]))
        for path, document in documents.items()
        if document.type in types
    }

    diagnostics = [
        d for document in found for d in _check(document, owners, known, types, indexes)
    ]
    return diagnostics + list(_check_cycles(found))


def _check_cycles(documents: list[_Document]) -> Iterator[Diagnostic]:
    """DL514 for each document whose status leads, by the ids statuses
    name, back to it (ADR-010)."""
    named: dict[tuple[str, str], list[str]] = defaultdict(list)
    for document in documents:
        if document.id:
            ids = [id for id in _status_ids(document) if id != document.id]
            named[document.kind, document.id] += ids
    for document in documents:
        way = document.id and _way_back(document.kind, document.id, named)
        if way and _status_ids(document):  # a duplicate id's may be elsewhere
            message = f"status leads back to this document: {' -> '.join(way)}"
            line = document.fields[STATUS].line
            yield Diagnostic(Path(document.path), STATUS_CYCLE, message, line)


def _way_back(
    kind: str, start: str, named: Mapping[tuple[str, str], list[str]]
) -> list[str] | None:
    """The shortest way from an id back to it, by the ids each names."""
    ways = deque([[start]])
    seen = set()
    while ways:
        way = ways.popleft()
        for id in named.get((kind, way[-1]), ()):
            if id == start:
                return [*way, id]
            if id not in seen:
                seen.add(id)
                ways.append([*way, id])
    return None


def _status_ids(document: _Document) -> list[str]:
    """Each id of the type the document's status names."""
    status = document.fields.get(STATUS)
    return ids_in(document.rules.id, status.value) if status else []


def _check(
    document: _Document,
    owners: Mapping[tuple[str, str], list[str]],
    known: set[tuple[str, str | None]],
    types: Mapping[str, TypeRules],
    indexes: Mapping[str, str],
) -> Iterator[Diagnostic]:
    path, rules, id = Path(document.path), document.rules, document.id
    id_name = rules.id_name(document.path)
    where = rules.id_in  # "file" or "folder", as the messages say it
    if rules.id and not id:
        message = f"{where} name should start with an id like {rules.id}"
        yield Diagnostic(path, INVALID_ID, message)
    elif rules.name and not matches_name(rules.name, rules.id, id_name or ""):
        message = f"{where} name should be like {rules.name}"
        if rules.name.endswith(TITLE_PART):
            message += ", the title part in lowercase words joined by -"
        yield Diagnostic(path, INVALID_NAME, message)
    if id:
        others = [p for p in owners[document.kind, id] if p != document.path]
        if others:
            yield Diagnostic(
                path, DUPLICATE_ID, f"{id} is also the id of {', '.join(others)}"
            )
    field = document.fields.get(rules.id_field) if rules.id_field else None
    if id and field and not same_id(rules.id, field.value, id):
        message = f"{rules.id_field} is {field.value}, not {id}, the {where}'s id"
        yield Diagnostic(path, ID_FIELD_MISMATCH, message, field.line)
    if rules.body.title:
        yield from _check_title(path, document.text, rules, id)
    if rules.body.sections or rules.body.last_section:
        yield from _check_sections(path, document.text, rules.body)

    status = document.fields.get(STATUS)
    if status and rules.statuses:
        yield from _check_status(path, status, rules)
    references = []  # (field, value, the type it names, line): ADR-006
    for named in _status_ids(document):
        references.append((STATUS, named, document.kind, status.line))
    for name, target in rules.references.items():
        written = document.fields.get(name)
        for item in written.values if written else ():
            if item.value:  # missing or empty: left to required
                references.append((name, item.value, target, item.line))
    own = _reference_key(document.path, rules) if references else None
    for name, value, target, line in references:
        key = id_key(types[target].id, value)
        if target == document.kind and own is not None and key == own:
            message = f"{name} names {value}, this document"
            yield Diagnostic(path, SELF_REFERENCE, message, line)
        elif key is None or (target, key) not in known:
            message = f"{name} names {value}, which no {target} has"
            yield Diagnostic(path, UNKNOWN_REFERENCE, message, line)

    if rules.index and id_name is not None:
        name = re.escape(comparable(path.name if where == IN_FILE else id_name))
        listed = rf"(?<![\w.-]){name}(?![\w.-])"  # not inside a longer name
        if not re.search(listed, indexes.get(comparable(rules.index), "")):
            yield _not_listed(document, rules.index)
    if rules.folder_index:
        found = _not_in_folder_index(document, rules.folder_index, indexes)
        if found:
            yield found


def _reference_key(path: str, rules: TypeRules) -> str | None:
    """What a reference calls the document (ADR-006), in the form values
    are compared in: its id where the type has one, else its file name less
    the extension, or its folder's name with id-in = "folder"."""
    name = path_id(path, rules) if rules.id else rules.id_name(path)
    return id_key(rules.id, name) if name else None


def _not_in_folder_index(
    document: _Document, index_name: str, indexes: Mapping[str, str]
) -> Diagnostic | None:
    """DL506 when the nearest index file at or above the document's folder
    doesn't link to it, or None when it does (ADR-001). An index file is
    listed by the nearest one above its own folder; the topmost, by none."""
    path, index_name = comparable(document.path), comparable(index_name)
    is_index = posixpath.basename(path) == index_name
    folders = [posixpath.dirname(path)]
    while folders[-1]:
        folders.append(posixpath.dirname(folders[-1]))
    for folder in folders[1:] if is_index else folders:
        index = posixpath.join(folder, index_name)
        if index in indexes:
            break
    else:
        if is_index:
            return None
        add = _line_to_add(document, posixpath.dirname(document.path))
        message = f"not listed: no {index_name} in its folder or above; add: {add}"
        return Diagnostic(Path(document.path), NOT_IN_INDEX, message)
    linked = linked_paths(indexes[index], folder)
    if path in linked or (is_index and posixpath.dirname(path) in linked):
        return None
    return _not_listed(document, index)


def _not_listed(document: _Document, index: str) -> Diagnostic:
    """DL506 for a document its index doesn't list, with the line to add
    as its fix."""
    add = _line_to_add(document, posixpath.dirname(index))
    message = f"not listed in {index}; add: {add}"
    return Diagnostic(Path(document.path), NOT_IN_INDEX, message, fix=Fix(index, add))


def _line_to_add(document: _Document, folder: str) -> str:
    """The list item an index in the folder needs: a link to the document
    named by its first H1, or by its file name when it has none."""
    h1 = first_h1(document.text)
    text = h1[1].strip() if h1 else posixpath.basename(document.path)
    return "- " + markdown_link(text, posixpath.relpath(document.path, folder or "."))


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


def _check_sections(path: Path, text: str, body: Body) -> Iterator[Diagnostic]:
    """The level-2 headings against the type's sections (ADR-009): DL512
    for each one missing, at the H1, and DL513 once, for the first heading
    out of the listed order or after the last section."""
    required = body.sections + ((body.last_section,) if body.last_section else ())
    headings = section_headings(text)
    position = {  # each section's first matching heading, by index
        section: next(
            (i for i, (_, h) in enumerate(headings) if matches_section(section, h)),
            None,
        )
        for section in required
    }
    # The last section may also be listed in sections. Keep its first spelling.
    missing: dict[str, str] = {}
    for section, index in position.items():
        if index is None:
            missing.setdefault(section.rstrip().casefold(), section)
    if missing:
        h1 = first_h1(text)
        for section in missing.values():
            message = f'no "## {section}" section'
            yield Diagnostic(path, MISSING_SECTION, message, h1[0] if h1 else 1)
    if body.sections_in_order:
        found = sorted(
            (index, order)
            for order, section in enumerate(body.sections)
            if (index := position[section]) is not None
        )
        for later, (index, order) in enumerate(found):
            before = next(((i, o) for i, o in found[:later] if o > order), None)
            if before:
                line, heading = headings[index]
                message = f"## {heading} should come before ## {headings[before[0]][1]}"
                yield Diagnostic(path, SECTION_OUT_OF_ORDER, message, line)
                return
    last = position[body.last_section] if body.last_section else None
    if last is not None and last < len(headings) - 1:
        line, heading = headings[last]
        message = f"## {heading} should be the last section"
        yield Diagnostic(path, SECTION_OUT_OF_ORDER, message, line)


def _check_status(path: Path, status: Field, rules: TypeRules) -> Iterator[Diagnostic]:
    """A status needs one of the type's forms. One whose entry has the
    id pattern, and that has the entry's text before it but no id there,
    is a missing reference rather than an unknown status (ADR-006)."""
    value = status.value
    if status_entry(rules.statuses, rules.id, value) is not None:
        return
    naming = missing_reference(rules.statuses, rules.id, value)
    if naming:
        message = f"status {value!r} should name an id: {naming}"
        yield Diagnostic(path, MISSING_REFERENCE, message, status.line)
    else:
        allowed = ", ".join(rules.statuses)
        message = f"status {value!r} should be one of: {allowed}"
        yield Diagnostic(path, UNKNOWN_STATUS, message, status.line)


def path_id(path: str, rules: TypeRules) -> str | None:
    """The id the type's id name starts with: its file name less the
    extension, or its folder's name (ADR-005), followed by -, . or nothing."""
    name = rules.id_name(path) if rules.id else None
    match = compile_id(rules.id).match(name) if name else None
    if match and name[match.end() :][:1] in _AFTER_ID:
        return match.group()
    return None


def document_to_supersede(
    kind: str, rules: TypeRules, id: str, documents: Mapping[str, Document]
) -> str:
    """The path of the document of the type with the id, which a new one
    can replace (ADR-010). ValueError when it can't."""
    if not rules.id:
        raise ValueError(f"type {kind!r} has no id")
    paths = [
        document.path
        for document in _numbered(documents, {kind: rules})
        if document.id and same_id(rules.id, id, document.id)
    ]
    if not paths:
        raise ValueError(f"no {kind} has the id {id}")
    if len(paths) > 1:
        raise ValueError(f"{id} is the id of {', '.join(paths)}")
    status = field_value(documents[paths[0]].fields, STATUS)
    if not status:
        raise ValueError(f"{paths[0]}: no status to set")
    if ids_in(rules.id, status):
        raise ValueError(f"{paths[0]}: already {status}")
    return paths[0]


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
    """The documents of types checked as a set."""
    for path, document in documents.items():
        kind = document.type
        rules = types.get(kind) if kind else None
        if rules and rules.checked_as_a_set:
            yield _Document(
                path=path,
                kind=kind,
                rules=rules,
                fields=document.fields or {},
                text=document.text,
                id=path_id(path, rules),
            )
