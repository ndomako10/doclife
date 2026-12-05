"""Writing the documents due for review in each output format (#32,
ADR-002)."""

import json
from datetime import date

import pytest

from doclife.output import DUE_FORMATS, render_due
from doclife.review import Due

TODAY = date(2026, 6, 15)
NEVER_REVIEWED = Due("docs/old.md", None)
OVERDUE = Due("docs/leave.md", date(2025, 3, 2))


@pytest.fixture
def root(tmp_path, monkeypatch):
    """The repo root, as the current folder."""
    monkeypatch.chdir(tmp_path)
    return tmp_path


def from_subfolder(root, monkeypatch) -> None:
    (root / "docs").mkdir()
    monkeypatch.chdir(root / "docs")


class TestDueFormats:
    def test_offers_text_json_and_markdown_with_text_first(self):
        assert DUE_FORMATS == ("text", "json", "markdown")


class TestDueText:
    def test_writes_a_line_each_with_the_date_and_how_long_ago(self, root):
        assert render_due([NEVER_REVIEWED, OVERDUE], "text", root, TODAY) == (
            "docs/old.md: never reviewed\n"
            "docs/leave.md: last reviewed 2025-03-02, 470 days ago\n"
        )

    def test_given_none_writes_nothing(self, root):
        assert render_due([], "text", root, TODAY) == ""


class TestDueJson:
    def test_writes_each_with_its_date_days_and_reason(self, root):
        written = render_due([NEVER_REVIEWED, OVERDUE], "json", root, TODAY)

        assert json.loads(written) == [
            {
                "path": "docs/old.md",
                "last_reviewed": None,
                "days": None,
                "reason": "never",
            },
            {
                "path": "docs/leave.md",
                "last_reviewed": "2025-03-02",
                "days": 470,
                "reason": "overdue",
            },
        ]

    def test_given_none_writes_an_empty_list(self, root):
        assert json.loads(render_due([], "json", root, TODAY)) == []

    def test_when_run_from_a_subfolder_shows_paths_from_there(self, root, monkeypatch):
        from_subfolder(root, monkeypatch)

        written = render_due([NEVER_REVIEWED], "json", root, TODAY)

        assert json.loads(written)[0]["path"] == "old.md"


class TestDueMarkdown:
    def test_writes_a_checklist_line_each_linking_the_document(self, root):
        assert render_due([NEVER_REVIEWED, OVERDUE], "markdown", root, TODAY) == (
            "- [ ] [docs/old.md](docs/old.md) (never reviewed)\n"
            "- [ ] [docs/leave.md](docs/leave.md) (last reviewed: 2025-03-02)\n"
        )

    def test_given_none_writes_nothing(self, root):
        assert render_due([], "markdown", root, TODAY) == ""

    def test_when_run_from_a_subfolder_still_shows_paths_from_the_repo_root(
        self, root, monkeypatch
    ):
        from_subfolder(root, monkeypatch)

        assert render_due([NEVER_REVIEWED], "markdown", root, TODAY) == (
            "- [ ] [docs/old.md](docs/old.md) (never reviewed)\n"
        )

    def test_given_the_settings_folder_prefix_puts_it_before_each_path(self, root):
        written = render_due([NEVER_REVIEWED], "markdown", root, TODAY, prefix="cfg/")

        assert written == "- [ ] [cfg/docs/old.md](cfg/docs/old.md) (never reviewed)\n"

    def test_escapes_brackets_in_the_text_and_spaces_in_the_link(self, root):
        due = Due("docs/[draft] my plan.md", None)

        assert render_due([due], "markdown", root, TODAY) == (
            r"- [ ] [docs/\[draft\] my plan.md](docs/%5Bdraft%5D%20my%20plan.md)"
            " (never reviewed)\n"
        )
