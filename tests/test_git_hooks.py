"""Stamping from git hooks (#43, ADR-002, ADR-003): the staged copy before
a commit, and the other copies after it. Real git throughout."""

import subprocess
import sys
from datetime import date

import pytest
from conftest import git

from doclife.cli import main
from doclife.git import git_version
from doclife.install import GIT_WITH_CONFIG_HOOKS

TODAY = date(2026, 6, 15)
SETTINGS = 'include = ["**/*.md"]\n[types.policy]\n'
OLD = "---\ntype: policy\ndate_modified: 2026-01-01\nstatus: Draft\n---\n# Leave\n"
NEW = OLD.replace("2026-01-01", "2026-06-15")
BOM = b"\xef\xbb\xbf"


def blob(root, name: str) -> bytes:
    """A file's bytes as git holds them: ":a.md" staged, "HEAD:a.md"."""
    return subprocess.run(
        ["git", "cat-file", "blob", name], cwd=root, check=True, capture_output=True
    ).stdout


def put(root, name: str, content: str | bytes) -> None:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    data = content.encode("utf-8") if isinstance(content, str) else content
    path.write_bytes(data)


def stage(root, name: str, content: str | bytes) -> None:
    put(root, name, content)
    git(root, "add", name)


def stamp_staged() -> int:
    return main(["stamp", "--staged"], today=TODAY)


def stamp_committed() -> int:
    return main(["stamp", "--committed"], today=date(2026, 6, 16))


@pytest.fixture
def repo(git_repo):
    """A repo with one policy committed, dated 2026-01-01."""
    git(git_repo, "config", "core.autocrlf", "false")
    stage(git_repo, "doclife.toml", SETTINGS)
    stage(git_repo, "a.md", OLD)
    git(git_repo, "commit", "-qm", "init")
    return git_repo


