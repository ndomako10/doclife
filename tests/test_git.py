"""Reading each file's last commit date from git."""

import subprocess
from datetime import date
from pathlib import Path
from unittest.mock import patch

import pytest

from doclife.git import (
    GitError,
    added_dates,
    committed_texts,
    file_history,
    files_on_branches,
    last_commit_dates,
    read_blobs,
    repo_prefix,
    tracked_files,
    working_tree_files,
)

ROOT = Path("/repo")


def run_returning(stdout: str):
    completed = subprocess.CompletedProcess(
        args=[], returncode=0, stdout=stdout.encode()
    )
    return patch("doclife.git.subprocess.run", return_value=completed)


class TestLastCommitDates:
    def test_given_a_file_in_several_commits_returns_the_newest_date(self):
        log = "@2026-03-09\n\ndocs/a.md\n@2026-03-02\n\ndocs/a.md\ndocs/b.md\n"

        with run_returning(log):
            dates = last_commit_dates(ROOT)

        assert dates == {"docs/a.md": date(2026, 3, 9), "docs/b.md": date(2026, 3, 2)}

    def test_given_a_shallow_clones_boundary_commit_gives_its_files_no_date(self):
        log = (
            "@2026-03-09\tHEAD\n\ndocs/a.md\n"
            "@2026-03-02\tgrafted\n\ndocs/a.md\ndocs/b.md\n"
        )

        with run_returning(log):
            dates = last_commit_dates(ROOT)

        assert dates == {"docs/a.md": date(2026, 3, 9), "docs/b.md": None}

    def test_given_an_empty_log_returns_nothing(self):
        with run_returning(""):
            assert last_commit_dates(ROOT) == {}

    def test_asks_git_for_author_dates_with_paths_unquoted_from_root(self):
        with run_returning("") as run:
            last_commit_dates(ROOT)

        command = run.call_args.args[0]
        assert command[:3] == ["git", "-c", "core.quotePath=false"]
        assert "--format=@%as%x09%D" in command
        assert "--decorate-refs-exclude=*" in command  # no branch named grafted
        assert "--name-only" in command
        assert "--relative" in command
        assert run.call_args.kwargs["cwd"] == ROOT

    def test_given_a_folder_that_is_not_a_git_repo_raises_a_git_error(self):
        failure = subprocess.CalledProcessError(
            128, ["git"], stderr=b"fatal: not a git repository"
        )
        with (
            patch("doclife.git.subprocess.run", side_effect=failure),
            pytest.raises(GitError, match="not a git repository"),
        ):
            last_commit_dates(ROOT)

    def test_given_git_is_not_installed_raises_a_git_error(self):
        with (
            patch("doclife.git.subprocess.run", side_effect=FileNotFoundError("git")),
            pytest.raises(GitError, match="git"),
        ):
            last_commit_dates(ROOT)


class TestTrackedFiles:
    def test_returns_each_tracked_path_from_the_repo_root(self):
        with run_returning("docs/a.md\0docs/café.md\0README.md\0") as run:
            files = tracked_files(ROOT)

        assert files == ["docs/a.md", "docs/café.md", "README.md"]
        assert run.call_args.args[0] == ["git", "ls-files", "-z"]
        assert run.call_args.kwargs["cwd"] == ROOT

    def test_given_an_empty_repo_returns_nothing(self):
        with run_returning(""):
            assert tracked_files(ROOT) == []

    def test_given_a_folder_that_is_not_a_git_repo_raises_a_git_error(self):
        failure = subprocess.CalledProcessError(
            128, ["git"], stderr=b"fatal: not a git repository"
        )
        with (
            patch("doclife.git.subprocess.run", side_effect=failure),
            pytest.raises(GitError, match="not a git repository"),
        ):
            tracked_files(ROOT)


def commit(root, files: dict[str, str]) -> None:
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="")
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "docs"], cwd=root, check=True)


