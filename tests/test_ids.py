"""Checking a type's numbered documents as a set: ids, statuses and indexes.

The sample type is an ADR, but nothing here is about ADRs: any type with an
`id`, `statuses` or `index` in its settings gets these checks.
"""

from pathlib import Path

import pytest

from doclife.check import parse_documents
from doclife.frontmatter import Document
from doclife.ids import (
    check_ids,
    index_files,
    needs_every_document,
    path_id,
    reads_folder_indexes,
)
from doclife.rules import Fix
from doclife.settings import Body, Settings, TypeRules

FOLDER = "docs/ADRs/"
INDEX = "docs/ADRs/README.md"
TYPES = {
    "adr": TypeRules(
        id="ADR-NNN",
        statuses=("Proposed", "Accepted", "Superseded by*"),
        index=INDEX,
        body=Body(title="ADR-NNN: *"),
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
        assert diagnostic.message == "H1 names ADR-002, not ADR-001, the file's id"

    def test_given_no_h1_reports_the_form_at_line_one(self):
        [diagnostic] = check(doc(A, title="Retry, with no heading"))

        assert diagnostic.rule.code == "DL509"
        assert diagnostic.line == 1
        assert diagnostic.message == "no H1; it should be like ADR-NNN: *"

    def test_given_another_type_shares_the_id_pattern_keeps_them_apart(self):
        types = {**TYPES, "note": TypeRules(id="ADR-NNN")}
        documents = parsed((doc(A), doc("ADR-001-note.md", type="note")))

        assert check_ids(documents, types, index_of(A)) == []


def titled(title: str | None, id: str | None = "KB-NNNN") -> dict[str, TypeRules]:
    """One type, kb, with this H1 pattern; None: no body table."""
    return {"kb": TypeRules(id=id, body=Body(title=title))}


def h1_check(heading: str, types: dict[str, TypeRules], name: str = "KB-0012-x.md"):
    """The id checks on one kb document whose H1 line is `heading`."""
    text = f"---\ntype: kb\n---\n\n{heading}\n\nText.\n"
    return check_ids(parsed([(FOLDER + name, text)]), types, {})


class TestTitles:
    """A type's H1, declared in its body table (ADR-009)."""

    def test_given_a_type_with_no_body_table_doesnt_read_the_h1(self):
        assert h1_check("# Docker basics", titled(None)) == []

    @pytest.mark.parametrize(
        "heading", ["# Docker basics", "# KB-0012: Docker basics", "# KB-0012"]
    )
    def test_given_any_title_accepts_an_h1_with_or_without_the_files_id(self, heading):
        assert h1_check(heading, titled("*")) == []

    def test_given_any_title_reports_an_h1_naming_another_id(self):
        [diagnostic] = h1_check("# KB-0013: Docker basics", titled("*"))

        assert diagnostic.rule.code == "DL503"
        assert diagnostic.line == 5
        assert diagnostic.message == "H1 names KB-0013, not KB-0012, the file's id"

    def test_given_a_title_requiring_the_id_reports_only_the_missing_id(self):
        [diagnostic] = h1_check("# Docker basics", titled("KB-NNNN: *"))

        assert diagnostic.rule.code == "DL503"
        assert diagnostic.message == "H1 should start with KB-0012, the file's id"

    def test_given_the_id_but_not_the_rest_of_the_form_reports_the_form(self):
        [diagnostic] = h1_check("# KB-0012 Docker basics", titled("KB-NNNN: *"))

        assert diagnostic.rule.code == "DL509"
        assert diagnostic.rule.name == "title-mismatch"
        assert diagnostic.line == 5
        assert diagnostic.message == "H1 should be like KB-NNNN: *"

    @pytest.mark.parametrize("heading", ["# KB-0012", "# KB-0012 Docker basics"])
    def test_given_the_id_then_a_star_checks_what_dl503_checked_before(self, heading):
        assert h1_check(heading, titled("KB-NNNN*")) == []

    def test_given_a_prefix_on_a_type_with_no_id_reports_an_h1_without_it(self):
        types = titled("SOP: *", id=None)

        assert h1_check("# SOP: Replacing a card", types, "card.md") == []
        assert codes(h1_check("# Replacing a card", types, "card.md")) == ["DL509"]

    def test_given_a_title_with_no_star_requires_the_whole_h1(self):
        types = titled("FAQ", id=None)

        assert h1_check("# FAQ", types, "faq.md") == []
        assert codes(h1_check("# FAQ for new starters", types, "faq.md")) == ["DL509"]

    def test_given_a_date_in_the_title_requires_a_real_one(self):
        types = titled("YYYY-MM-DD: *", id=None)

        assert h1_check("# 2026-03-02: Outage", types, "outage.md") == []
        assert codes(h1_check("# 2026-02-30: Outage", types, "outage.md")) == ["DL509"]

    def test_matches_the_text_as_written_not_as_a_pattern(self):
        types = titled("v1.0 *", id=None)

        assert codes(h1_check("# v1x0 notes", types, "notes.md")) == ["DL509"]

    def test_ignores_trailing_spaces_on_the_h1(self):
        types = titled("SOP: *", id=None)

        assert h1_check("# SOP: Replacing a card   ", types, "card.md") == []

    def test_given_a_file_name_with_no_id_reports_only_that(self):
        [diagnostic] = h1_check("# Docker basics", titled("KB-NNNN: *"), "docker.md")

        assert diagnostic.rule.code == "DL501"


def sop_check(*headings: str, **body):
    """The id checks on one sop document with an H1 and these lines after
    it, for a type whose body table holds `body`."""
    types = {"sop": TypeRules(body=Body(**body))}
    lines = "".join(f"{line}\n\nText.\n\n" for line in headings)
    text = f"---\ntype: sop\n---\n\n# Replacing a card\n\n{lines}"
    return check_ids(parsed([(FOLDER + "card.md", text)]), types, {})


STEPS = ("Purpose", "Steps")


class TestSections:
    """A type's required sections, declared in its body table (ADR-009)."""

    def test_given_every_section_reports_nothing(self):
        assert sop_check("## Purpose", "## Steps", sections=STEPS) == []

    def test_given_a_missing_section_reports_it_at_the_h1(self):
        [diagnostic] = sop_check("## Purpose", sections=STEPS)

        assert diagnostic.rule.code == "DL512"
        assert diagnostic.rule.name == "missing-section"
        assert diagnostic.line == 5
        assert diagnostic.message == 'no "## Steps" section'

    def test_given_several_missing_reports_each_in_the_order_listed(self):
        assert messages(sop_check(sections=STEPS)) == [
            'no "## Purpose" section',
            'no "## Steps" section',
        ]

    def test_given_no_h1_reports_at_line_1(self):
        types = {"sop": TypeRules(body=Body(sections=STEPS))}
        text = "---\ntype: sop\n---\n\n## Purpose\n"

        [diagnostic] = check_ids(parsed([(FOLDER + "card.md", text)]), types, {})

        assert diagnostic.line == 1

    def test_ignores_case_and_trailing_spaces(self):
        assert sop_check("## purpose  ", "## STEPS", sections=STEPS) == []

    def test_compares_the_whole_heading(self):
        assert codes(sop_check("## Purpose", "## Steps to take", sections=STEPS)) == [
            "DL512"
        ]

    @pytest.mark.parametrize("heading", ["## Steps", "## Steps to take"])
    def test_given_a_star_accepts_any_text_after_it(self, heading):
        assert sop_check(heading, sections=("Steps*",)) == []

    @pytest.mark.parametrize(
        "heading", ["### Steps", "# Steps", "Steps", "```\n## Steps\n```"]
    )
    def test_counts_only_level_2_headings_outside_code_blocks(self, heading):
        assert codes(sop_check(heading, sections=("Steps",))) == ["DL512"]

    def test_lets_other_headings_come_anywhere(self):
        headings = ("## Before", "## Purpose", "## Between", "## Steps", "## After")

        assert sop_check(*headings, sections=STEPS) == []

    def test_given_no_order_accepts_any_order(self):
        assert sop_check("## Steps", "## Purpose", sections=STEPS) == []

    def test_given_an_order_reports_the_first_heading_out_of_place(self):
        diagnostics = sop_check(
            "## Steps",
            "## Notes",
            "## Purpose",
            sections=STEPS,
            sections_in_order=True,
        )

        [diagnostic] = diagnostics
        assert diagnostic.rule.code == "DL513"
        assert diagnostic.rule.name == "section-out-of-order"
        assert diagnostic.line == 15
        assert diagnostic.message == "## Purpose should come before ## Steps"

    def test_given_an_order_names_the_first_heading_it_should_precede(self):
        diagnostics = sop_check(
            "## Purpose",
            "## Steps",
            "## Review",
            "## Context",
            sections=("Context", "Purpose", "Steps", "Review"),
            sections_in_order=True,
        )

        assert messages(diagnostics) == ["## Context should come before ## Purpose"]

    def test_given_an_order_leaves_a_missing_section_to_dl512(self):
        diagnostics = sop_check(
            "## Steps",
            sections=("Purpose", "Steps"),
            sections_in_order=True,
        )

        assert codes(diagnostics) == ["DL512"]

    def test_given_a_last_section_accepts_subsections_under_it(self):
        assert (
            sop_check("## Steps", "## Related", "### Elsewhere", last_section="Related")
            == []
        )

    def test_given_a_last_section_reports_it_missing(self):
        assert messages(sop_check("## Steps", last_section="Related")) == [
            'no "## Related" section'
        ]

    @pytest.mark.parametrize("last", ["Steps", "steps  "])
    def test_given_a_missing_last_section_also_listed_reports_it_once(self, last):
        [diagnostic] = sop_check("## Purpose", sections=STEPS, last_section=last)

        assert diagnostic.rule.code == "DL512"
        assert diagnostic.line == 5
        assert diagnostic.message == 'no "## Steps" section'

    def test_given_distinct_missing_patterns_reports_each_in_order(self):
        assert messages(sop_check(sections=STEPS, last_section="Steps*")) == [
            'no "## Purpose" section',
            'no "## Steps" section',
            'no "## Steps*" section',
        ]

    def test_given_a_last_section_also_listed_still_requires_it_last(self):
        [diagnostic] = sop_check(
            "## Steps", "## Purpose", sections=STEPS, last_section="Steps"
        )

        assert diagnostic.rule.code == "DL513"
        assert diagnostic.message == "## Steps should be the last section"

    def test_given_a_last_section_reports_one_followed_by_another(self):
        [diagnostic] = sop_check("## Related", "## Steps", last_section="Related")

        assert diagnostic.rule.code == "DL513"
        assert diagnostic.line == 7
        assert diagnostic.message == "## Related should be the last section"

    def test_reports_one_section_out_of_order_per_document(self):
        diagnostics = sop_check(
            "## Related",
            "## Steps",
            "## Purpose",
            sections=STEPS,
            sections_in_order=True,
            last_section="Related",
        )

        assert codes(diagnostics) == ["DL513"]


class TestStatuses:
    def test_given_a_status_that_is_not_allowed_reports_it_at_its_line(self):
        [diagnostic] = check(doc(A, status="Draft"))

        assert diagnostic.rule.code == "DL504"
        assert diagnostic.rule.name == "unknown-status"
        assert diagnostic.line == 3
        assert diagnostic.message == (
            "status 'Draft' should be one of: Proposed, Accepted, Superseded by*"
        )

    def test_given_text_after_an_entry_without_a_star_reports_it(self):
        assert codes(check(doc(A, status="Accepted (2026-01-05)"))) == ["DL504"]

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
        statuses=("Proposed", "Accepted", "Superseded by ADR-NNN*"),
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
            " Superseded by ADR-NNN*"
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
                id="ADR-NNN", statuses=("Superseded*", "Superseded by ADR-NNN")
            ),
        }
        documents = parsed((doc(A, status="Superseded by a later one"),))

        assert check_ids(documents, types, index_of(A)) == []

    def test_given_an_id_then_text_the_entry_does_not_allow_reports_unknown_status(
        self,
    ):
        types = {
            **REFERENCING,
            "adr": TypeRules(
                id="ADR-NNN", statuses=("Accepted", "Superseded by ADR-NNN")
            ),
        }
        documents = parsed((doc(A, status="Superseded by ADR-002 (partly)"), doc(B)))

        [diagnostic] = check_ids(documents, types, index_of(A, B))

        assert diagnostic.rule.code == "DL504"
        assert diagnostic.path == Path(FOLDER + A)


