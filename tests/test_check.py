"""Running every check over a repo's documents."""

from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from doclife.check import check_documents
from doclife.settings import Body, Label, Place, Settings, TypeRules

TODAY = date(2026, 6, 15)
INDEX = "docs/ADRs/README.md"
SETTINGS = Settings(
    include=("**/*.md",),
    places=(Place("docs/**", ("plan", "adr")),),
    types={
        "plan": TypeRules(required=("owner",)),
        "adr": TypeRules(id="ADR-NNN", index=INDEX),
    },
)
DATES = "date_created: 2026-01-05\ndate_modified: 2026-06-01\n"
PLAN = f"---\ntype: plan\nowner: sam\n{DATES}---\n# Plan\n"
A = "docs/ADRs/ADR-001-retry.md"
B = "docs/ADRs/ADR-001-cache.md"


def adr(number: str) -> str:
    return f"---\ntype: adr\n{DATES}---\n# ADR-{number}: Retry\n"


def check(
    texts: dict[str, str], *, committed=None, report=None, settings=SETTINGS
) -> list:
    indexes = {INDEX: f"{A}\n{B}\n"}
    return check_documents(
        texts, settings, TODAY, committed or {}, indexes, report=report
    )


def found(diagnostics: list) -> list[tuple[str, str]]:
    return [(d.path.as_posix(), d.rule.code) for d in diagnostics]


class TestCheckDocuments:
    def test_given_documents_that_follow_the_settings_reports_nothing(self):
        assert check({"docs/plan.md": PLAN, A: adr("001")}) == []

    def test_runs_the_field_check_on_each_document(self):
        text = PLAN.replace("owner: sam\n", "")

        assert found(check({"docs/plan.md": text})) == [("docs/plan.md", "DL102")]

    def test_runs_the_place_check_on_each_document(self):
        assert found(check({"plan.md": PLAN})) == [("plan.md", "DL201")]

    def test_checks_date_modified_against_the_documents_last_commit(self):
        committed = {"docs/plan.md": date(2026, 6, 10)}

        assert found(check({"docs/plan.md": PLAN}, committed=committed)) == [
            ("docs/plan.md", "DL304")
        ]

    def test_runs_the_id_checks_over_the_documents_as_a_set(self):
        assert found(check({A: adr("001"), B: adr("001")})) == [
            (B, "DL502"),
            (A, "DL502"),
        ]

    def test_lists_problems_by_path_then_line(self):
        late = PLAN.replace("type: plan\nowner: sam\n", "type: plan\n").replace(
            "2026-06-01", "2026-13-01"
        )

        diagnostics = check({"docs/b.md": late, "docs/a.md": late})

        assert [(d.path.as_posix(), d.line) for d in diagnostics] == [
            ("docs/a.md", 1),
            ("docs/a.md", 4),
            ("docs/b.md", 1),
            ("docs/b.md", 4),
        ]


LISTED = replace(
    SETTINGS,
    label=Label("team", ("ops", "dev")),
    types={
        "plan": TypeRules(required=("owner", "related"), dates=("due",)),
        "adr": TypeRules(id="ADR-NNN", index=INDEX),
    },
)


def plan_with(*lines: str) -> str:
    extra = "".join(f"{line}\n" for line in lines)
    return f"---\ntype: plan\nowner: sam\nteam: ops\nrelated: [x]\n{DATES}{extra}---\n# Plan\n"


class TestListsInSingleValueFields:
    """A list where a field takes one value (ADR-011)."""

    def test_given_lists_where_any_field_may_hold_one_reports_nothing(self):
        text = plan_with("tags: [a, b]")

        assert check({"docs/plan.md": text}, settings=LISTED) == []

    @pytest.mark.parametrize(
        ("line", "key"),
        [
            ("status: [Draft, Final]", "status"),
            ("due: [2026-01-01]", "due"),
            ("last_reviewed:\n- never", "last_reviewed"),
        ],
    )
    def test_given_a_list_reports_it_once_at_the_field(self, line, key):
        [diagnostic] = check({"docs/plan.md": plan_with(line)}, settings=LISTED)

        assert diagnostic.rule.code == "DL105"
        assert diagnostic.rule.name == "list-value"
        assert diagnostic.line == 8
        assert diagnostic.message == f"{key!r} is a list; it takes one value"

    def test_given_a_list_label_reports_only_that(self):
        text = plan_with().replace("team: ops", "team: [ops, dev]")

        assert found(check({"docs/plan.md": text}, settings=LISTED)) == [
            ("docs/plan.md", "DL105")
        ]

    def test_given_a_list_type_reports_only_that(self):
        text = plan_with().replace("type: plan", "type: [plan, adr]")

        assert found(check({"docs/plan.md": text}, settings=LISTED)) == [
            ("docs/plan.md", "DL105")
        ]

    def test_given_a_list_date_modified_reports_only_that(self):
        text = plan_with().replace(
            "date_modified: 2026-06-01", "date_modified: [2026-06-01]"
        )

        assert found(check({"docs/plan.md": text}, settings=LISTED)) == [
            ("docs/plan.md", "DL105")
        ]

    def test_given_an_empty_list_in_a_required_field_reports_it_missing(self):
        text = plan_with().replace("related: [x]", "related: []")

        assert found(check({"docs/plan.md": text}, settings=LISTED)) == [
            ("docs/plan.md", "DL102")
        ]

    def test_given_a_block_list_in_a_required_field_counts_it(self):
        text = plan_with().replace("related: [x]", "related:\n  - x")

        assert check({"docs/plan.md": text}, settings=LISTED) == []


