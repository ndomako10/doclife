"""What doclife reads from git."""

import subprocess
from datetime import date
from pathlib import Path

COMMIT_MARK = "@"  # starts each commit's date line, so it can't be a path


class GitError(Exception):
    """git isn't installed, or the folder isn't in a git repo (ADR-002)."""


def last_commit_dates(root: Path) -> dict[str, date]:
    """Each file's last commit date, keyed by its path from the repo root.

    The author date, which survives a rebase. Paths are left unquoted so
    names outside ASCII come back as they are.
    """
    command = [
        "git",
        "-c",
        "core.quotePath=false",
        "log",
        f"--format={COMMIT_MARK}%as",
        "--name-only",
    ]
    try:
        log = subprocess.run(
            command, cwd=root, capture_output=True, text=True, check=True
        ).stdout
    except FileNotFoundError as error:
        raise GitError("git is not installed or not on PATH") from error
    except subprocess.CalledProcessError as error:
        raise GitError(error.stderr.strip() or str(error)) from error

    dates: dict[str, date] = {}
    current: date | None = None
    for line in log.splitlines():
        if line.startswith(COMMIT_MARK):
            current = date.fromisoformat(line[1:])
        elif line and current is not None:
            dates.setdefault(line, current)  # newest first, so the first wins
    return dates