class TestStatusCycles:
    """Statuses that send readers round in a circle (#30, ADR-010)."""

    def cycles(self, *statuses: str):
        """DL514 among ADR-001, ADR-002..., with these statuses."""
        documents = [
            doc(f"ADR-{n:03}-x.md", status=status)
            for n, status in enumerate(statuses, start=1)
        ]
        return [d for d in check(*documents) if d.rule.code == "DL514"]

    def test_given_two_that_name_each_other_reports_both(self):
        first, second = self.cycles("Superseded by ADR-002", "Superseded by ADR-001")

        assert first.rule.name == "status-cycle"
        assert first.path.name == "ADR-001-x.md"
        assert first.line == 3
        assert first.message == (
            "status leads back to this document: ADR-001 -> ADR-002 -> ADR-001"
        )
        assert second.message.endswith("ADR-002 -> ADR-001 -> ADR-002")

    def test_given_a_longer_cycle_reports_each_document_in_it(self):
        found = self.cycles(
            "Superseded by ADR-002", "Superseded by ADR-003", "Superseded by ADR-001"
        )

        assert len(found) == 3

    def test_given_a_chain_that_ends_reports_nothing(self):
        found = self.cycles(
            "Superseded by ADR-002", "Superseded by ADR-003", "Accepted"
        )

        assert found == []

    def test_given_a_document_that_leads_into_a_cycle_leaves_it_out(self):
        found = self.cycles(
            "Superseded by ADR-002", "Superseded by ADR-003", "Superseded by ADR-002"
        )

        assert [d.path.name for d in found] == ["ADR-002-x.md", "ADR-003-x.md"]

    def test_given_a_document_naming_itself_leaves_it_to_dl511(self):
        assert self.cycles("Superseded by ADR-001") == []


