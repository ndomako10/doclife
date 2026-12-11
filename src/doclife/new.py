"""Starting a document: its folder, file name, frontmatter and body, from
what the settings say of its type (#30, ADR-002)."""

import posixpath
import re
from datetime import date

from doclife.checks import find_place
from doclife.files import is_document
from doclife.frontmatter import CREATED, MODIFIED, REVIEWED, STATUS
from doclife.idpatterns import TITLE_PART, fill, slug, status_entry
from doclife.settings import IN_FOLDER, Body, Place, Settings, TypeRules
from doclife.writing import new_block

FOLDER_FILE = "README.md"  # a document named by its folder, with no folder-index
WILDCARD = re.compile(r"[*?\[]")
PLACEHOLDER = re.compile(r"\{\{(id|title|date)\}\}")  # in a template (ADR-009)


def type_folder(kind: str, settings: Settings) -> str:
    """The folder, from the repo root, of the one place that allows the
    type: its path up to the first wildcard. ValueError unless there's
    one."""
    folders = {}  # in order, each once
    for place in settings.places:
        if kind in place.types:
            fixed = []
            for part in place.path.split("/")[:-1]:
                if WILDCARD.search(part):
                    break
                fixed.append(part)
            folders["/".join(fixed)] = None
    if not folders:
        raise ValueError(f"no place allows {kind}; name a folder with --folder")
    if len(folders) > 1:
        found = ", ".join(folder or "." for folder in folders)
        raise ValueError(f"{kind} goes in {found}; name one with --folder")
    return next(iter(folders))


def document_path(
    folder: str, rules: TypeRules, id: str | None, title: str, today: date
) -> str:
    """The new document's path from the repo root, by the type's id and
    name pattern (ADR-005). ValueError when the title leaves no file name."""
    pattern = rules.name or (f"{rules.id}-{TITLE_PART}" if id else TITLE_PART)
    part = slug(title)
    if not part and pattern.endswith(TITLE_PART):
        raise ValueError(f"the title {title!r} has no letters for a file name")
    name = fill(pattern, rules.id, id, today, part)
    if rules.id_in == IN_FOLDER:
        return posixpath.join(folder, name, rules.folder_index or FOLDER_FILE)
    return posixpath.join(folder, f"{name}.md")


def document_place(path: str, kind: str, settings: Settings) -> Place | None:
    """The place a new document goes in, None in a repo with no places.
    ValueError when check would report it there."""
    place = find_place(path, settings)
    if not is_document(path, settings):
        raise ValueError(f"{path}: not a document doclife checks")
    if place is None and settings.places:
        raise ValueError(f"{path}: matches no place in the settings")
    if place and kind not in place.types:
        raise ValueError(f"{path}: type {kind} doesn't belong in {place.path}")
    return place


def starting_status(
    kind: str, rules: TypeRules, place: Place | None, chosen: str | None
) -> str | None:
    """The status a new document has: the one chosen, or the one its place
    fixes, or else the type's first. ValueError when the type doesn't
    allow it, or the first isn't a whole status."""
    status = chosen or (place.fields.get(STATUS) if place else None)
    if not rules.statuses:
        return status
    first = rules.statuses[0]
    starting = status or first.removesuffix(TITLE_PART).rstrip()
    if status_entry(rules.statuses, rules.id, starting) is None:
        if status is None:
            raise ValueError(f"{kind}'s first status is {first}; choose with --status")
        allowed = ", ".join(rules.statuses)
        raise ValueError(f"status {status!r} should be one of: {allowed}")
    return starting


def superseded_status(rules: TypeRules, entry: str | None, id: str, today: date) -> str:
    """The status of a document superseded by the one with the id, from the
    entry chosen or the only one that names an id (ADR-010). ValueError
    when there's none, or none is chosen from several."""
    naming = [e for e in rules.statuses if rules.id in e]
    found = ", ".join(naming)
    if not naming:
        raise ValueError("the type has no status that names an id")
    if entry is None and len(naming) > 1:
        raise ValueError(f"choose a status with --supersedes-status, from: {found}")
    if entry is not None and entry not in naming:
        raise ValueError(f"--supersedes-status {entry!r} should be one of: {found}")
    return fill(entry or naming[0], rules.id, id, today).rstrip()


def document_text(
    kind: str,
    rules: TypeRules,
    place: Place | None,
    id: str | None,
    title: str,
    status: str | None,
    template: str | None,
    today: date,
) -> str:
    """The new document: its record as frontmatter, its H1, and its body
    from the template's text or the type's sections (ADR-009)."""
    fields: dict[str, str] = {}
    if place is None or len(place.types) > 1:  # else the place supplies it
        fields["type"] = kind
    if rules.id_field and id:
        fields[rules.id_field] = id
    if place:
        fields.update(place.fields)
    if status:
        fields[STATUS] = status
    fields[CREATED] = fields[MODIFIED] = today.isoformat()
    if rules.reviewed(status):  # vouched for by its author (ADR-010)
        fields[REVIEWED] = today.isoformat()

    parts = [f"# {_heading(rules, id, title, today)}"]
    if template is not None:
        values = {"id": id or "", "title": title, "date": today.isoformat()}
        parts.append(PLACEHOLDER.sub(lambda m: values[m[1]], template))
    else:
        parts += _sections(rules.body, today)
    body = "\n\n".join(part.strip("\n") for part in parts)
    return new_block(f"\n{body.rstrip()}\n", fields)


def _heading(rules: TypeRules, id: str | None, title: str, today: date) -> str:
    """The H1's text, by the type's title form."""
    form = rules.body.title or TITLE_PART
    if form.removesuffix(TITLE_PART)[-1:].isalnum():  # such as ADR-NNN*
        title = f": {title}"
    return fill(form, rules.id, id, today, title)


def _sections(body: Body, today: date) -> list[str]:
    """The headings the type requires, each once."""
    headings: dict[str, str] = {}
    for entry in (*body.sections, *([body.last_section] if body.last_section else [])):
        heading = fill(entry.rstrip(), None, None, today).rstrip()
        if heading:
            headings.setdefault(heading.casefold(), heading)
    return [f"## {heading}" for heading in headings.values()]