class TestFromASubfolder:
    """Real git: doclife runs git in the settings file's folder, which may be
    below the repo's top folder (#20)."""

    def test_last_commit_dates_gives_paths_from_that_folder(self, git_repo):
        commit(git_repo, {"cfg/a.md": "a\n", "top.md": "top\n"})

        assert last_commit_dates(git_repo / "cfg") == {"a.md": date(2026, 6, 1)}

    def test_last_commit_dates_and_tracked_files_name_paths_alike(self, git_repo):
        commit(git_repo, {"cfg/a.md": "a\n", "cfg/docs/b.md": "b\n"})
        folder = git_repo / "cfg"

        assert set(last_commit_dates(folder)) == set(tracked_files(folder))

    def test_repo_prefix_gives_the_folder_from_the_top_one(self, git_repo):
        commit(git_repo, {"cfg/docs/a.md": "a\n"})

        assert repo_prefix(git_repo / "cfg" / "docs") == "cfg/docs/"

    def test_repo_prefix_at_the_top_folder_is_empty(self, git_repo):
        commit(git_repo, {"a.md": "a\n"})

        assert repo_prefix(git_repo) == ""


class TestRepoPrefix:
    def test_asks_git_for_the_prefix_in_root(self):
        with run_returning("cfg/\n") as run:
            assert repo_prefix(ROOT) == "cfg/"

        assert run.call_args.args[0] == ["git", "rev-parse", "--show-prefix"]
        assert run.call_args.kwargs["cwd"] == ROOT

    def test_given_a_folder_that_is_not_a_git_repo_raises_a_git_error(self):
        failure = subprocess.CalledProcessError(
            128, ["git"], stderr=b"fatal: not a git repository"
        )
        with (
            patch("doclife.git.subprocess.run", side_effect=failure),
            pytest.raises(GitError, match="not a git repository"),
        ):
            repo_prefix(ROOT)


class TestInANewRepo:
    """Real git: a repo's first commit runs the hooks before any commit
    exists, and git log fails there rather than printing nothing."""

    def test_last_commit_dates_returns_nothing_before_the_first_commit(self, git_repo):
        (git_repo / "a.md").write_text("a\n", encoding="utf-8")
        subprocess.run(["git", "add", "a.md"], cwd=git_repo, check=True)

        assert last_commit_dates(git_repo) == {}


class TestInAShallowClone:
    """Real git: a shallow clone, as actions/checkout makes by default, shows
    each boundary commit as adding every file (#41)."""

    @pytest.fixture
    def history(self, git_repo, monkeypatch):
        """a.md in March, b.md in April, c.md in May."""
        for month, name in ((3, "a.md"), (4, "b.md"), (5, "c.md")):
            stamp = f"2026-{month:02}-01T12:00:00"
            monkeypatch.setenv("GIT_AUTHOR_DATE", stamp)
            monkeypatch.setenv("GIT_COMMITTER_DATE", stamp)
            commit(git_repo, {name: f"{name}\n"})
        return git_repo

    def clone(self, source, into, depth: int):
        git(into, "clone", "-q", f"--depth={depth}", source.as_uri(), "shallow")
        return into / "shallow"

    def test_files_changed_after_the_boundary_keep_their_dates(
        self, history, tmp_path_factory
    ):
        shallow = self.clone(history, tmp_path_factory.mktemp("clone"), depth=2)

        assert last_commit_dates(shallow)["c.md"] == date(2026, 5, 1)

    def test_files_last_committed_at_the_boundary_have_no_date(
        self, history, tmp_path_factory
    ):
        shallow = self.clone(history, tmp_path_factory.mktemp("clone"), depth=2)

        dates = last_commit_dates(shallow)

        assert dates["a.md"] is None  # really March, shown as April
        assert dates["b.md"] is None  # really April, but git can't tell

    def test_with_only_the_newest_commit_no_file_has_a_date(
        self, history, tmp_path_factory
    ):
        shallow = self.clone(history, tmp_path_factory.mktemp("clone"), depth=1)

        assert last_commit_dates(shallow) == {"a.md": None, "b.md": None, "c.md": None}

    def test_a_full_clone_with_a_branch_named_grafted_dates_every_file(self, history):
        git(history, "branch", "grafted")

        assert last_commit_dates(history) == {
            "a.md": date(2026, 3, 1),
            "b.md": date(2026, 4, 1),
            "c.md": date(2026, 5, 1),
        }


class TestWorkingTreeFiles:
    def test_asks_git_for_tracked_and_untracked_files_it_does_not_ignore(self):
        with run_returning("docs/new.md\0docs/café.md\0") as run:
            files = working_tree_files(ROOT)

        assert files == ["docs/new.md", "docs/café.md"]
        assert run.call_args.args[0] == [
            "git",
            "ls-files",
            "-z",
            "--cached",
            "--others",
            "--exclude-standard",
        ]
        assert run.call_args.kwargs["cwd"] == ROOT


