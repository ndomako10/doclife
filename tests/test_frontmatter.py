"""Reading a document's frontmatter."""

import pytest

from doclife.frontmatter import (
    Field,
    body,
    first_h1,
    ignore_comments,
    parse_frontmatter,
    section_headings,
)


class TestParseFrontmatter:
    def test_given_a_leading_block_returns_each_field_with_its_line(self):
        text = "---\ntype: policy\ndate_created: 2026-01-05\n---\n\n# Leave\n"

        assert parse_frontmatter(text) == {
            "type": Field("policy", line=2),
            "date_created": Field("2026-01-05", line=3),
        }

    def test_given_quoted_values_returns_them_unquoted(self):
        text = "---\ntitle: \"Leave: how it works\"\nstatus: 'Accepted'\n---\n"

        fields = parse_frontmatter(text)

        assert fields["title"].value == "Leave: how it works"
        assert fields["status"].value == "Accepted"

    def test_given_indented_comment_and_bare_lines_ignores_them(self):
        text = "---\ntype: plan\n  nested: x\n# note: y\njust text\n---\n"

        assert parse_frontmatter(text) == {"type": Field("plan", line=2)}

    def test_given_a_field_with_no_value_returns_it_empty(self):
        assert parse_frontmatter("---\ndate:\n---\n") == {"date": Field("", line=2)}

    def test_given_no_leading_block_returns_none(self):
        assert parse_frontmatter("# Leave\n\n---\ntype: policy\n---\n") is None

    def test_given_a_block_that_is_never_closed_returns_none(self):
        assert parse_frontmatter("---\ntype: policy\n\n# Leave\n") is None

    def test_given_an_empty_document_returns_none(self):
        assert parse_frontmatter("") is None


class TestLists:
    """Lists of plain scalars in frontmatter (ADR-011)."""

    def test_given_a_flow_list_reads_each_item_at_the_keys_line(self):
        fields = parse_frontmatter("---\ntype: adr\nrelated: [ADR-003, ADR-007]\n---\n")

        assert fields["related"] == Field(
            "[ADR-003, ADR-007]",
            line=3,
            items=(Field("ADR-003", line=3), Field("ADR-007", line=3)),
        )

    def test_given_quoted_flow_items_keeps_commas_inside_them(self):
        fields = parse_frontmatter("---\ntags: [\"a, b\", 'c', d ,]\n---\n")

        assert [item.value for item in fields["tags"].items] == ["a, b", "c", "d"]

    def test_given_an_empty_flow_list_reads_no_items(self):
        assert parse_frontmatter("---\nrelated: []\n---\n")["related"].items == ()

    @pytest.mark.parametrize("indent", ["", "  "])
    def test_given_a_block_list_reads_each_item_at_its_own_line(self, indent):
        text = (
            f"---\nrelated:\n{indent}- ADR-003\n{indent}- 'ADR-007'\nstatus: x\n---\n"
        )

        fields = parse_frontmatter(text)

        assert fields["related"] == Field(
            "", line=2, items=(Field("ADR-003", line=3), Field("ADR-007", line=4))
        )
        assert fields["status"] == Field("x", line=5)

    def test_given_a_key_with_nothing_after_it_reads_an_empty_value(self):
        assert parse_frontmatter("---\nowner:\nstatus: x\n---\n")["owner"] == Field(
            "", line=2
        )

    def test_given_an_item_like_a_map_keeps_it_as_text(self):
        fields = parse_frontmatter("---\nnotes:\n- note: x\n---\n")

        assert fields == {"notes": Field("", 2, (Field("note: x", 3),))}

    def test_given_a_quoted_bracketed_value_reads_a_single_value(self):
        assert parse_frontmatter('---\ntitle: "[draft]"\n---\n')["title"].items is None


class TestFirstH1:
    def test_given_frontmatter_skips_it_and_gives_the_h1_and_its_line(self):
        text = "---\ntype: adr\n---\n\n# ADR-001: Retry\n"

        assert first_h1(text) == (5, "ADR-001: Retry")

    def test_given_no_frontmatter_reads_from_the_first_line(self):
        assert first_h1("Intro\n# Title\n") == (2, "Title")

    def test_given_no_h1_gives_none(self):
        assert first_h1("---\ntype: adr\n---\n## Only a section\n") is None

    @pytest.mark.parametrize("fence", ["```", "~~~", "````"])
    def test_given_a_comment_in_a_fenced_block_before_it_skips_the_block(self, fence):
        text = f"Intro\n{fence}bash\n# not a heading\n{fence}\n# Title\n"

        assert first_h1(text) == (5, "Title")

    def test_given_a_shorter_fence_inside_a_block_keeps_the_block_open(self):
        text = "````\n```\n# inside\n```\n````\n# Title\n"

        assert first_h1(text) == (6, "Title")


class TestSectionHeadings:
    def test_given_level_2_headings_gives_each_with_its_line(self):
        text = "---\ntype: sop\n---\n# Title\n## Purpose\n### Detail\n## Steps  \n"

        assert section_headings(text) == [(5, "Purpose"), (7, "Steps")]

    def test_given_a_heading_in_a_fenced_block_skips_it(self):
        text = "## Steps\n```markdown\n## Example\n```\n## Related\n"

        assert section_headings(text) == [(1, "Steps"), (5, "Related")]


class TestIgnoreComments:
    def test_given_an_ignore_comment_returns_its_line_and_rules(self):
        text = "---\ntype: policy\n# doclife: ignore DL401\n---\n"

        assert ignore_comments(text) == [(3, ("DL401",))]

    def test_given_several_rules_splits_on_commas_and_spaces(self):
        text = "---\n# doclife: ignore DL401, DL3 missing-field\n---\n"

        assert ignore_comments(text) == [(2, ("DL401", "DL3", "missing-field"))]

    def test_given_other_comments_skips_them(self):
        text = "---\n# reviewed by legal\n# doclife ignore DL401\n---\n"

        assert ignore_comments(text) == []

    def test_given_an_ignore_comment_after_the_frontmatter_skips_it(self):
        text = "---\ntype: policy\n---\n# doclife: ignore DL401\n"

        assert ignore_comments(text) == []

    def test_given_no_frontmatter_returns_nothing(self):
        assert ignore_comments("# doclife: ignore DL401\n") == []


class TestBody:
    """What a document says, apart from its frontmatter (#28)."""

    def test_given_frontmatter_returns_what_follows_it(self):
        assert body("---\ntype: plan\n---\n# Plan\n") == "# Plan\n"

    def test_given_no_frontmatter_returns_the_whole_text(self):
        assert body("# Plan\n\nText.\n") == "# Plan\n\nText.\n"

    def test_given_unclosed_frontmatter_returns_the_whole_text(self):
        assert body("---\ntype: plan\n# Plan\n") == "---\ntype: plan\n# Plan\n"

    def test_given_windows_line_endings_reads_the_same_as_unix_ones(self):
        assert body("---\r\ntype: plan\r\n---\r\n# Plan\r\n") == body(
            "---\ntype: plan\n---\n# Plan\n"
        )