class TestIndexes:
    def test_given_a_document_missing_from_its_index_reports_it(self):
        [diagnostic] = check(doc(A), doc(B), indexes=index_of(A))

        assert diagnostic.rule.code == "DL506"
        assert diagnostic.rule.name == "not-in-index"
        assert diagnostic.path == Path(FOLDER + B)
        assert diagnostic.message == (
            f"not listed in {INDEX}; add: - [ADR-002: Retry]({B})"
        )

    def test_given_a_document_missing_from_its_index_carries_the_line_as_a_fix(self):
        [diagnostic] = check(doc(A), doc(B), indexes=index_of(A))

        assert diagnostic.fix == Fix(INDEX, f"- [ADR-002: Retry]({B})")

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

        assert index_files(types, []) == {INDEX}

    def test_given_a_folder_index_lists_each_tracked_file_of_its_name(self):
        types = {"runbook": TypeRules(folder_index="README.md")}
        tracked = ["README.md", "ops/README.md", "ops/backup.md", "ops/README.txt"]

        assert index_files(types, tracked) == {"README.md", "ops/README.md"}

    def test_given_a_folder_index_reads_the_tracked_files(self):
        assert reads_folder_indexes({"runbook": TypeRules(folder_index="README.md")})

    def test_given_no_folder_index_needs_no_tracked_files(self):
        assert not reads_folder_indexes(TYPES)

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


