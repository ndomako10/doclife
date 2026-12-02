"""Make the README's links work on PyPI, which shows README.md as the
project page with no repo to resolve a relative link against (ADR-004,
#38). Run from the repo's top folder:

    readme_links.py absolute REF   point README.md's relative links at the
                                   files at REF on GitHub; never committed
    readme_links.py check FILE...  fail if a built sdist's or wheel's
                                   description has a link that isn't absolute
"""

import email
import re
import sys
import tarfile
import tomllib
import zipfile
from collections.abc import Callable
from pathlib import Path

ABSOLUTE = re.compile(r"[a-zA-Z][a-zA-Z0-9+.-]*:")  # a scheme: https:, mailto:
FENCE = re.compile(r"\s{0,3}(```|~~~)")
CODE_SPAN = re.compile(r"(`+).*?\1")
INLINE = re.compile(r"(\]\()([^)\s]+)")  # [text](target "title"), ![alt](target)
REFERENCE = re.compile(r"^(\s{0,3}\[[^\]]+\]:\s*)(\S+)")  # [ref]: target
HTML = re.compile(r"""(\b(?:href|src)=["'])([^"']+)""")  # check only


def outside_code(text: str, change: Callable[[str], str]) -> str:
    """The text with change applied to its prose: everything outside
    fenced code blocks and code spans."""
    lines, fenced = [], False
    for line in text.splitlines(keepends=True):
        if FENCE.match(line):
            fenced = not fenced
        if fenced or FENCE.match(line):
            lines.append(line)
            continue
        parts, last = [], 0
        for span in CODE_SPAN.finditer(line):
            parts += [change(line[last : span.start()]), span.group()]
            last = span.end()
        lines.append("".join([*parts, change(line[last:])]))
    return "".join(lines)


def absolute(ref: str) -> None:
    with open("pyproject.toml", "rb") as file:
        source = tomllib.load(file)["project"]["urls"]["Source"]
    base = f"{source}/blob/{ref}/"

    def at_ref(match: re.Match) -> str:
        link = match[2]
        if ABSOLUTE.match(link):
            return match[0]
        new = base + ("README.md" + link if link.startswith("#") else link)
        print(f"{link} -> {new}")
        return match[1] + new

    with open("README.md", encoding="utf-8", newline="") as file:
        text = file.read()
    text = outside_code(
        text, lambda prose: REFERENCE.sub(at_ref, INLINE.sub(at_ref, prose))
    )
    with open("README.md", "w", encoding="utf-8", newline="") as file:
        file.write(text)


def description(path: Path) -> str:
    """The long description in a wheel's METADATA or an sdist's PKG-INFO:
    the body after the headers."""
    if path.suffix == ".whl":
        with zipfile.ZipFile(path) as archive:
            name = next(
                n for n in archive.namelist() if n.endswith(".dist-info/METADATA")
            )
            metadata = archive.read(name)
    else:
        with tarfile.open(path) as archive:
            member = next(
                m
                for m in archive.getmembers()
                if m.name.count("/") == 1 and m.name.endswith("/PKG-INFO")
            )
            metadata = archive.extractfile(member).read()
    # The email parser, as a blank-line split misses CRLF headers.
    body = email.message_from_bytes(metadata).get_payload(decode=True)
    return body.decode("utf-8")


def check(paths: list[str]) -> None:
    found = []
    for path in map(Path, paths):

        def note(prose: str, path: Path = path) -> str:
            for pattern in (INLINE, REFERENCE, HTML):
                for match in pattern.finditer(prose):
                    if not ABSOLUTE.match(match[2]):
                        found.append(f"{path.name}: relative link {match[2]}")
            return prose

        outside_code(description(path), note)
    if found:
        sys.exit("\n".join(found))


if __name__ == "__main__":
    command, *args = sys.argv[1:] or [""]
    if command == "absolute" and len(args) == 1:
        absolute(args[0])
    elif command == "check" and args:
        check(args)
    else:
        sys.exit(__doc__)
