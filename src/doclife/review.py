"""Which documents are reviewed, and which are due for review (ADR-010)."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta

from doclife.frontmatter import REVIEWED, STATUS, Document, field_value, parse_date
from doclife.settings import Settings

# Why a document is due, for tools reading review-due (#32).
NEVER = "never"  # no review date
OVERDUE = "overdue"  # its last review is older than the period


@dataclass(frozen=True)
class Due:
    path: str
    last_reviewed: date | None  # None: never reviewed, or no readable date

    @property
    def reason(self) -> str:
        return NEVER if self.last_reviewed is None else OVERDUE

    def days(self, today: date) -> int | None:
        """The days since the last review, or None when never reviewed."""
        return (today - self.last_reviewed).days if self.last_reviewed else None


def reviewed(document: Document, settings: Settings) -> bool | None:
    """Whether the document is reviewed, from its type and status; None
    when it has no type doclife knows, or a status matching no entry."""
    rules = settings.types.get(document.type) if document.type else None
    return rules.reviewed(field_value(document.fields, STATUS)) if rules else None


def unreviewable(document: Document, settings: Settings) -> str | None:
    """Why a review of the document can't be recorded, or None when it can:
    it has no frontmatter or type, or isn't reviewed in its type and status
    (ADR-010)."""
    if document.fields is None:
        return "no frontmatter"
    if document.type is None:
        return "no type"
    if reviewed(document, settings):
        return None
    status = field_value(document.fields, STATUS)
    detail = f"type {document.type}" + (f", status {status}" if status else "")
    return f"not reviewed ({detail})"


def review_due(
    documents: Mapping[str, Document],
    settings: Settings,
    today: date,
) -> list[Due]:
    """Reviewed documents whose last review is more than their type's
    period ago: the never reviewed first by path, then the oldest.

    A document with no frontmatter, no type or an unknown status is left to
    `check`.
    """
    due = []
    for path, document in documents.items():
        if document.fields is None or not reviewed(document, settings):
            continue
        days = settings.review_period(settings.types[document.type])
        if days is None:  # load_settings requires one
            raise ValueError("a reviewed type needs review_after_days")
        last = parse_date(field_value(document.fields, REVIEWED) or "")  # never too
        if last is None or today - last > timedelta(days=days):
            due.append(Due(path, last))
    # date.min puts the never reviewed first
    return sorted(due, key=lambda d: (d.last_reviewed or date.min, d.path))


def becomes_reviewed(
    before: Document | None, after: Document, settings: Settings
) -> bool:
    """Whether a change is a review: it moves the document from a status
    that isn't reviewed to one that is, or creates it already reviewed and
    with no last_reviewed (ADR-010). Not when the change sets last_reviewed
    itself, nor when doclife can't tell what the document was."""
    if reviewed(after, settings) is not True:
        return False
    last = field_value(after.fields, REVIEWED)
    if before is None:
        return last is None
    was_reviewed = reviewed(before, settings)
    return was_reviewed is False and field_value(before.fields, REVIEWED) == last
