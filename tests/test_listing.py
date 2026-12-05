"""What doclife resolves about each document, for other tools (#23, ADR-007)."""

import pytest

from doclife.check import parse_documents
from doclife.listing import Entry, list_documents
from doclife.settings import Label, Place, Settings, StatusRules, TypeRules

LABEL = Label("classification", ("public", "internal"))
SETTINGS = Settings(
    include=("**/*.md",),
    label=LABEL,
    places=(
        Place("docs/ADRs/**", ("adr",), "public"),
        Place("docs/runbooks/**", ("runbook",)),
        Place("**", ("plan", "runbook", "policy")),
    ),
    types={
        "adr": TypeRules(id="ADR-NNN"),
        "runbook": TypeRules(),
        "plan": TypeRules(),
        "policy": TypeRules(
            review=True,
            review_after_days=90,
            statuses=("Draft", "Active"),
            status={"Draft": StatusRules(review=False)},
        ),
    },
)


def listed(texts: dict[str, str], settings: Settings = SETTINGS) -> list[Entry]:
    return list_documents(parse_documents(texts, settings), settings)


def frontmatter(*lines: str) -> str:
    return "---\n" + "".join(f"{line}\n" for line in lines) + "---\n# Title\n"


class TestListDocuments:
    def test_given_a_document_lists_its_type_label_and_id(self):
        texts = {"docs/ADRs/ADR-001-retry.md": frontmatter("type: adr")}

        assert listed(texts) == [
            Entry("docs/ADRs/ADR-001-retry.md", "adr", "public", "ADR-001", None, False)
        ]

    def test_given_a_place_with_one_type_lists_the_type_it_supplies(self):
        texts = {"docs/runbooks/restore.md": frontmatter("classification: internal")}

        assert listed(texts) == [
            Entry("docs/runbooks/restore.md", "runbook", "internal", None, None, False)
        ]

    def test_given_a_place_that_sets_no_label_lists_the_documents_own(self):
        texts = {"plan.md": frontmatter("type: plan", "classification: public")}

        assert listed(texts)[0].label == "public"

    def test_given_a_place_that_sets_the_label_lists_the_places_over_the_field(
        self,
    ):
        text = frontmatter("type: adr", "classification: internal")

        assert listed({"docs/ADRs/ADR-001-retry.md": text})[0].label == "public"

    def test_given_a_label_that_is_not_one_of_the_values_lists_it_as_written(self):
        texts = {"plan.md": frontmatter("type: plan", "classification: secret")}

        assert listed(texts)[0].label == "secret"

    def test_given_no_label_table_lists_no_label(self):
        settings = Settings(include=("**/*.md",), types={"plan": TypeRules()})
        texts = {"plan.md": frontmatter("type: plan", "classification: public")}

        assert listed(texts, settings)[0].label is None

    def test_given_a_type_without_an_id_lists_no_id(self):
        texts = {"ADR-001-plan.md": frontmatter("type: plan")}

        assert listed(texts)[0].id is None

    def test_given_a_file_name_without_a_valid_id_lists_no_id(self):
        texts = {"docs/ADRs/retry.md": frontmatter("type: adr")}

        assert listed(texts)[0].id is None

    def test_given_a_document_with_no_frontmatter_lists_what_its_place_supplies(
        self,
    ):
        texts = {"docs/ADRs/ADR-001-retry.md": "# ADR-001: Retry\n", "a.md": "# A\n"}

        assert listed(texts) == [
            Entry("a.md", None, None, None, None, None),
            Entry(
                "docs/ADRs/ADR-001-retry.md", "adr", "public", "ADR-001", None, False
            ),
        ]

    def test_given_an_empty_type_or_label_lists_them_as_not_set(self):
        texts = {"plan.md": frontmatter("type:", "classification:")}

        assert listed(texts) == [Entry("plan.md", None, None, None, None, None)]

    def test_lists_the_documents_by_path(self):
        texts = {"b.md": frontmatter("type: plan"), "a.md": frontmatter("type: plan")}

        assert [entry.path for entry in listed(texts)] == ["a.md", "b.md"]


class TestStatusAndReview:
    """Each document's status, and whether it's reviewed (#49, ADR-010)."""

    @pytest.mark.parametrize(
        ("status", "reviewed"),
        [("Active", True), ("Draft", False), ("Withdrawn", None)],
    )
    def test_given_a_status_lists_it_and_whether_it_is_reviewed(self, status, reviewed):
        texts = {"leave.md": frontmatter("type: policy", f"status: {status}")}

        [entry] = listed(texts)

        assert (entry.status, entry.reviewed) == (status, reviewed)

    def test_given_no_status_lists_none_and_the_types_review(self):
        [entry] = listed({"leave.md": frontmatter("type: policy")})

        assert (entry.status, entry.reviewed) == (None, True)

    def test_given_no_type_lists_the_status_and_cannot_tell(self):
        [entry] = listed({"a.md": frontmatter("status: Active")})

        assert (entry.status, entry.reviewed) == ("Active", None)
