from datetime import date
from importlib.metadata import version

import pytest

from doclife.cli import main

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
