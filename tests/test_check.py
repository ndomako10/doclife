"""Running every check over a repo's documents."""

from datetime import date
from pathlib import Path

from doclife.check import check_documents
from doclife.settings import Place, Settings, TypeRules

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


def check(texts: dict[str, str], *, committed=None, report=None) -> list:
    indexes = {INDEX: f"{A}\n{B}\n"}
    return check_documents(
        texts, SETTINGS, TODAY, committed or {}, indexes, report=report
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