class TestReportingOnSomeDocuments:
    def test_reports_only_on_the_documents_asked_for(self):
        texts = {"docs/plan.md": PLAN.replace("owner: sam\n", ""), A: adr("001")}

        assert check(texts, report={A}) == []

    def test_still_checks_ids_against_documents_not_asked_for(self):
        diagnostics = check({A: adr("001"), B: adr("001")}, report={A})

        assert found(diagnostics) == [(A, "DL502")]
        assert diagnostics[0].message == f"ADR-001 is also the id of {B}"


class TestDiagnosticPaths:
    def test_reports_paths_from_the_repo_root(self):
        [diagnostic] = check({"plan.md": PLAN})

        assert diagnostic.path == Path("plan.md")


NO_OWNER = PLAN.replace("owner: sam\n", "")
STALE = {"docs/plan.md": date(2026, 6, 10)}  # after the plan's date_modified


def ignoring(*rules: str, per_file: dict | None = None) -> Settings:
    return replace(
        SETTINGS,
        ignore=rules,
        per_file_ignores={glob: tuple(r) for glob, r in (per_file or {}).items()},
    )


class TestIgnores:
    def test_given_a_rule_ignored_in_settings_drops_it_everywhere(self):
        texts = {"docs/plan.md": NO_OWNER, "docs/other.md": NO_OWNER}

        assert check(texts, settings=ignoring("DL102")) == []

    def test_given_a_rule_ignored_by_name_drops_it(self):
        texts = {"docs/plan.md": NO_OWNER}

        assert check(texts, settings=ignoring("missing-field")) == []

    def test_given_a_group_ignored_drops_every_rule_in_it(self):
        texts = {"docs/plan.md": NO_OWNER}

        diagnostics = check(texts, committed=STALE, settings=ignoring("DL3"))

        assert found(diagnostics) == [("docs/plan.md", "DL102")]

    def test_given_per_file_ignores_drops_the_rule_only_where_the_glob_matches(self):
        texts = {"docs/old/plan.md": NO_OWNER, "docs/plan.md": NO_OWNER}
        settings = ignoring(per_file={"docs/old/**": ["DL102"]})

        assert found(check(texts, settings=settings)) == [("docs/plan.md", "DL102")]

    def test_given_an_ignore_comment_drops_the_rule_for_that_document_only(self):
        excused = NO_OWNER.replace("---\n#", "# doclife: ignore DL102\n---\n#", 1)
        texts = {"docs/excused.md": excused, "docs/plan.md": NO_OWNER}

        assert found(check(texts)) == [("docs/plan.md", "DL102")]

    def test_given_an_ignore_comment_drops_a_check_across_documents(self):
        ignored = adr("001").replace("---\n#", "# doclife: ignore DL502\n---\n#", 1)
        texts = {A: ignored, B: adr("001")}

        assert found(check(texts)) == [(B, "DL502")]

    def test_given_an_unknown_rule_in_an_ignore_comment_reports_it_at_its_line(self):
        text = PLAN.replace("---\n#", "# doclife: ignore DL999\n---\n#", 1)

        [diagnostic] = check({"docs/plan.md": text})

        assert diagnostic.rule.code == "DL104"
        assert diagnostic.rule.name == "unknown-rule"
        assert diagnostic.line == 6
        assert diagnostic.message == (
            "'DL999' in doclife: ignore is not a rule code, name or group"
        )

    def test_given_a_rule_ignored_leaves_other_rules_on_the_same_document(self):
        texts = {"docs/plan.md": NO_OWNER}

        diagnostics = check(texts, committed=STALE, settings=ignoring("DL102"))

        assert found(diagnostics) == [("docs/plan.md", "DL304")]


# docs/runbooks and docs/ADRs each take one type, so they supply it.
SUPPLYING = Settings(
    include=("**/*.md",),
    places=(
        Place("docs/runbooks/**", ("runbook",)),
        Place("docs/ADRs/**", ("adr",)),
        Place("docs/**", ("plan", "adr")),
    ),
    types={
        "runbook": TypeRules(required=("owner",), dates=("date_tested",)),
        "plan": TypeRules(),
        "adr": TypeRules(id="ADR-NNN"),
    },
)
RUNBOOK = "docs/runbooks/restore.md"
UNTYPED = f"---\nowner: sam\n{DATES}---\n# Restore\n"


