import io
import json
import subprocess
from datetime import date
from importlib.metadata import version

import pytest

from doclife.cli import main
from doclife.git import GitError
from doclife.rule_docs import explain
from doclife.rules import MISSING_FIELD

TODAY = date(2026, 6, 15)
SETTINGS = 'include = ["**/*.md"]\nexclude = ["templates/**"]\n'
OLD = "---\ntype: plan\ndate_modified: 2026-03-02\n---\n# A\n"
NEW = "---\ntype: plan\ndate_modified: 2026-06-15\n---\n# A\n"
BOM = "﻿"  # UTF-8's byte order mark, as some Windows editors save


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A repo root holding doclife.toml, as the current folder."""
    (tmp_path / "doclife.toml").write_text(SETTINGS, encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def write(root, rel: str, text: str):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="")
    return path


class TestCli:
    def test_when_asked_for_its_version_prints_the_installed_version(self, capsys):
        with pytest.raises(SystemExit) as exited:
            main(["--version"])

        assert exited.value.code == 0
        assert capsys.readouterr().out.strip() == f"doclife {version('doclife')}"

    def test_when_given_no_command_shows_usage_and_exits_2(self, capsys):
        with pytest.raises(SystemExit) as exited:
            main([])

        assert exited.value.code == 2
        assert "usage" in capsys.readouterr().err


class TestStampCommand:
    def test_when_given_documents_stamps_them_and_exits_0(self, repo):
        path = write(repo, "docs/a.md", OLD)

        assert main(["stamp", "docs/a.md"], today=TODAY) == 0
        assert path.read_text(encoding="utf-8") == NEW

    def test_when_nothing_needs_stamping_still_exits_0(self, repo):
        path = write(repo, "docs/a.md", NEW)

        assert main(["stamp", "docs/a.md"], today=TODAY) == 0
        assert path.read_text(encoding="utf-8") == NEW

    def test_when_given_a_file_that_is_not_a_document_leaves_it(self, repo):
        excluded = write(repo, "templates/plan.md", OLD)
        other = write(repo, "notes.txt", OLD)

        assert main(["stamp", "templates/plan.md", "notes.txt"], today=TODAY) == 0
        assert excluded.read_text(encoding="utf-8") == OLD
        assert other.read_text(encoding="utf-8") == OLD

    def test_when_run_from_a_subfolder_matches_paths_from_the_repo_root(
        self, repo, monkeypatch
    ):
        excluded = write(repo, "templates/plan.md", OLD)
        monkeypatch.chdir(repo / "templates")

        assert main(["stamp", "plan.md"], today=TODAY) == 0
        assert excluded.read_text(encoding="utf-8") == OLD

    def test_when_it_stamps_a_file_names_it_on_stderr(self, repo, capsys):
        write(repo, "docs/a.md", OLD)

        main(["stamp", "docs/a.md"], today=TODAY)

        captured = capsys.readouterr()
        assert captured.out == ""
        assert "docs/a.md" in captured.err

    def test_when_given_a_path_that_does_not_exist_exits_2(self, repo, capsys):
        assert main(["stamp", "docs/gone.md"], today=TODAY) == 2
        assert "docs/gone.md" in capsys.readouterr().err

    def test_when_there_is_no_settings_file_exits_2_and_says_so(
        self, tmp_path, monkeypatch, capsys
    ):
        monkeypatch.chdir(tmp_path)
        write(tmp_path, "a.md", OLD)

        assert main(["stamp", "a.md"], today=TODAY) == 2
        assert "no doclife.toml" in capsys.readouterr().err

    def test_when_given_no_paths_shows_usage_and_exits_2(self, repo):
        with pytest.raises(SystemExit) as exited:
            main(["stamp"], today=TODAY)

        assert exited.value.code == 2


REVIEWED = (
    'include = ["**/*.md"]\nreview-after-days = 365\n[types.policy]\nreview = true\n'
)


@pytest.fixture
def reviewed_repo(repo, monkeypatch):
    """A repo whose policies are reviewed yearly, and git tracking its docs."""
    (repo / "doclife.toml").write_text(REVIEWED, encoding="utf-8")
    tracked = ["docs/old.md", "docs/new.md", "docs/plan.md", "notes.txt"]
    monkeypatch.setattr("doclife.cli.tracked_files", lambda root: tracked)
    write(repo, "docs/old.md", "---\ntype: policy\nlast_reviewed: never\n---\n")
    write(repo, "docs/new.md", "---\ntype: policy\nlast_reviewed: 2026-06-01\n---\n")
    write(repo, "docs/plan.md", "---\ntype: plan\n---\n")
    write(repo, "notes.txt", "---\ntype: policy\n---\n")
    return repo


POLICY = "---\ntype: policy\nlast_reviewed: never\n---\n# Leave\n"
RECORDED = "---\ntype: policy\nlast_reviewed: 2026-06-15\n---\n# Leave\n"


def track(monkeypatch, root, *names: str) -> None:
    """git tracks these files, written as policies not yet reviewed."""
    for name in names:
        write(root, name, POLICY)
    monkeypatch.setattr("doclife.cli.tracked_files", lambda r: sorted(names))


class TestReviewCommand:
    """doclife review records that documents were checked (#50, ADR-002)."""

    def test_when_given_a_reviewed_document_sets_last_reviewed_to_today(
        self, reviewed_repo, capsys
    ):
        assert main(["review", "docs/old.md"], today=TODAY) == 0

        assert read(reviewed_repo, "docs/old.md") == (
            "---\ntype: policy\nlast_reviewed: 2026-06-15\n---\n"
        )
        assert capsys.readouterr().err == "docs/old.md: last_reviewed 2026-06-15\n"

    def test_when_given_a_folder_records_each_document_under_it(
        self, reviewed_repo, monkeypatch, capsys
    ):
        track(monkeypatch, reviewed_repo, "ops/a.md", "ops/db/b.md", "hr/c.md")

        assert main(["review", "ops"], today=TODAY) == 0

        assert read(reviewed_repo, "ops/a.md") == RECORDED
        assert read(reviewed_repo, "ops/db/b.md") == RECORDED
        assert read(reviewed_repo, "hr/c.md") == POLICY
        assert capsys.readouterr().err == (
            "ops/a.md: last_reviewed 2026-06-15\n"
            "ops/db/b.md: last_reviewed 2026-06-15\n"
        )

    def test_when_a_document_isnt_reviewed_refuses_it_and_records_the_rest(
        self, reviewed_repo, capsys
    ):
        before = read(reviewed_repo, "docs/plan.md")

        assert main(["review", "docs/plan.md", "docs/old.md"], today=TODAY) == 1

        assert read(reviewed_repo, "docs/plan.md") == before
        assert "2026-06-15" in read(reviewed_repo, "docs/old.md")
        err = capsys.readouterr().err
        assert "docs/plan.md: not recorded: not reviewed (type plan)\n" in err
        assert "docs/old.md: last_reviewed 2026-06-15\n" in err

    def test_when_its_status_isnt_reviewed_names_the_status(
        self, reviewed_repo, capsys
    ):
        settings = reviewed_repo / "doclife.toml"
        settings.write_text(
            REVIEWED
            + 'statuses = ["Draft", "Active"]\n'
            + "[types.policy.status.Draft]\nreview = false\n",
            encoding="utf-8",
        )
        write(reviewed_repo, "docs/draft.md", "---\ntype: policy\nstatus: Draft\n---\n")

        assert main(["review", "docs/draft.md"], today=TODAY) == 1
        assert capsys.readouterr().err == (
            "docs/draft.md: not recorded: not reviewed (type policy, status Draft)\n"
        )

    @pytest.mark.parametrize(
        ("text", "reason"),
        [("# Leave\n", "no frontmatter"), ("---\nowner: sam\n---\n", "no type")],
    )
    def test_when_a_document_has_no_type_refuses_it(
        self, reviewed_repo, capsys, text, reason
    ):
        write(reviewed_repo, "docs/loose.md", text)

        assert main(["review", "docs/loose.md"], today=TODAY) == 1
        assert read(reviewed_repo, "docs/loose.md") == text
        assert capsys.readouterr().err == f"docs/loose.md: not recorded: {reason}\n"

    def test_when_given_a_file_doclife_doesnt_check_refuses_it(
        self, reviewed_repo, capsys
    ):
        assert main(["review", "notes.txt"], today=TODAY) == 1
        assert capsys.readouterr().err == (
            "notes.txt: not recorded: not a document doclife checks\n"
        )

    def test_when_already_reviewed_today_lists_it_and_leaves_the_file(
        self, reviewed_repo, capsys
    ):
        write(reviewed_repo, "docs/old.md", RECORDED)

        assert main(["review", "docs/old.md"], today=TODAY) == 0
        assert read(reviewed_repo, "docs/old.md") == RECORDED
        assert capsys.readouterr().err == "docs/old.md: last_reviewed 2026-06-15\n"

    def test_when_the_file_has_a_bom_and_crlf_keeps_both(self, reviewed_repo):
        write(reviewed_repo, "docs/old.md", BOM + POLICY.replace("\n", "\r\n"))

        main(["review", "docs/old.md"], today=TODAY)

        assert read(reviewed_repo, "docs/old.md") == BOM + RECORDED.replace(
            "\n", "\r\n"
        )

    def test_when_given_no_path_shows_usage_and_exits_2(self, reviewed_repo, capsys):
        with pytest.raises(SystemExit) as exited:
            main(["review"], today=TODAY)

        assert exited.value.code == 2

    def test_when_a_path_doesnt_exist_exits_2(self, reviewed_repo, capsys):
        assert main(["review", "docs/gone.md"], today=TODAY) == 2
        assert "docs/gone.md: no such file" in capsys.readouterr().err


class TestReviewDueCommand:
    def test_when_given_paths_lists_only_documents_under_them(
        self, reviewed_repo, monkeypatch, capsys
    ):
        track(monkeypatch, reviewed_repo, "ops/a.md", "ops/db/b.md", "hr/c.md")

        assert main(["review-due", "ops/db", "hr/c.md"], today=TODAY) == 1
        assert capsys.readouterr().out == (
            "hr/c.md: never reviewed\nops/db/b.md: never reviewed\n"
        )

    def test_when_given_paths_with_nothing_due_exits_0(self, reviewed_repo, capsys):
        assert main(["review-due", "docs/new.md"], today=TODAY) == 0
        assert capsys.readouterr().out == ""

    def test_when_documents_are_due_lists_them_on_stdout_and_exits_1(
        self, reviewed_repo, capsys
    ):
        assert main(["review-due"], today=TODAY) == 1
        assert capsys.readouterr().out == "docs/old.md: never reviewed\n"

    def test_when_a_due_document_starts_with_a_bom_still_lists_it(
        self, reviewed_repo, capsys
    ):
        write(
            reviewed_repo,
            "docs/old.md",
            BOM + "---\ntype: policy\nlast_reviewed: never\n---\n",
        )

        assert main(["review-due"], today=TODAY) == 1
        assert capsys.readouterr().out == "docs/old.md: never reviewed\n"

    def test_when_a_due_document_has_a_date_shows_it_and_how_long_ago(
        self, reviewed_repo, capsys
    ):
        write(
            reviewed_repo,
            "docs/old.md",
            "---\ntype: policy\nlast_reviewed: 2025-03-02\n---\n",
        )

        main(["review-due"], today=TODAY)

        assert capsys.readouterr().out == (
            "docs/old.md: last reviewed 2025-03-02, 470 days ago\n"
        )

    def test_when_nothing_is_due_prints_nothing_and_exits_0(
        self, reviewed_repo, capsys
    ):
        write(
            reviewed_repo,
            "docs/old.md",
            "---\ntype: policy\nlast_reviewed: 2026-06-01\n---\n",
        )

        assert main(["review-due"], today=TODAY) == 0
        assert capsys.readouterr().out == ""

    def test_when_run_from_a_subfolder_shows_paths_from_there(
        self, reviewed_repo, monkeypatch, capsys
    ):
        monkeypatch.chdir(reviewed_repo / "docs")

        main(["review-due"], today=TODAY)

        assert capsys.readouterr().out == "old.md: never reviewed\n"

    def test_when_not_in_a_git_repo_exits_2_and_says_so(
        self, reviewed_repo, monkeypatch, capsys
    ):
        def not_a_repo(root):
            raise GitError("fatal: not a git repository")

        monkeypatch.setattr("doclife.cli.tracked_files", not_a_repo)

        assert main(["review-due"], today=TODAY) == 2
        assert "not a git repository" in capsys.readouterr().err

    def test_when_asked_to_exit_zero_still_lists_them_and_exits_0(
        self, reviewed_repo, capsys
    ):
        assert main(["review-due", "--exit-zero"], today=TODAY) == 0
        assert capsys.readouterr().out == "docs/old.md: never reviewed\n"

    def test_when_asked_to_exit_zero_still_exits_2_when_it_cannot_run(
        self, reviewed_repo, monkeypatch
    ):
        def not_a_repo(root):
            raise GitError("fatal: not a git repository")

        monkeypatch.setattr("doclife.cli.tracked_files", not_a_repo)

        assert main(["review-due", "--exit-zero"], today=TODAY) == 2


CHECKED = """include = ["**/*.md"]
exclude = ["**/README.md"]

[[places]]
path = "docs/**"
types = ["plan", "adr"]

[types.plan]
required = ["owner"]

[types.adr]
id = "ADR-NNN"
index = "docs/ADRs/README.md"
"""
DATES = "date_created: 2026-01-05\ndate_modified: 2026-06-01\n"
PLAN = f"---\ntype: plan\nowner: sam\n{DATES}---\n# Plan\n"
NO_OWNER = f"---\ntype: plan\n{DATES}---\n# Plan\n"


def adr(number: str) -> str:
    return f"---\ntype: adr\n{DATES}---\n# ADR-{number}: Retry\n"


@pytest.fixture
def checked_repo(repo, monkeypatch):
    """A repo with a plan and an indexed ADR, all committed on 2026-06-01."""
    (repo / "doclife.toml").write_text(CHECKED, encoding="utf-8")
    write(repo, "docs/plan.md", PLAN)
    write(repo, "docs/ADRs/ADR-001-retry.md", adr("001"))
    write(repo, "docs/ADRs/README.md", "- ADR-001-retry.md\n- ADR-001-cache.md\n")
    write(repo, "notes.txt", "not a document\n")

    def tracked(root):
        return sorted(
            path.relative_to(root).as_posix()
            for path in root.rglob("*")
            if path.is_file() and path.name != "doclife.toml"
        )

    monkeypatch.setattr("doclife.cli.tracked_files", tracked)
    monkeypatch.setattr(
        "doclife.cli.last_commit_dates",
        lambda root: {path: date(2026, 6, 1) for path in tracked(root)},
    )
    return repo


MARKED_INDEX = (
    "# ADRs\n\n<!-- doclife:index -->\n- [ADR-001: Retry](ADR-001-retry.md)\n"
)
ADDED = "- [ADR-002: Retry](ADR-002-cache.md)"


@pytest.fixture
def unlisted_repo(checked_repo):
    """checked_repo with ADR-002 missing from an index with the marker."""
    write(checked_repo, "docs/ADRs/ADR-002-cache.md", adr("002"))
    write(checked_repo, "docs/ADRs/README.md", MARKED_INDEX)
    return checked_repo


class TestCheckFix:
    """check --fix adds the entries an index is missing (ADR-002)."""

    def test_when_an_index_has_the_marker_adds_the_entry_and_exits_0(
        self, unlisted_repo, capsys
    ):
        assert main(["check", "--fix"], today=TODAY) == 0

        out, err = capsys.readouterr()
        assert read(unlisted_repo, "docs/ADRs/README.md") == MARKED_INDEX + ADDED + "\n"
        assert out == ""
        assert f"docs/ADRs/README.md: added {ADDED}" in err

    def test_when_other_problems_remain_reports_only_those(self, unlisted_repo, capsys):
        write(unlisted_repo, "docs/plan.md", NO_OWNER)

        assert main(["check", "--fix"], today=TODAY) == 1
        assert capsys.readouterr().out == (
            "docs/plan.md:1:1: DL102 'owner' missing (required for type plan)\n"
        )

    def test_when_the_index_has_no_marker_reports_the_problem_and_says_why(
        self, unlisted_repo, capsys
    ):
        unmarked = "# ADRs\n- [ADR-001: Retry](ADR-001-retry.md)\n"
        write(unlisted_repo, "docs/ADRs/README.md", unmarked)

        assert main(["check", "--fix"], today=TODAY) == 1

        out, err = capsys.readouterr()
        assert read(unlisted_repo, "docs/ADRs/README.md") == unmarked
        assert "DL506" in out
        assert "docs/ADRs/README.md: not fixed: no <!-- doclife:index --> marker" in err

    def test_when_the_index_starts_with_a_bom_and_crlf_keeps_both(self, unlisted_repo):
        crlf = BOM + MARKED_INDEX.replace("\n", "\r\n")
        write(unlisted_repo, "docs/ADRs/README.md", crlf)

        main(["check", "--fix"], today=TODAY)

        raw = (unlisted_repo / "docs/ADRs/README.md").read_bytes().decode("utf-8")
        assert raw == crlf + ADDED + "\r\n"

    def test_when_asked_for_a_diff_prints_it_writes_nothing_and_exits_1(
        self, unlisted_repo, capsys
    ):
        assert main(["check", "--fix", "--diff"], today=TODAY) == 1

        out = capsys.readouterr().out
        assert read(unlisted_repo, "docs/ADRs/README.md") == MARKED_INDEX
        assert "--- docs/ADRs/README.md" in out
        assert f"+{ADDED}" in out
        assert "DL506" not in out

    def test_when_asked_for_a_diff_with_nothing_to_fix_exits_0(
        self, checked_repo, capsys
    ):
        assert main(["check", "--fix", "--diff"], today=TODAY) == 0
        assert capsys.readouterr().out == ""

    def test_when_given_diff_without_fix_exits_2(self, checked_repo, capsys):
        with pytest.raises(SystemExit) as exited:
            main(["check", "--diff"], today=TODAY)

        assert exited.value.code == 2
        assert "--diff needs --fix" in capsys.readouterr().err


class TestCheckCommand:
    def test_when_every_document_follows_the_settings_exits_0_quietly(
        self, checked_repo, capsys
    ):
        assert main(["check"], today=TODAY) == 0
        assert capsys.readouterr().out == ""

    def test_when_a_document_starts_with_a_bom_reads_its_frontmatter(
        self, checked_repo, capsys
    ):
        write(checked_repo, "docs/plan.md", BOM + PLAN)

        assert main(["check"], today=TODAY) == 0
        assert capsys.readouterr().out == ""

    def test_when_the_settings_ignore_a_rule_exits_0_on_that_problem(
        self, checked_repo, capsys
    ):
        settings = checked_repo / "doclife.toml"
        settings.write_text('ignore = ["DL102"]\n' + CHECKED, encoding="utf-8")
        write(checked_repo, "docs/plan.md", NO_OWNER)

        assert main(["check"], today=TODAY) == 0
        assert capsys.readouterr().out == ""

    def test_when_a_document_has_a_problem_prints_it_and_exits_1(
        self, checked_repo, capsys
    ):
        write(checked_repo, "docs/plan.md", NO_OWNER)

        assert main(["check"], today=TODAY) == 1
        assert capsys.readouterr().out == (
            "docs/plan.md:1:1: DL102 'owner' missing (required for type plan)\n"
        )

    def test_when_problems_are_found_counts_them_on_stderr(self, checked_repo, capsys):
        write(checked_repo, "docs/plan.md", NO_OWNER)
        write(checked_repo, "docs/other.md", NO_OWNER)

        main(["check"], today=TODAY)

        assert "2 problems" in capsys.readouterr().err

    def test_when_asked_for_json_writes_the_problems_as_json(
        self, checked_repo, capsys
    ):
        write(checked_repo, "docs/plan.md", NO_OWNER)

        assert main(["check", "--output-format", "json"], today=TODAY) == 1
        output = capsys.readouterr()
        [entry] = json.loads(output.out)
        assert (entry["path"], entry["code"]) == ("docs/plan.md", "DL102")
        assert output.err == "1 problem\n"

    def test_when_asked_for_json_and_nothing_is_found_writes_an_empty_list(
        self, checked_repo, capsys
    ):
        assert main(["check", "--output-format", "json"], today=TODAY) == 0
        assert json.loads(capsys.readouterr().out) == []

    def test_when_asked_for_github_writes_annotations(
        self, checked_repo, monkeypatch, capsys
    ):
        monkeypatch.setattr("doclife.cli.repo_prefix", lambda root: "")
        write(checked_repo, "docs/plan.md", NO_OWNER)

        assert main(["check", "--output-format", "github"], today=TODAY) == 1
        assert capsys.readouterr().out.startswith(
            "::error file=docs/plan.md,line=1,col=1,title=DL102::"
        )

    def test_when_asked_for_an_unknown_format_exits_2(self, checked_repo, capsys):
        with pytest.raises(SystemExit) as exit:
            main(["check", "--output-format", "yaml"], today=TODAY)

        assert exit.value.code == 2
        assert "invalid choice: 'yaml'" in capsys.readouterr().err

    def test_when_run_from_a_subfolder_shows_paths_from_there(
        self, checked_repo, monkeypatch, capsys
    ):
        write(checked_repo, "docs/plan.md", NO_OWNER)
        monkeypatch.chdir(checked_repo / "docs")

        main(["check"], today=TODAY)

        assert capsys.readouterr().out.startswith("plan.md:1:1: DL102 ")

    def test_when_a_document_was_committed_after_its_modified_date_says_so(
        self, checked_repo, monkeypatch, capsys
    ):
        monkeypatch.setattr(
            "doclife.cli.last_commit_dates",
            lambda root: {"docs/plan.md": date(2026, 6, 10)},
        )

        assert main(["check"], today=TODAY) == 1
        assert "docs/plan.md:5:1: DL304 " in capsys.readouterr().out

    def test_when_a_shallow_clone_cannot_date_a_document_skips_dl304_and_says_so(
        self, checked_repo, monkeypatch, capsys
    ):
        monkeypatch.setattr(
            "doclife.cli.last_commit_dates",
            lambda root: {"docs/plan.md": None, "notes.txt": None},
        )

        main(["check"], today=TODAY)

        output = capsys.readouterr()
        assert "DL304" not in output.out
        assert "1 document " in output.err  # notes.txt isn't a document
        assert "fetch-depth: 0" in output.err

    def test_when_every_document_has_a_commit_date_says_nothing_of_shallow_clones(
        self, checked_repo, capsys
    ):
        main(["check"], today=TODAY)

        assert "shallow" not in capsys.readouterr().err

    def test_when_given_paths_in_a_shallow_clone_counts_only_those_documents(
        self, checked_repo, monkeypatch, capsys
    ):
        monkeypatch.setattr(
            "doclife.cli.last_commit_dates",
            lambda root: {"docs/plan.md": None, "docs/ADRs/ADR-001-retry.md": None},
        )

        main(["check", "docs/plan.md"], today=TODAY)

        assert "1 document " in capsys.readouterr().err

    def test_when_an_adr_is_missing_from_its_index_reads_the_index_to_say_so(
        self, checked_repo, capsys
    ):
        write(checked_repo, "docs/ADRs/ADR-002-cache.md", adr("002"))

        assert main(["check"], today=TODAY) == 1
        assert capsys.readouterr().out == (
            "docs/ADRs/ADR-002-cache.md:1:1: DL506 not listed in docs/ADRs/README.md;"
            " add: - [ADR-002: Retry](ADR-002-cache.md)\n"
        )

    def test_when_a_folder_index_misses_a_document_reads_every_index_to_say_so(
        self, checked_repo, capsys
    ):
        settings = checked_repo / "doclife.toml"
        settings.write_text(
            settings.read_text(encoding="utf-8")
            + '\n[[places]]\npath = "ops/**"\ntypes = ["runbook"]\n'
            + '\n[types.runbook]\nfolder-index = "README.md"\n',
            encoding="utf-8",
        )
        runbook = f"---\ntype: runbook\n{DATES}---\n# Restore\n"
        write(checked_repo, "ops/README.md", "- [Backup](db/backup.md)\n")
        write(checked_repo, "ops/db/backup.md", runbook)
        write(checked_repo, "ops/db/restore.md", runbook)

        assert main(["check"], today=TODAY) == 1
        assert capsys.readouterr().out == (
            "ops/db/restore.md:1:1: DL506 not listed in ops/README.md;"
            " add: - [Restore](db/restore.md)\n"
        )

    def test_when_given_paths_reports_only_on_those(self, checked_repo, capsys):
        write(checked_repo, "docs/other.md", NO_OWNER)

        assert main(["check", "docs/plan.md"], today=TODAY) == 0
        assert capsys.readouterr().out == ""

    def test_when_given_paths_checks_ids_against_every_tracked_document(
        self, checked_repo, capsys
    ):
        write(checked_repo, "docs/ADRs/ADR-001-cache.md", adr("001"))

        assert main(["check", "docs/ADRs/ADR-001-cache.md"], today=TODAY) == 1
        assert capsys.readouterr().out.startswith(
            "docs/ADRs/ADR-001-cache.md:1:1: DL502 ADR-001 is also the id of"
        )

    def test_when_given_a_file_that_is_not_a_document_leaves_it(
        self, checked_repo, capsys
    ):
        write(checked_repo, "docs/plan.md", NO_OWNER)

        assert main(["check", "notes.txt", "docs/ADRs/README.md"], today=TODAY) == 0
        assert capsys.readouterr().out == ""

    def test_when_given_a_path_that_does_not_exist_exits_2(self, checked_repo, capsys):
        assert main(["check", "docs/gone.md"], today=TODAY) == 2
        assert "docs/gone.md" in capsys.readouterr().err

    def test_when_not_in_a_git_repo_exits_2_and_says_so(
        self, checked_repo, monkeypatch, capsys
    ):
        def not_a_repo(root):
            raise GitError("fatal: not a git repository")

        monkeypatch.setattr("doclife.cli.tracked_files", not_a_repo)

        assert main(["check"], today=TODAY) == 2
        assert "not a git repository" in capsys.readouterr().err

    def test_when_given_paths_and_no_type_has_an_id_reads_only_those(
        self, checked_repo, monkeypatch, capsys
    ):
        settings = CHECKED.split("[types.adr]")[0]
        (checked_repo / "doclife.toml").write_text(settings, encoding="utf-8")

        def not_needed(root):
            raise AssertionError("listed every tracked file")

        monkeypatch.setattr("doclife.cli.tracked_files", not_needed)

        assert main(["check", "docs/plan.md"], today=TODAY) == 0


NUMBERED = """include = ["**/*.md"]
exclude = ["**/README.md", "templates/**"]

[types.adr]
id = "ADR-NNN"
index = "docs/ADRs/README.md"

[types.note]
id = "ADR-NNN"

[types.plan]
"""


def numbered(kind: str, name: str) -> tuple[str, str]:
    """A document of `kind` in docs/ADRs, its H1 the file's id."""
    return f"docs/ADRs/{name}", f"---\ntype: {kind}\n---\n# {name[:7]}: A\n"


def git(root, *args: str) -> None:
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)


