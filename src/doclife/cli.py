"""Command line entry point (ADR-002)."""

import argparse
import difflib
import sys
from collections.abc import Iterable, Mapping, Sequence
from datetime import date
from importlib.metadata import version
from pathlib import Path

from doclife.backfill import backfill_text, fields_to_add
from doclife.check import check_documents, parse_documents
from doclife.files import is_document
from doclife.frontmatter import (
    CREATED,
    MODIFIED,
    REVIEWED,
    STATUS,
    Document,
    body,
    field_value,
    parse_date,
    parse_frontmatter,
)
from doclife.git import (
    GitError,
    GitFile,
    added_dates,
    blob_text,
    committed_texts,
    file_history,
    files_on_branches,
    last_commit_changes,
    last_commit_dates,
    read_blob_bytes,
    read_blobs,
    repo_prefix,
    staged_changes,
    staged_files,
    tracked_files,
    working_tree_files,
    write_staged,
)
from doclife.ids import (
    document_to_supersede,
    index_files,
    needs_every_document,
    next_free_id,
    path_id,
    reads_folder_indexes,
)
from doclife.install import install_hooks, uninstall_hooks
from doclife.listing import list_documents
from doclife.modified import last_body_change
from doclife.names import comparable
from doclife.new import (
    document_path,
    document_place,
    document_text,
    starting_status,
    superseded_status,
    type_folder,
)
from doclife.output import (
    DUE_FORMATS,
    FORMATS,
    LIST_FORMATS,
    render,
    render_due,
    render_list,
    shown,
)
from doclife.review import review_due, unreviewable
from doclife.rule_docs import explain
from doclife.rules import Diagnostic, find_rule
from doclife.settings import (
    BODY_CHANGE,
    Settings,
    SettingsError,
    SettingsNotFound,
    TypeRules,
    find_settings,
    load_settings,
)
from doclife.stamp import changes_to_stamp, stamp_file, stamp_text
from doclife.writing import (
    INDEX_MARKER,
    add_index_entries,
    encoded,
    read_file,
    set_fields,
    set_fields_in_file,
    write_file,
)

EXIT_OK = 0
EXIT_FOUND = 1  # problems found, documents due for review, or dates to add
EXIT_ERROR = 2  # doclife couldn't run; argparse uses 2 for usage errors too


class _Failure(Exception):
    """A reason doclife couldn't run, such as a path that doesn't exist."""


