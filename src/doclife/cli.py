"""Command line entry point (ADR-002)."""

import argparse
import sys
from collections.abc import Sequence
from datetime import date
from importlib.metadata import version
from pathlib import Path

from doclife.files import is_document
from doclife.settings import Settings, SettingsError, find_settings, load_settings
from doclife.stamp import stamp_file

EXIT_OK = 0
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
    args = parser.parse_args(argv)

    try:
        settings_path = find_settings(Path.cwd())
        settings = load_settings(settings_path)
    except SettingsError as error:
        return _fail(str(error))
    return _stamp(args.paths, settings, settings_path.parent, today or date.today())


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


def _fail(message: str) -> int:
    print(f"doclife: {message}", file=sys.stderr)
    return EXIT_ERROR
