"""The hooks other repos use from doclife by rev (#5).

pre-commit reads `.pre-commit-hooks.yaml` from doclife's repo. YAML isn't
in the standard library, so these tests read the few keys they need with
patterns, as test_tool_versions does.
"""

import re
import subprocess
import tomllib
from datetime import date
from pathlib import Path

import pytest

from doclife.cli import main

ROOT = Path(__file__).parent.parent
HOOKS_FILE = ROOT / ".pre-commit-hooks.yaml"
TODAY = date(2026, 6, 15)
PLAN = (
    f"---\ntype: plan\ndate_created: 2026-01-05\ndate_modified: {TODAY}\n---\n# Plan\n"
)


def hooks() -> dict[str, str]:
    """Each hook's block of the file, by id."""
    blocks = re.split(
        r"^- ", HOOKS_FILE.read_text(encoding="utf-8"), flags=re.MULTILINE
    )
    found = {}
    for block in blocks[1:]:
        hook_id = re.search(r"^id:\s*(\S+)", block, re.MULTILINE)
        found[hook_id.group(1)] = block
    return found


def key(block: str, name: str) -> str | None:
    match = re.search(rf"^\s*{name}:\s*(.+?)\s*$", block, re.MULTILINE)
    return match and match.group(1)


def console_scripts() -> dict[str, str]:
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    return pyproject["project"]["scripts"]


class TestHooksFile:
    def test_publishes_a_stamp_hook_and_a_check_hook(self):
        assert set(hooks()) == {"doclife-stamp", "doclife-check"}

    @pytest.mark.parametrize("hook_id", ["doclife-stamp", "doclife-check"])
    def test_each_hook_installs_doclife_as_a_python_package(self, hook_id):
        assert key(hooks()[hook_id], "language") == "python"

    @pytest.mark.parametrize("hook_id", ["doclife-stamp", "doclife-check"])
    def test_each_hook_runs_on_markdown_files_only(self, hook_id):
        assert key(hooks()[hook_id], "types") == "[markdown]"

    @pytest.mark.parametrize("hook_id", ["doclife-stamp", "doclife-check"])
    def test_each_hook_is_passed_the_staged_file_names(self, hook_id):
        assert key(hooks()[hook_id], "pass_filenames") in (None, "true")

    @pytest.mark.parametrize("hook_id", ["doclife-stamp", "doclife-check"])
    def test_each_hook_runs_the_installed_doclife_command(self, hook_id):
        command = key(hooks()[hook_id], "entry").split()[0]

        assert command in console_scripts()


class TestHookEntries:
    @pytest.mark.parametrize(
        ("hook_id", "subcommand"),
        [("doclife-stamp", "stamp"), ("doclife-check", "check")],
    )
    def test_runs_the_matching_subcommand(self, hook_id, subcommand):
        assert key(hooks()[hook_id], "entry").split()[1:] == [subcommand]

    @pytest.mark.parametrize("hook_id", ["doclife-stamp", "doclife-check"])
    def test_given_a_staged_document_that_follows_the_settings_exits_0(
        self, hook_id, git_repo
    ):
        (git_repo / "doclife.toml").write_text('include = ["**/*.md"]\n')
        (git_repo / "plan.md").write_text(PLAN)
        subprocess.run(["git", "add", "-A"], cwd=git_repo, check=True)
        argv = key(hooks()[hook_id], "entry").split()[1:]

        assert main([*argv, "plan.md"], today=TODAY) == 0