def main(argv: Sequence[str] | None = None, *, today: date | None = None) -> int:
    # Windows gives piped output the locale's code page; paths need UTF-8.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(
        prog="doclife", description="Frontmatter checks for docs in git."
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {version('doclife')}"
    )
    commands = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")
    configured = argparse.ArgumentParser(add_help=False)
    configured.add_argument(
        "--config",
        type=Path,
        metavar="PATH",
        help="the settings file (default: the nearest doclife.toml)",
    )
    check = commands.add_parser(
        "check",
        parents=[configured],
        help="report problems in the given documents, or all tracked ones",
    )
    check.add_argument("paths", nargs="*", type=Path, metavar="PATH")
    check.add_argument(
        "--output-format",
        choices=FORMATS,
        default=FORMATS[0],
        help="how to write the problems found (default: %(default)s)",
    )
    check.add_argument(
        "--fix",
        action="store_true",
        help="add the entries indexes are missing, below their marker",
    )
    check.add_argument(
        "--diff",
        action="store_true",
        help="with --fix, print what it would change and write nothing;"
        " exits 1 if anything",
    )
    stamp = commands.add_parser(
        "stamp",
        parents=[configured],
        help="set date_modified to today in the given documents",
    )
    stamp.add_argument("paths", nargs="*", type=Path, metavar="PATH")
    stamp.add_argument(
        "--staged",
        action="store_true",
        help="stamp the staged documents, in their staged copies only",
    )
    stamp.add_argument(
        "--committed",
        action="store_true",
        help="copy the dates the last commit stamped into the working copies",
    )
    commands.add_parser(
        "install",
        parents=[configured],
        help="add git hooks to this clone that stamp each commit",
    )
    commands.add_parser("uninstall", help="remove the hooks install added")
    backfill = commands.add_parser(
        "backfill",
        parents=[configured],
        help="add the date fields documents are missing, from git history",
    )
    backfill.add_argument("paths", nargs="*", type=Path, metavar="PATH")
    backfill.add_argument(
        "--diff",
        action="store_true",
        help="print what it would add and write nothing; exits 1 if anything",
    )
    record = commands.add_parser(
        "review",
        parents=[configured],
        help="set last_reviewed to today in the given documents, once checked",
    )
    record.add_argument("paths", nargs="+", type=Path, metavar="PATH")
    review = commands.add_parser(
        "review-due",
        parents=[configured],
        help="list documents due for review; exits 1 if any are",
    )
    review.add_argument("paths", nargs="*", type=Path, metavar="PATH")
    review.add_argument(
        "--output-format",
        choices=DUE_FORMATS,
        default=DUE_FORMATS[0],
        help="how to write the documents due (default: %(default)s)",
    )
    review.add_argument(
        "--exit-zero",
        action="store_true",
        help="exit 0 even when documents are due",
    )
    next_free = commands.add_parser(
        "next-id",
        parents=[configured],
        help="print the next free id for a numbered type",
    )
    next_free.add_argument("type", metavar="TYPE")
    fresh = commands.add_parser(
        "new",
        parents=[configured],
        help="start a document: its file name, frontmatter and H1",
    )
    fresh.add_argument("type", metavar="TYPE")
    fresh.add_argument("title", metavar="TITLE")
    fresh.add_argument(
        "--folder",
        type=Path,
        metavar="PATH",
        help="where to put it (default: the folder of the place for its type)",
    )
    fresh.add_argument(
        "--status", help="its status (default: the first its type allows)"
    )
    fresh.add_argument(
        "--supersedes",
        metavar="ID",
        help="the document it replaces, whose status is set to name it",
    )
    fresh.add_argument(
        "--supersedes-status",
        metavar="ENTRY",
        help="with --supersedes, the status entry to set, when several name an id",
    )
    listing = commands.add_parser(
        "list",
        parents=[configured],
        help="list each document's type, label and id, for other tools",
    )
    listing.add_argument("paths", nargs="*", type=Path, metavar="PATH")
    listing.add_argument(
        "--output-format",
        choices=LIST_FORMATS,
        default=LIST_FORMATS[0],
        help="how to write the list (default: %(default)s)",
    )
    rule = commands.add_parser("rule", help="explain a rule, by its code or name")
    rule.add_argument("selector", metavar="CODE|NAME")
    args = parser.parse_args(argv)
    if args.command == "check" and args.diff and not args.fix:
        parser.error("--diff needs --fix")
    from_hook = args.command == "stamp" and (args.staged or args.committed)
    if args.command == "stamp" and (
        [bool(args.paths), args.staged, args.committed].count(True) != 1
    ):
        parser.error("stamp takes one of PATH..., --staged or --committed")
    if args.command == "new" and args.supersedes_status and not args.supersedes:
        parser.error("--supersedes-status needs --supersedes")

    try:
        if args.command == "rule":
            return _rule(args.selector)
        if args.command == "uninstall":
            uninstall_hooks(Path.cwd())
            return EXIT_OK
        try:
            settings_path = args.config or find_settings(Path.cwd())
            settings = load_settings(settings_path)
        except SettingsNotFound:
            if from_hook:  # a branch from before the repo used doclife
                return EXIT_OK
            raise
        root = settings_path.parent
        today = today or date.today()
        if args.command == "check":
            return _check(
                args.paths,
                settings,
                root,
                today,
                args.output_format,
                args.fix,
                args.diff,
            )
        if args.command == "install":
            install_hooks(settings_path)
            return EXIT_OK
        if args.command == "stamp":
            if args.staged:
                return _stamp_staged(settings, root, today)
            if args.committed:
                return _stamp_committed(settings, root)
            return _stamp(args.paths, settings, root, today)
        if args.command == "backfill":
            return _backfill(args.paths, settings, root, today, args.diff)
        if args.command == "list":
            return _list(args.paths, settings, root, args.output_format)
        if args.command == "next-id":
            return _next_id(args.type, settings, root)
        if args.command == "new":
            return _new(args, settings, root, today)
        if args.command == "review":
            return _review(args.paths, settings, root, today)
        return _review_due(
            args.paths, settings, root, today, args.output_format, args.exit_zero
        )
    except (SettingsError, GitError, _Failure) as error:
        print(f"doclife: {error}", file=sys.stderr)
        return EXIT_ERROR


