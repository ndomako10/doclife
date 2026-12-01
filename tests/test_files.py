"""Which files are documents: the settings' include and exclude."""

from doclife.files import is_document
from doclife.settings import Settings

SETTINGS = Settings(include=("**/*.md",), exclude=("**/README.md", "templates/**"))


class TestIsDocument:
    def test_given_a_path_include_matches_is_a_document(self):
        assert is_document("docs/leave.md", SETTINGS)

    def test_given_a_path_include_does_not_match_is_not(self):
        assert not is_document("src/app.py", SETTINGS)

    def test_given_a_path_exclude_matches_is_not_even_when_included(self):
        assert not is_document("docs/README.md", SETTINGS)
        assert not is_document("templates/policy.md", SETTINGS)
