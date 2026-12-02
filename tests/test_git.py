"""Reading each file's last commit date from git."""

import subprocess
from datetime import date
from pathlib import Path
from unittest.mock import patch

import pytest

from doclife.git import (
    GitError,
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

    def test_given_nothing_to_read_does_not_run_git(self):
        with run_returning("") as run:
            assert read_blobs(ROOT, []) == {}

        run.assert_not_called()