PLANS = "plans/"
PLAN_INDEX = "plans/README.md"
IN_FOLDERS = {
    "plan": TypeRules(
        id="NNN", id_in="folder", name="NNN-*", index=PLAN_INDEX, id_field="plan"
    )
}


def plan(folder: str, *fields: str, file: str = "README.md") -> tuple[str, str]:
    """A plan, `file` in `PLANS + folder`, with these frontmatter lines."""
    lines = "".join(f"{line}\n" for line in ("type: plan", *fields))
    return f"{PLANS}{folder}/{file}", f"---\n{lines}---\n\n# Plan\n"


def check_plans(*documents: tuple[str, str], index: str | None = None):
    if index is None:
        index = "".join(
            f"- [Plan]({path.removeprefix(PLANS)})\n" for path, _ in documents
        )
    found = parse_documents(dict(documents), Settings(types=IN_FOLDERS))
    return check_ids(found, IN_FOLDERS, {PLAN_INDEX: index})


class TestIdsInFolders:
    """A type whose id is in its folder's name (#29, ADR-005)."""

    def test_given_folders_named_with_ids_reports_nothing(self):
        assert check_plans(plan("014-new-network"), plan("015-backups")) == []

    def test_reads_the_id_from_the_folder_not_the_file(self):
        rules = IN_FOLDERS["plan"]

        assert path_id("plans/014-new-network/README.md", rules) == "014"
        assert path_id("plans/new-network/014-notes.md", rules) is None

    def test_given_a_folder_name_with_no_id_reports_it(self):
        [diagnostic] = check_plans(plan("new-network"))

        assert diagnostic.rule.code == "DL501"
        assert diagnostic.path == Path("plans/new-network/README.md")
        assert diagnostic.message == "folder name should start with an id like NNN"

    def test_given_a_document_in_no_folder_reports_it(self):
        found = parse_documents(
            {"README.md": "---\ntype: plan\nplan: 1\n---\n"},
            Settings(types=IN_FOLDERS),
        )

        assert codes(check_ids(found, IN_FOLDERS, {PLAN_INDEX: "README.md"})) == [
            "DL501"
        ]

    def test_given_a_folder_name_not_of_the_types_form_reports_it(self):
        [diagnostic] = check_plans(plan("014-New Network"))

        assert diagnostic.rule.code == "DL507"
        assert diagnostic.message == (
            "folder name should be like NNN-*, the title part in lowercase"
            " words joined by -"
        )

    def test_given_two_folders_with_one_id_reports_both(self):
        diagnostics = check_plans(plan("014-new-network"), plan("014-backups"))

        assert codes(diagnostics) == ["DL502", "DL502"]

    def test_given_an_index_listing_the_folder_finds_it(self):
        index = "- [New network](014-new-network/)\n"

        assert check_plans(plan("014-new-network"), index=index) == []

    def test_given_an_index_listing_only_another_folder_reports_it(self):
        index = "- [Backups](015-backups/README.md)\n"

        [diagnostic] = check_plans(plan("014-new-network"), index=index)

        assert diagnostic.rule.code == "DL506"