def git(root, *args: str) -> None:
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)


class TestOtherBranches:
    """Real git: ids taken on another branch count as in use (#24)."""

    def test_lists_the_files_on_each_local_branch(self, git_repo):
        commit(git_repo, {"a.md": "a\n"})
        git(git_repo, "switch", "-q", "-c", "feature")
        commit(git_repo, {"b.md": "b\n"})
        git(git_repo, "switch", "-q", "-")

        branches = files_on_branches(git_repo)

        assert sorted(branches["feature"]) == ["a.md", "b.md"]
        assert "b.md" not in next(v for k, v in branches.items() if k != "feature")

    def test_lists_remote_tracking_branches_but_not_a_remotes_head(self, git_repo):
        commit(git_repo, {"a.md": "a\n"})
        git(git_repo, "update-ref", "refs/remotes/origin/feature", "HEAD")
        git(
            git_repo,
            "symbolic-ref",
            "refs/remotes/origin/HEAD",
            "refs/remotes/origin/feature",
        )

        branches = files_on_branches(git_repo)

        assert list(branches["origin/feature"]) == ["a.md"]
        assert "origin/HEAD" not in branches
        assert "origin" not in branches

    def test_from_a_subfolder_lists_only_its_files_with_paths_from_there(
        self, git_repo
    ):
        commit(git_repo, {"cfg/docs/a.md": "a\n", "top.md": "top\n"})
        git(git_repo, "branch", "feature")

        assert list(files_on_branches(git_repo / "cfg")["feature"]) == ["docs/a.md"]

    def test_before_the_first_commit_returns_nothing(self, git_repo):
        assert files_on_branches(git_repo) == {}

    def test_reads_each_files_text_as_it_is_on_a_branch(self, git_repo):
        commit(git_repo, {"cfg/a.md": "old\n", "cfg/b.md": "b\n"})
        git(git_repo, "branch", "feature")
        commit(git_repo, {"cfg/a.md": "new\n"})
        files = files_on_branches(git_repo / "cfg")["feature"]

        texts = read_blobs(git_repo / "cfg", files.values())

        assert {path: texts[oid] for path, oid in files.items()} == {
            "a.md": "old\n",
            "b.md": "b\n",
        }

    def test_given_a_name_git_cannot_find_leaves_it_out(self, git_repo):
        commit(git_repo, {"a.md": "a\n"})

        assert read_blobs(git_repo, ["HEAD:gone.md", "HEAD:a.md"]) == {
            "HEAD:a.md": "a\n"
        }

    def test_given_nothing_to_read_does_not_run_git(self):
        with run_returning("") as run:
            assert read_blobs(ROOT, []) == {}

        run.assert_not_called()


def commit_on(monkeypatch, root, day: str, files: dict[str, str]) -> None:
    """Commit the files with the given author and committer date."""
    monkeypatch.setenv("GIT_AUTHOR_DATE", f"{day}T12:00:00")
    monkeypatch.setenv("GIT_COMMITTER_DATE", f"{day}T12:00:00")
    commit(root, files)


