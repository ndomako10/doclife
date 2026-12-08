"""Reading and validating a repo's doclife.toml."""

import re
from pathlib import Path

import pytest

from doclife.settings import SettingsError, find_settings, load_settings

EXAMPLE = """\
include = ["**/*.md"]
exclude = ["**/README.md", "templates/**"]
review-after-days = 365

[label]
field = "classification"
values = ["public", "internal"]

[[places]]
path = "docs/ADRs/**"
types = ["adr"]

[[places]]
path = "*.md"
types = ["policy", "plan"]
label = "internal"

[types.policy]
review = true

[types.adr]
required = ["date"]
id = "ADR-NNN"
name = "ADR-NNN-*"
statuses = ["Proposed", "Accepted"]
index = "docs/ADRs/README.md"
"""


INCLUDE = 'include = ["**/*.md"]\n'


def write_settings(folder: Path, text: str) -> Path:
    """Write a doclife.toml, adding the required include unless the text
    sets include itself, so each test shows only the keys it's about."""
    if not text.startswith("include "):
        text = INCLUDE + text
    path = folder / "doclife.toml"
    path.write_text(text, encoding="utf-8")
    return path


class TestFindSettings:
    def test_given_a_settings_file_in_the_start_folder_returns_it(self, tmp_path):
        path = write_settings(tmp_path, EXAMPLE)

        assert find_settings(tmp_path) == path

    def test_given_a_settings_file_in_a_parent_folder_walks_up_to_it(self, tmp_path):
        path = write_settings(tmp_path, EXAMPLE)
        nested = tmp_path / "docs" / "ADRs"
        nested.mkdir(parents=True)

        assert find_settings(nested) == path

    def test_given_settings_files_at_two_levels_returns_the_nearest(self, tmp_path):
        write_settings(tmp_path, EXAMPLE)
        nested = tmp_path / "sub"
        nested.mkdir()
        nearest = write_settings(nested, EXAMPLE)

        assert find_settings(nested) == nearest

    def test_given_no_settings_file_up_to_the_root_says_none_was_found(self, tmp_path):
        with pytest.raises(SettingsError, match="no doclife.toml"):
            find_settings(tmp_path)


class TestLoadSettings:
    def test_given_the_example_file_reads_every_rule(self, tmp_path):
        settings = load_settings(write_settings(tmp_path, EXAMPLE))

        assert settings.include == ("**/*.md",)
        assert settings.exclude == ("**/README.md", "templates/**")
        assert settings.review_after_days == 365
        assert settings.label.field == "classification"
        assert settings.label.values == ("public", "internal")
        assert settings.types["policy"].review is True
        assert settings.types["adr"].required == ("date",)
        assert settings.types["adr"].id == "ADR-NNN"
        assert settings.types["adr"].name == "ADR-NNN-*"
        assert settings.types["adr"].statuses == ("Proposed", "Accepted")
        assert settings.types["adr"].index == "docs/ADRs/README.md"

    def test_given_several_places_keeps_them_in_the_order_written(self, tmp_path):
        settings = load_settings(write_settings(tmp_path, EXAMPLE))

        assert [place.path for place in settings.places] == ["docs/ADRs/**", "*.md"]
        assert settings.places[0].label is None
        assert settings.places[1].label == "internal"

    def test_given_a_file_that_is_not_valid_toml_names_the_file(self, tmp_path):
        path = write_settings(tmp_path, "include = [")

        with pytest.raises(SettingsError, match="doclife.toml"):
            load_settings(path)


class TestUnknownKeys:
    @pytest.mark.parametrize(
        ("text", "key"),
        [
            ("includes = []\n", "includes"),
            ("review_after_days = 365\n", "review_after_days"),
            ('[label]\nfield = "x"\nvalues = ["a"]\nlevel = 1\n', "label.level"),
            (
                '[[places]]\npath = "*.md"\ntypes = ["a"]\ntype = "b"\n',
                "places[0].type",
            ),
            ("[types.policy]\nreveiw = true\n", "types.policy.reveiw"),
            ("[types.adr]\nstate = []\n", "types.adr.state"),
            ('[adr]\npath = "docs/ADRs/"\n', "adr"),
            ("[types.adr.body]\nheadings = []\n", "types.adr.body.headings"),
        ],
    )
    def test_given_an_unknown_key_anywhere_names_it(self, tmp_path, text, key):
        path = write_settings(tmp_path, text)

        with pytest.raises(SettingsError, match=re.escape(f"unknown key {key!r}")):
            load_settings(path)


