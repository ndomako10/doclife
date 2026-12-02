"""Id and name patterns: the next free id (#24), and file names (#25)."""

import pytest

from doclife.idpatterns import matches_name, next_id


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


class TestMatchesName:
    @pytest.mark.parametrize(
        ("name", "id", "file_name"),
        [
            ("ADR-NNN-*", "ADR-NNN", "ADR-001-retry-policy.md"),
            ("YYYY-MM-DD-*", None, "2026-03-02-database-outage.md"),
            ("sop-*", None, "sop-replace-a-card.md"),
            ("*", None, "naming-conventions.md"),
            ("*", None, "python-3-12.md"),
            ("*", None, "faq.md"),
            ("ADR-NNN", "ADR-NNN", "ADR-001.md"),
        ],
    )
    def test_given_a_name_of_the_patterns_form_accepts_it(self, name, id, file_name):
        assert matches_name(name, id, file_name)

    @pytest.mark.parametrize(
        "file_name",
        [
            "ADR-001-Retry Policy.md",
            "ADR-001-retry_policy.md",
            "ADR-001-retry--policy.md",
            "ADR-001-retry-.md",
            "ADR-001-.md",
            "ADR-001.md",
            "ADR-01-retry.md",
        ],
    )
    def test_given_a_title_part_that_is_not_a_slug_or_missing_rejects_it(
        self, file_name
    ):
        assert not matches_name("ADR-NNN-*", "ADR-NNN", file_name)

    @pytest.mark.parametrize(
        "file_name", ["2026-02-30-outage.md", "2026-3-2-outage.md", "outage.md"]
    )
    def test_given_a_date_that_is_not_a_real_yyyy_mm_dd_date_rejects_it(
        self, file_name
    ):
        assert not matches_name("YYYY-MM-DD-*", None, file_name)

    def test_given_a_name_without_its_fixed_prefix_rejects_it(self):
        assert not matches_name("sop-*", None, "replace-a-card.md")

    def test_given_a_fixed_name_rejects_anything_longer(self):
        assert not matches_name("ADR-NNN", "ADR-NNN", "ADR-001-retry.md")

    def test_matches_the_prefix_as_written_not_as_a_pattern(self):
        assert not matches_name("v1.0-*", None, "v1x0-notes.md")
