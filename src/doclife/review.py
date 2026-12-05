"""Which documents are due for review."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta

from doclife.frontmatter import Document, parse_date
from doclife.settings import Settings


@dataclass(frozen=True)
class Due:
    path: str
    last_reviewed: date | None  # None: never reviewed, or no readable date


def review_due(
    documents: Mapping[str, Document],
    settings: Settings,
    today: date,
) -> list[Due]:
    """Documents of a reviewed type whose last review is more than
    review_after_days ago: the never reviewed first by path, then the oldest.

    A document with no frontmatter or no type is left to `check`.
    """
    if not any(rules.review for rules in settings.types.values()):
        return []
    if settings.review_after_days is None:  # load_settings requires it
        raise ValueError("a reviewed type needs review_after_days")
    period = timedelta(days=settings.review_after_days)
    due = []
    for path, document in documents.items():
        fields, kind = document.fields, document.type
        rules = settings.types.get(kind) if kind else None
        if fields is None or not rules or not rules.review:
            continue
        reviewed = fields.get("last_reviewed")
        last = parse_date(reviewed.value) if reviewed else None  # never: None too
        if last is None or today - last > period:
            due.append(Due(path, last))
    # date.min puts the never reviewed first
    return sorted(due, key=lambda d: (d.last_reviewed or date.min, d.path))