def committed(root, *documents: tuple[str, str]) -> None:
    for name, text in documents:
        write(root, name, text)
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "docs")


@pytest.fixture
def numbered_repo(git_repo):
    """A git repo whose settings give ADRs, and notes, an ADR-NNN id."""
    write(git_repo, "doclife.toml", NUMBERED)
    return git_repo


class TestNextIdCommand:
    """Real git: the ids in use come from the working tree, the type's
    index and every branch (#24)."""

    def test_given_ids_with_a_gap_prints_one_past_the_highest_and_exits_0(
        self, numbered_repo, capsys
    ):
        committed(
            numbered_repo,
            numbered("adr", "ADR-001-retry.md"),
            numbered("adr", "ADR-003-cache.md"),
        )

        assert main(["next-id", "adr"]) == 0
        assert capsys.readouterr().out == "ADR-004\n"

    def test_given_no_documents_of_the_type_prints_the_first_id(
        self, numbered_repo, capsys
    ):
        assert main(["next-id", "adr"]) == 0
        assert capsys.readouterr().out == "ADR-001\n"

    def test_counts_a_document_not_yet_added(self, numbered_repo, capsys):
        committed(numbered_repo, numbered("adr", "ADR-001-retry.md"))
        write(numbered_repo, *numbered("adr", "ADR-002-cache.md"))

        assert main(["next-id", "adr"]) == 0
        assert capsys.readouterr().out == "ADR-003\n"

    def test_counts_an_id_the_index_lists_whose_file_is_gone(
        self, numbered_repo, capsys
    ):
        committed(
            numbered_repo,
            numbered("adr", "ADR-001-retry.md"),
            ("docs/ADRs/README.md", "- ADR-001-retry.md\n- ADR-002-dropped.md\n"),
        )

        assert main(["next-id", "adr"]) == 0
        assert capsys.readouterr().out == "ADR-003\n"

    def test_leaves_out_another_type_that_shares_the_pattern(
        self, numbered_repo, capsys
    ):
        committed(
            numbered_repo,
            numbered("adr", "ADR-001-retry.md"),
            numbered("note", "ADR-007-aside.md"),
        )

        assert main(["next-id", "adr"]) == 0
        assert capsys.readouterr().out == "ADR-002\n"

    def test_leaves_out_a_file_that_is_not_a_document(self, numbered_repo, capsys):
        committed(
            numbered_repo,
            numbered("adr", "ADR-001-retry.md"),
            ("templates/ADR-999-template.md", "---\ntype: adr\n---\n# ADR-999: T\n"),
        )

        assert main(["next-id", "adr"]) == 0
        assert capsys.readouterr().out == "ADR-002\n"

    def test_counts_a_document_on_another_branch_and_names_it_on_stderr(
        self, numbered_repo, capsys
    ):
        committed(numbered_repo, numbered("adr", "ADR-001-retry.md"))
        git(numbered_repo, "switch", "-q", "-c", "feature")
        committed(numbered_repo, numbered("adr", "ADR-002-cache.md"))
        git(numbered_repo, "switch", "-q", "-")

        assert main(["next-id", "adr"]) == 0
        output = capsys.readouterr()
        assert output.out == "ADR-003\n"
        assert "ADR-002" in output.err
        assert "feature" in output.err

    def test_counts_a_document_on_a_remote_tracking_branch(self, numbered_repo, capsys):
        committed(numbered_repo, numbered("adr", "ADR-001-retry.md"))
        git(numbered_repo, "switch", "-q", "-c", "theirs")
        committed(numbered_repo, numbered("adr", "ADR-002-cache.md"))
        git(numbered_repo, "switch", "-q", "-")
        git(numbered_repo, "update-ref", "refs/remotes/origin/theirs", "theirs")
        git(numbered_repo, "branch", "-q", "-D", "theirs")

        assert main(["next-id", "adr"]) == 0
        output = capsys.readouterr()
        assert output.out == "ADR-003\n"
        assert "origin/theirs" in output.err

    def test_on_another_branch_leaves_out_a_type_that_shares_the_pattern(
        self, numbered_repo, capsys
    ):
        committed(numbered_repo, numbered("adr", "ADR-001-retry.md"))
        git(numbered_repo, "switch", "-q", "-c", "feature")
        committed(numbered_repo, numbered("note", "ADR-005-aside.md"))
        git(numbered_repo, "switch", "-q", "-")

        assert main(["next-id", "adr"]) == 0
        assert capsys.readouterr().out == "ADR-002\n"

    def test_when_the_highest_id_is_on_this_branch_says_nothing_on_stderr(
        self, numbered_repo, capsys
    ):
        committed(numbered_repo, numbered("adr", "ADR-001-retry.md"))
        git(numbered_repo, "branch", "feature")

        assert main(["next-id", "adr"]) == 0
        assert capsys.readouterr().err == ""

    def test_counts_a_document_with_no_frontmatter_whose_place_supplies_the_type(
        self, numbered_repo, capsys
    ):
        write(
            numbered_repo,
            "doclife.toml",
            NUMBERED + '\n[[places]]\npath = "docs/ADRs/**"\ntypes = ["adr"]\n',
        )
        committed(
            numbered_repo,
            numbered("adr", "ADR-001-retry.md"),
            ("docs/ADRs/ADR-002-cache.md", "# ADR-002: Cache\n"),
        )

        assert main(["next-id", "adr"]) == 0
        assert capsys.readouterr().out == "ADR-003\n"

    def test_given_a_type_the_settings_do_not_have_exits_2_and_says_so(
        self, numbered_repo, capsys
    ):
        assert main(["next-id", "rfc"]) == 2
        assert "rfc" in capsys.readouterr().err

    def test_given_a_type_with_no_id_exits_2_and_says_so(self, numbered_repo, capsys):
        assert main(["next-id", "plan"]) == 2
        assert "plan" in capsys.readouterr().err

    def test_when_every_id_is_taken_exits_2_and_says_so(self, numbered_repo, capsys):
        committed(numbered_repo, numbered("adr", "ADR-999-last.md"))

        assert main(["next-id", "adr"]) == 2
        output = capsys.readouterr()
        assert output.out == ""
        assert "ADR-999" in output.err

    def test_given_a_settings_file_reads_ids_only_from_its_folder(
        self, numbered_repo, capsys
    ):
        write(numbered_repo, "cfg/doclife.toml", NUMBERED)
        committed(numbered_repo, numbered("adr", "ADR-004-retry.md"))
        git(numbered_repo, "branch", "feature")

        assert main(["next-id", "adr", "--config", "cfg/doclife.toml"]) == 0
        assert capsys.readouterr().out == "ADR-001\n"


