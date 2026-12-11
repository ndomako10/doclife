"""Everything doclife asks of git: what it reads, and the staged files and
config it writes."""

import re
import subprocess
from collections.abc import Iterable, Mapping
from datetime import date
from pathlib import Path
from typing import NamedTuple

COMMIT_MARK = "@"  # starts each commit's date line, so it can't be a path
# git log's decoration for a shallow clone's boundary commit, which it shows
# as adding every file, so the dates it gives are wrong (#41).
SHALLOW_BOUNDARY = "grafted"
NOT_FOUND = 1  # git rev-parse --verify --quiet's and config's for a missing name
REGULAR_FILE = "100"  # starts a file's mode; a symlink or submodule has another
MISSING = b" missing"  # ends git cat-file --batch's line for a name it can't find

# A commit's date, and a file's text before it (None where it added the file)
# and after it.
Change = tuple[date | None, str | None, str]


class GitFile(NamedTuple):
    """A file git holds, staged or committed."""

    path: str  # from root
    mode: str
    oid: str
    before: str | None = None  # in a change, the oid it had, None when added


class GitError(Exception):
    """git isn't installed, or the folder isn't in a git repo (ADR-002)."""


def last_commit_dates(root: Path) -> dict[str, date | None]:
    """Each file's last commit date, keyed by its path from root, as
    tracked_files names it. root may be below the repo's top folder.

    The author date, which survives a rebase. Paths are left unquoted so
    names outside ASCII come back as they are. None for a file whose last
    commit is a shallow clone's boundary: git can't know its date.
    """
    dates: dict[str, date | None] = {}
    current: date | None = None
    for line in _dated_log(root, "--name-only").splitlines():
        if line.startswith(COMMIT_MARK):
            current = _commit_date(line)
        elif line:  # a path; the log starts with a commit line
            dates.setdefault(line, current)  # newest first, so the first wins
    return dates


def added_dates(root: Path) -> dict[str, date | None]:
    """When each file there now was added, by its path from root, followed
    back across renames (#44): one git log over the whole history, oldest
    first. None for a file a shallow clone's boundary commit adds, as git
    can't know when; a file with no commits is left out."""
    added: dict[str, date | None] = {}
    current: date | None = None
    # --topo-order, so a parent always comes before its children
    log = _dated_log(root, "--reverse", "--topo-order", "--name-status", "-M")
    for line in log.splitlines():
        if line.startswith(COMMIT_MARK):
            current = _commit_date(line)
        elif line:
            # "A<TAB>path" where it was added, "D<TAB>path" where deleted,
            # "R<score><TAB>old<TAB>new" for a rename.
            status, *names = line.split("\t")
            if status == "A":
                added[names[0]] = current
            elif status == "D":
                added.pop(names[0], None)
            elif status.startswith("R"):
                added[names[1]] = added.pop(names[0], current)
    return added


def _dated_log(root: Path, *options: str) -> str:
    """git log with each commit's date line and the paths it changed, from
    root and unquoted; empty before a repo's first commit, when git log
    fails and no file has a commit date yet (#33)."""
    command = [
        "git",
        "-c",
        "core.quotePath=false",
        "log",
        f"--format={COMMIT_MARK}%as%x09%D",
        "--decorate-refs-exclude=*",  # so a branch can't be named grafted
        "--relative",  # from root, not the repo's top folder
        *options,
    ]
    try:
        return _git(command, root)
    except GitError:
        head = ["git", "rev-parse", "--verify", "--quiet", "HEAD"]
        if _git(head, root, missing_ok=True):
            raise
        return ""


def _commit_date(line: str) -> date | None:
    """The date on a commit line, or None for a shallow clone's boundary."""
    day, _, decorations = line[1:].partition("\t")
    boundary = SHALLOW_BOUNDARY in decorations.split(", ")
    return None if boundary else date.fromisoformat(day)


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


def read_blobs(root: Path, names: Iterable[str]) -> dict[str, str]:
    """Each blob's text by the name given, an oid or a "commit:path", read
    with one git process. A name git can't find is left out."""
    return {
        name: blob_text(data) for name, data in read_blob_bytes(root, names).items()
    }


