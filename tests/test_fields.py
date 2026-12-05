"""Checking a document's fields against its type's rules."""

from pathlib import Path

from doclife.checks import check_fields, document_type
from doclife.frontmatter import parse_frontmatter
from doclife.settings import Settings, StatusRules, TypeRules

PATH = Path("docs/a.md")
TYPES = {
    "policy": TypeRules(review=True),
    "adr": TypeRules(required=("date", "status")),
    "guide": TypeRules(
        review=True,
        statuses=("Draft", "Active"),
        status={"Draft": StatusRules(review=False)},
    ),
    "plan": TypeRules(
        statuses=("Draft", "Active"), status={"Active": StatusRules(review=True)}
    ),
}


def check(*lines: str) -> list:
    """Check a document whose frontmatter holds these lines."""
    text = "\n".join(("---", *lines, "---", "", "# A"))
    fields = parse_frontmatter(text)
    return check_fields(
        PATH, fields, document_type(PATH.as_posix(), fields, Settings()), TYPES
    )


def codes(diagnostics: list) -> list[str]:
    return [diagnostic.rule.code for diagnostic in diagnostics]


class TestCheckFields:
    def test_given_a_document_with_every_field_its_type_needs_reports_nothing(self):
        assert check("type: adr", "date: 2026-01-05", "status: Accepted") == []

    def test_given_no_frontmatter_reports_it_at_line_one_and_nothing_else(self):
        [diagnostic] = check_fields(PATH, parse_frontmatter("# A\n"), None, TYPES)

        assert diagnostic.rule.code == "DL101"
        assert diagnostic.rule.name == "no-frontmatter"
        assert (diagnostic.path, diagnostic.line, diagnostic.column) == (PATH, 1, 1)

    def test_given_no_type_reports_it(self):
        assert codes(check("title: Leave")) == ["DL103"]

    def test_given_an_empty_type_reports_it_as_missing(self):
        assert codes(check("type:")) == ["DL103"]

    def test_given_a_type_with_no_rules_needs_only_the_type(self):
        assert check("type: plan") == []

    def test_given_a_required_field_is_missing_names_it_and_the_type(self):
        [diagnostic] = check("type: adr", "date: 2026-01-05")

        assert diagnostic.rule.code == "DL102"
        assert diagnostic.rule.name == "missing-field"
        assert diagnostic.message == "'status' missing (required for type adr)"
        assert diagnostic.line == 1

    def test_given_several_required_fields_are_missing_reports_each_in_order(self):
        messages = [d.message for d in check("type: adr")]

        assert messages == [
            "'date' missing (required for type adr)",
            "'status' missing (required for type adr)",
        ]

    def test_given_a_required_field_left_empty_reports_it_at_its_line(self):
        [diagnostic] = check("type: adr", "date:", "status: Accepted")

        assert diagnostic.rule.code == "DL102"
        assert diagnostic.line == 3

    def test_given_a_type_that_needs_review_without_last_reviewed_reports_it(self):
        [diagnostic] = check("type: policy")

        assert diagnostic.rule.code == "DL401"
        assert diagnostic.rule.name == "missing-last-reviewed"

    def test_given_a_type_that_needs_review_with_last_reviewed_accepts_it(self):
        assert check("type: policy", "last_reviewed: never") == []

    def test_given_a_status_that_is_not_reviewed_does_not_need_last_reviewed(self):
        assert check("type: guide", "status: Draft") == []

    def test_given_a_status_that_matches_no_entry_does_not_need_last_reviewed(self):
        assert check("type: guide", "status: Withdrawn") == []

    def test_given_a_reviewed_status_of_a_type_not_reviewed_needs_last_reviewed(
        self,
    ):
        assert codes(check("type: plan", "status: Active")) == ["DL401"]
        assert check("type: plan", "status: Draft") == []