class TestRuleCommand:
    def test_given_a_code_prints_its_explanation_and_exits_0(self, repo, capsys):
        assert main(["rule", "DL102"]) == 0
        assert capsys.readouterr().out == explain(MISSING_FIELD)

    def test_given_a_name_prints_the_same_explanation(self, repo, capsys):
        assert main(["rule", "missing-field"]) == 0
        assert capsys.readouterr().out == explain(MISSING_FIELD)

    def test_when_run_outside_a_repo_needs_no_settings(
        self, tmp_path, monkeypatch, capsys
    ):
        monkeypatch.chdir(tmp_path)

        assert main(["rule", "DL102"]) == 0
        assert capsys.readouterr().out == explain(MISSING_FIELD)

    @pytest.mark.parametrize("selector", ["DL999", "no-such-rule", "DL1", "dl102"])
    def test_given_no_single_rule_it_names_says_so_and_exits_2(
        self, repo, capsys, selector
    ):
        assert main(["rule", selector]) == 2
        output = capsys.readouterr()
        assert output.out == ""
        assert f"doclife: {selector!r} is not a rule code or name" in output.err

    def test_does_not_take_a_settings_file(self, repo, capsys):
        with pytest.raises(SystemExit) as exited:
            main(["rule", "--config", "doclife.toml", "DL102"])

        assert exited.value.code == 2
        assert "unrecognized arguments: --config" in capsys.readouterr().err


