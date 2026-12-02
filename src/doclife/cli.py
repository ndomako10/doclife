"""Command line entry point (ADR-002)."""

import argparse
import os
import sys
from collections.abc import Sequence
from datetime import date
from importlib.metadata import version
from pathlib import Path

from doclife.check import check_documents
from doclife.files import is_document
from doclife.frontmatter import parse_frontmatter
from doclife.git import GitError, last_commit_dates, tracked_files
from doclife.ids import index_files, needs_every_document
from doclife.names import comparable
from doclife.review import review_due
from doclife.settings import Settings, SettingsError, find_settings, load_settings
from doclife.stamp import stamp_file

EXIT_OK = 0
EXIT_FOUND = 1  # problems found, or documents due for review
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
    check = commands.add_parser(
        "check", help="report problems in the given documents, or all tracked ones"
    )
    check.add_argument("paths", nargs="*", type=Path, metavar="PATH")
    stamp = commands.add_parser(
        "stamp", help="set date_modified to today in the given documents"
    )
    stamp.add_argument("paths", nargs="+", type=Path, metavar="PATH")
    review = commands.add_parser(
        "review-due", help="list documents due for review; exits 1 if any are"
    )
    review.add_argument(
        "--exit-zero",
        action="store_true",
        help="exit 0 even when documents are due",
    )
    args = parser.parse_args(argv)

    try:
        settings_path = find_settings(Path.cwd())
        settings = load_settings(settings_path)
        root = settings_path.parent
        today = today or date.today()
        if args.command == "check":
            return _check(args.paths, settings, root, today)
        if args.command == "stamp":
            return _stamp(args.paths, settings, root, today)
        return _review_due(settings, root, today, args.exit_zero)
    except (SettingsError, GitError, _Failure) as error:
        print(f"doclife: {error}", file=sys.stderr)
        return EXIT_ERROR


def _check(paths: list[Path], settings: Settings, root: Path, today: date) -> int:
    report = None  # every document
    texts = {}
    if paths:
        report = {name for _, name in _given_documents(paths, settings, root)}
        texts = {name: _read(root, name) for name in report}
    tracked = []
    if not paths or needs_every_document(settings.types):  # always, with an index
        tracked = tracked_files(root)
        texts = _tracked_documents(root, settings, tracked) | texts  # given: new
    indexes = {}
    if wanted := index_files(settings.types):
        # The settings may spell an accented name in another form than git.
        by_form = {comparable(name): name for name in tracked}
        for name in wanted:
            found = name if (root / name).is_file() else by_form.get(comparable(name))
            if found:
                indexes[name] = _read(root, found)
    diagnostics = check_documents(
        texts, settings, today, last_commit_dates(root), indexes, report=report
    )
    for d in diagnostics:
        shown = _shown(root, d.path.as_posix())
        print(f"{shown}:{d.line}:{d.column}: {d.rule.code} {d.message}")
    if diagnostics:
        count = len(diagnostics)
        print(f"{count} problem{'' if count == 1 else 's'}", file=sys.stderr)
    return EXIT_FOUND if diagnostics else EXIT_OK


def _stamp(paths: list[Path], settings: Settings, root: Path, today: date) -> int:
    for path, _ in _given_documents(paths, settings, root):
        if stamp_file(path, today):
            print(f"stamped {path.as_posix()}", file=sys.stderr)
    return EXIT_OK


def _review_due(settings: Settings, root: Path, today: date, exit_zero: bool) -> int:
    documents = [
        (name, parse_frontmatter(text))
        for name, text in _tracked_documents(
            root, settings, tracked_files(root)
        ).items()
    ]
    due = review_due(documents, settings, today)
    for entry in due:
        shown = _shown(root, entry.path)
        if entry.last_reviewed is None:
            print(f"{shown}: never reviewed")
        else:
            days = (today - entry.last_reviewed).days
            print(f"{shown}: last reviewed {entry.last_reviewed}, {days} days ago")
    return EXIT_FOUND if due and not exit_zero else EXIT_OK


def _given_documents(
    paths: list[Path], settings: Settings, root: Path
) -> list[tuple[Path, str]]:
    """The documents among the paths given, each with its path from the root.

    Every path must exist and be in the repo, or doclife can't run.
    """
    root = root.resolve()
    documents = []
    for path in paths:
        if not path.is_file():
            raise _Failure(f"{path.as_posix()}: no such file")
        try:
            name = path.resolve().relative_to(root).as_posix()
        except ValueError:
            raise _Failure(f"{path.as_posix()}: outside the repo at {root}") from None
        if is_document(name, settings):
            documents.append((path, name))
    return documents


def _tracked_documents(
    root: Path, settings: Settings, tracked: list[str]
) -> dict[str, str]:
    """Each tracked document's text, by its path from the root."""
    return {
        name: _read(root, name)
        for name in tracked
        if is_document(name, settings) and (root / name).is_file()  # not deleted
    }


def _shown(root: Path, name: str) -> str:
    """A path from the root, shown from the current folder as git shows it."""
    return Path(os.path.relpath(root / name)).as_posix()


def _read(root: Path, name: str) -> str:
    return (root / name).read_text("utf-8-sig")  # drops a byte order mark
