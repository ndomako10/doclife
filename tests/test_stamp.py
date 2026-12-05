"""Setting a document's date_modified, or last_reviewed, to today."""

from datetime import date

from doclife.frontmatter import MODIFIED, REVIEWED
from doclife.stamp import stamp_file, stamp_text

TODAY = date(2026, 6, 15)
BOM = b"\xef\xbb\xbf"  # UTF-8's byte order mark, as some Windows editors save


class TestStampText:
    def test_given_an_older_date_modified_replaces_it_in_place(self):
        text = "---\ntype: plan\ndate_modified: 2026-03-02\ntags: [a]\n---\n# A\n"

        assert stamp_text(text, TODAY) == (
            "---\ntype: plan\ndate_modified: 2026-06-15\ntags: [a]\n---\n# A\n"
        )

    def test_given_a_quoted_date_modified_replaces_the_whole_value(self):
        text = '---\ndate_modified: "2026-03-02"\n---\n'

        assert stamp_text(text, TODAY) == "---\ndate_modified: 2026-06-15\n---\n"

    def test_given_no_date_modified_inserts_it_after_date_created(self):
        text = "---\ntype: plan\ndate_created: 2026-01-05\ntags: [a]\n---\n"

        assert stamp_text(text, TODAY) == (
            "---\ntype: plan\ndate_created: 2026-01-05\ndate_modified: 2026-06-15\n"
            "tags: [a]\n---\n"
        )

    def test_given_neither_date_inserts_it_before_the_closing_line(self):
        text = "---\ntype: plan\n---\n# A\n"

        assert stamp_text(text, TODAY) == (
            "---\ntype: plan\ndate_modified: 2026-06-15\n---\n# A\n"
        )

    def test_given_a_document_already_stamped_today_returns_none(self):
        assert stamp_text("---\ndate_modified: 2026-06-15\n---\n", TODAY) is None

    def test_given_no_frontmatter_returns_none(self):
        assert stamp_text("# A\n", TODAY) is None

    def test_given_windows_line_endings_keeps_them(self):
        text = "---\r\ntype: plan\r\ndate_modified: 2026-03-02\r\n---\r\n# A\r\n"

        assert stamp_text(text, TODAY) == (
            "---\r\ntype: plan\r\ndate_modified: 2026-06-15\r\n---\r\n# A\r\n"
        )

    def test_given_windows_line_endings_inserts_with_them_too(self):
        text = "---\r\ntype: plan\r\n---\r\n"

        assert stamp_text(text, TODAY) == (
            "---\r\ntype: plan\r\ndate_modified: 2026-06-15\r\n---\r\n"
        )

    def test_given_no_final_newline_leaves_the_end_as_it_was(self):
        text = "---\ndate_modified: 2026-03-02\n---\n# A"

        assert stamp_text(text, TODAY) == "---\ndate_modified: 2026-06-15\n---\n# A"


class TestStampingLastReviewed:
    """Becoming reviewable sets last_reviewed to today (#49, ADR-010)."""

    def test_given_last_reviewed_replaces_it_in_place(self):
        text = "---\nlast_reviewed: never\nstatus: Active\n---\n"

        assert stamp_text(text, TODAY, (REVIEWED,)) == (
            "---\nlast_reviewed: 2026-06-15\nstatus: Active\n---\n"
        )

    def test_given_no_last_reviewed_inserts_it_after_date_modified(self):
        text = "---\ndate_modified: 2026-03-02\nstatus: Active\n---\n"

        assert stamp_text(text, TODAY, (REVIEWED,)) == (
            "---\ndate_modified: 2026-03-02\nlast_reviewed: 2026-06-15\n"
            "status: Active\n---\n"
        )

    def test_given_no_dates_inserts_it_before_the_closing_line(self):
        text = "---\nstatus: Active\n---\n# A\n"

        assert stamp_text(text, TODAY, (REVIEWED,)) == (
            "---\nstatus: Active\nlast_reviewed: 2026-06-15\n---\n# A\n"
        )

    def test_given_both_fields_sets_each_in_order(self):
        text = "---\ndate_created: 2026-01-05\nstatus: Active\n---\n"

        assert stamp_text(text, TODAY, (MODIFIED, REVIEWED)) == (
            "---\ndate_created: 2026-01-05\ndate_modified: 2026-06-15\n"
            "last_reviewed: 2026-06-15\nstatus: Active\n---\n"
        )

    def test_given_last_reviewed_already_today_returns_none(self):
        text = "---\nlast_reviewed: 2026-06-15\n---\n"

        assert stamp_text(text, TODAY, (REVIEWED,)) is None


class TestStampFile:
    def test_given_an_older_date_rewrites_the_file_and_says_so(self, tmp_path):
        path = tmp_path / "a.md"
        path.write_bytes(b"---\r\ndate_modified: 2026-03-02\r\n---\r\n")

        assert stamp_file(path, TODAY) is True
        assert path.read_bytes() == b"---\r\ndate_modified: 2026-06-15\r\n---\r\n"

    def test_given_a_file_already_stamped_leaves_it_untouched(self, tmp_path):
        path = tmp_path / "a.md"
        path.write_bytes(b"---\ndate_modified: 2026-06-15\n---\n")
        before = path.stat().st_mtime_ns

        assert stamp_file(path, TODAY) is False
        assert path.stat().st_mtime_ns == before

    def test_given_a_file_that_starts_with_a_bom_stamps_it_and_keeps_the_bom(
        self, tmp_path
    ):
        path = tmp_path / "a.md"
        path.write_bytes(BOM + b"---\ndate_modified: 2026-03-02\n---\n")

        assert stamp_file(path, TODAY) is True
        assert path.read_bytes() == BOM + b"---\ndate_modified: 2026-06-15\n---\n"

    def test_given_a_file_with_no_bom_does_not_add_one(self, tmp_path):
        path = tmp_path / "a.md"
        path.write_bytes(b"---\ndate_modified: 2026-03-02\n---\n")

        stamp_file(path, TODAY)

        assert path.read_bytes() == b"---\ndate_modified: 2026-06-15\n---\n"
