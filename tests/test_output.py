"""Writing diagnostics in each output format (ADR-002)."""

import json
from pathlib import Path

import pytest

from doclife.output import FORMATS, render
from doclife.rules import MISSING_FIELD, UNKNOWN_STATUS, Diagnostic

MISSING = Diagnostic(
    Path("docs/plan.md"), MISSING_FIELD, "'owner' missing (required for type plan)", 3
)


@pytest.fixture
def root(tmp_path, monkeypatch):
    """The repo root, as the current folder."""
    monkeypatch.chdir(tmp_path)
    return tmp_path


def from_subfolder(root, monkeypatch) -> None:
    (root / "notes").mkdir()
    monkeypatch.chdir(root / "notes")


class TestFormats:
    def test_offers_text_json_and_github_with_text_first(self):
        assert FORMATS == ("text", "json", "github")


class TestText:
    def test_given_diagnostics_writes_one_line_each(self, root):
        assert render([MISSING], "text", root) == (
            "docs/plan.md:3:1: DL102 'owner' missing (required for type plan)\n"
        )

    def test_given_none_writes_nothing(self, root):
        assert render([], "text", root) == ""

    def test_given_a_prefix_still_shows_paths_from_the_current_folder(self, root):
        assert render([MISSING], "text", root, prefix="cfg/").startswith(
            "docs/plan.md:3:1:"
        )


class TestJson:
    def test_given_diagnostics_writes_a_list_of_objects(self, root):
        assert json.loads(render([MISSING], "json", root)) == [
            {
                "path": "docs/plan.md",
                "line": 3,
                "column": 1,
                "code": "DL102",
                "name": "missing-field",
                "message": "'owner' missing (required for type plan)",
            }
        ]

    def test_given_none_writes_an_empty_list(self, root):
        assert json.loads(render([], "json", root)) == []

    def test_when_run_from_a_subfolder_shows_paths_from_there(self, root, monkeypatch):
        from_subfolder(root, monkeypatch)

        [entry] = json.loads(render([MISSING], "json", root))

        assert entry["path"] == "../docs/plan.md"

    def test_given_a_prefix_still_shows_paths_from_the_current_folder(self, root):
        [entry] = json.loads(render([MISSING], "json", root, prefix="cfg/"))

        assert entry["path"] == "docs/plan.md"


class TestGithub:
    def test_given_diagnostics_writes_an_error_annotation_each(self, root):
        assert render([MISSING], "github", root) == (
            "::error file=docs/plan.md,line=3,col=1,title=DL102::"
            "'owner' missing (required for type plan)\n"
        )

    def test_given_none_writes_nothing(self, root):
        assert render([], "github", root) == ""

    def test_when_run_from_a_subfolder_still_shows_paths_from_the_repo_root(
        self, root, monkeypatch
    ):
        from_subfolder(root, monkeypatch)

        assert "file=docs/plan.md," in render([MISSING], "github", root)

    def test_given_the_settings_folder_prefix_puts_it_before_each_path(self, root):
        output = render([MISSING], "github", root, prefix="cfg/")

        assert output.startswith("::error file=cfg/docs/plan.md,")

    def test_escapes_percent_and_line_breaks_in_the_message(self, root):
        diagnostic = Diagnostic(
            Path("docs/memo.md"), UNKNOWN_STATUS, "status '50%\r\nsent'", 2
        )

        assert render([diagnostic], "github", root).endswith(
            "::status '50%25%0D%0Asent'\n"
        )

    def test_escapes_commas_and_colons_in_the_file_name(self, root):
        diagnostic = Diagnostic(Path("docs/a,b:c.md"), MISSING_FIELD, "x", 1)

        assert "file=docs/a%2Cb%3Ac.md," in render([diagnostic], "github", root)
