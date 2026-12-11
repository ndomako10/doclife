"""doclife new: starting a document from what the settings say (#30,
ADR-002, ADR-009, ADR-010). Real git, which next-id reads."""

from datetime import date

import pytest
from conftest import git, put

from doclife.cli import main
from doclife.idpatterns import slug

TODAY = date(2026, 6, 15)
ADRS = """include = ["docs/**/*.md"]
review-after-days = 365

[[places]]
path = "docs/adr/**"
types = ["adr"]

[types.adr]
id = "ADR-NNN"
name = "ADR-NNN-*"
statuses = ["Proposed", "Accepted", "Superseded by ADR-NNN"]
[types.adr.body]
title = "ADR-NNN: *"
"""
PLAIN = 'include = ["**/*.md"]\n'


def text_of(root, name: str) -> str:
    return (root / name).read_bytes().decode("utf-8")


def new(*args: str) -> int:
    return main(["new", *args], today=TODAY)


def files(root) -> list[str]:
    """Every file but the settings."""
    found = (p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())
    return sorted(n for n in found if n != "doclife.toml" and n[:5] != ".git/")


@pytest.fixture
def repo(git_repo):
    put(git_repo, "doclife.toml", ADRS)
    return git_repo


def settings(root, text: str) -> None:
    put(root, "doclife.toml", text)


def adr(status: str = "Accepted", *extra: str) -> str:
    lines = "".join(f"{line}\n" for line in extra)
    return (
        f"---\nstatus: {status}\n{lines}date_created: 2026-01-01\n"
        "date_modified: 2026-01-01\n---\n\n# ADR-001: Old\n"
    )


class TestSlug:
    @pytest.mark.parametrize(
        ("title", "expected"),
        [
            ("Retry policy", "retry-policy"),
            ("  Use git: what, why & how? ", "use-git-what-why-how"),
            ("Dépôt à Orléans", "depot-a-orleans"),
            ("v2.0", "v2-0"),
            ("日本", ""),
        ],
    )
    def test_is_the_title_in_lowercase_words_joined_by_hyphens(self, title, expected):
        assert slug(title) == expected