STALE = "---\ntype: plan\ndate_created: 2026-01-05\ndate_modified: 2026-03-02\n---\n"
STALE_MESSAGE = (
    "4:1: DL304 date_modified 2026-03-02 is older than the last commit"
    " (2026-06-01); run doclife stamp\n"
)


@pytest.fixture
def settings_below_top(git_repo):
    """A committed repo whose settings and stale plan are in cfg/ (#20)."""
    write(git_repo, "cfg/doclife.toml", 'include = ["**/*.md"]\n')
    write(git_repo, "cfg/plan.md", STALE)
    subprocess.run(["git", "add", "-A"], cwd=git_repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "docs"], cwd=git_repo, check=True)
    return git_repo


class TestSettingsBelowTheRepoTop:
    def test_when_found_from_their_folder_reports_a_stale_date(
        self, settings_below_top, monkeypatch, capsys
    ):
        monkeypatch.chdir(settings_below_top / "cfg")

        assert main(["check"], today=TODAY) == 1
        assert capsys.readouterr().out == "plan.md:" + STALE_MESSAGE

    def test_when_named_with_config_reports_a_stale_date(
        self, settings_below_top, capsys
    ):
        assert main(["check", "--config", "cfg/doclife.toml"], today=TODAY) == 1
        assert capsys.readouterr().out == "cfg/plan.md:" + STALE_MESSAGE

    @pytest.mark.parametrize(
        ("folder", "config"), [("cfg", []), (".", ["--config", "cfg/doclife.toml"])]
    )
    def test_github_annotations_give_paths_from_the_repo_top(
        self, settings_below_top, monkeypatch, capsys, folder, config
    ):
        monkeypatch.chdir(settings_below_top / folder)

        args = ["check", *config, "--output-format", "github"]
        assert main(args, today=TODAY) == 1
        assert capsys.readouterr().out.startswith(
            "::error file=cfg/plan.md,line=4,col=1,title=DL304::"
        )

    def test_when_not_asked_for_github_does_not_ask_git_for_the_prefix(
        self, settings_below_top, monkeypatch
    ):
        def not_needed(root):
            raise AssertionError("asked git for the prefix")

        monkeypatch.setattr("doclife.cli.repo_prefix", not_needed, raising=False)

        assert main(["check", "--config", "cfg/doclife.toml"], today=TODAY) == 1