class TestValueTypes:
    @pytest.mark.parametrize(
        ("text", "key"),
        [
            ('include = "**/*.md"\n', "include"),
            ('ignore = "DL3"\n', "ignore"),
            ('review-after-days = "365"\n', "review-after-days"),
            ("review-after-days = true\n", "review-after-days"),
            ("[types.policy]\nreview = 1\n", "types.policy.review"),
            ('[[places]]\npath = "*.md"\ntypes = "adr"\n', "places[0].types"),
            ("[types.sop.body]\ntitle = 1\n", "types.sop.body.title"),
            ('[types.sop]\nbody = "SOP: *"\n', "types.sop.body"),
            ('[types.sop.body]\nsections = "Steps"\n', "types.sop.body.sections"),
            (
                '[types.sop.body]\nsections = ["Steps"]\nsections-in-order = "yes"\n',
                "types.sop.body.sections-in-order",
            ),
            ("[types.sop.body]\nlast-section = 1\n", "types.sop.body.last-section"),
        ],
    )
    def test_given_a_value_of_the_wrong_type_names_the_key(self, tmp_path, text, key):
        path = write_settings(tmp_path, text)

        with pytest.raises(SettingsError, match=re.escape(f"{key!r} must be")):
            load_settings(path)

    @pytest.mark.parametrize(
        ("text", "key"),
        [
            ('[[places]]\ntypes = ["adr"]\n', "places[0].path"),
            ('[label]\nvalues = ["a"]\n', "label.field"),
        ],
    )
    def test_given_a_table_missing_a_required_key_names_it(self, tmp_path, text, key):
        path = write_settings(tmp_path, text)

        with pytest.raises(SettingsError, match=re.escape(f"missing key {key!r}")):
            load_settings(path)


class TestPlaceRules:
    def test_given_a_place_label_the_label_values_do_not_list_names_it(self, tmp_path):
        text = (
            '[label]\nfield = "classification"\nvalues = ["public"]\n'
            '[[places]]\npath = "*.md"\ntypes = ["a"]\nlabel = "secret"\n'
        )

        with pytest.raises(SettingsError, match=re.escape("places[0].label")):
            load_settings(write_settings(tmp_path, text))

    def test_given_a_place_label_with_no_label_table_names_it(self, tmp_path):
        text = '[[places]]\npath = "*.md"\ntypes = ["a"]\nlabel = "public"\n'

        with pytest.raises(SettingsError, match=re.escape("places[0].label")):
            load_settings(write_settings(tmp_path, text))

    @pytest.mark.parametrize(
        ("text", "key"),
        [
            ('[[places]]\npath = "docs/**.md"\ntypes = ["a"]\n', "places[0].path"),
            ('include = ["a**/b"]\n', "include"),
            ('exclude = ["**.md"]\n', "exclude"),
        ],
    )
    def test_given_an_invalid_glob_names_the_key(self, tmp_path, text, key):
        with pytest.raises(SettingsError, match=re.escape(key)):
            load_settings(write_settings(tmp_path, text))


class TestPlaceFields:
    """A place fixing a field's value (#54)."""

    def test_given_fields_on_a_place_reads_them(self, tmp_path):
        text = (
            '[[places]]\npath = "assets/**"\ntypes = ["asset"]\n'
            'fields = { kind = "server" }\n'
        )

        settings = load_settings(write_settings(tmp_path, text))

        assert settings.places[0].fields == {"kind": "server"}

    @pytest.mark.parametrize(
        ("fields", "message"),
        [
            ("{ kind = 1 }", "'places[0].fields' must be a table of field names"),
            ("{}", "'places[0].fields' must be a table of field names"),
            (
                '{ type = "asset" }',
                "'places[0].fields.type' is set by 'places[0].types'",
            ),
            (
                '{ classification = "public" }',
                (
                    "'places[0].fields.classification' is the label's field;"
                    " use 'places[0].label'"
                ),
            ),
        ],
    )
    def test_given_a_field_it_cannot_fix_names_the_key(self, tmp_path, fields, message):
        text = (
            '[label]\nfield = "classification"\nvalues = ["public"]\n'
            f'[[places]]\npath = "assets/**"\ntypes = ["asset"]\nfields = {fields}\n'
        )

        with pytest.raises(SettingsError, match=re.escape(message)):
            load_settings(write_settings(tmp_path, text))