def blob_text(data: bytes) -> str:
    """A blob as text to read, not to write back: less any byte order mark,
    with a stand-in for what isn't UTF-8."""
    return data.decode("utf-8-sig", "replace")


def read_blob_bytes(root: Path, names: Iterable[str]) -> dict[str, bytes]:
    """read_blobs, as the bytes git holds."""
    names = list(dict.fromkeys(names))
    if not names:
        return {}
    asked = "".join(f"{name}\n" for name in names)
    output = _run(["git", "cat-file", "--batch"], root, stdin=asked.encode())
    found, at = {}, 0
    for name in names:
        # Each object is "<oid> blob <size>\n<bytes>\n"; a name git can't
        # find is "<name> missing\n".
        end = output.index(b"\n", at)
        header = output[at:end]
        if header.endswith(MISSING):
            at = end + 1
            continue
        size = int(header.rsplit(b" ", 1)[1])
        found[name] = output[end + 1 : end + 1 + size]
        at = end + 1 + size + 1
    return found


def file_history(root: Path, paths: Iterable[str]) -> dict[str, list[Change]]:
    """Each commit that changed a file, newest first, by its path from root,
    followed back across renames (#28). Each compares the file with its
    commit's parent, so a change merged from a branch is dated by the
    commit that made it; a merge, which git shows changing nothing, is
    left out. The oldest commit is where the file was added. A shallow
    clone's boundary commit has no date and no text before, as git can't
    know either (#41); a file with no commits has no changes."""
    found = {}
    names = []
    for path in paths:  # --follow takes one path, so one git log each
        log = _git(
            [
                "git",
                "-c",
                "core.quotePath=false",
                "log",
                "--follow",
                "--diff-filter=d",  # not where it was deleted, before a re-add
                f"--format={COMMIT_MARK}%H%x09%as%x09%D",
                "--decorate-refs-exclude=*",
                "--name-status",  # its names then, from the repo's top folder
                "--",
                path,
            ],
            root,
        )
        commits, current = [], None
        for line in log.splitlines():
            if line.startswith(COMMIT_MARK):
                sha, day, decorations = line[1:].split("\t")
                boundary = SHALLOW_BOUNDARY in decorations.split(", ")
                current = (sha, None if boundary else date.fromisoformat(day))
            elif line and current:
                # "A<TAB>path" where it was added, "R<score><TAB>old<TAB>new"
                # for a rename, and "<status><TAB>path" for any other change.
                status, *named = line.split("\t")
                sha, day = current
                before = None if status == "A" else f"{sha}^:{named[0]}"
                commits.append((day, before, f"{sha}:{named[-1]}"))
                current = None
        found[path] = commits
        names += [name for _, *pair in commits for name in pair if name]
    texts = read_blobs(root, names)
    return {
        path: [
            (day, texts.get(before) if before else None, texts[after])
            for day, before, after in commits
        ]
        for path, commits in found.items()
    }


def committed_texts(root: Path, paths: Iterable[str]) -> dict[str, str | None]:
    """Each file's text at HEAD, by its path from root, under its name
    there when a rename is pending (#28). None for a file HEAD doesn't
    have, or before the first commit."""
    paths = list(paths)
    head = ["git", "rev-parse", "--verify", "--quiet", "HEAD"]
    if not _git(head, root, missing_ok=True):
        return dict.fromkeys(paths)
    changes = _git(
        [
            "git",
            "-c",
            "core.quotePath=false",
            "diff",
            "-M",
            "--name-status",
            "-z",
            "HEAD",  # the working tree and the index against HEAD
        ],
        root,
    ).split("\0")
    renamed, at = {}, 0
    while at < len(changes) - 1:  # entries are "status\0path\0", or a rename's
        status = changes[at]  # "R<score>\0old\0new\0"
        if status.startswith(("R", "C")):
            renamed[changes[at + 2]] = changes[at + 1]
            at += 3
        else:
            at += 2
    prefix = repo_prefix(root)
    names = {
        path: "HEAD:" + renamed.get(prefix + path, prefix + path) for path in paths
    }
    texts = read_blobs(root, names.values())
    return {path: texts.get(name) for path, name in names.items()}