class TestConfigOption:
    def test_given_a_settings_file_check_reads_paths_from_its_folder(
        self, checked_repo, capsys
    ):
        write(checked_repo, "other/strict.toml", CHECKED)
        write(checked_repo, "other/docs/plan.md", NO_OWNER)

        assert main(["check", "--config", "other/strict.toml"], today=TODAY) == 1
        assert capsys.readouterr().out == (
            "other/docs/plan.md:1:1: DL102 'owner' missing (required for type plan)\n"
        )

    def test_given_a_settings_file_stamp_uses_it(self, repo):
        write(repo, "all.toml", 'include = ["**/*.md"]\n')
        path = write(repo, "templates/plan.md", OLD)

        assert (
            main(["stamp", "--config", "all.toml", "templates/plan.md"], today=TODAY)
            == 0
        )
        assert path.read_text(encoding="utf-8") == NEW

    def test_given_a_settings_file_review_due_uses_it(self, reviewed_repo, capsys):
        write(reviewed_repo, "unreviewed.toml", SETTINGS)

        assert main(["review-due", "--config", "unreviewed.toml"], today=TODAY) == 0
        assert capsys.readouterr().out == ""

    @pytest.mark.parametrize("command", [["check"], ["stamp", "a.md"], ["review-due"]])
    def test_given_a_missing_file_says_so_and_exits_2(self, repo, capsys, command):
        [name, *paths] = command

        assert main([name, "--config", "missing.toml", *paths], today=TODAY) == 2
        assert "missing.toml" in capsys.readouterr().err


def locale_stream() -> io.TextIOWrapper:
    """A stream like Windows gives a piped Python: the locale's code page."""
    return io.TextIOWrapper(io.BytesIO(), encoding="cp1252", newline="")


def written(stream: io.TextIOWrapper) -> bytes:
    stream.flush()
    return stream.buffer.getvalue()


