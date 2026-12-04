"""When a document's body last changed, for modified-on = "body" (#28)."""

from collections.abc import Iterable
from datetime import date

from doclife.frontmatter import body
from doclife.git import Change


def last_body_change(history: Iterable[Change]) -> date | None:
    """The date of the newest commit that changed the body, from the
    document's commits newest first; adding the file counts. None with no
    commits, or when that commit is a shallow clone's boundary, which git
    can't date (#41)."""
    for day, before, after in history:
        if before is None or body(before) != body(after):
            return day
    return None
