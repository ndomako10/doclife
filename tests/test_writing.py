"""Writing into a document or an index file, keeping how it was saved."""

import pytest

from doclife.writing import INDEX_MARKER, add_index_entries, set_fields

ENTRY = "- [ADR-003: Cache](ADR-003-cache.md)"


class TestAddIndexEntries:
    """Lines `check --fix` adds below an index's marker (ADR-002)."""

    def test_given_a_list_after_the_marker_adds_the_entry_after_its_last_item(self):
        text = f"# ADRs\n\n{INDEX_MARKER}\n- [ADR-001](a.md)\n- [ADR-002](b.md)\n"

        assert add_index_entries(text, [ENTRY]) == (
            f"# ADRs\n\n{INDEX_MARKER}\n- [ADR-001](a.md)\n- [ADR-002](b.md)\n{ENTRY}\n"
        )

    def test_given_text_after_the_list_adds_the_entry_before_it(self):
        text = f"{INDEX_MARKER}\n- [ADR-001](a.md)\n\n## Superseded\n\n- [Old](o.md)\n"

        assert add_index_entries(text, [ENTRY]) == (
            f"{INDEX_MARKER}\n- [ADR-001](a.md)\n{ENTRY}\n\n## Superseded\n\n"
            "- [Old](o.md)\n"
        )

    def test_given_nothing_after_the_marker_adds_the_entry_below_it(self):
        assert add_index_entries(f"# ADRs\n{INDEX_MARKER}\n", [ENTRY]) == (
            f"# ADRs\n{INDEX_MARKER}\n{ENTRY}\n"
        )

    def test_given_a_blank_line_before_the_list_keeps_the_list_together(self):
        text = f"{INDEX_MARKER}\n\n- [ADR-001](a.md)\n"

        assert add_index_entries(text, [ENTRY]) == (
            f"{INDEX_MARKER}\n\n- [ADR-001](a.md)\n{ENTRY}\n"
        )

    @pytest.mark.parametrize("item", ["* [A](a.md)", "1. [A](a.md)", "+ [A](a.md)"])
    def test_given_other_list_markers_treats_them_as_entries(self, item):
        text = f"{INDEX_MARKER}\n{item}\n\nText.\n"

        assert add_index_entries(text, [ENTRY]) == (
            f"{INDEX_MARKER}\n{item}\n{ENTRY}\n\nText.\n"
        )

    def test_given_an_item_running_onto_indented_lines_adds_after_them(self):
        text = f"{INDEX_MARKER}\n- [A](a.md)\n  what it decided\n"

        assert add_index_entries(text, [ENTRY]) == (
            f"{INDEX_MARKER}\n- [A](a.md)\n  what it decided\n{ENTRY}\n"
        )

    def test_given_several_entries_adds_them_in_the_order_given(self):
        assert add_index_entries(
            f"{INDEX_MARKER}\n", ["- [B](b.md)", "- [C](c.md)"]
        ) == (f"{INDEX_MARKER}\n- [B](b.md)\n- [C](c.md)\n")

    def test_given_two_markers_uses_the_first(self):
        text = f"{INDEX_MARKER}\n- [A](a.md)\n\n{INDEX_MARKER}\n"

        assert add_index_entries(text, [ENTRY]) == (
            f"{INDEX_MARKER}\n- [A](a.md)\n{ENTRY}\n\n{INDEX_MARKER}\n"
        )

    def test_given_windows_line_endings_keeps_them(self):
        text = f"{INDEX_MARKER}\r\n- [A](a.md)\r\n"

        assert add_index_entries(text, [ENTRY]) == (
            f"{INDEX_MARKER}\r\n- [A](a.md)\r\n{ENTRY}\r\n"
        )

    def test_given_no_line_ending_on_the_last_item_ends_it(self):
        assert add_index_entries(f"{INDEX_MARKER}\n- [A](a.md)", [ENTRY]) == (
            f"{INDEX_MARKER}\n- [A](a.md)\n{ENTRY}\n"
        )

    def test_given_spaces_around_the_marker_still_finds_it(self):
        assert add_index_entries(f"  {INDEX_MARKER} \n", [ENTRY]) == (
            f"  {INDEX_MARKER} \n{ENTRY}\n"
        )

    def test_given_no_marker_returns_none(self):
        assert add_index_entries("# ADRs\n- [A](a.md)\n", [ENTRY]) is None


class TestSetFieldsBesideLists:
    """Date fields written beside a block list keep it whole (ADR-011)."""

    def test_given_a_block_list_before_inserts_after_its_last_item(self):
        text = "---\ndate_created:\n- 2026-01-05\n- x\n---\n"

        assert set_fields(text, {"date_modified": "2026-06-15"}) == (
            "---\ndate_created:\n- 2026-01-05\n- x\ndate_modified: 2026-06-15\n---\n"
        )

    def test_given_a_date_written_as_a_block_list_replaces_its_items_too(self):
        text = "---\ndate_modified:\n  - 2026-01-05\nowner: sam\n---\n"

        assert set_fields(text, {"date_modified": "2026-06-15"}) == (
            "---\ndate_modified: 2026-06-15\nowner: sam\n---\n"
        )
