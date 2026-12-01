from datetime import date
from importlib.metadata import version

import pytest

from doclife.cli import main
from doclife.git import GitError

TODAY = date(2026, 6, 15)
SETTINGS = 'include = ["**/*.md"]\nexclude = ["templates/**"]\n'
OLD = "---\ntype: plan\ndate_modified: 2026-03-02\n---\n# A\n"
NEW = "---\ntype: plan\ndate_modified: 2026-06-15\n---\n# A\n"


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
    'include = ["**/*.md"]\nreview_after_days = 365\n[types.policy]\nreview = true\n'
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


class TestReviewDueCommand:
    def test_when_documents_are_due_lists_them_on_stdout_and_exits_1(
        self, reviewed_repo, capsys
    ):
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