class TestFileHistory:
    """Real git: each commit that changed a document, with its text before
    and after, for when its body last changed (#28)."""

    def test_given_a_file_in_several_commits_returns_each_change_newest_first(
        self, git_repo, monkeypatch
    ):
        commit_on(monkeypatch, git_repo, "2026-03-01", {"a.md": "one\n"})
        commit_on(monkeypatch, git_repo, "2026-04-01", {"b.md": "other\n"})
        commit_on(monkeypatch, git_repo, "2026-05-01", {"a.md": "two\n"})

        assert file_history(git_repo, ["a.md"]) == {
            "a.md": [
                (date(2026, 5, 1), "one\n", "two\n"),
                (date(2026, 3, 1), None, "one\n"),
            ]
        }

    def test_given_a_change_merged_from_a_branch_gives_each_side_its_own_parent(
        self, git_repo, monkeypatch
    ):
        commit_on(monkeypatch, git_repo, "2026-03-01", {"a.md": "1\n2\n3\n4\n5\n"})
        git(git_repo, "checkout", "-q", "-b", "side")
        commit_on(monkeypatch, git_repo, "2026-04-01", {"a.md": "1\n2\n3\n4\nfive\n"})
        git(git_repo, "checkout", "-q", "-")
        commit_on(monkeypatch, git_repo, "2026-05-01", {"a.md": "one\n2\n3\n4\n5\n"})
        git(git_repo, "merge", "-q", "--no-edit", "side")

        assert file_history(git_repo, ["a.md"]) == {
            "a.md": [  # the merge itself changes nothing either side didn't
                (date(2026, 5, 1), "1\n2\n3\n4\n5\n", "one\n2\n3\n4\n5\n"),
                (date(2026, 4, 1), "1\n2\n3\n4\n5\n", "1\n2\n3\n4\nfive\n"),
                (date(2026, 3, 1), None, "1\n2\n3\n4\n5\n"),
            ]
        }

    def test_given_a_renamed_file_follows_it_to_its_old_name(
        self, git_repo, monkeypatch
    ):
        commit_on(monkeypatch, git_repo, "2026-03-01", {"a.md": "kept\n"})
        git(git_repo, "mv", "a.md", "plans.md")
        commit_on(monkeypatch, git_repo, "2026-05-01", {})

        assert file_history(git_repo, ["plans.md"]) == {
            "plans.md": [
                (date(2026, 5, 1), "kept\n", "kept\n"),
                (date(2026, 3, 1), None, "kept\n"),
            ]
        }

    def test_given_a_file_with_no_commits_returns_no_changes(self, git_repo):
        commit(git_repo, {"a.md": "a\n"})
        (git_repo / "new.md").write_text("new\n", encoding="utf-8")

        assert file_history(git_repo, ["new.md"]) == {"new.md": []}

    def test_from_a_subfolder_takes_and_gives_paths_from_there(
        self, git_repo, monkeypatch
    ):
        commit_on(monkeypatch, git_repo, "2026-03-01", {"cfg/a.md": "one\n"})

        assert file_history(git_repo / "cfg", ["a.md"]) == {
            "a.md": [(date(2026, 3, 1), None, "one\n")]
        }

    def test_in_a_shallow_clone_the_boundary_has_no_date_and_no_text_before(
        self, git_repo, monkeypatch, tmp_path_factory
    ):
        commit_on(monkeypatch, git_repo, "2026-03-01", {"a.md": "one\n"})
        commit_on(monkeypatch, git_repo, "2026-05-01", {"a.md": "two\n"})
        into = tmp_path_factory.mktemp("clone")
        git(into, "clone", "-q", "--depth=1", git_repo.as_uri(), "shallow")

        assert file_history(into / "shallow", ["a.md"]) == {
            "a.md": [(None, None, "two\n")]
        }


class TestCommittedTexts:
    """Real git: each file's text at HEAD, for what stamp compares (#28)."""

    def test_returns_each_files_text_at_head_not_the_working_copy(self, git_repo):
        commit(git_repo, {"a.md": "committed\n"})
        (git_repo / "a.md").write_text("edited\n", encoding="utf-8")

        assert committed_texts(git_repo, ["a.md"]) == {"a.md": "committed\n"}

    def test_given_a_file_not_at_head_gives_none(self, git_repo):
        commit(git_repo, {"a.md": "a\n"})
        (git_repo / "new.md").write_text("new\n", encoding="utf-8")

        assert committed_texts(git_repo, ["new.md"]) == {"new.md": None}

    def test_given_a_staged_rename_gives_the_text_under_its_old_name(self, git_repo):
        commit(git_repo, {"a.md": "a long enough text to be seen as renamed\n"})
        git(git_repo, "mv", "a.md", "plans.md")

        assert committed_texts(git_repo, ["plans.md"]) == {
            "plans.md": "a long enough text to be seen as renamed\n"
        }

    def test_before_the_first_commit_gives_none(self, git_repo):
        (git_repo / "a.md").write_text("a\n", encoding="utf-8")

        assert committed_texts(git_repo, ["a.md"]) == {"a.md": None}