class TestDateFields:
    def test_given_dates_for_a_type_reads_them(self, tmp_path):
        text = '[types.adr]\nrequired = ["date"]\ndates = ["date"]\n'

        settings = load_settings(write_settings(tmp_path, text))

        assert settings.types["adr"].dates == ("date",)

    def test_given_dates_that_are_not_a_list_of_strings_names_the_key(self, tmp_path):
        text = '[types.adr]\ndates = "date"\n'

        with pytest.raises(SettingsError, match=re.escape("types.adr.dates")):
            load_settings(write_settings(tmp_path, text))


class TestRequiredInclude:
    def test_given_no_include_says_it_is_missing(self, tmp_path):
        path = tmp_path / "doclife.toml"
        path.write_text(
            '[[places]]\npath = "docs/**"\ntypes = ["a"]\n', encoding="utf-8"
        )

        with pytest.raises(SettingsError, match=re.escape("missing key 'include'")):
            load_settings(path)


class TestReviewPeriod:
    def test_given_a_reviewed_type_and_no_period_names_the_type(self, tmp_path):
        text = "[types.policy]\nreview = true\n"

        with pytest.raises(SettingsError, match=re.escape("types.policy.review")):
            load_settings(write_settings(tmp_path, text))

    @pytest.mark.parametrize("days", [0, -30])
    def test_given_a_period_below_one_day_names_the_key(self, tmp_path, days):
        text = f"review-after-days = {days}\n"

        with pytest.raises(
            SettingsError, match=re.escape("'review-after-days' must be at least 1")
        ):
            load_settings(write_settings(tmp_path, text))


class TestIdPattern:
    @pytest.mark.parametrize("pattern", ["ADR-", "ADR-NNN-X", ""])
    def test_given_an_id_not_ending_in_a_run_of_n_names_the_key(
        self, tmp_path, pattern
    ):
        text = f'[types.adr]\nid = "{pattern}"\n'

        with pytest.raises(SettingsError, match="'types.adr.id' .*end with a run of N"):
            load_settings(write_settings(tmp_path, text))

    def test_given_an_index_for_a_type_with_no_id_names_the_key(self, tmp_path):
        text = '[types.adr]\nindex = "docs/ADRs/README.md"\n'

        with pytest.raises(SettingsError, match="'types.adr.index' needs an id"):
            load_settings(write_settings(tmp_path, text))


class TestStatusReferences:
    def test_given_an_entry_naming_the_id_reads_it_as_written(self, tmp_path):
        text = '[types.adr]\nid = "ADR-NNN"\nstatuses = ["Superseded by ADR-NNN"]\n'

        rules = load_settings(write_settings(tmp_path, text)).types["adr"]

        assert rules.statuses == ("Superseded by ADR-NNN",)

    def test_given_an_entry_naming_the_id_twice_names_the_key(self, tmp_path):
        text = (
            '[types.adr]\nid = "ADR-NNN"\n'
            'statuses = ["Superseded by ADR-NNN and ADR-NNN"]\n'
        )

        with pytest.raises(
            SettingsError,
            match="'types.adr.statuses' 'Superseded by ADR-NNN and ADR-NNN'"
            " may name the id ADR-NNN only once",
        ):
            load_settings(write_settings(tmp_path, text))


class TestStatusPatterns:
    """Status entries in ADR-005's pattern language (#53, ADR-006)."""

    def test_given_an_entry_ending_in_a_star_reads_it_as_written(self, tmp_path):
        text = '[types.policy]\nstatuses = ["Active", "Retired*"]\n'

        rules = load_settings(write_settings(tmp_path, text)).types["policy"]

        assert rules.statuses == ("Active", "Retired*")

    def test_given_a_star_before_the_end_names_the_entry(self, tmp_path):
        text = '[types.policy]\nstatuses = ["Retired* soon"]\n'

        with pytest.raises(
            SettingsError,
            match=r"'types.policy.statuses' 'Retired\* soon' may have \* only at the end",
        ):
            load_settings(write_settings(tmp_path, text))

    def test_given_an_empty_entry_names_the_key(self, tmp_path):
        text = '[types.policy]\nstatuses = ["Active", ""]\n'

        with pytest.raises(
            SettingsError, match="'types.policy.statuses' '' must not be empty"
        ):
            load_settings(write_settings(tmp_path, text))


