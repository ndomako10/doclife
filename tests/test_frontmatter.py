"""Reading a document's frontmatter."""

from doclife.frontmatter import Field, first_h1, parse_frontmatter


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


class TestFirstH1:
    def test_given_frontmatter_skips_it_and_gives_the_h1_and_its_line(self):
        text = "---\ntype: adr\n---\n\n# ADR-001: Retry\n"

        assert first_h1(text) == (5, "ADR-001: Retry")

    def test_given_no_frontmatter_reads_from_the_first_line(self):
        assert first_h1("Intro\n# Title\n") == (2, "Title")

    def test_given_no_h1_gives_none(self):
        assert first_h1("---\ntype: adr\n---\n## Only a section\n") is None