def staged_changes(root: Path) -> list[GitFile]:
    """The files under root the next commit adds or changes, as staged. In
    a merge, less those staged as they are on the branch merged in, which
    the commit only brings across."""
    staged = ["git", "diff", "--cached"]
    changes = _changed_files(staged, root)
    merging = ["git", "rev-parse", "--verify", "--quiet", "MERGE_HEAD"]
    if changes and _git(merging, root, missing_ok=True):
        differ = {file.path for file in _changed_files([*staged, "MERGE_HEAD"], root)}
        changes = [file for file in changes if file.path in differ]
    return changes


def last_commit_changes(root: Path) -> list[GitFile]:
    """The files under root that HEAD's commit added or changed, against
    its first parent."""
    command = ["git", "diff-tree", "-r", "--root", "--no-commit-id"]
    return _changed_files([*command, "--diff-merges=first-parent", "HEAD"], root)


def _changed_files(command: list[str], root: Path) -> list[GitFile]:
    """The regular files a git diff command says were added or changed,
    each under its new name when it was renamed."""
    options = ["--raw", "-z", "--no-abbrev", "-M", "--relative", "--diff-filter=AMR"]
    parts = iter(_paths(_git([*command, *options], root)))
    files = []
    for info in parts:  # ":<old mode> <mode> <old oid> <oid> <status>", its path
        _, mode, before, oid, status = info.split(" ")
        path = next(parts)
        if status.startswith("R"):  # that was its old path
            path = next(parts)
        if mode.startswith(REGULAR_FILE):
            files.append(
                GitFile(path, mode, oid, before if before.strip("0") else None)
            )
    return files


def staged_files(root: Path, paths: Iterable[str]) -> list[GitFile]:
    """The staged copy of each file that has one, by its path from root."""
    paths = list(paths)
    if not paths:
        return []
    command = ["git", "--literal-pathspecs", "ls-files", "-s", "-z", "--", *paths]
    files = []
    for entry in _paths(_git(command, root)):
        info, path = entry.split("\t", 1)  # "<mode> <oid> <stage>\t<path>"
        mode, oid, _ = info.split(" ")
        files.append(GitFile(path, mode, oid))
    return files


def write_staged(root: Path, contents: Mapping[GitFile, bytes]) -> None:
    """Replace what's staged for each file, leaving the working copy."""
    if not contents:
        return
    prefix = repo_prefix(root)  # --index-info takes paths from the top folder
    store = ["git", "hash-object", "-w", "--stdin"]
    entries = ""
    for file, data in contents.items():
        oid = _run(store, root, stdin=data).decode("ascii").strip()
        entries += f"{file.mode} {oid}\t{prefix}{file.path}\0"
    update = ["git", "update-index", "-z", "--index-info"]
    _run(update, root, stdin=entries.encode("utf-8"))


def git_version() -> tuple[int, int]:
    """git's major and minor version."""
    said = _git(["git", "version"], Path.cwd())
    found = re.search(r"(\d+)\.(\d+)", said)
    if found is None:
        raise GitError(f"can't read git's version in {said.strip()!r}")
    return int(found[1]), int(found[2])


def set_config(root: Path, key: str, value: str) -> None:
    """Set a value in the clone's own git config."""
    _git(["git", "config", "--local", "--replace-all", key, value], root)


def remove_config(root: Path, section: str) -> None:
    """Remove a section from the clone's own git config, if it's there."""
    has = ["git", "config", "--local", "--get-regexp", f"^{re.escape(section)}\\."]
    if _git(has, root, missing_ok=True):
        _git(["git", "config", "--local", "--remove-section", section], root)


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
    """git's output; empty, with missing_ok, when rev-parse or config finds
    no such name."""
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