def _next_id(kind: str, settings: Settings, root: Path) -> int:
    """Print the type's next free id."""
    rules = _rules(kind, settings)
    if not rules.id:
        raise _Failure(f"type {kind!r} has no id")
    listed = working_tree_files(root)
    here = _numbered(rules, settings, root, listed)
    print(_free_id(kind, rules, settings, root, listed, here))
    return EXIT_OK


def _rules(kind: str, settings: Settings) -> TypeRules:
    if kind not in settings.types:
        raise _Failure(f"no type {kind!r} in the settings")
    return settings.types[kind]


def _with_ids(paths: Iterable[str], rules: TypeRules, settings: Settings) -> list[str]:
    """The documents among the paths whose names start with the type's id."""
    return [p for p in paths if is_document(p, settings) and path_id(p, rules)]


def _numbered(
    rules: TypeRules, settings: Settings, root: Path, listed: list[str]
) -> dict[str, Document]:
    """The working tree's documents whose names start with the type's id."""
    names = _with_ids(listed, rules, settings)
    return parse_documents(_documents(root, settings, names), settings)


def _free_id(
    kind: str,
    rules: TypeRules,
    settings: Settings,
    root: Path,
    listed: list[str],
    here: Mapping[str, Document],
) -> str:
    """One past the highest id the type uses in the working tree, its
    index or any branch (#24). An id taken only on another branch is named
    on stderr, so stdout stays the id alone for scripts."""
    index = ""
    if rules.index:
        index = _read_indexes(root, {rules.index}, listed).get(rules.index, "")
    on_branches = {
        branch: {path: files[path] for path in _with_ids(files, rules, settings)}
        for branch, files in files_on_branches(root).items()
    }
    oids = (oid for files in on_branches.values() for oid in files.values())
    blobs = read_blobs(root, oids)
    branches = {
        branch: parse_documents(
            {path: blobs[oid] for path, oid in files.items()}, settings
        )
        for branch, files in on_branches.items()
    }
    try:
        found, elsewhere = next_free_id(kind, rules, here, index, branches)
    except ValueError as error:
        raise _Failure(str(error)) from None
    if elsewhere:
        print("{} is taken on {}".format(*elsewhere), file=sys.stderr)
    return found


def _new(args: argparse.Namespace, settings: Settings, root: Path, today: date) -> int:
    """Write a new document and print its path; with --supersedes, set the
    status of the one it replaces too (#30). Everything is worked out
    before anything is written, so a refusal changes nothing."""
    kind, title = args.type, " ".join(args.title.split())
    rules = _rules(kind, settings)
    listed = working_tree_files(root) if rules.id else []
    here = _numbered(rules, settings, root, listed)
    old = id = template = None
    try:
        if args.supersedes:
            old = document_to_supersede(kind, rules, args.supersedes, here)
        if args.folder:
            folder = _repo_name(args.folder, root)
        else:
            folder = type_folder(kind, settings)
        if rules.id:
            id = _free_id(kind, rules, settings, root, listed, here)
        path = document_path(folder, rules, id, title, today)
        place = document_place(path, kind, settings)
        status = starting_status(kind, rules, place, args.status)
        if old:
            ended = superseded_status(rules, args.supersedes_status, id, today)
    except ValueError as error:
        raise _Failure(str(error)) from None
    if rules.body.template:
        if not (root / rules.body.template).is_file():
            raise _Failure(f"{rules.body.template}: no such template")
        template = _read(root, rules.body.template).replace("\r\n", "\n")
    text = document_text(kind, rules, place, id, title, status, template, today)

    shown_as = shown(root, path)
    (root / path).parent.mkdir(parents=True, exist_ok=True)
    try:
        with (root / path).open("xb") as file:  # never over another
            file.write(text.encode("utf-8"))
    except FileExistsError:
        raise _Failure(f"{shown_as} already exists") from None
    if old:
        set_fields_in_file(root / old, {STATUS: ended})
        print(f"{shown(root, old)}: status {ended}", file=sys.stderr)
    print(shown_as)
    return EXIT_OK