class TestStampStaged:
    def test_given_a_staged_change_stamps_the_staged_copy_only(self, repo, capsys):
        stage(repo, "a.md", OLD + "More.\n")

        assert stamp_staged() == 0

        assert blob(repo, ":a.md").decode() == NEW + "More.\n"
        assert (repo / "a.md").read_text(encoding="utf-8") == OLD + "More.\n"
        assert capsys.readouterr().err == "stamped a.md\n"

    def test_given_a_document_not_staged_leaves_it(self, repo):
        put(repo, "a.md", OLD + "More.\n")

        assert stamp_staged() == 0

        assert blob(repo, ":a.md").decode() == OLD

    def test_given_a_partly_staged_document_keeps_the_rest_unstaged(self, repo):
        stage(repo, "a.md", OLD + "Staged.\n")
        put(repo, "a.md", OLD.replace("Draft", "Active") + "Staged.\n")

        stamp_staged()

        assert blob(repo, ":a.md").decode() == NEW + "Staged.\n"
        assert "status: Active" in (repo / "a.md").read_text(encoding="utf-8")

    def test_before_the_first_commit_stamps_a_new_document(self, git_repo):
        stage(git_repo, "doclife.toml", SETTINGS)
        stage(git_repo, "a.md", OLD)

        assert stamp_staged() == 0

        assert blob(git_repo, ":a.md").decode() == NEW

    def test_given_crlf_and_a_byte_order_mark_keeps_both(self, repo):
        old = BOM + (OLD + "More.\n").replace("\n", "\r\n").encode()
        stage(repo, "a.md", old)

        stamp_staged()

        assert blob(repo, ":a.md") == old.replace(b"2026-01-01", b"2026-06-15")

    def test_given_a_file_that_is_not_a_document_leaves_it(self, repo):
        stage(repo, "notes.txt", OLD)

        assert stamp_staged() == 0

        assert blob(repo, ":notes.txt").decode() == OLD

    def test_given_an_executable_document_keeps_its_mode(self, repo):
        stage(repo, "a.md", OLD + "More.\n")
        git(repo, "update-index", "--chmod=+x", "a.md")

        stamp_staged()

        assert git(repo, "ls-files", "-s", "a.md").startswith("100755 ")

    def test_given_a_renamed_document_stamps_it_under_its_new_name(self, repo):
        git(repo, "mv", "a.md", "dépôt.md")

        stamp_staged()

        assert blob(repo, ":dépôt.md").decode() == NEW

    def test_given_a_deleted_document_does_nothing(self, repo, capsys):
        git(repo, "rm", "-q", "a.md")

        assert stamp_staged() == 0
        assert capsys.readouterr().err == ""

    def test_given_a_document_that_is_not_utf_8_exits_2_naming_it(self, repo, capsys):
        stage(repo, "a.md", OLD.encode() + b"caf\xe9\n")

        assert stamp_staged() == 2
        assert "a.md: not UTF-8" in capsys.readouterr().err

    def test_when_only_the_body_counts_compares_the_staged_body_with_head(self, repo):
        stage(repo, "doclife.toml", 'modified-on = "body"\n' + SETTINGS)
        active = OLD.replace("Draft", "Active")
        stage(repo, "a.md", active)
        put(repo, "a.md", active + "A body change, not staged.\n")

        stamp_staged()

        assert blob(repo, ":a.md").decode() == active

    def test_when_the_change_makes_it_reviewed_sets_last_reviewed(self, repo, capsys):
        settings = (
            "review-after-days = 365\n" + SETTINGS + "review = true\n"
            'statuses = ["Draft", "Active"]\n'
            "[types.policy.status.Draft]\nreview = false\n"
        )
        put(repo, "doclife.toml", settings)
        stage(repo, "a.md", OLD.replace("Draft", "Active"))

        stamp_staged()

        assert "last_reviewed: 2026-06-15" in blob(repo, ":a.md").decode()
        assert "a.md: last_reviewed set to 2026-06-15" in capsys.readouterr().err

    def test_when_ending_a_merge_stamps_only_what_differs_from_both_sides(self, repo):
        main_branch = git(repo, "branch", "--show-current").strip()
        git(repo, "switch", "-qc", "other")
        stage(repo, "a.md", OLD + "Theirs.\n")
        stage(repo, "b.md", OLD)
        git(repo, "commit", "-qm", "theirs")
        git(repo, "switch", "-q", main_branch)
        stage(repo, "a.md", OLD + "Ours.\n")
        git(repo, "commit", "-qm", "ours")
        subprocess.run(
            ["git", "merge", "-q", "other"], cwd=repo, capture_output=True, check=False
        )
        stage(repo, "a.md", OLD + "Both.\n")

        stamp_staged()

        assert blob(repo, ":a.md").decode() == NEW + "Both.\n"
        assert blob(repo, ":b.md").decode() == OLD

    def test_when_settings_are_below_the_top_stamps_only_documents_there(
        self, git_repo, monkeypatch
    ):
        stage(git_repo, "cfg/doclife.toml", SETTINGS)
        stage(git_repo, "cfg/a.md", OLD)
        stage(git_repo, "top.md", OLD)
        # git gives a hook the index by a path from the top folder
        monkeypatch.setenv("GIT_INDEX_FILE", str(git_repo / ".git" / "index"))

        args = ["stamp", "--staged", "--config", "cfg/doclife.toml"]
        assert main(args, today=TODAY) == 0

        assert blob(git_repo, ":cfg/a.md").decode() == NEW
        assert blob(git_repo, ":top.md").decode() == OLD

    def test_when_there_is_no_settings_file_does_nothing(self, git_repo):
        stage(git_repo, "a.md", OLD)

        assert stamp_staged() == 0
        assert main(["stamp", "--staged", "--config", "gone.toml"], today=TODAY) == 0

        assert blob(git_repo, ":a.md").decode() == OLD


