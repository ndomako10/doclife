"""Fixtures shared by the test modules."""

import subprocess

import pytest

COMMITTED = "2026-06-01T12:00:00"  # every commit in a git_repo


def git(root, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=root, check=True, capture_output=True
    ).stdout.decode("utf-8")


@pytest.fixture
def git_repo(tmp_path, monkeypatch):
    """An empty git repo as the current folder; commits get a fixed date."""
    for key, value in {
        "GIT_AUTHOR_NAME": "Test",
        "GIT_AUTHOR_EMAIL": "test@example.com",
        "GIT_COMMITTER_NAME": "Test",
        "GIT_COMMITTER_EMAIL": "test@example.com",
        "GIT_AUTHOR_DATE": COMMITTED,
        "GIT_COMMITTER_DATE": COMMITTED,
    }.items():
        monkeypatch.setenv(key, value)
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    monkeypatch.chdir(tmp_path)
    return tmp_path