def kb(name: str, *fields: str) -> tuple[str, str]:
    lines = "".join(f"{line}\n" for line in ("type: kb", *fields))
    return f"kb/{name}", f"---\n{lines}---\n\n# Printer setup\n"


ID_FIELDS = {"kb": TypeRules(id="KB-NNNN", id_field="doc_id")}


def check_kb(*documents: tuple[str, str]):
    found = parse_documents(dict(documents), Settings(types=ID_FIELDS))
    return check_ids(found, ID_FIELDS, {})


class TestIdFields:
    """A frontmatter field that must hold the document's id (#29, ADR-005)."""

    def test_given_a_field_holding_the_files_id_reports_nothing(self):
        assert check_kb(kb("KB-0012-printer.md", "doc_id: KB-0012")) == []

    def test_given_a_field_holding_another_id_reports_it_at_the_field(self):
        [diagnostic] = check_kb(kb("KB-0012-printer.md", "doc_id: KB-0013"))

        assert diagnostic.rule.code == "DL510"
        assert diagnostic.rule.name == "id-field-mismatch"
        assert diagnostic.path == Path("kb/KB-0012-printer.md")
        assert diagnostic.line == 3
        assert diagnostic.message == "doc_id is KB-0013, not KB-0012, the file's id"

    def test_given_an_id_with_a_prefix_needs_the_whole_id(self):
        assert codes(check_kb(kb("KB-0012-printer.md", "doc_id: 12"))) == ["DL510"]

    def test_given_no_field_leaves_it_to_required(self):
        assert check_kb(kb("KB-0012-printer.md")) == []

    def test_given_a_file_with_no_valid_id_reports_only_the_id(self):
        assert codes(check_kb(kb("printer.md", "doc_id: KB-0012"))) == ["DL501"]

    @pytest.mark.parametrize("value", ["14", "014", "0014"])
    def test_given_an_id_with_no_prefix_compares_numbers(self, value):
        assert check_plans(plan("014-new-network", f"plan: {value}")) == []

    @pytest.mark.parametrize("value", ["15", "fourteen", "-14", ""])
    def test_given_an_id_with_no_prefix_reports_another_value(self, value):
        [diagnostic] = check_plans(plan("014-new-network", f"plan: {value}"))

        assert diagnostic.rule.code == "DL510"
        assert diagnostic.message == f"plan is {value}, not 014, the folder's id"