def untyped_adr(number: str) -> str:
    return f"---\n{DATES}---\n# ADR-{number}: Retry\n"


class TestTypeSuppliedByPlace:
    def test_given_no_type_in_a_place_with_one_type_reports_nothing(self):
        assert check({RUNBOOK: UNTYPED}, settings=SUPPLYING) == []

    def test_given_an_empty_type_in_a_place_with_one_type_reports_nothing(self):
        text = UNTYPED.replace("---\n", "---\ntype:\n", 1)

        assert check({RUNBOOK: text}, settings=SUPPLYING) == []

    def test_applies_the_supplied_types_required_fields(self):
        text = UNTYPED.replace("owner: sam\n", "")

        [diagnostic] = check({RUNBOOK: text}, settings=SUPPLYING)

        assert diagnostic.rule.code == "DL102"
        assert diagnostic.message == "'owner' missing (required for type runbook)"

    def test_applies_the_supplied_types_dates(self):
        text = UNTYPED.replace("---\n#", "date_tested: soon\n---\n#")

        assert found(check({RUNBOOK: text}, settings=SUPPLYING)) == [(RUNBOOK, "DL302")]

    def test_applies_the_supplied_types_id_checks(self):
        texts = {A: untyped_adr("001"), B: untyped_adr("001")}

        assert sorted(found(check(texts, settings=SUPPLYING))) == [
            (B, "DL502"),
            (A, "DL502"),
        ]

    def test_given_a_type_written_in_the_document_keeps_it(self):
        text = UNTYPED.replace("---\n", "---\ntype: plan\n", 1)

        assert found(check({RUNBOOK: text}, settings=SUPPLYING)) == [(RUNBOOK, "DL202")]

    def test_given_no_type_in_a_place_with_several_types_reports_it(self):
        assert found(check({"docs/notes.md": UNTYPED}, settings=SUPPLYING)) == [
            ("docs/notes.md", "DL103")
        ]

    def test_given_no_type_and_no_place_reports_both(self):
        assert sorted(found(check({"notes.md": UNTYPED}, settings=SUPPLYING))) == [
            ("notes.md", "DL103"),
            ("notes.md", "DL201"),
        ]

    def test_given_no_frontmatter_in_a_place_with_one_type_reports_it(self):
        assert found(check({RUNBOOK: "# Restore\n"}, settings=SUPPLYING)) == [
            (RUNBOOK, "DL101")
        ]


# The ADR place supplies adr, whose documents are numbered and indexed.
INDEXED = replace(
    SUPPLYING,
    types={
        **SUPPLYING.types,
        "adr": TypeRules(id="ADR-NNN", index=INDEX, body=Body(title="ADR-NNN: *")),
    },
)


class TestDocumentWithNoFrontmatter:
    """A check that can run still runs: what needs only the path, the file
    name and the type its place supplies (ADR-008, #45)."""

    def test_given_two_sharing_an_id_reports_the_duplicate(self):
        texts = {A: "# ADR-001: Retry\n", B: "# ADR-001: Cache\n"}

        assert sorted(found(check(texts, settings=INDEXED))) == [
            (B, "DL101"),
            (B, "DL502"),
            (A, "DL101"),
            (A, "DL502"),
        ]

    def test_given_an_h1_without_the_id_reports_it(self):
        assert found(check({A: "# Retry\n"}, settings=INDEXED)) == [
            (A, "DL101"),
            (A, "DL503"),
        ]

    def test_given_a_file_its_index_doesnt_list_reports_it(self):
        name = "docs/ADRs/ADR-002-queue.md"

        assert found(check({name: "# ADR-002: Queue\n"}, settings=INDEXED)) == [
            (name, "DL101"),
            (name, "DL506"),
        ]

    def test_given_a_file_name_without_an_id_reports_it(self):
        name = "docs/ADRs/retry.md"

        assert found(check({name: "# Retry\n"}, settings=INDEXED)) == [
            (name, "DL101"),
            (name, "DL501"),
            (name, "DL506"),  # nor is it in the index
        ]

    def test_given_a_path_in_no_place_reports_it(self):
        assert found(check({"notes.md": "# Notes\n"}, settings=INDEXED)) == [
            ("notes.md", "DL101"),
            ("notes.md", "DL201"),
        ]

    def test_given_a_type_with_a_label_leaves_the_missing_label_to_dl101(self):
        labelled = replace(INDEXED, label=Label("visibility", ("public", "internal")))

        assert found(check({A: "# ADR-001: Retry\n"}, settings=labelled)) == [
            (A, "DL101")
        ]

    def test_given_a_place_with_several_types_reports_only_the_frontmatter(self):
        name = "docs/ADR-001-retry.md"  # docs/** allows plan and adr

        assert found(check({name: "# Retry\n"}, settings=INDEXED)) == [(name, "DL101")]