class TestNewCommand:
    def test_given_a_numbered_type_writes_the_next_document(self, repo, capsys):
        put(repo, "docs/adr/ADR-001-old.md", adr())

        assert new("adr", "Retry policy") == 0

        assert capsys.readouterr().out == "docs/adr/ADR-002-retry-policy.md\n"
        assert text_of(repo, "docs/adr/ADR-002-retry-policy.md") == (
            "---\nstatus: Proposed\ndate_created: 2026-06-15\n"
            "date_modified: 2026-06-15\n---\n\n# ADR-002: Retry policy\n"
        )

    def test_what_it_writes_passes_check(self, repo):
        new("adr", "Retry policy")
        git(repo, "add", "-A")

        assert main(["check"], today=TODAY) == 0

    def test_given_a_type_with_no_rules_writes_a_plain_document(self, repo):
        settings(repo, PLAIN + "[types.note]\n")

        assert new("note", "Café opening", "--folder", "notes") == 0

        assert text_of(repo, "notes/cafe-opening.md") == (
            "---\ntype: note\ndate_created: 2026-06-15\n"
            "date_modified: 2026-06-15\n---\n\n# Café opening\n"
        )

    def test_given_an_id_and_no_name_pattern_names_the_file_by_both(self, repo):
        settings(repo, PLAIN + '[types.kb]\nid = "KB-NNNN"\n')

        new("kb", "Printers", "--folder", "kb")

        assert files(repo) == ["kb/KB-0001-printers.md"]

    def test_given_a_dated_name_and_title_fills_in_today(self, repo):
        settings(
            repo,
            PLAIN + '[types.log]\nname = "YYYY-MM-DD-*"\n'
            '[types.log.body]\ntitle = "YYYY-MM-DD: *"\n',
        )

        new("log", "Outage", "--folder", "logs")

        assert files(repo) == ["logs/2026-06-15-outage.md"]
        assert "\n# 2026-06-15: Outage\n" in text_of(repo, files(repo)[0])

    def test_given_a_title_form_open_straight_after_the_id_adds_a_colon(self, repo):
        settings(repo, ADRS.replace('"ADR-NNN: *"', '"ADR-NNN*"'))

        new("adr", "Retry policy")

        text = text_of(repo, "docs/adr/ADR-001-retry-policy.md")
        assert "\n# ADR-001: Retry policy\n" in text

    def test_given_ids_in_folders_names_the_folder(self, repo):
        settings(
            repo,
            PLAIN + '[types.plan]\nid = "NNN"\nname = "NNN-*"\n'
            'id-in = "folder"\nid-field = "plan"\n',
        )

        new("plan", "New network", "--folder", "plans")

        assert files(repo) == ["plans/001-new-network/README.md"]
        assert "\nplan: 001\n" in text_of(repo, files(repo)[0])

    def test_given_a_place_that_fixes_fields_writes_them(self, repo):
        settings(
            repo,
            PLAIN + '[[places]]\npath = "servers/*.md"\ntypes = ["asset", "rack"]\n'
            'fields = { kind = "server" }\n[types.asset]\n[types.rack]\n',
        )

        new("asset", "Web 1")

        assert text_of(repo, "servers/web-1.md").startswith(
            "---\ntype: asset\nkind: server\ndate_created"
        )

    def test_given_a_reviewed_type_sets_last_reviewed_to_today(self, repo):
        settings(repo, ADRS.replace("[types.adr]\n", "[types.adr]\nreview = true\n"))

        new("adr", "Retry policy")

        text = text_of(repo, "docs/adr/ADR-001-retry-policy.md")
        assert "date_modified: 2026-06-15\nlast_reviewed: 2026-06-15\n---" in text

    def test_given_a_starting_status_not_reviewed_leaves_last_reviewed_out(self, repo):
        settings(
            repo,
            ADRS.replace("[types.adr]\n", "[types.adr]\nreview = true\n")
            + "[types.adr.status.Proposed]\nreview = false\n",
        )

        new("adr", "Retry policy")

        text = text_of(repo, "docs/adr/ADR-001-retry-policy.md")
        assert "last_reviewed" not in text

    def test_given_a_status_writes_it(self, repo):
        new("adr", "Retry policy", "--status", "Accepted")

        text = text_of(repo, "docs/adr/ADR-001-retry-policy.md")
        assert text.startswith("---\nstatus: Accepted\n")

    def test_from_a_subfolder_prints_the_path_from_there(
        self, repo, monkeypatch, capsys
    ):
        (repo / "docs").mkdir()
        monkeypatch.chdir(repo / "docs")

        new("adr", "Retry policy")

        assert capsys.readouterr().out == "adr/ADR-001-retry-policy.md\n"

    def test_when_the_highest_id_is_on_another_branch_says_so(self, repo, capsys):
        git(repo, "add", "-A")
        git(repo, "commit", "-qm", "init")
        git(repo, "switch", "-qc", "other")
        put(repo, "docs/adr/ADR-001-old.md", adr())
        git(repo, "add", "-A")
        git(repo, "commit", "-qm", "adr")
        git(repo, "switch", "-q", "-")

        assert new("adr", "Retry policy") == 0

        captured = capsys.readouterr()
        assert captured.out == "docs/adr/ADR-002-retry-policy.md\n"
        assert captured.err == "ADR-001 is taken on other\n"


class TestTheBodyOfANewDocument:
    def test_given_a_template_copies_it_under_the_h1(self, repo):
        settings(repo, ADRS + 'template = "templates/adr.md"\n')
        put(
            repo,
            "templates/adr.md",
            "## Context\r\n\r\n{{id}}, {{title}}, {{date}}, {{other}}\r\n",
        )

        new("adr", "Use {{date}}")

        text = text_of(repo, "docs/adr/ADR-001-use-date.md")
        assert text.endswith(
            "# ADR-001: Use {{date}}\n\n## Context\n\n"
            "ADR-001, Use {{date}}, 2026-06-15, {{other}}\n"
        )

    def test_given_no_template_starts_the_required_sections(self, repo):
        settings(
            repo,
            ADRS + 'sections = ["Context", "Rollback*", "Related"]\n'
            'last-section = "related"\n',
        )

        new("adr", "Retry policy")

        text = text_of(repo, "docs/adr/ADR-001-retry-policy.md")
        assert text.endswith(
            "# ADR-001: Retry policy\n\n## Context\n\n## Rollback\n\n## Related\n"
        )

    def test_given_a_template_that_is_missing_refuses(self, repo, capsys):
        settings(repo, ADRS + 'template = "templates/adr.md"\n')

        assert new("adr", "Retry policy") == 2
        assert "templates/adr.md" in capsys.readouterr().err
        assert files(repo) == []


