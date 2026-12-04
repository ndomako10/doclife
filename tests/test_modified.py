"""The date a document's body last changed, from its commits in git (#28)."""

from datetime import date

from doclife.modified import last_body_change

MARCH, APRIL, MAY = date(2026, 3, 1), date(2026, 4, 1), date(2026, 5, 1)


def doc(says: str, reviewed: str = "never") -> str:
    return f"---\ntype: plan\nlast_reviewed: {reviewed}\n---\n# Plan\n\n{says}\n"


class TestLastBodyChange:
    def test_given_only_frontmatter_changed_since_returns_the_body_changes_date(self):
        history = [
            (MAY, doc("Ship it."), doc("Ship it.", "2026-05-01")),
            (APRIL, doc("Draft."), doc("Ship it.")),
            (MARCH, None, doc("Draft.")),
        ]

        assert last_body_change(history) == APRIL

    def test_given_the_newest_commit_changed_the_body_returns_its_date(self):
        history = [(MAY, doc("Draft."), doc("Ship it.")), (MARCH, None, doc("Draft."))]

        assert last_body_change(history) == MAY

    def test_given_a_body_never_changed_returns_the_date_it_was_added(self):
        history = [
            (MAY, doc("Draft."), doc("Draft.", "2026-05-01")),
            (MARCH, None, doc("Draft.")),
        ]

        assert last_body_change(history) == MARCH

    def test_given_a_change_of_line_endings_only_does_not_count_it(self):
        history = [
            (MAY, doc("Draft."), doc("Draft.").replace("\n", "\r\n")),
            (MARCH, None, doc("Draft.")),
        ]

        assert last_body_change(history) == MARCH

    def test_given_a_shallow_clones_boundary_where_the_change_would_be_returns_none(
        self,
    ):
        history = [
            (MAY, doc("Draft."), doc("Draft.", "2026-05-01")),
            (None, None, doc("Draft.")),  # git can't date a boundary (#41)
        ]

        assert last_body_change(history) is None

    def test_given_no_commits_returns_none(self):
        assert last_body_change([]) is None
