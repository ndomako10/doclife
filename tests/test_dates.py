"""Checking a document's dates."""

from datetime import date
from pathlib import Path

from doclife.checks import check_dates, document_type
from doclife.frontmatter import parse_frontmatter
from doclife.settings import Settings, TypeRules

PATH = Path("docs/a.md")
TODAY = date(2026, 6, 15)
TYPES = {"adr": TypeRules(dates=("date",))}
CREATED = "date_created: 2026-01-05"
MODIFIED = "date_modified: 2026-03-02"


def check(*lines: str, committed: date | None = None) -> list:
    text = "\n".join(("---", *lines, "---", "", "# A"))
    fields = parse_frontmatter(text)
    return check_dates(
        PATH,
        fields,
        document_type(PATH.as_posix(), fields, Settings()),
        TYPES,
        TODAY,
        committed,
    )


def codes(diagnostics: list) -> list[str]:
    return [diagnostic.rule.code for diagnostic in diagnostics]


class TestCreatedAndModified:
    def test_given_both_dates_in_order_reports_nothing(self):
        assert check("type: plan", CREATED, MODIFIED) == []

    def test_given_no_frontmatter_leaves_it_to_the_fields_check(self):
        assert check_dates(PATH, None, None, TYPES, TODAY, None) == []

    def test_given_a_missing_date_names_it_at_line_one(self):
        [diagnostic] = check("type: plan", CREATED)

        assert diagnostic.rule.code == "DL301"
        assert diagnostic.rule.name == "missing-date"
        assert diagnostic.message == "'date_modified' missing"
        assert diagnostic.line == 1

    def test_given_an_empty_date_reports_it_as_missing_at_its_line(self):
        [diagnostic] = check("type: plan", "date_created:", MODIFIED)

        assert diagnostic.rule.code == "DL301"
        assert diagnostic.line == 3

    def test_given_a_date_not_written_yyyy_mm_dd_reports_it_at_its_line(self):
        [diagnostic] = check("type: plan", CREATED, "date_modified: 3/2/2026")

        assert diagnostic.rule.code == "DL302"
        assert diagnostic.rule.name == "invalid-date"
        assert diagnostic.message == "date_modified '3/2/2026' is not YYYY-MM-DD"
        assert diagnostic.line == 4

    def test_given_a_day_that_does_not_exist_reports_it(self):
        assert codes(check("type: plan", "date_created: 2026-02-30", MODIFIED)) == [
            "DL302"
        ]

    def test_given_created_after_modified_reports_it_at_the_created_line(self):
        [diagnostic] = check(
            "type: plan", "date_created: 2026-04-01", "date_modified: 2026-03-02"
        )

        assert diagnostic.rule.code == "DL303"
        assert diagnostic.rule.name == "created-after-modified"
        assert diagnostic.message == (
            "date_created 2026-04-01 is after date_modified 2026-03-02"
        )
        assert diagnostic.line == 3


class TestModifiedAgainstTheLastCommit:
    def test_given_a_commit_after_date_modified_reports_the_stale_date(self):
        [diagnostic] = check(
            "type: plan", CREATED, MODIFIED, committed=date(2026, 3, 9)
        )

        assert diagnostic.rule.code == "DL304"
        assert diagnostic.rule.name == "modified-before-commit"
        assert diagnostic.message == (
            "date_modified 2026-03-02 is older than the last commit (2026-03-09);"
            " run doclife stamp"
        )
        assert diagnostic.line == 4

    def test_given_a_commit_on_the_same_day_accepts_it(self):
        assert check("type: plan", CREATED, MODIFIED, committed=date(2026, 3, 2)) == []

    def test_given_an_uncommitted_file_skips_the_comparison(self):
        assert check("type: plan", CREATED, MODIFIED, committed=None) == []


class TestDatesDeclaredByType:
    def test_given_a_declared_date_field_that_is_not_a_date_reports_it(self):
        [diagnostic] = check("type: adr", CREATED, MODIFIED, "date: soon")

        assert diagnostic.rule.code == "DL302"
        assert diagnostic.message == "date 'soon' is not YYYY-MM-DD"
        assert diagnostic.line == 5

    def test_given_a_declared_date_field_that_is_absent_leaves_it_to_required(self):
        assert check("type: adr", CREATED, MODIFIED) == []

    def test_given_a_type_that_does_not_declare_the_field_does_not_check_it(self):
        assert check("type: plan", CREATED, MODIFIED, "date: soon") == []


class TestLastReviewed:
    def test_given_never_accepts_it(self):
        assert check("type: plan", CREATED, MODIFIED, "last_reviewed: never") == []

    def test_given_a_past_date_accepts_it(self):
        assert check("type: plan", CREATED, MODIFIED, "last_reviewed: 2026-06-01") == []

    def test_given_neither_a_date_nor_never_reports_it(self):
        [diagnostic] = check("type: plan", CREATED, MODIFIED, "last_reviewed: soon")

        assert diagnostic.rule.code == "DL402"
        assert diagnostic.rule.name == "invalid-last-reviewed"
        assert diagnostic.message == "last_reviewed 'soon' is not YYYY-MM-DD or never"
        assert diagnostic.line == 5

    def test_given_a_date_after_today_reports_it(self):
        [diagnostic] = check(
            "type: plan", CREATED, MODIFIED, "last_reviewed: 2026-06-16"
        )

        assert diagnostic.rule.code == "DL403"
        assert diagnostic.rule.name == "reviewed-in-future"
        assert diagnostic.message == "last_reviewed 2026-06-16 is after today"
