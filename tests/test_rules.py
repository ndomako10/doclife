"""The rule catalogue: codes and names are public interface (ADR-002)."""

import re

from doclife.rules import RULES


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
