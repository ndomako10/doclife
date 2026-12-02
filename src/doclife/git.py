"""What doclife reads from git."""

import subprocess
from collections.abc import Iterable
from datetime import date
from pathlib import Path

COMMIT_MARK = "@"  # starts each commit's date line, so it can't be a path
# git log's decoration for a shallow clone's boundary commit, which it shows
# as adding every file, so the dates it gives are wrong (#41).
SHALLOW_BOUNDARY = "grafted"
NOT_FOUND = 1  # git rev-parse --verify --quiet's exit code for a missing name


class GitError(Exception):
    """git isn't installed, or the folder isn't in a git repo (ADR-002)."""


def last_commit_dates(root: Path) -> dict[str, date | None]:
    """Each file's last commit date, keyed by its path from root, as
    tracked_files names it. root may be below the repo's top folder.

    The author date, which survives a rebase. Paths are left unquoted so
    names outside ASCII come back as they are. None for a file whose last
    commit is a shallow clone's boundary: git can't know its date.
    """
    command = [
        "git",
        "-c",
        "core.quotePath=false",
        "log",
        f"--format={COMMIT_MARK}%as%x09%D",
        "--decorate-refs-exclude=*",  # so a branch can't be named grafted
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
    dates: dict[str, date | None] = {}
    current: date | None = None
    for line in log.splitlines():
        if line.startswith(COMMIT_MARK):
            day, _, decorations = line[1:].partition("\t")
            boundary = SHALLOW_BOUNDARY in decorations.split(", ")
            current = None if boundary else date.fromisoformat(day)
        elif line:  # a path; the log starts with a commit line
            dates.setdefault(line, current)  # newest first, so the first wins
    return dates


def tracked_files(root: Path) -> list[str]:
    """Every tracked file's path from root (ADR-002)."""
    return _paths(_git(["git", "ls-files", "-z"], root))


def working_tree_files(root: Path) -> list[str]:
    """Every file in the working tree, tracked or not, less those git
    ignores, with paths from root."""
    command = ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"]
    return _paths(_git(command, root))


def files_on_branches(root: Path) -> dict[str, dict[str, str]]:
    """Each local and remote-tracking branch's files, by the branch's short
    name, as {path from root: blob oid}. A remote's HEAD only points at one
    of its branches, so it is left out."""
    refs = _git(
        [
            "git",
            "for-each-ref",
            "--format=%(refname)%09%(refname:short)%09%(symref)",
            "refs/heads",
            "refs/remotes",
        ],
        root,
    )
    branches = {}
    for line in refs.splitlines():
        ref, branch, symref = line.split("\t")
        if symref:
            continue
        # In a subfolder, ls-tree lists only its files, with paths from it.
        listing = _git(["git", "ls-tree", "-r", "-z", ref], root)
        files = {}
        for entry in _paths(listing):
            # Each entry is "<mode> <type> <oid>\t<path>".
            info, path = entry.split("\t", 1)
            _, kind, oid = info.split(" ")
            if kind == "blob":
                files[path] = oid
        branches[branch] = files
    return branches


def read_blobs(root: Path, oids: Iterable[str]) -> dict[str, str]:
    """Each blob's text by its oid, read with one git process."""
    oids = list(dict.fromkeys(oids))
    if not oids:
        return {}
    names = "".join(f"{oid}\n" for oid in oids)
    output = _run(["git", "cat-file", "--batch"], root, stdin=names.encode())
    texts, at = {}, 0
    for oid in oids:
        # Each object is "<oid> blob <size>\n<bytes>\n".
        end = output.index(b"\n", at)
        size = int(output[at:end].rsplit(b" ", 1)[1])
        texts[oid] = output[end + 1 : end + 1 + size].decode("utf-8-sig", "replace")
        at = end + 1 + size + 1
    return texts


def repo_prefix(root: Path) -> str:
    """root's folder from the repo's top one, ending in /: "cfg/", or ""
    at the top."""
    return _git(["git", "rev-parse", "--show-prefix"], root).rstrip("\n")


def _paths(listing: str) -> list[str]:
    """The paths in a NUL-separated listing, in which git leaves names
    outside ASCII unquoted."""
    return [path for path in listing.split("\0") if path]


def _git(command: list[str], root: Path, *, missing_ok: bool = False) -> str:
    return _run(command, root, missing_ok=missing_ok).decode("utf-8")


def _run(
    command: list[str],
    root: Path,
    *,
    stdin: bytes | None = None,
    missing_ok: bool = False,
) -> bytes:
    """git's output; empty, with missing_ok, when rev-parse finds no such
    name."""
    try:
        return subprocess.run(
            command, cwd=root, input=stdin, capture_output=True, check=True
        ).stdout
    except FileNotFoundError as error:
        raise GitError("git is not installed or not on PATH") from error
    except subprocess.CalledProcessError as error:
        if missing_ok and error.returncode == NOT_FOUND:
            return b""
        message = error.stderr.decode("utf-8", errors="replace").strip()
        raise GitError(message or str(error)) from error