class TestNamePattern:
    @pytest.mark.parametrize("name", ["*", "sop-*", "YYYY-MM-DD-*", "faq"])
    def test_given_a_name_for_a_type_with_no_id_reads_it(self, tmp_path, name):
        text = f'[types.sop]\nname = "{name}"\n'

        assert load_settings(write_settings(tmp_path, text)).types["sop"].name == name

    def test_given_a_name_that_does_not_start_with_the_id_names_the_key(self, tmp_path):
        text = '[types.adr]\nid = "ADR-NNN"\nname = "YYYY-MM-DD-*"\n'

        with pytest.raises(
            SettingsError, match="'types.adr.name' must start with the id ADR-NNN"
        ):
            load_settings(write_settings(tmp_path, text))

    @pytest.mark.parametrize("name", ["*-sop", "sop-*-x", "*-*"])
    def test_given_a_star_before_the_end_names_the_key(self, tmp_path, name):
        text = f'[types.sop]\nname = "{name}"\n'

        with pytest.raises(
            SettingsError, match=r"'types.sop.name' .*\* only at the end"
        ):
            load_settings(write_settings(tmp_path, text))

    def test_given_an_empty_name_names_the_key(self, tmp_path):
        text = '[types.sop]\nname = ""\n'

        with pytest.raises(SettingsError, match="'types.sop.name' must not be empty"):
            load_settings(write_settings(tmp_path, text))


class TestTitlePattern:
    """A type's H1, in its body table (ADR-009)."""

    def test_given_no_body_table_reads_no_title(self, tmp_path):
        text = '[types.adr]\nid = "ADR-NNN"\n'

        assert (
            load_settings(write_settings(tmp_path, text)).types["adr"].body.title
            is None
        )

    @pytest.mark.parametrize("title", ["ADR-NNN: *", "ADR-NNN*", "*", "Decision: *"])
    def test_given_a_title_for_a_numbered_type_reads_it(self, tmp_path, title):
        text = f'[types.adr]\nid = "ADR-NNN"\n[types.adr.body]\ntitle = "{title}"\n'

        assert (
            load_settings(write_settings(tmp_path, text)).types["adr"].body.title
            == title
        )

    @pytest.mark.parametrize("title", ["SOP: *", "YYYY-MM-DD: *", "FAQ"])
    def test_given_a_title_for_a_type_with_no_id_reads_it(self, tmp_path, title):
        text = f'[types.sop.body]\ntitle = "{title}"\n'

        assert (
            load_settings(write_settings(tmp_path, text)).types["sop"].body.title
            == title
        )

    def test_given_an_empty_title_names_the_key(self, tmp_path):
        text = '[types.sop.body]\ntitle = ""\n'

        with pytest.raises(
            SettingsError, match="'types.sop.body.title' must not be empty"
        ):
            load_settings(write_settings(tmp_path, text))

    @pytest.mark.parametrize("title", ["*: SOP", "SOP: * draft", "* *"])
    def test_given_a_star_before_the_end_names_the_key(self, tmp_path, title):
        text = f'[types.sop.body]\ntitle = "{title}"\n'

        with pytest.raises(
            SettingsError, match=r"'types.sop.body.title' .*\* only at the end"
        ):
            load_settings(write_settings(tmp_path, text))

    def test_given_the_id_after_the_start_names_the_key(self, tmp_path):
        text = (
            '[types.adr]\nid = "ADR-NNN"\n'
            '[types.adr.body]\ntitle = "Decision ADR-NNN: *"\n'
        )

        with pytest.raises(
            SettingsError,
            match="'types.adr.body.title' may name the id ADR-NNN only at the start",
        ):
            load_settings(write_settings(tmp_path, text))