def _list(paths: list[Path], settings: Settings, root: Path, output_format: str) -> int:
    if paths:
        given = _given_documents(paths, settings, root)
        texts = {name: _read(root, name) for _, name in given}
    else:
        texts = _documents(root, settings, tracked_files(root))
    entries = list_documents(parse_documents(texts, settings), settings)
    labels = settings.label.values if settings.label else None
    sys.stdout.write(render_list(entries, labels, output_format, root))
    return EXIT_OK


def _rule(selector: str) -> int:
    found = find_rule(selector)
    if found is None:
        raise _Failure(f"{selector!r} is not a rule code or name")
    sys.stdout.write(explain(found))
    return EXIT_OK


def _check(
    paths: list[Path],
    settings: Settings,
    root: Path,
    today: date,
    output_format: str,
    fix: bool = False,
    diff: bool = False,
) -> int:
    """Report the problems in the documents; with fix, apply the fixes
    diagnostics carry first, or with diff too, print them instead."""
    report = None  # every document
    texts = {}
    if paths:
        report = {name for _, name in _given_documents(paths, settings, root)}
        texts = {name: _read(root, name) for name in report}
    every = not paths or needs_every_document(settings.types)
    reads_tracked = every or reads_folder_indexes(settings.types)
    tracked = tracked_files(root) if reads_tracked else []
    if every:  # always, with an index
        texts = _documents(root, settings, tracked) | texts  # given: new
    indexes = _read_indexes(root, index_files(settings.types, tracked), tracked)
    reported = texts if report is None else report
    committed = last_commit_dates(root)
    if settings.modified_on == BODY_CHANGE:
        committed |= _body_changes(root, {n: texts[n] for n in reported}, committed)
    diagnostics = check_documents(
        texts, settings, today, committed, indexes, report=report
    )
    if fix:
        left = _fix(diagnostics, root, tracked, diff=diff)
        if diff:
            return EXIT_FOUND if len(left) < len(diagnostics) else EXIT_OK
        diagnostics = left
    prefix = repo_prefix(root) if output_format == "github" else ""
    sys.stdout.write(render(diagnostics, output_format, root, prefix=prefix))
    undated = sum(
        1 for name in reported if name in committed and committed[name] is None
    )
    if undated:
        print(
            f"{undated} document{'' if undated == 1 else 's'} not checked for DL304:"
            " no commit date in a shallow clone; fetch the full history"
            " (fetch-depth: 0) to check",
            file=sys.stderr,
        )
    if diagnostics:
        count = len(diagnostics)
        print(f"{count} problem{'' if count == 1 else 's'}", file=sys.stderr)
    return EXIT_FOUND if diagnostics else EXIT_OK