class TestWhenNewRefuses:
    def refused(self, repo, capsys, *args: str) -> str:
        before = files(repo)
        assert new(*args) == 2
        assert files(repo) == before
        captured = capsys.readouterr()
        assert captured.out == ""
        return captured.err

    def test_given_a_file_already_there_leaves_it(self, repo, capsys):
        settings(repo, PLAIN + "[types.note]\n")
        put(repo, "notes/a.md", "mine\n")

        err = self.refused(repo, capsys, "note", "A", "--folder", "notes")

        assert "notes/a.md already exists" in err
        assert text_of(repo, "notes/a.md") == "mine\n"

    def test_given_a_type_not_in_the_settings(self, repo, capsys):
        assert "no type 'memo'" in self.refused(repo, capsys, "memo", "A")

    @pytest.mark.parametrize("title", ["", "  ", "日本"])
    def test_given_a_title_with_nothing_for_a_file_name(self, repo, capsys, title):
        assert "file name" in self.refused(repo, capsys, "adr", title)

    def test_given_a_type_no_place_allows_asks_for_a_folder(self, repo, capsys):
        settings(repo, ADRS + "[types.note]\n")

        assert "--folder" in self.refused(repo, capsys, "note", "A")

    def test_given_a_type_several_places_allow_names_their_folders(self, repo, capsys):
        settings(repo, ADRS + '[[places]]\npath = "docs/old/*.md"\ntypes = ["adr"]\n')

        err = self.refused(repo, capsys, "adr", "A")

        assert "--folder" in err
        assert "docs/adr" in err
        assert "docs/old" in err

    def test_given_a_folder_where_the_type_does_not_belong(self, repo, capsys):
        settings(
            repo, ADRS + '[[places]]\npath = "docs/n/**"\ntypes = ["n"]\n[types.n]\n'
        )

        err = self.refused(repo, capsys, "adr", "A", "--folder", "docs/n")
        assert "docs/n/ADR-001-a.md: type adr doesn't belong in docs/n/**" in err

    def test_given_a_folder_in_no_place(self, repo, capsys):
        err = self.refused(repo, capsys, "adr", "A", "--folder", "docs/x")
        assert "docs/x/ADR-001-a.md: matches no place" in err

    def test_given_a_folder_doclife_does_not_check(self, repo, capsys):
        err = self.refused(repo, capsys, "adr", "A", "--folder", "src")
        assert "src/ADR-001-a.md: not a document doclife checks" in err

    def test_given_a_folder_outside_the_repo(self, repo, capsys):
        assert "outside" in self.refused(repo, capsys, "adr", "A", "--folder", "..")

    def test_given_a_status_the_type_does_not_have(self, repo, capsys):
        err = self.refused(repo, capsys, "adr", "A", "--status", "Done")
        assert "'Done'" in err

    def test_given_a_first_status_that_is_not_whole_asks_for_one(self, repo, capsys):
        settings(repo, ADRS.replace('"Proposed", ', "").replace('"Accepted", ', ""))

        assert "--status" in self.refused(repo, capsys, "adr", "A")