class TestOutputEncoding:
    def test_when_output_is_in_another_encoding_writes_paths_as_utf_8(
        self, checked_repo, monkeypatch
    ):
        write(checked_repo, "docs/café.md", NO_OWNER)
        stdout = locale_stream()
        monkeypatch.setattr("sys.stdout", stdout)

        main(["check"], today=TODAY)

        assert "docs/café.md:1:1: DL102".encode() in written(stdout)

    def test_when_messages_are_in_another_encoding_writes_them_as_utf_8(
        self, repo, monkeypatch
    ):
        write(repo, "docs/café.md", OLD)
        stderr = locale_stream()
        monkeypatch.setattr("sys.stderr", stderr)

        main(["stamp", "docs/café.md"], today=TODAY)

        assert "stamped docs/café.md".encode() in written(stderr)

    def test_when_output_cannot_change_encoding_still_writes_it(
        self, checked_repo, monkeypatch
    ):
        write(checked_repo, "docs/café.md", NO_OWNER)
        stdout = io.StringIO()
        monkeypatch.setattr("sys.stdout", stdout)

        assert main(["check"], today=TODAY) == 1
        assert "docs/café.md:1:1: DL102" in stdout.getvalue()


LABELLED = CHECKED.replace(
    '[[places]]\npath = "docs/**"',
    '[label]\nfield = "classification"\nvalues = ["public", "internal"]\n\n'
    '[[places]]\npath = "docs/ADRs/**"\ntypes = ["adr"]\nlabel = "public"\n\n'
    '[[places]]\npath = "docs/**"',
)


@pytest.fixture
def labelled_repo(checked_repo):
    """checked_repo with a label: its ADRs public by place, its plan internal
    by its own field."""
    (checked_repo / "doclife.toml").write_text(LABELLED, encoding="utf-8")
    plan = PLAN.replace("owner: sam\n", "owner: sam\nclassification: internal\n")
    write(checked_repo, "docs/plan.md", plan)
    return checked_repo


class TestListCommand:
    """What doclife resolves about each document, for other tools (#23)."""

    def test_with_json_writes_the_label_values_and_each_document(
        self, labelled_repo, capsys
    ):
        assert main(["list", "--output-format", "json"], today=TODAY) == 0

        assert json.loads(capsys.readouterr().out) == {
            "labels": ["public", "internal"],
            "documents": [
                {
                    "path": "docs/ADRs/ADR-001-retry.md",
                    "type": "adr",
                    "label": "public",
                    "id": "ADR-001",
                    "status": None,
                    "reviewed": False,
                },
                {
                    "path": "docs/plan.md",
                    "type": "plan",
                    "label": "internal",
                    "id": None,
                    "status": None,
                    "reviewed": False,
                },
            ],
        }

    def test_by_default_writes_a_tab_separated_line_per_document(
        self, labelled_repo, capsys
    ):
        assert main(["list"], today=TODAY) == 0

        assert capsys.readouterr().out == (
            "docs/ADRs/ADR-001-retry.md\tadr\tpublic\tADR-001\t-\tno\n"
            "docs/plan.md\tplan\tinternal\t-\t-\tno\n"
        )

    def test_given_no_label_table_writes_null_labels(self, checked_repo, capsys):
        assert main(["list", "--output-format", "json"], today=TODAY) == 0

        listing = json.loads(capsys.readouterr().out)
        assert listing["labels"] is None
        assert [d["label"] for d in listing["documents"]] == [None, None]

    def test_given_paths_lists_only_the_documents_among_them(
        self, labelled_repo, capsys
    ):
        assert main(["list", "docs/plan.md", "notes.txt"], today=TODAY) == 0

        assert capsys.readouterr().out == "docs/plan.md\tplan\tinternal\t-\t-\tno\n"

    def test_given_a_document_with_problems_lists_it_and_exits_0(
        self, labelled_repo, capsys
    ):
        write(labelled_repo, "docs/plan.md", NO_OWNER)

        assert main(["list"], today=TODAY) == 0
        assert "docs/plan.md\tplan\t-\t-\t-\tno\n" in capsys.readouterr().out

    def test_from_a_subfolder_shows_paths_from_there(
        self, labelled_repo, monkeypatch, capsys
    ):
        monkeypatch.chdir(labelled_repo / "docs")

        assert main(["list", "plan.md"], today=TODAY) == 0
        assert capsys.readouterr().out == "plan.md\tplan\tinternal\t-\t-\tno\n"

    def test_given_no_settings_file_exits_2(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)

        assert main(["list"], today=TODAY) == 2


BODY_ONLY = 'include = ["**/*.md"]\nmodified-on = "body"\n'


def plan(reviewed: str = "never", says: str = "Ship it.") -> str:
    """A plan modified on 2026-03-01."""
    return (
        "---\ntype: plan\ndate_created: 2026-03-01\ndate_modified: 2026-03-01\n"
        f"last_reviewed: {reviewed}\n---\n# Plan\n\n{says}\n"
    )


def committed_on(monkeypatch, root, day: str, *documents: tuple[str, str]) -> None:
    monkeypatch.setenv("GIT_AUTHOR_DATE", f"{day}T12:00:00")
    monkeypatch.setenv("GIT_COMMITTER_DATE", f"{day}T12:00:00")
    committed(root, *documents)


@pytest.fixture
def body_only_repo(git_repo, monkeypatch):
    """A repo whose date_modified moves only with the body, holding a plan
    added on 2026-03-01."""
    write(git_repo, "doclife.toml", BODY_ONLY)
    committed_on(monkeypatch, git_repo, "2026-03-01", ("plan.md", plan()))
    return git_repo


class TestStampWhenOnlyTheBodyCounts:
    """With modified-on = "body", stamp leaves a frontmatter-only edit
    alone (#28)."""

    def test_given_only_the_frontmatter_changed_leaves_the_file_alone(
        self, body_only_repo
    ):
        write(body_only_repo, "plan.md", plan(reviewed="2026-06-15"))

        assert main(["stamp", "plan.md"], today=TODAY) == 0

        assert "date_modified: 2026-03-01" in (body_only_repo / "plan.md").read_text()

    def test_given_the_body_changed_stamps_it(self, body_only_repo):
        write(body_only_repo, "plan.md", plan(says="Ship it on Friday."))

        assert main(["stamp", "plan.md"], today=TODAY) == 0

        assert "date_modified: 2026-06-15" in (body_only_repo / "plan.md").read_text()

    def test_given_a_new_file_stamps_it(self, body_only_repo):
        write(body_only_repo, "new.md", plan())

        assert main(["stamp", "new.md"], today=TODAY) == 0

        assert "date_modified: 2026-06-15" in (body_only_repo / "new.md").read_text()

    def test_given_a_staged_rename_with_the_same_body_leaves_it_alone(
        self, body_only_repo
    ):
        git(body_only_repo, "mv", "plan.md", "plans.md")

        assert main(["stamp", "plans.md"], today=TODAY) == 0

        assert "date_modified: 2026-03-01" in (body_only_repo / "plans.md").read_text()


