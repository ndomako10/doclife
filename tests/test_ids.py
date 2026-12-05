"""Checking a type's numbered documents as a set: ids, statuses and indexes.

The sample type is an ADR, but nothing here is about ADRs: any type with an
`id`, `statuses` or `index` in its settings gets these checks.
"""

from pathlib import Path

from doclife.check import parse_documents
from doclife.frontmatter import Document
from doclife.ids import check_ids, index_files, needs_every_document
from doclife.settings import Settings, TypeRules

FOLDER = "docs/ADRs/"
INDEX = "docs/ADRs/README.md"
TYPES = {
    "adr": TypeRules(
        id="ADR-NNN", statuses=("Proposed", "Accepted", "Superseded by"), index=INDEX
    ),
    "memo": TypeRules(statuses=("Draft", "Sent")),
    "plan": TypeRules(),
    "record": TypeRules(name="YYYY-MM-DD-*"),
}


def doc(
    name: str,
    *,
    type: str = "adr",
    status: str | None = "Accepted",
    title: str | None = None,
) -> tuple[str, str]:
    """A document at `FOLDER + name`; its H1 starts with the file's id."""
    heading = f"# {name[:7]}: Retry" if title is None else title
    status_line = "" if status is None else f"status: {status}\n"
    text = f"---\ntype: {type}\n{status_line}---\n\n{heading}\n\nText.\n"
    return FOLDER + name, text


def parsed(documents) -> dict[str, Document]:
    return parse_documents(dict(documents), Settings(types=TYPES))


def index_of(*names: str) -> dict[str, str]:
    return {INDEX: "# ADRs\n\n" + "".join(f"- [{n}]({n})\n" for n in names)}


def check(*documents: tuple[str, str], indexes: dict[str, str] | None = None):
    names = [path.removeprefix(FOLDER) for path, _ in documents]
    return check_ids(
        parsed(documents), TYPES, index_of(*names) if indexes is None else indexes
    )


def codes(diagnostics: list) -> list[str]:
    return [diagnostic.rule.code for diagnostic in diagnostics]


A = "ADR-001-retry.md"
B = "ADR-002-cache.md"


class TestAWellFormedSet:
    def test_given_named_numbered_and_indexed_documents_reports_nothing(self):
        assert check(doc(A), doc(B)) == []

    def test_given_a_type_with_none_of_the_settings_leaves_it_alone(self):
        plan = doc("anything.md", type="plan", status="Whatever", title="No id")

        assert check(plan) == []

    def test_given_a_document_with_no_frontmatter_leaves_it_to_check(self):
        assert check((FOLDER + A, "# ADR-001: Retry\n")) == []


class TestIds:
    def test_given_a_file_name_that_does_not_start_with_an_id_reports_it(self):
        name = "ADR-12-retry.md"

        [diagnostic] = check(doc(name, title="# ADR-12: Retry"))

        assert diagnostic.rule.code == "DL501"
        assert diagnostic.rule.name == "invalid-id"
        assert diagnostic.path == Path(FOLDER + name)
        assert diagnostic.message == "file name should start with an id like ADR-NNN"

    def test_given_a_file_name_that_is_only_the_id_accepts_it(self):
        assert check(doc("ADR-001.md")) == []

    def test_given_two_documents_with_one_id_reports_both(self):
        other = "ADR-001-cache.md"

        diagnostics = check(doc(A), doc(other))

        assert codes(diagnostics) == ["DL502", "DL502"]
        assert diagnostics[0].rule.name == "duplicate-id"
        assert {d.path for d in diagnostics} == {
            Path(FOLDER + A),
            Path(FOLDER + other),
        }
        assert diagnostics[0].message.startswith("ADR-001 is also the id of ")

    def test_given_an_h1_with_another_id_reports_it_at_the_h1(self):
        [diagnostic] = check(doc(A, title="# ADR-002: Retry"))

        assert diagnostic.rule.code == "DL503"
        assert diagnostic.rule.name == "title-id-mismatch"
        assert diagnostic.line == 6
        assert diagnostic.message == "H1 should start with ADR-001, the file's id"

    def test_given_no_h1_reports_it_at_line_one(self):
        [diagnostic] = check(doc(A, title="Retry, with no heading"))

        assert diagnostic.rule.code == "DL503"
        assert diagnostic.line == 1

    def test_given_another_type_shares_the_id_pattern_keeps_them_apart(self):
        types = {**TYPES, "note": TypeRules(id="ADR-NNN")}
        documents = parsed((doc(A), doc("ADR-001-note.md", type="note")))

        assert check_ids(documents, types, index_of(A)) == []