def _fix(
    diagnostics: list[Diagnostic], root: Path, listed: list[str], *, diff: bool
) -> list[Diagnostic]:
    """Add each line the diagnostics' fixes name to its index, below its
    marker (ADR-002), or with diff print the change on stdout; the
    diagnostics left are the ones not fixed."""
    lines: dict[str, list[str]] = {}  # by index, in the form names compare in
    names = {}  # each index's name as a fix gives it
    for diagnostic in diagnostics:
        if diagnostic.fix:
            key = comparable(diagnostic.fix.file)
            lines.setdefault(key, []).append(diagnostic.fix.line)
            names.setdefault(key, diagnostic.fix.file)
    by_form = {comparable(name): name for name in listed}
    fixed = set()
    for key, added in lines.items():
        file = _on_disk(root, names[key], by_form)
        if file is None:
            print(
                f"{shown(root, names[key])}: not fixed: no such file", file=sys.stderr
            )
            continue
        text, shown_as = _read(root, file), shown(root, file)
        new = add_index_entries(text, added)
        if new is None:
            print(f"{shown_as}: not fixed: no {INDEX_MARKER} marker", file=sys.stderr)
            continue
        fixed.add(key)
        if diff:
            _print_diff(text, new, shown_as)
        else:
            write_file(root / file, new)
            for line in added:
                print(f"{shown_as}: added {line}", file=sys.stderr)
    return [d for d in diagnostics if not (d.fix and comparable(d.fix.file) in fixed)]


def _print_diff(old: str, new: str, shown_as: str) -> None:
    """A unified diff of a file's change on stdout, for --diff."""
    sys.stdout.writelines(
        difflib.unified_diff(
            old.splitlines(keepends=True),
            new.splitlines(keepends=True),
            shown_as,
            shown_as,
        )
    )


def _body_changes(
    root: Path, texts: dict[str, str], committed: dict[str, date | None]
) -> dict[str, date | None]:
    """For modified-on = "body": the date each document's body last
    changed, looked up only where date_modified is older than the last
    commit, as DL304 would otherwise flag it (#28)."""
    behind = []
    for name, text in texts.items():
        modified = (parse_frontmatter(text) or {}).get(MODIFIED)
        day = parse_date(modified.value) if modified else None
        if day and committed.get(name) and day < committed[name]:
            behind.append(name)
    return _last_body_changes(root, behind)


def _last_body_changes(root: Path, names: list[str]) -> dict[str, date | None]:
    """When each document's body last changed, from its history in git."""
    return {
        name: last_body_change(versions)
        for name, versions in file_history(root, names).items()
    }


def _stamp(paths: list[Path], settings: Settings, root: Path, today: date) -> int:
    """date_modified on each changed document, and last_reviewed on each
    one the change makes reviewed (ADR-010), judged against HEAD."""
    given = _given_documents(paths, settings, root)
    names = [name for _, name in given]
    at_head = {}
    reviewable = any(rules.reviewable for rules in settings.types.values())
    if settings.modified_on == BODY_CHANGE or reviewable:
        at_head = committed_texts(root, names)
    now = {name: _read(root, name) for name in names}
    head = {name: text for name, text in at_head.items() if text is not None}
    changes = changes_to_stamp(head, now, settings)
    for path, name in given:
        document, keys = changes[name]
        if stamp_file(path, today, keys):
            _report_stamped(path.as_posix(), document, keys, today)
    return EXIT_OK


def _report_stamped(
    shown_as: str, document: Document, keys: list[str], today: date
) -> None:
    print(f"stamped {shown_as}", file=sys.stderr)
    if REVIEWED in keys:
        why = field_value(document.fields, STATUS) or f"type {document.type}"
        print(
            f"{shown_as}: last_reviewed set to {today}, as {why} is reviewed",
            file=sys.stderr,
        )


def _stamp_staged(settings: Settings, root: Path, today: date) -> int:
    """_stamp for the staged copy of each document the next commit
    changes, for a hook that runs before it (#43)."""
    contents = {}
    for file, data, document, keys in _changed(staged_changes(root), settings, root):
        values = dict.fromkeys(keys, today.isoformat())
        stamped = _set_in_bytes(data, values, shown(root, file.path))
        if stamped is not None:
            contents[file] = stamped
            _report_stamped(shown(root, file.path), document, keys, today)
    write_staged(root, contents)
    return EXIT_OK


