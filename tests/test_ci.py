"""CI's checks on doclife itself. YAML isn't in the standard library, so
these tests read the workflow with patterns, as test_release does."""

import re
from pathlib import Path

CI = Path(__file__).resolve().parents[1] / ".github/workflows/ci.yml"


def job(name: str) -> str:
    """A job's block of ci.yml, up to the next job."""
    match = re.search(
        rf"^  {name}:\n(.*?)(?=^  [\w-]+:\n|\Z)",
        CI.read_text(encoding="utf-8"),
        re.MULTILINE | re.DOTALL,
    )
    return match.group(1) if match else ""


class TestLintChecksDoclifesOwnDocs:
    """The lint job runs the working tree's doclife over its own docs, as
    the pre-commit hook does (#40)."""

    def test_installs_doclife_from_the_working_tree(self):
        assert "pip install --no-index --no-deps --no-build-isolation -e ." in job(
            "lint"
        )

    def test_checks_the_docs_with_annotations_on_the_changed_lines(self):
        assert "doclife check --output-format github" in job("lint")

    def test_fetches_the_full_history_so_every_file_has_its_commit_date(self):
        assert "fetch-depth: 0" in job("lint")
