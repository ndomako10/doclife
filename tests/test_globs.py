"""Glob patterns, as git's pathspec `glob` magic reads them."""

import pytest

from doclife.globs import glob_match


class TestGlobMatch:
    @pytest.mark.parametrize(
        ("pattern", "path"),
        [
            ("*.md", "leave.md"),
            ("docs/*.md", "docs/leave.md"),
            ("docs/ADR-00?-*.md", "docs/ADR-001-retry.md"),
            ("docs/[ab].md", "docs/a.md"),
            ("**/README.md", "README.md"),
            ("**/README.md", "docs/ADRs/README.md"),
            ("docs/**", "docs/a.md"),
            ("docs/**", "docs/ADRs/ADR-001-retry.md"),
            ("docs/**/a.md", "docs/a.md"),
            ("docs/**/a.md", "docs/x/y/a.md"),
            ("**", "any/depth/a.md"),
        ],
    )
    def test_given_a_path_the_pattern_describes_matches(self, pattern, path):
        assert glob_match(pattern, path)

    @pytest.mark.parametrize(
        ("pattern", "path", "why"),
        [
            ("*.md", "docs/leave.md", "anchored at the repo root"),
            ("docs/*.md", "docs/ADRs/a.md", "* doesn't cross a folder"),
            ("docs/?.md", "docs//.md", "? doesn't match a slash"),
            ("docs/[ab].md", "docs/c.md", "not in the bracket"),
            ("docs/**", "docs", "/** is everything inside, not the folder"),
            ("docs/**/a.md", "docs/xa.md", "**/ is whole folders"),
            ("docs/*.md", "other/docs/a.md", "anchored at the repo root"),
        ],
    )
    def test_given_a_path_the_pattern_does_not_describe_does_not_match(
        self, pattern, path, why
    ):
        assert not glob_match(pattern, path), why

    @pytest.mark.parametrize("pattern", ["docs/**.md", "a**/b", "***/a"])
    def test_given_asterisks_that_are_not_a_whole_folder_rejects_the_pattern(
        self, pattern
    ):
        with pytest.raises(ValueError, match=r"\*\*"):
            glob_match(pattern, "docs/a.md")