class TestStatuses:
    def test_given_a_status_that_is_not_allowed_reports_it_at_its_line(self):
        [diagnostic] = check(doc(A, status="Draft"))

        assert diagnostic.rule.code == "DL504"
        assert diagnostic.rule.name == "unknown-status"
        assert diagnostic.line == 3
        assert diagnostic.message == (
            "status 'Draft' should start with one of: Proposed, Accepted, Superseded by"
        )

    def test_given_a_status_that_starts_with_an_allowed_one_reports_nothing(self):
        assert check(doc(A, status="Accepted (2026-01-05)")) == []

    def test_given_a_type_with_statuses_and_no_id_checks_the_status(self):
        memo = doc("call.md", type="memo", status="Lost", title="# Call")

        assert codes(check(memo)) == ["DL504"]

    def test_given_no_status_leaves_it_to_the_fields_check(self):
        assert check(doc(A, status=None)) == []

    def test_given_a_status_naming_an_id_that_exists_reports_nothing(self):
        assert check(doc(A, status="Superseded by ADR-002"), doc(B)) == []

    def test_given_a_status_naming_an_id_that_does_not_exist_reports_it(self):
        [diagnostic] = check(doc(A, status="Superseded by ADR-009"))

        assert diagnostic.rule.code == "DL505"
        assert diagnostic.rule.name == "unknown-reference"
        assert diagnostic.line == 3
        assert diagnostic.message == "status names ADR-009, which no adr has"

    def test_given_an_entry_without_the_id_pattern_needs_no_id(self):
        assert check(doc(A, status="Superseded by a later one")) == []


REFERENCING = {
    **TYPES,
    "adr": TypeRules(
        id="ADR-NNN",
        statuses=("Proposed", "Accepted", "Superseded by ADR-NNN"),
        index=INDEX,
    ),
}


def check_referencing(*documents: tuple[str, str]):
    names = [path.removeprefix(FOLDER) for path, _ in documents]
    return check_ids(parsed(documents), REFERENCING, index_of(*names))


class TestRequiredReferences:
    """A status entry with the type's id pattern requires an id (#39, ADR-006)."""

    def test_given_a_status_naming_an_id_that_exists_reports_nothing(self):
        superseded = doc(A, status="Superseded by ADR-002")

        assert check_referencing(superseded, doc(B)) == []

    def test_given_text_after_the_id_reports_nothing(self):
        superseded = doc(A, status="Superseded by ADR-002 (2026-12-01)")

        assert check_referencing(superseded, doc(B)) == []

    def test_given_several_ids_that_exist_reports_nothing(self):
        superseded = doc(A, status="Superseded by ADR-002 and ADR-003")
        third = doc("ADR-003-queue.md")

        assert check_referencing(superseded, doc(B), third) == []

    def test_given_no_id_where_the_entry_needs_one_reports_it_at_its_line(self):
        [diagnostic] = check_referencing(doc(A, status="Superseded by a later one"))

        assert diagnostic.rule.code == "DL508"
        assert diagnostic.rule.name == "missing-reference"
        assert diagnostic.path == Path(FOLDER + A)
        assert diagnostic.line == 3
        assert diagnostic.message == (
            "status 'Superseded by a later one' should name an id:"
            " Superseded by ADR-NNN"
        )

    def test_given_an_id_of_the_wrong_form_reports_it_as_missing(self):
        superseded = doc(A, status="Superseded by ADR-2")

        assert codes(check_referencing(superseded, doc(B))) == ["DL508"]

    def test_given_an_id_that_does_not_exist_reports_only_that(self):
        superseded = doc(A, status="Superseded by ADR-009")

        assert codes(check_referencing(superseded)) == ["DL505"]

    def test_given_a_status_with_none_of_the_forms_reports_only_unknown_status(
        self,
    ):
        assert codes(check_referencing(doc(A, status="Draft"))) == ["DL504"]

    def test_given_another_entry_allows_the_status_reports_nothing(self):
        types = {
            **REFERENCING,
            "adr": TypeRules(
                id="ADR-NNN", statuses=("Superseded", "Superseded by ADR-NNN")
            ),
        }
        documents = parsed((doc(A, status="Superseded by a later one"),))

        assert check_ids(documents, types, index_of(A)) == []


