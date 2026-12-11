"""Adding the date fields a document is missing (#44, ADR-002)."""

from datetime import date

from doclife.backfill import backfill_text, fields_to_add
from doclife.check import parse_documents
from doclife.frontmatter import CREATED, MODIFIED, REVIEWED
from doclife.settings import Settings, StatusRules, TypeRules

CREATED_ON = date(2026, 3, 1)
MODIFIED_ON = date(2026, 4, 1)
SETTINGS = Settings(
    include=("**/*.md",),
    review_after_days=365,
    types={
        "policy": TypeRules(
            review=True,
            statuses=("Draft", "Active"),
            status={"Draft": StatusRules(review=False)},
        ),
        "plan": TypeRules(),
    },
)


def to_add(*lines: str, created: date | None = CREATED_ON) -> dict[str, str] | None:
    text = "\n".join(("---", *lines, "---", "# A", ""))
    document = parse_documents({"a.md": text}, SETTINGS)["a.md"]
    return fields_to_add(document, SETTINGS, created, MODIFIED_ON)


class TestFieldsToAdd:
    def test_given_no_dates_adds_both_from_the_dates_given(self):
        assert to_add("type: plan") == {
            CREATED: "2026-03-01",
            MODIFIED: "2026-04-01",
        }

    def test_given_date_created_keeps_it_and_adds_only_date_modified(self):
        assert to_add("type: plan", "date_created: 2025-01-05") == {
            MODIFIED: "2026-04-01"
        }

    def test_given_both_dates_adds_nothing(self):
        assert (
            to_add(
                "type: plan", "date_created: 2025-01-05", "date_modified: 2025-02-05"
            )
            == {}
        )

    def test_given_a_missing_date_no_one_can_know_returns_none(self):
        assert to_add("type: plan", created=None) is None

    def test_given_an_unknown_date_for_a_field_it_has_still_adds_the_rest(self):
        assert to_add("type: plan", "date_created: 2025-01-05", created=None) == {
            MODIFIED: "2026-04-01"
        }

    def test_given_a_date_written_as_a_list_leaves_it_to_check(self):
        lines = (
            "type: plan",
            "date_created: [2026-01-01]",
            "date_modified: 2026-01-02",
        )

        assert to_add(*lines) == {}

    def test_given_a_date_that_is_not_a_date_leaves_it_to_check(self):
        assert (
            to_add("type: plan", "date_created: soon", "date_modified: 2025-02-05")
            == {}
        )

    def test_given_an_empty_date_created_adds_it(self):
        assert to_add("type: plan", "date_created:", "date_modified: 2025-02-05") == {
            CREATED: "2026-03-01"
        }

    def test_given_a_reviewed_document_with_no_last_reviewed_adds_never(self):
        assert to_add("type: policy", "status: Active")[REVIEWED] == "never"

    def test_given_a_reviewed_document_with_last_reviewed_keeps_it(self):
        assert REVIEWED not in to_add(
            "type: policy", "status: Active", "last_reviewed: 2026-02-01"
        )

    def test_given_a_status_that_is_not_reviewed_adds_no_last_reviewed(self):
        assert REVIEWED not in to_add("type: policy", "status: Draft")

    def test_given_a_type_that_is_not_reviewed_adds_no_last_reviewed(self):
        assert REVIEWED not in to_add("type: plan")

    def test_given_no_type_adds_no_last_reviewed(self):
        assert REVIEWED not in to_add("title: A")


DATES = {CREATED: "2026-03-01", MODIFIED: "2026-04-01"}


class TestBackfillText:
    def test_given_no_dates_inserts_them_in_order_before_the_closing_line(self):
        text = "---\ntype: plan\n---\n# A\n"

        assert backfill_text(text, DATES) == (
            "---\ntype: plan\ndate_created: 2026-03-01\ndate_modified: 2026-04-01\n"
            "---\n# A\n"
        )

    def test_given_date_modified_inserts_date_created_before_it(self):
        text = "---\ntype: plan\ndate_modified: 2026-04-01\ntags: [a]\n---\n"

        assert backfill_text(text, {CREATED: "2026-03-01"}) == (
            "---\ntype: plan\ndate_created: 2026-03-01\ndate_modified: 2026-04-01\n"
            "tags: [a]\n---\n"
        )

    def test_given_last_reviewed_to_add_inserts_it_after_date_modified(self):
        text = "---\ntype: policy\nstatus: Active\n---\n"

        assert backfill_text(text, {**DATES, REVIEWED: "never"}) == (
            "---\ntype: policy\nstatus: Active\ndate_created: 2026-03-01\n"
            "date_modified: 2026-04-01\nlast_reviewed: never\n---\n"
        )

    def test_given_an_empty_field_sets_it_in_place(self):
        text = "---\ndate_created:\ntype: plan\n---\n"

        assert backfill_text(text, {CREATED: "2026-03-01"}) == (
            "---\ndate_created: 2026-03-01\ntype: plan\n---\n"
        )

    def test_given_no_frontmatter_adds_a_block_at_the_top(self):
        assert backfill_text("# A\n\nText.\n", DATES) == (
            "---\ndate_created: 2026-03-01\ndate_modified: 2026-04-01\n---\n"
            "# A\n\nText.\n"
        )

    def test_given_no_frontmatter_and_windows_line_endings_uses_them(self):
        assert backfill_text("# A\r\n", DATES) == (
            "---\r\ndate_created: 2026-03-01\r\ndate_modified: 2026-04-01\r\n"
            "---\r\n# A\r\n"
        )

    def test_given_windows_line_endings_inserts_with_them(self):
        text = "---\r\ntype: plan\r\n---\r\n"

        assert backfill_text(text, {CREATED: "2026-03-01"}) == (
            "---\r\ntype: plan\r\ndate_created: 2026-03-01\r\n---\r\n"
        )

    def test_given_nothing_to_add_returns_none(self):
        assert backfill_text("---\ntype: plan\n---\n", {}) is None

    def test_given_a_frontmatter_block_with_no_closing_line_leaves_it_to_check(self):
        assert backfill_text("---\ntype: plan\n# A\n", DATES) is None