def _stamp_committed(settings: Settings, root: Path) -> int:
    """The dates the last commit set, copied from it into the working and
    staged copies, for a hook that runs after it (#43)."""
    committed = {}
    dates = {}
    for file, _, document, keys in _changed(last_commit_changes(root), settings, root):
        found = {key: field_value(document.fields, key) for key in keys}
        values = {key: day for key, day in found.items() if day}
        if (root / file.path).is_file():
            set_fields_in_file(root / file.path, values)
        committed[file.path] = file.oid
        dates[file.path] = values
    staged = [f for f in staged_files(root, dates) if f.oid != committed[f.path]]
    blobs = read_blob_bytes(root, [file.oid for file in staged])
    contents = {}
    for file in staged:
        name = shown(root, file.path)
        data = _set_in_bytes(blobs[file.oid], dates[file.path], name)
        if data is not None:
            contents[file] = data
    write_staged(root, contents)
    return EXIT_OK


def _changed(
    files: list[GitFile], settings: Settings, root: Path
) -> list[tuple[GitFile, bytes, Document, list[str]]]:
    """Each document among the files a commit changes, as bytes and
    parsed, and the date fields its change sets."""
    files = [file for file in files if is_document(file.path, settings)]
    oids = [oid for file in files for oid in (file.before, file.oid) if oid]
    blobs = read_blob_bytes(root, oids)
    texts = {oid: blob_text(data) for oid, data in blobs.items()}
    before = {file.path: texts[file.before] for file in files if file.before}
    after = {file.path: texts[file.oid] for file in files}
    changes = changes_to_stamp(before, after, settings)
    return [(file, blobs[file.oid], *changes[file.path]) for file in files]


def _set_in_bytes(data: bytes, values: Mapping[str, str], name: str) -> bytes | None:
    """set_fields for a document as git holds it."""
    try:
        text = set_fields(data.decode("utf-8-sig"), values)
    except UnicodeDecodeError:
        raise _Failure(f"{name}: not UTF-8") from None
    return None if text is None else encoded(text, data)


def _backfill(
    paths: list[Path], settings: Settings, root: Path, today: date, diff: bool
) -> int:
    """Add the date fields each document is missing, from when git says it
    was added and last changed; with diff, print them and write nothing.
    git is asked only about documents missing a date."""
    if paths:
        texts = {
            name: _read(root, name)
            for _, name in _given_documents(paths, settings, root)
        }
    else:
        texts = _documents(root, settings, tracked_files(root))
    documents = parse_documents(texts, settings)
    missing = {
        key: [n for n, d in documents.items() if field_value(d.fields, key) is None]
        for key in (CREATED, MODIFIED)
    }
    created = added_dates(root) if missing[CREATED] else {}
    modified = {}
    if settings.modified_on == BODY_CHANGE and missing[MODIFIED]:
        at_head = committed_texts(root, missing[MODIFIED])
        unchanged = [
            name
            for name, text in at_head.items()
            if text is not None and body(text) == body(texts[name])
        ]
        modified = _last_body_changes(root, unchanged)
    filled, undated = {}, []
    for name, document in documents.items():
        # A document with no commits, or a body changed since, gets today.
        values = fields_to_add(
            document, settings, created.get(name, today), modified.get(name, today)
        )
        if values is None:
            undated.append(name)
        elif (text := backfill_text(texts[name], values)) is not None:
            filled[name] = text, values
    for name in undated:
        print(
            f"{shown(root, name)}: not backfilled: no commit date in a shallow"
            " clone; fetch the full history (fetch-depth: 0) to date it",
            file=sys.stderr,
        )
    for name, (text, values) in filled.items():
        shown_as = shown(root, name)
        if diff:
            _print_diff(texts[name], text, shown_as)
            continue
        write_file(root / name, text)
        for key, value in values.items():
            print(f"{shown_as}: {key} {value}", file=sys.stderr)
    return EXIT_FOUND if undated or (diff and filled) else EXIT_OK


