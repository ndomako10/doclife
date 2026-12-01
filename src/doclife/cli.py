"""Command line entry point (ADR-002)."""

import argparse
import os
import sys
from collections.abc import Sequence
from datetime import date
from importlib.metadata import version
from pathlib import Path

from doclife.files import is_document
from doclife.frontmatter import parse_frontmatter
from doclife.git import GitError, tracked_files
from doclife.review import review_due
from doclife.settings import Settings, SettingsError, find_settings, load_settings
from doclife.stamp import stamp_file

EXIT_OK = 0
EXIT_FOUND = 1  # problems found, or documents due for review
EXIT_ERROR = 2  # doclife couldn't run; argparse uses 2 for usage errors too


def main(argv: Sequence[str] | None = None, *, today: date | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="doclife", description="Frontmatter checks for docs in git."
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {version('doclife')}"
    )
    commands = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")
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
    except SettingsError as error:
        return _fail(str(error))
    root = settings_path.parent
    today = today or date.today()
    if args.command == "stamp":
        return _stamp(args.paths, settings, root, today)
    return _review_due(settings, root, today, args.exit_zero)


def _stamp(paths: list[Path], settings: Settings, root: Path, today: date) -> int:
    root = root.resolve()
    documents = []
    for path in paths:
        if not path.is_file():
            return _fail(f"{path.as_posix()}: no such file")
        try:
            from_root = path.resolve().relative_to(root).as_posix()
        except ValueError:
            return _fail(f"{path.as_posix()}: outside the repo at {root}")
        if is_document(from_root, settings):
            documents.append(path)
    for path in documents:
        if stamp_file(path, today):
            print(f"stamped {path.as_posix()}", file=sys.stderr)
    return EXIT_OK


def _review_due(settings: Settings, root: Path, today: date, exit_zero: bool) -> int:
    try:
        tracked = tracked_files(root)
    except GitError as error:
        return _fail(str(error))
    documents = []
    for path in tracked:
        file = root / path
        if is_document(path, settings) and file.is_file():  # not deleted since
            documents.append((path, parse_frontmatter(file.read_text("utf-8"))))
    due = review_due(documents, settings, today)
    for entry in due:
        shown = Path(os.path.relpath(root / entry.path)).as_posix()
        if entry.last_reviewed is None:
            print(f"{shown}: never reviewed")
        else:
            days = (today - entry.last_reviewed).days
            print(f"{shown}: last reviewed {entry.last_reviewed}, {days} days ago")
    return EXIT_FOUND if due and not exit_zero else EXIT_OK


def _fail(message: str) -> int:
    print(f"doclife: {message}", file=sys.stderr)
    return EXIT_ERROR