BY_FOLDER = {
    "runbook": TypeRules(folder_index="README.md"),
    "plan": TypeRules(id="NNN", id_in="folder", folder_index="README.md"),
}
NETWORK = ("plans/014-network/README.md", "---\ntype: plan\n---\n\n# Network\n")


def runbook(path: str, heading: str | None = "# Backup") -> tuple[str, str]:
    body = f"\n{heading}\n" if heading else "\nText.\n"
    return path, f"---\ntype: runbook\n---\n{body}"


def check_folders(*documents: tuple[str, str], indexes: dict[str, str]):
    found = parse_documents(dict(documents), Settings(types=BY_FOLDER))
    return check_ids(found, BY_FOLDER, indexes)


def messages(diagnostics: list) -> list[str]:
    return [diagnostic.message for diagnostic in diagnostics]


class TestFolderIndexes:
    """Each document listed by the nearest index file above it (#56)."""

    def test_given_a_link_from_its_folders_index_reports_nothing(self):
        indexes = {"ops/README.md": "- [Backup](backup.md)\n"}

        assert check_folders(runbook("ops/backup.md"), indexes=indexes) == []

    def test_given_no_link_reports_it_with_the_line_to_add(self):
        indexes = {"ops/README.md": "# Runbooks\n"}

        [diagnostic] = check_folders(runbook("ops/backup.md"), indexes=indexes)

        assert diagnostic.rule.code == "DL506"
        assert diagnostic.message == (
            "not listed in ops/README.md; add: - [Backup](backup.md)"
        )
        assert diagnostic.fix == Fix("ops/README.md", "- [Backup](backup.md)")

    def test_given_no_index_in_its_folder_uses_the_nearest_above(self):
        indexes = {"README.md": "- [Backup](ops/db/backup.md)\n"}

        assert check_folders(runbook("ops/db/backup.md"), indexes=indexes) == []

    def test_given_an_index_in_its_folder_does_not_look_above_it(self):
        indexes = {
            "ops/README.md": "# Runbooks\n",
            "README.md": "- [Backup](ops/backup.md)\n",
        }

        found = check_folders(runbook("ops/backup.md"), indexes=indexes)

        assert messages(found) == [
            "not listed in ops/README.md; add: - [Backup](backup.md)"
        ]

    def test_given_its_name_with_no_link_reports_it(self):
        indexes = {"ops/README.md": "backup.md\n"}

        assert codes(check_folders(runbook("ops/backup.md"), indexes=indexes)) == [
            "DL506"
        ]

    def test_given_a_link_to_a_document_of_the_same_name_elsewhere_reports_it(
        self,
    ):
        indexes = {"ops/README.md": "- [Backup](../db/backup.md)\n"}

        assert codes(check_folders(runbook("ops/backup.md"), indexes=indexes)) == [
            "DL506"
        ]

    @pytest.mark.parametrize(
        "link",
        [
            "[Backup](./backup.md)",
            "[Backup](backup.md#steps)",
            "[Backup](<backup.md>)",
            '[Backup](backup.md "The backup runbook")',
            "[backup]: backup.md",
            "[backup]: ./backup.md#steps",
        ],
    )
    def test_given_a_link_in_another_form_finds_it(self, link):
        indexes = {"ops/README.md": link + "\n"}

        assert check_folders(runbook("ops/backup.md"), indexes=indexes) == []

    def test_given_an_escaped_name_in_the_link_finds_it(self):
        indexes = {"ops/README.md": "- [Backup](full%20backup.md)\n"}

        assert check_folders(runbook("ops/full backup.md"), indexes=indexes) == []

    def test_given_a_link_up_and_back_down_finds_it(self):
        indexes = {"ops/db/README.md": "- [Backup](../db/backup.md)\n"}

        assert check_folders(runbook("ops/db/backup.md"), indexes=indexes) == []

    @pytest.mark.parametrize("target", ["014-network/", "014-network/README.md"])
    def test_given_a_folders_index_is_listed_by_the_index_above_it(self, target):
        indexes = {"plans/README.md": f"- [Network]({target})\n"}

        assert check_folders(NETWORK, indexes=indexes) == []

    def test_given_a_folders_index_listed_only_by_itself_reports_it(self):
        indexes = {
            "plans/014-network/README.md": "- [Network](README.md)\n",
            "plans/README.md": "# Plans\n",
        }

        found = check_folders(NETWORK, indexes=indexes)

        assert messages(found) == [
            "not listed in plans/README.md; add: - [Network](014-network/README.md)"
        ]

    def test_given_the_topmost_index_reports_nothing(self):
        indexes = {"README.md": "# Docs\n"}

        assert check_folders(runbook("README.md"), indexes=indexes) == []

    def test_given_no_index_in_its_folder_or_above_says_so(self):
        [diagnostic] = check_folders(runbook("ops/backup.md"), indexes={})

        assert diagnostic.message == (
            "not listed: no README.md in its folder or above;"
            " add: - [Backup](backup.md)"
        )
        assert diagnostic.fix is None  # doclife doesn't create an index

    def test_given_no_h1_names_the_link_by_the_file(self):
        found = check_folders(
            runbook("ops/backup.md", heading=None), indexes={"ops/README.md": ""}
        )

        assert messages(found) == [
            "not listed in ops/README.md; add: - [backup.md](backup.md)"
        ]

    def test_escapes_brackets_in_the_link_text_and_quotes_the_target(self):
        found = check_folders(
            runbook("ops/full backup.md", heading="# Backup [old]"),
            indexes={"ops/README.md": ""},
        )

        assert messages(found) == [
            "not listed in ops/README.md; add: - [Backup \\[old\\]](full%20backup.md)"
        ]