class TestStampCommitted:
    @pytest.fixture
    def stamped(self, repo):
        """A commit whose document was stamped only in its staged copy."""
        stage(repo, "a.md", OLD + "More.\n")
        stamp_staged()
        git(repo, "commit", "-qm", "more")
        return repo

    def test_copies_the_committed_date_and_leaves_the_working_copy_clean(self, stamped):
        assert stamp_committed() == 0

        assert (stamped / "a.md").read_text(encoding="utf-8") == NEW + "More.\n"
        assert git(stamped, "status", "--short") == ""

    def test_given_unstaged_changes_keeps_them(self, stamped):
        put(stamped, "a.md", OLD.replace("Draft", "Active") + "More.\n")

        stamp_committed()

        text = (stamped / "a.md").read_text(encoding="utf-8")
        assert text == NEW.replace("Draft", "Active") + "More.\n"
        assert git(stamped, "status", "--short") == " M a.md\n"

    def test_given_a_crlf_working_copy_keeps_its_line_endings(self, stamped):
        put(stamped, "a.md", (OLD + "More.\n").replace("\n", "\r\n"))

        stamp_committed()

        expected = (NEW + "More.\n").replace("\n", "\r\n").encode()
        assert (stamped / "a.md").read_bytes() == expected

    def test_given_a_staged_copy_with_the_old_date_updates_it(self, stamped):
        git(stamped, "add", "a.md")  # as a commit by path leaves it

        stamp_committed()

        assert blob(stamped, ":a.md").decode() == NEW + "More.\n"

    def test_given_a_document_with_no_frontmatter_leaves_it(self, repo):
        stage(repo, "a.md", "# Leave\n")
        git(repo, "commit", "-qm", "plain")

        assert stamp_committed() == 0
        assert (repo / "a.md").read_text(encoding="utf-8") == "# Leave\n"

    def test_given_a_working_copy_deleted_since_leaves_it_deleted(self, stamped):
        (stamped / "a.md").unlink()

        assert stamp_committed() == 0
        assert not (stamped / "a.md").exists()

    def test_given_the_first_commit_copies_its_dates(self, git_repo):
        stage(git_repo, "doclife.toml", SETTINGS)
        stage(git_repo, "a.md", OLD)
        stamp_staged()
        git(git_repo, "commit", "-qm", "init")

        assert stamp_committed() == 0
        assert (git_repo / "a.md").read_text(encoding="utf-8") == NEW

    def test_given_a_merge_commit_copies_the_dates_it_stamped(self, repo):
        main_branch = git(repo, "branch", "--show-current").strip()
        git(repo, "switch", "-qc", "other")
        stage(repo, "a.md", OLD + "Theirs.\n")
        git(repo, "commit", "-qm", "theirs")
        git(repo, "switch", "-q", main_branch)
        stage(repo, "a.md", OLD + "Ours.\n")
        git(repo, "commit", "-qm", "ours")
        subprocess.run(
            ["git", "merge", "-q", "other"], cwd=repo, capture_output=True, check=False
        )
        stage(repo, "a.md", OLD + "Both.\n")
        stamp_staged()
        git(repo, "commit", "-qm", "merge")

        stamp_committed()

        assert (repo / "a.md").read_text(encoding="utf-8") == NEW + "Both.\n"


class TestStampUsage:
    @pytest.mark.parametrize(
        "args", [["--staged", "a.md"], ["--committed", "a.md"], []]
    )
    def test_given_not_exactly_one_of_paths_staged_or_committed_exits_2(
        self, repo, args
    ):
        with pytest.raises(SystemExit) as exited:
            main(["stamp", *args], today=TODAY)

        assert exited.value.code == 2


