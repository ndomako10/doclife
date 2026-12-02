"""What doclife reads from git."""

import subprocess
from datetime import date
from pathlib import Path

COMMIT_MARK = "@"  # starts each commit's date line, so it can't be a path
NOT_FOUND = 1  # git rev-parse --verify --quiet's exit code for a missing name


class GitError(Exception):
    """git isn't installed, or the folder isn't in a git repo (ADR-002)."""


def last_commit_dates(root: Path) -> dict[str, date]:
    """Each file's last commit date, keyed by its path from root, as
    tracked_files names it. root may be below the repo's top folder.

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
        "--relative",  # from root, not the repo's top folder
    ]
    try:
        log = _git(command, root)
    except GitError:
        # git log fails before a repo's first commit, when no file has a
        # commit date yet (#33).
        head = ["git", "rev-parse", "--verify", "--quiet", "HEAD"]
        if _git(head, root, missing_ok=True):
            raise
        return {}
    dates: dict[str, date] = {}
    current: date | None = None
    for line in log.splitlines():
        if line.startswith(COMMIT_MARK):
            current = date.fromisoformat(line[1:])
        elif line and current is not None:
            dates.setdefault(line, current)  # newest first, so the first wins
    return dates


def tracked_files(root: Path) -> list[str]:
    """Every tracked file's path from root (ADR-002).

    NUL-separated, so git leaves names outside ASCII unquoted.
    """
    return [path for path in _git(["git", "ls-files", "-z"], root).split("\0") if path]


def repo_prefix(root: Path) -> str:
    """root's folder from the repo's top one, ending in /: "cfg/", or ""
    at the top."""
    return _git(["git", "rev-parse", "--show-prefix"], root).rstrip("\n")


def _git(command: list[str], root: Path, *, missing_ok: bool = False) -> str:
    """git's output; empty, with missing_ok, when rev-parse finds no such
    name."""
    try:
        return subprocess.run(
            command, cwd=root, capture_output=True, encoding="utf-8", check=True
        ).stdout
    except FileNotFoundError as error:
        raise GitError("git is not installed or not on PATH") from error
    except subprocess.CalledProcessError as error:
        if missing_ok and error.returncode == NOT_FOUND:
            return ""
        raise GitError(error.stderr.strip() or str(error)) from error
