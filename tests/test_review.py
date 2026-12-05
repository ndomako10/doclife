"""Which documents are due for review."""

from datetime import date

import pytest

from doclife.check import parse_documents
from doclife.review import Due, review_due
from doclife.settings import Place, Settings, TypeRules

TODAY = date(2026, 6, 15)
SETTINGS = Settings(
    include=("**/*.md",),
    review_after_days=365,
    types={"policy": TypeRules(review=True), "plan": TypeRules()},
)


def document(path: str, *lines: str) -> tuple[str, str]:
    return path, "\n".join(("---", *lines, "---", ""))


def reviews(documents, settings: Settings) -> list[Due]:
    return review_due(parse_documents(dict(documents), settings), settings, TODAY)


def due(*documents) -> list[Due]:
    return reviews(documents, SETTINGS)


class TestReviewDue:
    def test_given_a_review_inside_the_period_lists_nothing(self):
        assert due(document("a.md", "type: policy", "last_reviewed: 2026-01-05")) == []

    def test_given_a_review_exactly_one_period_ago_is_not_yet_due(self):
        assert due(document("a.md", "type: policy", "last_reviewed: 2025-06-15")) == []

    def test_given_a_review_older_than_the_period_lists_it_with_its_date(self):
        listed = due(document("a.md", "type: policy", "last_reviewed: 2025-06-14"))

        assert listed == [Due("a.md", date(2025, 6, 14))]

    def test_given_never_lists_it_with_no_date(self):
        assert due(document("a.md", "type: policy", "last_reviewed: never")) == [
            Due("a.md", None)
        ]

    def test_given_no_last_reviewed_lists_it_with_no_date(self):
        assert due(document("a.md", "type: policy")) == [Due("a.md", None)]

    def test_given_a_last_reviewed_that_is_not_a_date_lists_it_with_no_date(self):
        assert due(document("a.md", "type: policy", "last_reviewed: soon")) == [
            Due("a.md", None)
        ]

    def test_given_a_type_that_is_not_reviewed_never_lists_it(self):
        assert due(document("a.md", "type: plan", "last_reviewed: never")) == []

    def test_given_no_frontmatter_leaves_it_to_check(self):
        assert due(("a.md", "# A\n")) == []

    def test_lists_the_never_reviewed_first_then_the_oldest(self):
        listed = due(
            document("c.md", "type: policy", "last_reviewed: 2025-01-01"),
            document("b.md", "type: policy", "last_reviewed: never"),
            document("d.md", "type: policy", "last_reviewed: 2024-01-01"),
            document("a.md", "type: policy"),
        )

        assert [entry.path for entry in listed] == ["a.md", "b.md", "d.md", "c.md"]

    def test_given_a_reviewed_type_and_no_review_period_raises(self):
        settings = Settings(include=("**/*.md",), types=SETTINGS.types)
        documents = [document("a.md", "type: policy")]

        with pytest.raises(ValueError, match="review_after_days"):
            reviews(documents, settings)

    def test_given_no_reviewed_type_and_no_review_period_lists_nothing(self):
        settings = Settings(include=("**/*.md",), types={"plan": TypeRules()})

        assert reviews([document("a.md", "type: plan")], settings) == []

    def test_given_no_type_in_a_place_with_one_reviewed_type_lists_it(self):
        settings = Settings(
            include=("**/*.md",),
            review_after_days=365,
            places=(Place("policies/**", ("policy",)),),
            types=SETTINGS.types,
        )
        documents = [document("policies/leave.md", "last_reviewed: never")]

        assert reviews(documents, settings) == [Due("policies/leave.md", None)]