class TestNewSuperseding:
    def test_sets_the_old_documents_status_to_name_the_new_one(self, repo, capsys):
        put(repo, "docs/adr/ADR-001-old.md", adr(tag := "Accepted", "tags: [a]"))

        assert new("adr", "Retry policy", "--supersedes", "ADR-001") == 0

        expected = adr(tag, "tags: [a]").replace(
            "status: Accepted", "status: Superseded by ADR-002"
        )
        assert text_of(repo, "docs/adr/ADR-001-old.md") == expected
        captured = capsys.readouterr()
        assert captured.out == "docs/adr/ADR-002-retry-policy.md\n"
        assert captured.err == "docs/adr/ADR-001-old.md: status Superseded by ADR-002\n"

    def test_given_several_entries_that_name_an_id_takes_the_one_named(self, repo):
        both = ADRS.replace('ADR-NNN"]', 'ADR-NNN", "Merged into ADR-NNN*"]')
        settings(repo, both)
        put(repo, "docs/adr/ADR-001-old.md", adr())

        args = ["--supersedes", "ADR-001", "--supersedes-status"]
        assert new("adr", "B", *args, "Merged into ADR-NNN*") == 0

        text = text_of(repo, "docs/adr/ADR-001-old.md")
        assert "status: Merged into ADR-002\n" in text

    def test_keeps_the_old_files_line_endings_and_byte_order_mark(self, repo):
        old = "\ufeff" + adr().replace("\n", "\r\n")
        put(repo, "docs/adr/ADR-001-old.md", old)

        new("adr", "B", "--supersedes", "ADR-001")

        assert text_of(repo, "docs/adr/ADR-001-old.md") == old.replace(
            "Accepted", "Superseded by ADR-002"
        )

    def refused(self, repo, capsys, *args: str) -> str:
        before = {name: text_of(repo, name) for name in files(repo)}
        assert new("adr", "B", *args) == 2
        assert {name: text_of(repo, name) for name in files(repo)} == before
        return capsys.readouterr().err

    def test_given_an_id_no_document_has_refuses(self, repo, capsys):
        err = self.refused(repo, capsys, "--supersedes", "ADR-009")
        assert "no adr has the id ADR-009" in err

    def test_given_a_document_of_another_type_refuses(self, repo, capsys):
        settings(repo, ADRS.replace('["adr"]', '["adr", "memo"]') + "[types.memo]\n")
        put(repo, "docs/adr/ADR-001-old.md", adr("Accepted", "type: memo"))

        err = self.refused(repo, capsys, "--supersedes", "ADR-001")
        assert "no adr has the id ADR-001" in err

    def test_given_an_id_two_documents_have_refuses(self, repo, capsys):
        put(repo, "docs/adr/ADR-001-old.md", adr())
        put(repo, "docs/adr/ADR-001-older.md", adr())

        err = self.refused(repo, capsys, "--supersedes", "ADR-001")
        assert "ADR-001-older.md" in err

    def test_given_a_document_already_superseded_refuses(self, repo, capsys):
        put(repo, "docs/adr/ADR-001-old.md", adr("Superseded by ADR-002"))
        put(repo, "docs/adr/ADR-002-x.md", adr())

        err = self.refused(repo, capsys, "--supersedes", "ADR-001")
        assert "already Superseded by ADR-002" in err

    @pytest.mark.parametrize(
        "old", ["# No frontmatter\n", "---\ntype: adr\n---\n# No status\n"]
    )
    def test_given_a_document_with_no_status_refuses(self, repo, capsys, old):
        put(repo, "docs/adr/ADR-001-old.md", old)

        err = self.refused(repo, capsys, "--supersedes", "ADR-001")
        assert "ADR-001-old.md: no status to set" in err

    def test_given_a_type_with_no_status_naming_an_id_refuses(self, repo, capsys):
        settings(repo, ADRS.replace(', "Superseded by ADR-NNN"', ""))
        put(repo, "docs/adr/ADR-001-old.md", adr())

        err = self.refused(repo, capsys, "--supersedes", "ADR-001")
        assert "no status that names an id" in err

    def test_given_several_entries_and_none_named_refuses(self, repo, capsys):
        both = ADRS.replace('ADR-NNN"]', 'ADR-NNN", "Merged into ADR-NNN"]')
        settings(repo, both)
        put(repo, "docs/adr/ADR-001-old.md", adr())

        err = self.refused(repo, capsys, "--supersedes", "ADR-001")
        assert "--supersedes-status" in err
        assert "Merged into ADR-NNN" in err

    def test_given_an_entry_that_names_no_id_refuses(self, repo, capsys):
        put(repo, "docs/adr/ADR-001-old.md", adr())

        args = ["--supersedes", "ADR-001", "--supersedes-status", "Accepted"]
        assert "'Accepted'" in self.refused(repo, capsys, *args)

    def test_given_a_type_with_no_id_refuses(self, repo, capsys):
        settings(repo, PLAIN + "[types.adr]\n")

        args = ["--folder", "x", "--supersedes", "ADR-001"]
        assert "has no id" in self.refused(repo, capsys, *args)

    def test_given_a_status_entry_but_nothing_to_supersede_exits_2(self, repo):
        with pytest.raises(SystemExit) as exited:
            new("adr", "B", "--supersedes-status", "Superseded by ADR-NNN")

        assert exited.value.code == 2