REFS = {
    "asset": TypeRules(),
    "vm": TypeRules(references={"host": "asset", "parent": "vm"}),
    "adr": TypeRules(
        id="ADR-NNN",
        statuses=("Accepted", "Superseded by ADR-NNN*"),
        references={"supersedes": "adr"},
    ),
    "plan": TypeRules(id="NNN", id_in="folder", references={"after": "plan"}),
}
SERVER = ("assets/rack-server-2.md", "---\ntype: asset\n---\n\n# Rack server 2\n")


def page(path: str, kind: str, *lines: str) -> tuple[str, str]:
    fields = "".join(line + "\n" for line in lines)
    return path, f"---\ntype: {kind}\n{fields}---\n\n# Page\n"


def check_refs(*documents: tuple[str, str]):
    found = parse_documents(dict(documents), Settings(types=REFS))
    return check_ids(found, REFS, {})


class TestReferenceFields:
    """A field naming a document of another type, or its own (#55)."""

    def test_given_a_file_name_of_the_target_type_reports_nothing(self):
        vm = page("vms/web.md", "vm", "host: rack-server-2")

        assert check_refs(vm, SERVER) == []

    def test_given_a_name_no_document_has_reports_it_at_the_field(self):
        [diagnostic] = check_refs(
            page("vms/web.md", "vm", "host: rack-server-9"), SERVER
        )

        assert diagnostic.rule.code == "DL505"
        assert diagnostic.rule.name == "unknown-reference"
        assert diagnostic.path == Path("vms/web.md")
        assert diagnostic.line == 3
        assert diagnostic.message == "host names rack-server-9, which no asset has"

    def test_given_a_list_checks_each_item_at_its_line(self):
        vm = page("vms/web.md", "vm", "host:", "  - rack-server-2", "  - rack-server-9")

        [diagnostic] = check_refs(vm, SERVER)

        assert diagnostic.rule.code == "DL505"
        assert diagnostic.line == 5
        assert diagnostic.message == "host names rack-server-9, which no asset has"

    def test_given_a_flow_list_naming_itself_reports_dl511(self):
        found = check_refs(
            page("adr/ADR-002-cache.md", "adr", "supersedes: [ADR-001, ADR-002]"),
            page("adr/ADR-001-retry.md", "adr"),
        )

        assert codes(found) == ["DL511"]

    def test_given_an_empty_list_names_nothing(self):
        assert check_refs(page("vms/web.md", "vm", "host: []"), SERVER) == []

    def test_given_the_name_of_a_document_of_another_type_reports_it(self):
        found = check_refs(
            page("vms/web.md", "vm", "host: db"), page("vms/db.md", "vm")
        )

        assert codes(found) == ["DL505"]

    def test_given_an_id_of_the_target_type_reports_nothing(self):
        found = check_refs(
            page("adr/ADR-002-cache.md", "adr", "supersedes: ADR-001"),
            page("adr/ADR-001-retry.md", "adr"),
        )

        assert found == []

    def test_given_an_id_no_document_has_reports_it(self):
        [diagnostic] = check_refs(
            page("adr/ADR-002-cache.md", "adr", "supersedes: ADR-009")
        )

        assert diagnostic.message == "supersedes names ADR-009, which no adr has"

    def test_given_a_target_named_by_id_needs_the_id_not_the_file_name(self):
        found = check_refs(
            page("adr/ADR-002-cache.md", "adr", "supersedes: ADR-001-retry"),
            page("adr/ADR-001-retry.md", "adr"),
        )

        assert codes(found) == ["DL505"]

    @pytest.mark.parametrize("value", ["14", "014"])
    def test_given_an_id_with_no_prefix_compares_numbers(self, value):
        found = check_refs(
            page("plans/015-dns/README.md", "plan", f"after: {value}"),
            page("plans/014-network/README.md", "plan"),
        )

        assert found == []

    def test_given_its_own_id_reports_a_self_reference(self):
        [diagnostic] = check_refs(
            page("adr/ADR-002-cache.md", "adr", "supersedes: ADR-002")
        )

        assert diagnostic.rule.code == "DL511"
        assert diagnostic.rule.name == "self-reference"
        assert diagnostic.line == 3
        assert diagnostic.message == "supersedes names ADR-002, this document"

    def test_given_its_own_file_name_reports_a_self_reference(self):
        found = check_refs(page("vms/web.md", "vm", "parent: web"))

        assert codes(found) == ["DL511"]

    def test_given_a_status_naming_its_own_id_reports_a_self_reference(self):
        [diagnostic] = check_refs(
            page("adr/ADR-007-cache.md", "adr", "status: Superseded by ADR-007")
        )

        assert diagnostic.rule.code == "DL511"
        assert diagnostic.message == "status names ADR-007, this document"

    def test_given_an_empty_field_leaves_it_to_required(self):
        assert check_refs(page("vms/web.md", "vm", "host:"), SERVER) == []

    def test_given_a_flow_list_naming_a_document_reports_nothing(self):
        assert (
            check_refs(page("vms/web.md", "vm", "host: [rack-server-2]"), SERVER) == []
        )

    def test_given_references_needs_every_document(self):
        assert needs_every_document({"vm": TypeRules(references={"host": "a"})})