class TestDl304WhenOnlyTheBodyCounts:
    """With modified-on = "body", DL304 compares date_modified with the last
    commit that changed the body (#28)."""

    def test_given_a_frontmatter_only_commit_since_passes(
        self, body_only_repo, monkeypatch, capsys
    ):
        committed_on(
            monkeypatch, body_only_repo, "2026-05-01", ("plan.md", plan("2026-05-01"))
        )

        assert main(["check"], today=TODAY) == 0

        assert "DL304" not in capsys.readouterr().out

    def test_given_a_body_commit_since_names_its_date(
        self, body_only_repo, monkeypatch, capsys
    ):
        committed_on(
            monkeypatch, body_only_repo, "2026-05-01", ("plan.md", plan(says="Hold."))
        )

        assert main(["check"], today=TODAY) == 1

        assert (
            "plan.md:4:1: DL304 date_modified 2026-03-01 is older than the last"
            " commit that changed its body (2026-05-01)"
        ) in capsys.readouterr().out

    def test_given_a_body_change_merged_from_a_branch_names_that_commits_date(
        self, body_only_repo, monkeypatch, capsys
    ):
        git(body_only_repo, "checkout", "-q", "-b", "side")
        committed_on(
            monkeypatch, body_only_repo, "2026-04-01", ("plan.md", plan(says="Hold."))
        )
        git(body_only_repo, "checkout", "-q", "-")
        committed_on(
            monkeypatch, body_only_repo, "2026-05-01", ("plan.md", plan("2026-05-01"))
        )
        git(body_only_repo, "merge", "-q", "--no-edit", "side")

        assert main(["check"], today=TODAY) == 1
        assert "last commit that changed its body (2026-04-01)" in (
            capsys.readouterr().out
        )

    def test_given_a_rename_since_that_kept_the_body_passes(
        self, body_only_repo, monkeypatch, capsys
    ):
        git(body_only_repo, "mv", "plan.md", "plans.md")
        committed_on(monkeypatch, body_only_repo, "2026-05-01")

        assert main(["check"], today=TODAY) == 0

        assert "DL304" not in capsys.readouterr().out

    def test_given_any_change_counts_a_frontmatter_only_commit_still_fails(
        self, body_only_repo, monkeypatch, capsys
    ):
        write(body_only_repo, "doclife.toml", 'include = ["**/*.md"]\n')
        committed_on(
            monkeypatch, body_only_repo, "2026-05-01", ("plan.md", plan("2026-05-01"))
        )

        assert main(["check"], today=TODAY) == 1

        assert (
            "DL304 date_modified 2026-03-01 is older than the last commit (2026-05-01)"
            in (capsys.readouterr().out)
        )


PER_STATUS = """include = ["**/*.md"]
review-after-days = 365

[types.policy]
review = true
statuses = ["Draft", "Active"]

[types.policy.status.Draft]
review = false
"""


def policy(status: str, *extra: str, says: str = "Take leave.") -> str:
    """A policy modified on 2026-03-01."""
    lines = "".join(f"{line}\n" for line in extra)
    return (
        "---\ntype: policy\ndate_created: 2026-03-01\ndate_modified: 2026-03-01\n"
        f"{lines}status: {status}\n---\n# Leave\n\n{says}\n"
    )


@pytest.fixture
def policy_repo(git_repo, monkeypatch):
    """A repo whose policies are reviewed once Active, holding a Draft added
    on 2026-03-01."""
    write(git_repo, "doclife.toml", PER_STATUS)
    committed_on(monkeypatch, git_repo, "2026-03-01", ("leave.md", policy("Draft")))
    return git_repo


class TestStampWhenADocumentBecomesReviewed:
    """Moving a document into a reviewed status is a review (#49, ADR-010)."""

    def test_given_a_move_into_a_reviewed_status_sets_last_reviewed_and_says_so(
        self, policy_repo, capsys
    ):
        write(policy_repo, "leave.md", policy("Active"))

        assert main(["stamp", "leave.md"], today=TODAY) == 0

        text = (policy_repo / "leave.md").read_text()
        assert "date_modified: 2026-06-15\nlast_reviewed: 2026-06-15\n" in text
        assert (
            "leave.md: last_reviewed set to 2026-06-15, as Active is reviewed\n"
            in capsys.readouterr().err
        )

    def test_given_the_move_also_sets_last_reviewed_keeps_the_persons_date(
        self, policy_repo
    ):
        write(policy_repo, "leave.md", policy("Active", "last_reviewed: 2026-06-01"))

        assert main(["stamp", "leave.md"], today=TODAY) == 0

        assert "last_reviewed: 2026-06-01\n" in (policy_repo / "leave.md").read_text()

    def test_given_an_edit_to_a_reviewed_document_leaves_last_reviewed(
        self, policy_repo, monkeypatch
    ):
        active = policy("Active", "last_reviewed: 2026-03-01")
        committed_on(monkeypatch, policy_repo, "2026-03-02", ("leave.md", active))
        edited = policy("Active", "last_reviewed: 2026-03-01", says="Take more.")
        write(policy_repo, "leave.md", edited)

        assert main(["stamp", "leave.md"], today=TODAY) == 0

        assert "last_reviewed: 2026-03-01\n" in (policy_repo / "leave.md").read_text()

    def test_given_a_new_reviewed_document_with_no_last_reviewed_sets_it(
        self, policy_repo
    ):
        write(policy_repo, "sick.md", policy("Active"))

        assert main(["stamp", "sick.md"], today=TODAY) == 0

        assert "last_reviewed: 2026-06-15\n" in (policy_repo / "sick.md").read_text()

    def test_given_only_the_body_counts_still_sets_last_reviewed(self, policy_repo):
        settings = PER_STATUS.replace("\n\n", '\nmodified-on = "body"\n\n', 1)
        write(policy_repo, "doclife.toml", settings)
        write(policy_repo, "leave.md", policy("Active"))

        assert main(["stamp", "leave.md"], today=TODAY) == 0

        text = (policy_repo / "leave.md").read_text()
        assert "date_modified: 2026-03-01\nlast_reviewed: 2026-06-15\n" in text


class TestListingWhetherReviewed:
    def test_given_a_reviewed_status_writes_the_status_and_yes(
        self, policy_repo, capsys
    ):
        write(policy_repo, "leave.md", policy("Active"))

        assert main(["list", "leave.md"], today=TODAY) == 0

        assert capsys.readouterr().out == "leave.md\tpolicy\t-\t-\tActive\tyes\n"


def a_plan(*extra: str) -> str:
    lines = "".join(f"{line}\n" for line in extra)
    return f"---\ntype: plan\n{lines}---\n# Plan\n"


def read(root, rel: str) -> str:
    return (root / rel).read_bytes().decode("utf-8")


@pytest.fixture
def backfill_repo(git_repo, monkeypatch):
    """A repo whose policies are reviewed once Active, holding a plan with
    no dates, added on 2026-03-01."""
    write(git_repo, "doclife.toml", PER_STATUS)
    committed_on(monkeypatch, git_repo, "2026-03-01", ("docs/plan.md", a_plan()))
    return git_repo


