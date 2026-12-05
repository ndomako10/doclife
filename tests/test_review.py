"""Which documents are reviewed, and which are due for review."""

from datetime import date

import pytest

from doclife.check import parse_documents
from doclife.frontmatter import Document
from doclife.review import NEVER, OVERDUE, Due, becomes_reviewed, review_due
from doclife.settings import Place, Settings, StatusRules, TypeRules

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


class TestDueReason:
    """Why a document is listed, for tools reading review-due (#32)."""

    def test_given_no_review_date_is_never(self):
        assert Due("a.md", None).reason == NEVER == "never"

    def test_given_a_review_date_is_overdue(self):
        assert Due("a.md", date(2025, 3, 2)).reason == OVERDUE == "overdue"

    def test_given_a_review_date_counts_the_days_since_it(self):
        assert Due("a.md", date(2025, 3, 2)).days(TODAY) == 470

    def test_given_no_review_date_has_no_days(self):
        assert Due("a.md", None).days(TODAY) is None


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


NOT_REVIEWED = StatusRules(review=False)
REVIEWED = StatusRules(review=True)
POLICY = TypeRules(
    review=True,
    statuses=("Draft", "Active", "Retired*", "Superseded by ADR-NNN*"),
    status={"Draft": NOT_REVIEWED, "Retired*": NOT_REVIEWED},
    id="ADR-NNN",
)


class TestReviewed:
    """One answer to "is this document reviewed?" (#49, ADR-010)."""

    def test_given_a_status_with_no_table_takes_the_types_review(self):
        assert POLICY.reviewed("Active") is True

    def test_given_a_status_whose_table_says_not_reviewed_says_no(self):
        assert POLICY.reviewed("Draft") is False

    def test_given_a_status_matching_an_entry_with_a_star_uses_its_table(self):
        assert POLICY.reviewed("Retired: use the new policy") is False

    def test_given_a_status_table_that_reviews_overrides_a_type_that_does_not(self):
        rules = TypeRules(statuses=("Draft", "Active"), status={"Active": REVIEWED})

        assert rules.reviewed("Active") is True
        assert rules.reviewed("Draft") is False

    def test_given_two_matching_entries_uses_the_table_of_the_longer(self):
        rules = TypeRules(
            review=True,
            statuses=("Superseded*", "Superseded by ADR-NNN*"),
            status={"Superseded by ADR-NNN*": NOT_REVIEWED},
            id="ADR-NNN",
        )

        assert rules.reviewed("Superseded by ADR-007") is False
        assert rules.reviewed("Superseded, see the wiki") is True

    @pytest.mark.parametrize("status", [None, ""])
    def test_given_no_status_takes_the_types_review(self, status):
        assert POLICY.reviewed(status) is True
        assert TypeRules(statuses=("Draft",)).reviewed(status) is False

    def test_given_a_status_that_matches_no_entry_cannot_tell(self):
        assert POLICY.reviewed("Withdrawn") is None

    def test_given_a_type_with_no_statuses_any_status_takes_the_types_review(self):
        assert TypeRules(review=True).reviewed("Withdrawn") is True


PER_STATUS = Settings(
    include=("**/*.md",),
    review_after_days=365,
    types={"policy": POLICY, "runbook": TypeRules(review=True, review_after_days=90)},
)


