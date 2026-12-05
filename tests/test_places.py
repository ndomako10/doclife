"""Checking a document's type and label against the place it lives in."""

from pathlib import Path

from doclife.checks import check_place
from doclife.frontmatter import parse_frontmatter
from doclife.settings import Label, Place, Settings

SETTINGS = Settings(
    label=Label(field="classification", values=("public", "internal")),
    places=(
        Place(path="docs/ADRs/**", types=("adr",)),
        Place(path="docs/**", types=("policy", "plan"), label="internal"),
        Place(path="*.md", types=("readme",), label="public"),
    ),
)


def check(path: str, *lines: str, settings: Settings = SETTINGS) -> list:
    text = "\n".join(("---", *lines, "---", "", "# A"))
    return check_place(Path(path), parse_frontmatter(text), settings)


def codes(diagnostics: list) -> list[str]:
    return [diagnostic.rule.code for diagnostic in diagnostics]


class TestPlaceTypes:
    def test_given_a_type_its_place_allows_reports_nothing(self):
        assert check("docs/leave.md", "type: policy") == []

    def test_given_a_document_in_no_place_reports_it_at_line_one(self):
        [diagnostic] = check("notes/leave.md", "type: policy")

        assert diagnostic.rule.code == "DL201"
        assert diagnostic.rule.name == "no-place"
        assert diagnostic.line == 1

    def test_given_a_type_its_place_does_not_allow_lists_the_allowed_ones(self):
        [diagnostic] = check("docs/leave.md", "", "type: adr")

        assert diagnostic.rule.code == "DL202"
        assert diagnostic.rule.name == "type-not-allowed"
        assert diagnostic.message == (
            "type 'adr' doesn't belong in docs/** (allowed: plan, policy)"
        )
        assert diagnostic.line == 3

    def test_given_two_places_match_the_first_one_written_wins(self):
        assert (
            check("docs/ADRs/ADR-001-a.md", "type: adr", "classification: public") == []
        )
        assert codes(check("docs/ADRs/ADR-001-a.md", "type: policy")) == [
            "DL202",
            "DL203",
        ]

    def test_given_no_type_leaves_it_to_the_fields_check(self):
        assert check("docs/leave.md", "title: Leave") == []

    def test_given_no_frontmatter_leaves_it_to_the_fields_check(self):
        assert check_place(Path("docs/leave.md"), None, SETTINGS) == []


class TestNoPlaces:
    def test_given_settings_with_no_places_checks_no_place(self):
        settings = Settings(label=None)

        assert check("anywhere/leave.md", "type: policy", settings=settings) == []

    def test_given_no_places_still_needs_each_document_to_set_its_label(self):
        settings = Settings(label=SETTINGS.label)

        assert codes(check("leave.md", "type: policy", settings=settings)) == ["DL203"]


class TestPlaceLabels:
    def test_given_a_place_with_no_label_needs_the_document_to_set_one(self):
        [diagnostic] = check("docs/ADRs/ADR-001-a.md", "type: adr")

        assert diagnostic.rule.code == "DL203"
        assert diagnostic.rule.name == "missing-label"
        assert (
            diagnostic.message == "'classification' missing (one of: public, internal)"
        )

    def test_given_a_label_value_the_settings_do_not_list_reports_it(self):
        [diagnostic] = check(
            "docs/ADRs/ADR-001-a.md", "type: adr", "classification: secret"
        )

        assert diagnostic.rule.code == "DL204"
        assert diagnostic.rule.name == "unknown-label"
        assert diagnostic.line == 3

    def test_given_a_label_on_a_document_whose_place_sets_it_reports_it(self):
        [diagnostic] = check(
            "docs/leave.md", "type: policy", "classification: internal"
        )

        assert diagnostic.rule.code == "DL205"
        assert diagnostic.rule.name == "label-set-by-place"
        assert diagnostic.message == (
            "'classification' is set by docs/** (internal); remove the field"
        )
        assert diagnostic.line == 3

    def test_given_settings_with_no_label_checks_no_label(self):
        settings = Settings(places=(Place(path="**", types=("adr",)),))

        assert check("a.md", "type: adr", "classification: x", settings=settings) == []


ASSETS = Settings(
    places=(
        Place(path="assets/servers/**", types=("asset",), fields={"kind": "server"}),
    ),
)


class TestPlaceFields:
    """A field whose value the place fixes (#54)."""

    def test_given_the_value_the_place_fixes_reports_nothing(self):
        found = check(
            "assets/servers/db1.md", "type: asset", "kind: server", settings=ASSETS
        )

        assert found == []

    def test_given_another_value_reports_it_at_the_fields_line(self):
        [diagnostic] = check(
            "assets/servers/db1.md", "type: asset", "kind: printer", settings=ASSETS
        )

        assert diagnostic.rule.code == "DL206"
        assert diagnostic.rule.name == "place-value-mismatch"
        assert diagnostic.message == (
            "kind is printer, but assets/servers/** sets server"
        )
        assert diagnostic.line == 3

    def test_given_no_such_field_leaves_it_to_the_required_fields(self):
        assert check("assets/servers/db1.md", "type: asset", settings=ASSETS) == []