class TestIndexes:
    def test_given_a_document_missing_from_its_index_reports_it(self):
        [diagnostic] = check(doc(A), doc(B), indexes=index_of(A))

        assert diagnostic.rule.code == "DL506"
        assert diagnostic.rule.name == "not-in-index"
        assert diagnostic.path == Path(FOLDER + B)
        assert diagnostic.message == f"not listed in {INDEX}"

    def test_given_the_name_only_inside_a_longer_one_reports_it(self):
        indexes = {INDEX: f"- old-{A}\n- {A}x\n"}

        assert codes(check(doc(A), indexes=indexes)) == ["DL506"]

    def test_given_the_name_in_a_relative_link_finds_it(self):
        indexes = {INDEX: f"- [Retry](./{A}#decision)\n"}

        assert check(doc(A), indexes=indexes) == []

    def test_given_no_index_file_reports_every_document(self):
        assert codes(check(doc(A), doc(B), indexes={})) == ["DL506", "DL506"]

    def test_given_a_type_with_no_index_skips_the_index_check(self):
        types = {"adr": TypeRules(id="ADR-NNN")}

        assert check_ids(parsed([doc(A)]), types, {}) == []


class TestWhatTheChecksRead:
    def test_lists_each_index_file_once(self):
        types = {
            "adr": TypeRules(id="ADR-NNN", index=INDEX),
            "rfc": TypeRules(id="RFC-NNNN", index=INDEX),
            "plan": TypeRules(),
        }

        assert index_files(types) == {INDEX}

    def test_given_a_type_with_an_id_needs_every_document(self):
        assert needs_every_document(TYPES) is True

    def test_given_only_statuses_checks_each_document_alone(self):
        assert needs_every_document({"memo": TypeRules(statuses=("Sent",))}) is False


class TestNames:
    """A type's `name` pattern for its file names (#25, ADR-005)."""

    def test_given_a_file_name_of_the_types_form_reports_nothing(self):
        types = {**TYPES, "adr": TypeRules(id="ADR-NNN", name="ADR-NNN-*")}
        documents = parsed((doc(A), doc(B)))

        assert check_ids(documents, types, index_of(A, B)) == []

    def test_given_a_title_part_that_is_not_a_slug_reports_it(self):
        types = {**TYPES, "adr": TypeRules(id="ADR-NNN", name="ADR-NNN-*")}
        name = "ADR-001-Retry Policy.md"

        [diagnostic] = check_ids(parsed((doc(name),)), types, {})

        assert diagnostic.rule.code == "DL507"
        assert diagnostic.rule.name == "invalid-name"
        assert diagnostic.path == Path(FOLDER + name)
        assert diagnostic.message == (
            "file name should be like ADR-NNN-*, the title part in lowercase"
            " words joined by -"
        )

    def test_given_a_type_with_only_a_name_checks_it(self):
        record = doc("2026-02-30-outage.md", type="record", status=None)

        [diagnostic] = check(record)

        assert diagnostic.rule.code == "DL507"

    def test_given_a_dated_name_of_the_types_form_reports_nothing(self):
        assert check(doc("2026-03-02-outage.md", type="record", status=None)) == []

    def test_given_a_fixed_name_leaves_out_the_title_part_from_the_message(self):
        types = {"faq": TypeRules(name="faq")}

        [diagnostic] = check_ids(parsed((doc("help.md", type="faq"),)), types, {})

        assert diagnostic.message == "file name should be like faq"

    def test_given_a_file_with_no_valid_id_reports_only_the_id(self):
        types = {**TYPES, "adr": TypeRules(id="ADR-NNN", name="ADR-NNN-*")}

        diagnostics = check_ids(parsed((doc("Retry.md"),)), types, {})

        assert codes(diagnostics) == ["DL501"]

    def test_given_a_type_with_only_a_name_checks_each_document_alone(self):
        assert not needs_every_document({"record": TypeRules(name="YYYY-MM-DD-*")})