class TestSections:
    """A type's required sections, in its body table (ADR-009)."""

    def test_given_no_body_table_requires_no_sections(self, tmp_path):
        body = (
            load_settings(write_settings(tmp_path, "[types.sop]\n")).types["sop"].body
        )

        assert (body.sections, body.sections_in_order, body.last_section) == (
            (),
            False,
            None,
        )

    def test_given_sections_their_order_and_a_last_one_reads_them(self, tmp_path):
        text = (
            "[types.sop.body]\n"
            'sections = ["Purpose", "Steps*"]\n'
            "sections-in-order = true\n"
            'last-section = "Related"\n'
        )

        body = load_settings(write_settings(tmp_path, text)).types["sop"].body

        assert (body.sections, body.sections_in_order, body.last_section) == (
            ("Purpose", "Steps*"),
            True,
            "Related",
        )

    def test_given_a_last_section_alone_reads_it(self, tmp_path):
        text = '[types.sop.body]\nlast-section = "Related"\n'

        body = load_settings(write_settings(tmp_path, text)).types["sop"].body

        assert body.last_section == "Related"

    def test_given_an_empty_list_names_the_key(self, tmp_path):
        text = "[types.sop.body]\nsections = []\n"

        with pytest.raises(
            SettingsError, match="'types.sop.body.sections' must not be empty"
        ):
            load_settings(write_settings(tmp_path, text))

    @pytest.mark.parametrize(
        ("entries", "error"),
        [
            ('["Steps", ""]', "'' must not be empty"),
            ('["* steps"]', r"'\* steps' may have \* only at the end"),
            ('["Steps", "steps "]', "'steps ' is listed twice"),
        ],
    )
    def test_given_a_bad_entry_names_the_key_and_the_entry(
        self, tmp_path, entries, error
    ):
        text = f"[types.sop.body]\nsections = {entries}\n"

        with pytest.raises(SettingsError, match=r"'types.sop.body.sections' " + error):
            load_settings(write_settings(tmp_path, text))

    @pytest.mark.parametrize(
        ("value", "error"),
        [("", "must not be empty"), ("Related *x", r"may have \* only at the end")],
    )
    def test_given_a_bad_last_section_names_the_key(self, tmp_path, value, error):
        text = f'[types.sop.body]\nlast-section = "{value}"\n'

        with pytest.raises(
            SettingsError, match=r"'types.sop.body.last-section' " + error
        ):
            load_settings(write_settings(tmp_path, text))

    def test_given_an_order_but_no_sections_names_the_key(self, tmp_path):
        text = "[types.sop.body]\nsections-in-order = true\n"

        with pytest.raises(
            SettingsError,
            match="'types.sop.body.sections-in-order' needs 'sections'",
        ):
            load_settings(write_settings(tmp_path, text))


class TestIgnores:
    def test_given_ignore_and_per_file_ignores_reads_them(self, tmp_path):
        text = (
            'ignore = ["DL304", "missing-field"]\n'
            '[per-file-ignores]\n"archive/**" = ["DL3", "DL4"]\n'
        )

        settings = load_settings(write_settings(tmp_path, text))

        assert settings.ignore == ("DL304", "missing-field")
        assert settings.per_file_ignores == {"archive/**": ("DL3", "DL4")}

    def test_given_neither_ignores_nothing(self, tmp_path):
        settings = load_settings(write_settings(tmp_path, ""))

        assert settings.ignore == ()
        assert settings.per_file_ignores == {}

    @pytest.mark.parametrize(
        ("text", "message"),
        [
            ('ignore = ["DL999"]\n', "'ignore' 'DL999' is not a rule"),
            (
                '[per-file-ignores]\n"a/**" = ["nope"]\n',
                "'per-file-ignores.\"a/**\"' 'nope' is not a rule",
            ),
        ],
    )
    def test_given_an_unknown_rule_names_the_key_and_the_rule(
        self, tmp_path, text, message
    ):
        with pytest.raises(SettingsError, match=re.escape(message)):
            load_settings(write_settings(tmp_path, text))

    def test_given_per_file_rules_that_are_not_a_list_names_the_key(self, tmp_path):
        text = '[per-file-ignores]\n"a/**" = "DL3"\n'

        with pytest.raises(
            SettingsError,
            match=re.escape("'per-file-ignores.\"a/**\"' must be a list of strings"),
        ):
            load_settings(write_settings(tmp_path, text))

    def test_given_a_per_file_glob_with_a_partial_double_star_names_it(self, tmp_path):
        text = '[per-file-ignores]\n"a**/b.md" = ["DL3"]\n'

        with pytest.raises(
            SettingsError, match=re.escape("'per-file-ignores.\"a**/b.md\"'")
        ):
            load_settings(write_settings(tmp_path, text))