def _review(paths: list[Path], settings: Settings, root: Path, today: date) -> int:
    """Set last_reviewed to today in each document the paths name, once a
    person has checked it (ADR-002, ADR-010). A document that isn't
    reviewed, or a path that isn't a document, is refused and left as it
    is; exits 1 if any were."""
    named, others = _named_documents(paths, settings, root)
    texts = {name: _read(root, name) for name in named}
    refusals = [(path.as_posix(), "not a document doclife checks") for path in others]
    for name, document in parse_documents(texts, settings).items():
        shown_as = shown(root, name)
        why = unreviewable(document, settings)
        if why:
            refusals.append((shown_as, why))
            continue
        stamped = stamp_text(texts[name], today, (REVIEWED,))
        if stamped is not None:  # None: already reviewed today
            write_file(root / name, stamped)
        print(f"{shown_as}: last_reviewed {today}", file=sys.stderr)
    for shown_as, why in refusals:
        print(f"{shown_as}: not recorded: {why}", file=sys.stderr)
    return EXIT_FOUND if refusals else EXIT_OK


def _review_due(
    paths: list[Path],
    settings: Settings,
    root: Path,
    today: date,
    output_format: str,
    exit_zero: bool,
) -> int:
    if paths:
        named, _ = _named_documents(paths, settings, root)
        texts = {name: _read(root, name) for name in named}
    else:
        texts = _documents(root, settings, tracked_files(root))
    due = review_due(parse_documents(texts, settings), settings, today)
    prefix = repo_prefix(root) if output_format == "markdown" else ""
    sys.stdout.write(render_due(due, output_format, root, today, prefix=prefix))
    return EXIT_FOUND if due and not exit_zero else EXIT_OK


def _given_documents(
    paths: list[Path], settings: Settings, root: Path
) -> list[tuple[Path, str]]:
    """The documents among the paths given, each with its path from the root.

    Every path must exist and be in the repo, or doclife can't run.
    """
    documents = []
    for path in paths:
        if not path.is_file():
            raise _Failure(f"{path.as_posix()}: no such file")
        name = _repo_name(path, root)
        if is_document(name, settings):
            documents.append((path, name))
    return documents


def _named_documents(
    paths: list[Path], settings: Settings, root: Path
) -> tuple[list[str], list[Path]]:
    """The documents the paths name, by path from the root: each file, and
    each tracked document under each folder; and the files named that
    aren't documents doclife checks. Every path must exist and be in the
    repo, or doclife can't run."""
    named, others, tracked = [], [], None
    for path in paths:
        if not path.exists():
            raise _Failure(f"{path.as_posix()}: no such file")
        name = _repo_name(path, root)
        if path.is_dir():
            tracked = tracked_files(root) if tracked is None else tracked
            under = "" if name == "." else name + "/"
            named += [
                found
                for found in tracked
                if found.startswith(under) and is_document(found, settings)
            ]
        elif is_document(name, settings):
            named.append(name)
        else:
            others.append(path)
    return list(dict.fromkeys(named)), others  # each once, in the order named


def _repo_name(path: Path, root: Path) -> str:
    """The path from the repo root, which it must be inside."""
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        raise _Failure(f"{path.as_posix()}: outside the repo at {root}") from None


def _documents(root: Path, settings: Settings, names: list[str]) -> dict[str, str]:
    """The text of each document git listed, by its path from the root."""
    return {
        name: _read(root, name)
        for name in names
        if is_document(name, settings) and (root / name).is_file()  # not deleted
    }


def _read_indexes(root: Path, wanted: set[str], listed: list[str]) -> dict[str, str]:
    """Each wanted index file's text, by its name in the settings; an index
    that doesn't exist is left out."""
    by_form = {comparable(name): name for name in listed}
    indexes = {}
    for name in wanted:
        found = _on_disk(root, name, by_form)
        if found:
            indexes[name] = _read(root, found)
    return indexes


def _on_disk(root: Path, name: str, by_form: dict[str, str]) -> str | None:
    """The file's name as it is on disk, or None when there's no such file.
    The settings may spell an accented name in another form than git, so
    by_form gives git's name for each name's comparable form."""
    return name if (root / name).is_file() else by_form.get(comparable(name))


def _read(root: Path, name: str) -> str:
    return read_file(root / name)
