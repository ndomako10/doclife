"""Reading a document's frontmatter."""

from doclife.frontmatter import Field, parse_frontmatter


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