class TestReviewDueByStatus:
    """review-due follows the status and the type's own period (#49)."""

    def test_given_a_status_that_is_not_reviewed_never_lists_it(self):
        documents = [document("a.md", "type: policy", "status: Draft")]

        assert reviews(documents, PER_STATUS) == []

    def test_given_a_status_that_matches_no_entry_leaves_it_to_check(self):
        documents = [document("a.md", "type: policy", "status: Withdrawn")]

        assert reviews(documents, PER_STATUS) == []

    def test_given_a_reviewed_status_lists_it_when_due(self):
        documents = [document("a.md", "type: policy", "status: Active")]

        assert reviews(documents, PER_STATUS) == [Due("a.md", None)]

    def test_given_a_types_own_period_uses_it_over_the_repos(self):
        documents = [
            document("a.md", "type: runbook", "last_reviewed: 2026-03-16"),
            document("b.md", "type: runbook", "last_reviewed: 2026-03-17"),
        ]

        assert reviews(documents, PER_STATUS) == [Due("a.md", date(2026, 3, 16))]

    def test_given_only_a_status_is_reviewed_lists_it_when_due(self):
        rules = TypeRules(statuses=("Draft", "Active"), status={"Active": REVIEWED})
        settings = Settings(
            include=("**/*.md",), review_after_days=365, types={"policy": rules}
        )
        documents = [
            document("a.md", "type: policy", "status: Active"),
            document("b.md", "type: policy", "status: Draft"),
        ]

        assert reviews(documents, settings) == [Due("a.md", None)]


def parsed(*lines: str) -> Document:
    [found] = parse_documents(dict([document("a.md", *lines)]), PER_STATUS).values()
    return found


def becomes(before: Document | None, after: Document) -> bool:
    return becomes_reviewed(before, after, PER_STATUS)


class TestBecomesReviewed:
    """Moving a document into a reviewed status is a review (#49, ADR-010)."""

    def test_given_a_move_from_a_status_not_reviewed_to_one_that_is_says_yes(self):
        before = parsed("type: policy", "status: Draft")

        assert becomes(before, parsed("type: policy", "status: Active"))

    def test_given_a_new_reviewed_document_with_no_last_reviewed_says_yes(self):
        assert becomes(None, parsed("type: policy", "status: Active"))

    def test_given_a_new_reviewed_document_with_last_reviewed_says_no(self):
        after = parsed("type: policy", "status: Active", "last_reviewed: never")

        assert not becomes(None, after)

    def test_given_a_new_document_that_is_not_reviewed_says_no(self):
        assert not becomes(None, parsed("type: policy", "status: Draft"))

    def test_given_a_move_between_two_reviewed_statuses_says_no(self):
        before = parsed("type: policy", "status: Active")

        assert not becomes(
            before, parsed("type: policy", "status: Superseded by ADR-007")
        )

    def test_given_an_edit_to_a_reviewed_document_says_no(self):
        before = parsed("type: policy", "status: Active", "owner: sam")

        assert not becomes(
            before, parsed("type: policy", "status: Active", "owner: jo")
        )

    def test_given_a_move_into_a_status_that_is_not_reviewed_says_no(self):
        before = parsed("type: policy", "status: Active")

        assert not becomes(before, parsed("type: policy", "status: Draft"))

    def test_given_a_move_into_a_status_matching_no_entry_says_no(self):
        before = parsed("type: policy", "status: Draft")

        assert not becomes(before, parsed("type: policy", "status: Withdrawn"))

    def test_given_an_old_status_matching_no_entry_cannot_tell_and_says_no(self):
        before = parsed("type: policy", "status: Proposal")

        assert not becomes(before, parsed("type: policy", "status: Active"))

    @pytest.mark.parametrize("old_type", ["type: guide", "owner: sam"])
    def test_given_an_old_type_doclife_does_not_know_says_no(self, old_type):
        before = parsed(old_type, "status: Draft")

        assert not becomes(before, parsed("type: policy", "status: Active"))

    def test_given_the_same_change_sets_last_reviewed_keeps_the_persons_value(
        self,
    ):
        before = parsed("type: policy", "status: Draft", "last_reviewed: never")
        after = parsed("type: policy", "status: Active", "last_reviewed: 2026-06-01")

        assert not becomes(before, after)

    def test_given_last_reviewed_unchanged_by_the_move_says_yes(self):
        before = parsed("type: policy", "status: Draft", "last_reviewed: never")
        after = parsed("type: policy", "status: Active", "last_reviewed: never")

        assert becomes(before, after)