class TestBackfillCommand:
    """Adding the date fields a document is missing, from git (#44)."""

    def test_adds_the_date_it_was_added_and_today_as_modified_and_exits_0(
        self, backfill_repo
    ):
        assert main(["backfill"], today=TODAY) == 0

        assert read(backfill_repo, "docs/plan.md") == a_plan(
            "date_created: 2026-03-01", "date_modified: 2026-06-15"
        )

    def test_reports_each_field_it_adds_on_stderr(self, backfill_repo, capsys):
        main(["backfill"], today=TODAY)

        assert capsys.readouterr().err == (
            "docs/plan.md: date_created 2026-03-01\n"
            "docs/plan.md: date_modified 2026-06-15\n"
        )

    def test_given_a_renamed_document_dates_it_from_its_first_name(
        self, backfill_repo, monkeypatch
    ):
        git(backfill_repo, "mv", "docs/plan.md", "docs/roadmap.md")
        committed_on(monkeypatch, backfill_repo, "2026-05-01")

        main(["backfill"], today=TODAY)

        assert "date_created: 2026-03-01\n" in read(backfill_repo, "docs/roadmap.md")

    def test_a_second_run_changes_nothing_and_reports_nothing(
        self, backfill_repo, capsys
    ):
        main(["backfill"], today=TODAY)
        backfilled = read(backfill_repo, "docs/plan.md")
        capsys.readouterr()

        assert main(["backfill"], today=TODAY) == 0

        assert read(backfill_repo, "docs/plan.md") == backfilled
        assert capsys.readouterr().err == ""

    def test_keeps_a_date_the_document_already_has(self, backfill_repo, monkeypatch):
        dated = a_plan("date_created: 2025-01-05")
        committed_on(monkeypatch, backfill_repo, "2026-04-01", ("docs/dated.md", dated))

        main(["backfill"], today=TODAY)

        assert read(backfill_repo, "docs/dated.md") == a_plan(
            "date_created: 2025-01-05", "date_modified: 2026-06-15"
        )

    def test_given_a_document_with_no_commits_dates_it_today(self, backfill_repo):
        write(backfill_repo, "docs/new.md", a_plan())
        git(backfill_repo, "add", "docs/new.md")

        main(["backfill"], today=TODAY)

        assert read(backfill_repo, "docs/new.md") == a_plan(
            "date_created: 2026-06-15", "date_modified: 2026-06-15"
        )

    def test_given_a_document_with_no_frontmatter_adds_a_block(
        self, backfill_repo, monkeypatch
    ):
        committed_on(
            monkeypatch, backfill_repo, "2026-04-01", ("docs/bare.md", "# Bare\n")
        )

        main(["backfill"], today=TODAY)

        assert read(backfill_repo, "docs/bare.md") == (
            "---\ndate_created: 2026-04-01\ndate_modified: 2026-06-15\n---\n# Bare\n"
        )

    def test_given_a_reviewed_document_adds_last_reviewed_never(
        self, backfill_repo, monkeypatch
    ):
        active = "---\ntype: policy\nstatus: Active\n---\n# Leave\n"
        committed_on(monkeypatch, backfill_repo, "2026-04-01", ("leave.md", active))

        main(["backfill"], today=TODAY)

        assert "last_reviewed: never\n" in read(backfill_repo, "leave.md")

    def test_given_a_document_not_yet_reviewed_adds_no_last_reviewed(
        self, backfill_repo, monkeypatch
    ):
        draft = "---\ntype: policy\nstatus: Draft\n---\n# Leave\n"
        committed_on(monkeypatch, backfill_repo, "2026-04-01", ("leave.md", draft))

        main(["backfill"], today=TODAY)

        assert "last_reviewed" not in read(backfill_repo, "leave.md")

    def test_given_paths_backfills_only_those(self, backfill_repo, monkeypatch):
        committed_on(
            monkeypatch, backfill_repo, "2026-04-01", ("docs/other.md", a_plan())
        )

        main(["backfill", "docs/other.md"], today=TODAY)

        assert read(backfill_repo, "docs/plan.md") == a_plan()
        assert "date_created: 2026-04-01\n" in read(backfill_repo, "docs/other.md")

    def test_leaves_a_file_that_is_not_a_document(self, backfill_repo, monkeypatch):
        committed_on(monkeypatch, backfill_repo, "2026-04-01", ("notes.txt", a_plan()))

        main(["backfill"], today=TODAY)

        assert read(backfill_repo, "notes.txt") == a_plan()

    def test_keeps_a_byte_order_mark(self, backfill_repo, monkeypatch):
        committed_on(
            monkeypatch, backfill_repo, "2026-04-01", ("docs/bom.md", BOM + a_plan())
        )

        main(["backfill"], today=TODAY)

        assert read(backfill_repo, "docs/bom.md") == BOM + a_plan(
            "date_created: 2026-04-01", "date_modified: 2026-06-15"
        )

    def test_with_diff_prints_what_it_would_add_writes_nothing_and_exits_1(
        self, backfill_repo, capsys
    ):
        assert main(["backfill", "--diff"], today=TODAY) == 1

        assert capsys.readouterr().out == (
            "--- docs/plan.md\n+++ docs/plan.md\n@@ -1,4 +1,6 @@\n"
            " ---\n type: plan\n+date_created: 2026-03-01\n"
            "+date_modified: 2026-06-15\n ---\n # Plan\n"
        )
        assert read(backfill_repo, "docs/plan.md") == a_plan()

    def test_with_diff_and_nothing_to_add_prints_nothing_and_exits_0(
        self, backfill_repo, capsys
    ):
        main(["backfill"], today=TODAY)
        capsys.readouterr()

        assert main(["backfill", "--diff"], today=TODAY) == 0

        assert capsys.readouterr().out == ""

    def test_given_a_document_a_shallow_clone_cannot_date_leaves_it_and_exits_1(
        self, backfill_repo, monkeypatch, capsys
    ):
        committed_on(
            monkeypatch, backfill_repo, "2026-04-01", ("docs/other.md", a_plan())
        )
        monkeypatch.setattr(
            "doclife.cli.added_dates",
            lambda root: {
                "doclife.toml": None,
                "docs/plan.md": None,
                "docs/other.md": date(2026, 4, 1),
            },
        )

        assert main(["backfill"], today=TODAY) == 1

        assert read(backfill_repo, "docs/plan.md") == a_plan()
        assert "date_created: 2026-04-01\n" in read(backfill_repo, "docs/other.md")
        err = capsys.readouterr().err
        assert "docs/plan.md" in err
        assert "fetch-depth: 0" in err


class TestBackfillWhenOnlyTheBodyCounts:
    """With modified-on = "body", date_modified is when the body last
    changed (#28, #44)."""

    @pytest.fixture
    def history(self, git_repo, monkeypatch):
        """A plan added on 2026-03-01, its body changed on 2026-04-01 and its
        frontmatter on 2026-05-01."""
        write(git_repo, "doclife.toml", BODY_ONLY)
        committed_on(monkeypatch, git_repo, "2026-03-01", ("plan.md", a_plan()))
        committed_on(
            monkeypatch, git_repo, "2026-04-01", ("plan.md", a_plan() + "More.\n")
        )
        changed = a_plan("owner: sam") + "More.\n"
        committed_on(monkeypatch, git_repo, "2026-05-01", ("plan.md", changed))
        return git_repo

    def test_dates_date_modified_from_the_last_commit_that_changed_the_body(
        self, history
    ):
        main(["backfill"], today=TODAY)

        assert (
            read(history, "plan.md")
            == a_plan(
                "owner: sam", "date_created: 2026-03-01", "date_modified: 2026-04-01"
            )
            + "More.\n"
        )

    def test_given_a_body_change_not_yet_committed_dates_it_today(self, history):
        write(history, "plan.md", a_plan("owner: sam") + "Even more.\n")

        main(["backfill"], today=TODAY)

        assert "date_modified: 2026-06-15\n" in read(history, "plan.md")


class TestReviewDueFormats:
    """review-due as json, for tools, and markdown, for an issue (#32)."""

    def test_when_asked_for_json_writes_each_with_its_reason(
        self, reviewed_repo, capsys
    ):
        assert main(["review-due", "--output-format", "json"], today=TODAY) == 1

        assert json.loads(capsys.readouterr().out) == [
            {
                "path": "docs/old.md",
                "last_reviewed": None,
                "days": None,
                "reason": "never",
            }
        ]

    def test_when_asked_for_markdown_writes_a_checklist_from_the_repo_top(
        self, reviewed_repo, monkeypatch, capsys
    ):
        monkeypatch.setattr("doclife.cli.repo_prefix", lambda root: "")
        monkeypatch.chdir(reviewed_repo / "docs")

        assert main(["review-due", "--output-format", "markdown"], today=TODAY) == 1

        assert capsys.readouterr().out == (
            "- [ ] [docs/old.md](docs/old.md) (never reviewed)\n"
        )

    def test_when_asked_for_markdown_puts_the_settings_folder_first(
        self, reviewed_repo, monkeypatch, capsys
    ):
        monkeypatch.setattr("doclife.cli.repo_prefix", lambda root: "cfg/")

        main(["review-due", "--output-format", "markdown"], today=TODAY)

        assert capsys.readouterr().out == (
            "- [ ] [cfg/docs/old.md](cfg/docs/old.md) (never reviewed)\n"
        )

    def test_when_asked_for_text_does_not_ask_git_for_the_prefix(
        self, reviewed_repo, monkeypatch
    ):
        def not_needed(root):
            raise AssertionError("repo_prefix called")

        monkeypatch.setattr("doclife.cli.repo_prefix", not_needed)

        assert main(["review-due"], today=TODAY) == 1

    def test_when_asked_for_an_unknown_format_exits_2(self, reviewed_repo, capsys):
        with pytest.raises(SystemExit) as exited:
            main(["review-due", "--output-format", "github"], today=TODAY)

        assert exited.value.code == 2
