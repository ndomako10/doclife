"""Id patterns: the next free id after the ones in use (#24)."""

import pytest

from doclife.idpatterns import next_id


class TestNextId:
    def test_given_no_ids_in_use_returns_the_first(self):
        assert next_id("ADR-NNN", []) == "ADR-001"

    def test_given_a_gap_returns_one_past_the_highest_not_the_gap(self):
        assert next_id("ADR-NNN", ["ADR-003", "ADR-001"]) == "ADR-004"

    def test_pads_the_number_to_the_patterns_digits(self):
        assert next_id("RFC-NNNN", ["RFC-0009"]) == "RFC-0010"

    def test_given_a_pattern_with_no_prefix_returns_the_number_alone(self):
        assert next_id("NNN", ["041"]) == "042"

    def test_when_the_highest_fills_every_digit_raises_a_value_error_naming_it(self):
        with pytest.raises(ValueError, match="ADR-999"):
            next_id("ADR-NNN", ["ADR-999"])