class TestIdLocation:
    """Where a type's id is: in the file name or the folder's (#29, ADR-005)."""

    def test_given_no_id_in_reads_the_id_from_the_file_name(self, tmp_path):
        text = '[types.adr]\nid = "ADR-NNN"\n'

        assert (
            load_settings(write_settings(tmp_path, text)).types["adr"].id_in == "file"
        )

    def test_given_id_in_folder_reads_it(self, tmp_path):
        text = '[types.plan]\nid = "NNN"\nid-in = "folder"\n'

        rules = load_settings(write_settings(tmp_path, text)).types["plan"]

        assert rules.id_in == "folder"

    def test_given_any_other_id_in_names_the_key_and_the_choices(self, tmp_path):
        text = '[types.plan]\nid = "NNN"\nid-in = "path"\n'

        with pytest.raises(
            SettingsError, match=r"'types.plan.id-in' must be 'file' or 'folder'"
        ):
            load_settings(write_settings(tmp_path, text))


class TestIdField:
    """A frontmatter field that holds the document's id (#29, ADR-005)."""

    def test_given_an_id_field_reads_it(self, tmp_path):
        text = '[types.kb]\nid = "KB-NNNN"\nid-field = "doc_id"\n'

        rules = load_settings(write_settings(tmp_path, text)).types["kb"]

        assert rules.id_field == "doc_id"

    def test_given_an_id_field_for_a_type_with_no_id_names_the_key(self, tmp_path):
        text = '[types.kb]\nid-field = "doc_id"\n'

        with pytest.raises(SettingsError, match="'types.kb.id-field' needs an id"):
            load_settings(write_settings(tmp_path, text))


class TestReferences:
    """Fields naming a document of a type (#55, ADR-006)."""

    def test_given_references_reads_them(self, tmp_path):
        text = '[types.asset]\n[types.vm]\nreferences = { host = "asset" }\n'

        rules = load_settings(write_settings(tmp_path, text)).types["vm"]

        assert rules.references == {"host": "asset"}

    @pytest.mark.parametrize(
        ("references", "message"),
        [
            (
                '{ host = "server" }',
                "'types.vm.references.host' names 'server', which isn't a type",
            ),
            (
                '{ status = "asset" }',
                "'types.vm.references.status' is set by 'types.vm.statuses'",
            ),
            ("{ host = 1 }", "'types.vm.references' must be a table of field names"),
            ("{}", "'types.vm.references' must be a table of field names"),
        ],
    )
    def test_given_a_reference_it_cannot_check_names_the_key(
        self, tmp_path, references, message
    ):
        text = f"[types.asset]\n[types.vm]\nreferences = {references}\n"

        with pytest.raises(SettingsError, match=re.escape(message)):
            load_settings(write_settings(tmp_path, text))


class TestFolderIndex:
    """An index file in each folder, the nearest one listing each document
    (#56, ADR-001)."""

    def test_given_a_folder_index_reads_it_with_no_id(self, tmp_path):
        text = '[types.runbook]\nfolder-index = "README.md"\n'

        rules = load_settings(write_settings(tmp_path, text)).types["runbook"]

        assert rules.folder_index == "README.md"

    def test_given_an_index_as_well_names_both_keys(self, tmp_path):
        text = (
            '[types.adr]\nid = "ADR-NNN"\nindex = "docs/README.md"\n'
            'folder-index = "README.md"\n'
        )

        with pytest.raises(
            SettingsError,
            match="'types.adr.folder-index' can't be set with 'types.adr.index'",
        ):
            load_settings(write_settings(tmp_path, text))

    @pytest.mark.parametrize("name", ["docs/README.md", "", "."])
    def test_given_a_path_or_no_file_name_names_the_key(self, tmp_path, name):
        text = f'[types.runbook]\nfolder-index = "{name}"\n'

        with pytest.raises(
            SettingsError, match="'types.runbook.folder-index' must be a file name"
        ):
            load_settings(write_settings(tmp_path, text))