class TestInstall:
    @pytest.fixture(autouse=True)
    def new_enough_git(self, monkeypatch):
        monkeypatch.setattr("doclife.install.git_version", lambda: (2, 54))

    def config(self, root, key: str) -> str:
        return git(root, "config", "--local", "--get-all", key).strip()

    def test_adds_a_hook_before_each_commit_and_one_after(self, repo):
        assert main(["install"]) == 0

        assert self.config(repo, "hook.doclife-stamp.event") == "pre-commit"
        before = self.config(repo, "hook.doclife-stamp.command")
        assert before.endswith("-P -m doclife stamp --staged")
        assert self.config(repo, "hook.doclife-sync.event") == "post-commit"
        after = self.config(repo, "hook.doclife-sync.command")
        assert after.endswith("-P -m doclife stamp --committed")

    def test_when_run_again_changes_nothing(self, repo):
        main(["install"])
        before = git(repo, "config", "--local", "--list")

        assert main(["install"]) == 0

        assert git(repo, "config", "--local", "--list") == before

    def test_given_settings_below_the_top_names_them_in_the_hooks(self, git_repo):
        put(git_repo, "cfg/my doclife.toml", SETTINGS)

        main(["install", "--config", "cfg/my doclife.toml"])

        command = self.config(git_repo, "hook.doclife-stamp.command")
        assert command.endswith("--config 'cfg/my doclife.toml'")

    def test_given_a_git_that_ignores_config_hooks_refuses(
        self, repo, monkeypatch, capsys
    ):
        monkeypatch.setattr("doclife.install.git_version", lambda: (2, 53))

        assert main(["install"]) == 2

        assert "needs git 2.54 or newer" in capsys.readouterr().err
        assert "doclife" not in git(repo, "config", "--local", "--list")

    def test_outside_a_git_repo_exits_2(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
        put(tmp_path, "doclife.toml", SETTINGS)

        assert main(["install"]) == 2


class TestUninstall:
    def test_when_installed_removes_both_hooks(self, repo, monkeypatch):
        monkeypatch.setattr("doclife.install.git_version", lambda: (2, 54))
        main(["install"])

        assert main(["uninstall"]) == 0

        assert "doclife" not in git(repo, "config", "--local", "--list")

    def test_when_not_installed_exits_0(self, repo):
        assert main(["uninstall"]) == 0

    def test_without_a_settings_file_still_works(self, git_repo):
        assert main(["uninstall"]) == 0


@pytest.mark.skipif(
    git_version() < GIT_WITH_CONFIG_HOOKS, reason="git doesn't run hooks in its config"
)
class TestACommitInAnInstalledClone:
    """The hooks as git runs them, so dated with the real today."""

    @pytest.fixture
    def installed(self, repo):
        assert main(["install"]) == 0
        return repo

    def dated(self) -> str:
        return OLD.replace("2026-01-01", date.today().isoformat())

    @pytest.mark.parametrize("how", [["-qm", "c"], ["-qam", "c"], ["-qm", "c", "a.md"]])
    def test_is_stamped_the_first_time_and_leaves_the_repo_clean(self, installed, how):
        put(installed, "a.md", OLD + "More.\n")
        if how == ["-qm", "c"]:
            git(installed, "add", "a.md")

        git(installed, "commit", *how)

        assert blob(installed, "HEAD:a.md").decode() == self.dated() + "More.\n"
        assert git(installed, "status", "--short") == ""

    def test_with_an_unstaged_edit_beside_the_date_keeps_it(self, installed):
        stage(installed, "a.md", OLD + "More.\n")
        put(installed, "a.md", OLD.replace("Draft", "Active") + "More.\n")

        git(installed, "commit", "-qm", "c")

        assert blob(installed, "HEAD:a.md").decode() == self.dated() + "More.\n"
        text = (installed / "a.md").read_text(encoding="utf-8")
        assert text == self.dated().replace("Draft", "Active") + "More.\n"

    def test_after_one_another_hook_refused_is_stamped(self, installed):
        stage(installed, "a.md", OLD + "More.\n")
        refuse = ["-c", "hook.no.event=commit-msg", "-c", "hook.no.command=exit 1"]
        with pytest.raises(subprocess.CalledProcessError):
            git(installed, *refuse, "commit", "-qm", "c")

        git(installed, "commit", "-qm", "c")

        assert blob(installed, "HEAD:a.md").decode() == self.dated() + "More.\n"
        assert git(installed, "status", "--short") == ""

    def test_in_a_repo_with_its_own_doclife_folder_runs_the_real_doclife(
        self, installed
    ):
        put(installed, "doclife/__main__.py", "raise SystemExit('wrong doclife')\n")
        stage(installed, "a.md", OLD + "More.\n")

        git(installed, "commit", "-qm", "c")

        assert blob(installed, "HEAD:a.md").decode() == self.dated() + "More.\n"

    def test_runs_the_python_that_installed_it(self, installed):
        command = git(installed, "config", "hook.doclife-stamp.command")

        assert sys.executable.replace("\\", "/") in command
