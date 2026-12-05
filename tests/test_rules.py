"""The rule catalogue: codes and names are public interface (ADR-002)."""

import re

import pytest

from doclife.rules import MISSING_LAST_REVIEWED, RULES, select_rules


class TestRules:
    def test_every_code_is_dl_and_three_digits(self):
        assert all(re.fullmatch(r"DL\d{3}", rule.code) for rule in RULES)

    def test_every_name_is_kebab_case(self):
        assert all(re.fullmatch(r"[a-z]+(-[a-z]+)*", rule.name) for rule in RULES)

    def test_no_two_rules_share_a_code(self):
        codes = [rule.code for rule in RULES]
        assert len(codes) == len(set(codes))

    def test_no_two_rules_share_a_name(self):
        names = [rule.name for rule in RULES]
        assert len(names) == len(set(names))


class TestSelectRules:
    def test_given_a_code_selects_that_rule(self):
        assert select_rules("DL401") == {MISSING_LAST_REVIEWED}

    def test_given_a_name_selects_that_rule(self):
        assert select_rules("missing-last-reviewed") == {MISSING_LAST_REVIEWED}

    def test_given_a_group_selects_every_rule_in_it(self):
        group = {rule for rule in RULES if rule.code.startswith("DL4")}

        assert len(group) > 1
        assert select_rules("DL4") == group

    @pytest.mark.parametrize(
        "selector", ["DL999", "DL9", "DL", "DL40", "dl401", "missing", ""]
    )
    def test_given_no_rule_group_or_name_it_matches_selects_nothing(self, selector):
        assert select_rules(selector) == set()


class TestInvalidName:
    def test_is_dl507_in_the_id_group(self):
        [rule] = select_rules("invalid-name")

        assert rule.code == "DL507"
        assert rule in select_rules("DL5")


class TestTitleMismatch:
    def test_is_dl509_in_the_id_group(self):
        [rule] = select_rules("title-mismatch")

        assert rule.code == "DL509"
        assert rule in select_rules("DL5")


class TestMissingReference:
    def test_is_dl508_in_the_id_group(self):
        [rule] = select_rules("missing-reference")

        assert rule.code == "DL508"
        assert rule in select_rules("DL5")
