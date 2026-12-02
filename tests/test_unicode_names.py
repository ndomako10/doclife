"""File names with accents, through real git (#14).

An accented letter can be one code point, composed (NFC), or a letter and
a combining accent, decomposed (NFD). They look the same and compare
different. Linux and Windows keep whichever form a name was created in;
git on macOS gives names back composed. These tests run real git, since
what matters is the form git hands doclife.
"""

import os
import subprocess
from datetime import date

import pytest

from doclife.cli import main
from doclife.git import tracked_files

TODAY = date(2026, 6, 15)
COMPOSED = "caf\u00e9"  # the accent as one code point
DECOMPOSED = "cafe\u0301"  # e, then a combining acute accent
COMMITTED = "2026-06-01T12:00:00"
DATES = "date_created: 2026-01-05\ndate_modified: 2026-06-01\n"

SETTINGS = """include = ["**/*.md"]
exclude = ["**/README.md"]

[[places]]
path = "docs/{folder}/**"
types = ["adr", "plan"]

[types.adr]
id = "ADR-NNN"
index = "docs/{folder}/README.md"

[types.plan]
required = ["owner"]
"""


def adr(name: str) -> str:
    return f"---\ntype: adr\n{DATES}---\n# {name[:7]}: Coffee\n"


@pytest.fixture
def git_repo(tmp_path, monkeypatch):
    """An empty git repo as the current folder; commits get a fixed date."""
    for key, value in {
        "GIT_AUTHOR_NAME": "Test",
        "GIT_AUTHOR_EMAIL": "test@example.com",
        "GIT_COMMITTER_NAME": "Test",
        "GIT_COMMITTER_EMAIL": "test@example.com",
        "GIT_AUTHOR_DATE": COMMITTED,
        "GIT_COMMITTER_DATE": COMMITTED,
    }.items():
        monkeypatch.setenv(key, value)
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    monkeypatch.chdir(tmp_path)
    return tmp_path


def commit(root, files: dict[str, str], folder: str = "adrs") -> None:
    """Write doclife.toml and the files, then commit them all."""
    files = {"doclife.toml": SETTINGS.format(folder=folder), **files}
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="")
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "docs"], cwd=root, check=True)


class TestIndexEntries:
    @pytest.mark.parametrize(
        ("on_disk", "in_index"),
        [(DECOMPOSED, COMPOSED), (COMPOSED, DECOMPOSED)],
        ids=["decomposed file, composed entry", "composed file, decomposed entry"],
    )
    def test_given_a_name_in_either_form_finds_it_in_the_index(
        self, git_repo, capsys, on_disk, in_index
    ):
        name = f"ADR-001-{on_disk}.md"
        commit(
            git_repo,
            {
                f"docs/adrs/{name}": adr(name),
                "docs/adrs/README.md": f"- ADR-001-{in_index}.md\n",
            },
        )

        assert main(["check"], today=TODAY) == 0
        assert capsys.readouterr().out == ""


class TestPlaces:
    def test_given_a_composed_glob_matches_a_decomposed_folder(self, git_repo, capsys):
        commit(
            git_repo,
            {
                f"docs/{DECOMPOSED}/ADR-001-retry.md": adr("ADR-001"),
                f"docs/{DECOMPOSED}/README.md": "- ADR-001-retry.md\n",
            },
            folder=COMPOSED,
        )

        assert main(["check"], today=TODAY) == 0
        assert capsys.readouterr().out == ""


class TestPrintedPaths:
    def test_given_a_problem_prints_the_path_as_git_lists_it(self, git_repo, capsys):
        commit(
            git_repo,
            {
                f"docs/adrs/{DECOMPOSED}.md": f"---\ntype: plan\n{DATES}---\n",
            },
        )
        [listed] = [n for n in tracked_files(git_repo) if n.startswith("docs/")]

        assert main(["check"], today=TODAY) == 1
        assert capsys.readouterr().out == (
            f"{listed}:1:1: DL102 'owner' missing (required for type plan)\n"
        )
        assert os.path.exists(listed)