class TestModifiedOn:
    """What moves date_modified, for the whole repo (#28)."""

    def test_given_no_modified_on_any_change_counts(self, tmp_path):
        assert load_settings(write_settings(tmp_path, "")).modified_on == "any"

    def test_given_modified_on_body_reads_it(self, tmp_path):
        settings = load_settings(write_settings(tmp_path, 'modified-on = "body"\n'))

        assert settings.modified_on == "body"

    def test_given_any_other_value_names_the_key_and_the_choices(self, tmp_path):
        path = write_settings(tmp_path, 'modified-on = "frontmatter"\n')

        with pytest.raises(SettingsError, match=r"'modified-on'.*'any' or 'body'"):
            load_settings(path)


POLICY = """\
review-after-days = 365

[types.policy]
review = true
statuses = ["Draft", "Active", "Retired*"]
"""


class TestStatusReview:
    """A status table overrides its type's review (#49, ADR-010)."""

    def test_given_a_status_table_its_review_overrides_the_types(self, tmp_path):
        text = POLICY + '[types.policy.status."Retired*"]\nreview = false\n'

        rules = load_settings(write_settings(tmp_path, text)).types["policy"]

        assert rules.reviewed("Retired: use the new policy") is False
        assert rules.reviewed("Active") is True

    @pytest.mark.parametrize("key", ["Retired", "Retird*", "retired*"])
    def test_given_a_key_that_is_not_a_statuses_entry_names_it(self, tmp_path, key):
        text = POLICY + f'[types.policy.status."{key}"]\nreview = false\n'
        message = f"'types.policy.status.\"{key}\"' is not in 'types.policy.statuses'"

        with pytest.raises(SettingsError, match=re.escape(message)):
            load_settings(write_settings(tmp_path, text))

    def test_given_a_status_table_on_a_type_with_no_statuses_names_it(self, tmp_path):
        text = "[types.plan]\n[types.plan.status.Draft]\nreview = false\n"
        message = "'types.plan.status.\"Draft\"' is not in 'types.plan.statuses'"

        with pytest.raises(SettingsError, match=re.escape(message)):
            load_settings(write_settings(tmp_path, text))

    def test_given_a_status_table_without_review_names_the_missing_key(self, tmp_path):
        text = POLICY + "[types.policy.status.Draft]\n"

        with pytest.raises(SettingsError, match=r"missing key .*Draft.*review"):
            load_settings(write_settings(tmp_path, text))

    @pytest.mark.parametrize(
        ("table", "message"),
        [
            ("review = false\nexpires = true\n", r"unknown key .*Draft.*expires"),
            ("review = 0\n", r"Draft.*review.* must be true or false"),
        ],
    )
    def test_given_a_status_table_with_a_bad_key_names_it(
        self, tmp_path, table, message
    ):
        text = POLICY + f"[types.policy.status.Draft]\n{table}"

        with pytest.raises(SettingsError, match=message):
            load_settings(write_settings(tmp_path, text))

    def test_given_a_status_that_is_not_a_table_names_it(self, tmp_path):
        text = POLICY.replace("statuses", 'status = "Draft"\nstatuses')
        message = "'types.policy.status' must be a table"

        with pytest.raises(SettingsError, match=re.escape(message)):
            load_settings(write_settings(tmp_path, text))

    def test_given_a_reviewed_status_and_no_period_names_the_status(self, tmp_path):
        text = (
            '[types.policy]\nstatuses = ["Draft", "Active"]\n'
            "[types.policy.status.Active]\nreview = true\n"
        )

        with pytest.raises(SettingsError, match=r"types\.policy\.status.*Active"):
            load_settings(write_settings(tmp_path, text))


class TestTypeReviewPeriod:
    """A type can set its own review period (#49, ADR-010)."""

    def test_given_a_types_own_period_reads_it(self, tmp_path):
        text = POLICY + "review-after-days = 90\n"

        rules = load_settings(write_settings(tmp_path, text)).types["policy"]

        assert rules.review_after_days == 90

    def test_given_a_reviewed_type_with_its_own_period_needs_no_repo_period(
        self, tmp_path
    ):
        text = "[types.policy]\nreview = true\nreview-after-days = 90\n"

        assert load_settings(write_settings(tmp_path, text)).review_after_days is None

    @pytest.mark.parametrize("days", [0, -30])
    def test_given_a_types_period_below_one_day_names_the_key(self, tmp_path, days):
        text = POLICY + f"review-after-days = {days}\n"

        with pytest.raises(
            SettingsError,
            match=re.escape("'types.policy.review-after-days' must be at least 1"),
        ):
            load_settings(write_settings(tmp_path, text))