class TestAddedDates:
    """Real git: when each file was added, followed across renames, for
    backfilling date_created (#44)."""

    def test_given_files_added_on_different_days_gives_each_its_own(
        self, git_repo, monkeypatch
    ):
        commit_on(monkeypatch, git_repo, "2026-03-01", {"a.md": "a\n"})
        commit_on(monkeypatch, git_repo, "2026-04-01", {"b.md": "b\n"})
        commit_on(monkeypatch, git_repo, "2026-05-01", {"a.md": "changed\n"})

        assert added_dates(git_repo) == {
            "a.md": date(2026, 3, 1),
            "b.md": date(2026, 4, 1),
        }

    def test_given_a_renamed_file_gives_the_date_its_old_name_was_added(
        self, git_repo, monkeypatch
    ):
        commit_on(monkeypatch, git_repo, "2026-03-01", {"a.md": "kept\n"})
        git(git_repo, "mv", "a.md", "plans.md")
        commit_on(monkeypatch, git_repo, "2026-05-01", {})

        assert added_dates(git_repo) == {"plans.md": date(2026, 3, 1)}

    def test_given_a_file_renamed_twice_follows_it_to_the_first_name(
        self, git_repo, monkeypatch
    ):
        commit_on(monkeypatch, git_repo, "2026-03-01", {"a.md": "kept\n"})
        git(git_repo, "mv", "a.md", "b.md")
        commit_on(monkeypatch, git_repo, "2026-04-01", {})
        git(git_repo, "mv", "b.md", "c.md")
        commit_on(monkeypatch, git_repo, "2026-05-01", {})

        assert added_dates(git_repo) == {"c.md": date(2026, 3, 1)}

    def test_given_a_file_deleted_and_added_again_gives_the_later_add(
        self, git_repo, monkeypatch
    ):
        commit_on(monkeypatch, git_repo, "2026-03-01", {"a.md": "a\n", "b.md": "b\n"})
        git(git_repo, "rm", "-q", "a.md")
        commit_on(monkeypatch, git_repo, "2026-04-01", {})
        commit_on(monkeypatch, git_repo, "2026-05-01", {"a.md": "new\n"})

        assert added_dates(git_repo)["a.md"] == date(2026, 5, 1)

    def test_given_a_file_added_on_a_merged_branch_gives_the_branch_commits_date(
        self, git_repo, monkeypatch
    ):
        commit_on(monkeypatch, git_repo, "2026-03-01", {"a.md": "a\n"})
        git(git_repo, "checkout", "-q", "-b", "side")
        commit_on(monkeypatch, git_repo, "2026-04-01", {"b.md": "b\n"})
        git(git_repo, "checkout", "-q", "-")
        commit_on(monkeypatch, git_repo, "2026-05-01", {"c.md": "c\n"})
        git(git_repo, "merge", "-q", "--no-edit", "side")

        assert added_dates(git_repo)["b.md"] == date(2026, 4, 1)

    def test_given_a_deleted_file_leaves_it_out(self, git_repo, monkeypatch):
        commit_on(monkeypatch, git_repo, "2026-03-01", {"a.md": "a\n", "b.md": "b\n"})
        git(git_repo, "rm", "-q", "b.md")
        commit_on(monkeypatch, git_repo, "2026-04-01", {})

        assert added_dates(git_repo) == {"a.md": date(2026, 3, 1)}

    def test_given_a_file_with_no_commits_leaves_it_out(self, git_repo, monkeypatch):
        commit_on(monkeypatch, git_repo, "2026-03-01", {"a.md": "a\n"})
        (git_repo / "new.md").write_text("new\n", encoding="utf-8")
        git(git_repo, "add", "new.md")

        assert added_dates(git_repo) == {"a.md": date(2026, 3, 1)}

    def test_from_a_subfolder_gives_paths_from_there(self, git_repo, monkeypatch):
        commit_on(
            monkeypatch, git_repo, "2026-03-01", {"cfg/a.md": "a\n", "top.md": "t\n"}
        )

        assert added_dates(git_repo / "cfg") == {"a.md": date(2026, 3, 1)}

    def test_before_the_first_commit_returns_nothing(self, git_repo):
        assert added_dates(git_repo) == {}

    def test_in_a_shallow_clone_a_file_added_at_the_boundary_has_no_date(
        self, git_repo, monkeypatch, tmp_path_factory
    ):
        commit_on(monkeypatch, git_repo, "2026-03-01", {"a.md": "a\n"})
        commit_on(monkeypatch, git_repo, "2026-04-01", {"b.md": "b\n"})
        commit_on(monkeypatch, git_repo, "2026-05-01", {"c.md": "c\n"})
        into = tmp_path_factory.mktemp("clone")
        git(into, "clone", "-q", "--depth=2", git_repo.as_uri(), "shallow")

        assert added_dates(into / "shallow") == {
            "a.md": None,
            "b.md": None,
            "c.md": date(2026, 5, 1),
        }
