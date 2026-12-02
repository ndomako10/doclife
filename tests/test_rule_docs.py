"""Each rule's explanation, as `doclife rule` prints it (ADR-002)."""

import pytest

from doclife.rule_docs import EXPLANATIONS, explain
from doclife.rules import MISSING_FIELD, MISSING_TYPE, RULES

HEADINGS = ("## What it checks", "## Why", "## Example", "## How to fix")


class TestExplanations:
    def test_every_rule_has_an_explanation(self):
        assert [rule for rule in RULES if rule not in EXPLANATIONS] == []

    def test_every_explanation_is_for_a_rule(self):
        assert [rule for rule in EXPLANATIONS if rule not in RULES] == []

    @pytest.mark.parametrize("rule", RULES, ids=lambda rule: rule.code)
    def test_each_has_the_same_headings_in_order(self, rule):
        text = EXPLANATIONS.get(rule, "")
        found = [text.find(heading + "\n") for heading in HEADINGS]

        assert -1 not in found
        assert found == sorted(found)


class TestMissingTypeExplanation:
    def test_says_a_place_with_one_type_supplies_it(self):
        assert "place that allows only one type" in EXPLANATIONS[MISSING_TYPE]


class TestExplain:
    def test_starts_with_the_rule_code_and_name(self):
        assert explain(MISSING_FIELD).startswith("# DL102 missing-field\n\n")

    def test_includes_the_rule_explanation(self):
        assert EXPLANATIONS[MISSING_FIELD] in explain(MISSING_FIELD)

    def test_ends_with_how_to_switch_the_rule_off_in_each_place(self):
        page = explain(MISSING_FIELD)
        switching_off = page[page.index("## Switching it off") :]

        assert 'ignore = ["DL102"]' in switching_off
        assert "[per-file-ignores]" in switching_off
        assert "# doclife: ignore DL102" in switching_off
        assert page.endswith("\n")
