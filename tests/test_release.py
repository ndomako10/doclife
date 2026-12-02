"""The release workflow (ADR-004, #4).

YAML isn't in the standard library, so the workflow is read with patterns,
as test_tool_versions does. The tag check is a script, run for real.
"""

import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/release.yml"
TAG_CHECK = ROOT / ".github/scripts/tag_matches_version.py"
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
    "project"
]["version"]
JOB_NAMES = ["build", "attest", "publish", "release"]


def workflow() -> str:
    return WORKFLOW.read_text(encoding="utf-8")


def top_level(key: str) -> str:
    """The block under a top-level key, up to the next one."""
    match = re.search(
        rf"^{key}:\n(.*?)(?=^\S|\Z)", workflow(), re.MULTILINE | re.DOTALL
    )
    return match.group(1) if match else ""


def jobs() -> dict[str, str]:
    """Each job's block, by its id."""
    parts = re.split(r"^  ([\w-]+):\n", top_level("jobs"), flags=re.MULTILINE)
    return dict(zip(parts[1::2], parts[2::2], strict=True))


def permissions(job: str) -> set[str]:
    block = re.search(
        r"^    permissions:\n((?:      .*\n)+)", jobs()[job], re.MULTILINE
    )
    return {line.strip() for line in block.group(1).splitlines()} if block else set()


def run_tag_check(tag: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-I", str(TAG_CHECK), tag],
        check=False,
        cwd=ROOT,
        capture_output=True,
        encoding="utf-8",
    )


class TestTagCheck:
    def test_given_the_tag_for_the_version_in_pyproject_exits_0(self):
        assert run_tag_check(f"v{VERSION}").returncode == 0

    def test_given_a_tag_for_another_version_exits_1_and_names_both(self):
        result = run_tag_check("v9.9.9")

        assert result.returncode == 1
        assert "v9.9.9" in result.stderr
        assert VERSION in result.stderr

    def test_given_the_version_without_its_v_exits_1(self):
        assert run_tag_check(VERSION).returncode == 1


class TestTrigger:
    def test_runs_only_when_a_version_tag_is_pushed(self):
        trigger = top_level("on")

        assert re.search(r"tags:\n\s+- \"v\*\.\*\.\*\"", trigger)
        assert "branches" not in trigger
        assert "pull_request" not in trigger

    def test_gives_jobs_read_only_contents_unless_they_ask_for_more(self):
        assert top_level("permissions").strip() == "contents: read"


class TestJobs:
    def test_builds_attests_publishes_and_releases_in_separate_jobs(self):
        assert list(jobs()) == JOB_NAMES

    def test_build_checks_the_tag_against_the_version_first(self):
        build = jobs()["build"]

        assert "tag_matches_version.py" in build
        assert build.index("tag_matches_version.py") < build.index("-m build")

    def test_build_uses_setuptools_from_the_lock_not_an_isolated_install(self):
        assert "python -m build --no-isolation" in jobs()["build"]

    def test_build_needs_no_token_permissions(self):
        assert permissions("build") == set()

    def test_attest_signs_build_provenance(self):
        attest = jobs()["attest"]

        assert "actions/attest-build-provenance@" in attest
        assert permissions("attest") == {"id-token: write", "attestations: write"}

    def test_publish_alone_runs_in_the_pypi_environment(self):
        in_pypi = [name for name, job in jobs().items() if "environment: pypi" in job]

        assert in_pypi == ["publish"]

    def test_publish_uploads_with_trusted_publishing_only(self):
        publish = jobs()["publish"]

        assert "pypa/gh-action-pypi-publish@" in publish
        assert permissions("publish") == {"id-token: write"}
        assert "password:" not in publish

    def test_release_creates_the_github_release_with_the_tags_notes(self):
        release = jobs()["release"]

        assert "gh release create" in release
        assert permissions("release") == {"contents: write"}

    def test_release_reads_the_tags_message_from_the_api_not_a_clone(self):
        # The job has no checkout, and gh refuses --notes-from-tag with
        # --repo: it reads the tag from a local clone.
        release = jobs()["release"]

        assert "--notes-from-tag" not in release
        assert "git/tags/" in release
        assert "--notes-file -" in release

    @pytest.mark.parametrize(
        ("job", "needed"),
        [("attest", "build"), ("publish", "attest"), ("release", "publish")],
    )
    def test_each_job_waits_for_the_one_before(self, job, needed):
        assert re.search(rf"^    needs: \[?{needed}\]?$", jobs()[job], re.MULTILINE)


class TestToolchain:
    def test_build_is_in_the_hash_locked_toolchain(self):
        lock = (ROOT / "requirements-dev.txt").read_text(encoding="utf-8")

        assert re.search(r"^build==\S+ \\\n\s+--hash=sha256:", lock, re.MULTILINE)

    def test_every_action_is_pinned_by_commit_sha(self):
        uses = re.findall(r"uses: (\S+)", workflow())

        assert uses
        assert all(re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", u) for u in uses)

    def test_checkouts_keep_no_credentials(self):
        checkouts = re.findall(
            r"uses: actions/checkout@.*\n((?:\s+(?:with:|\w[\w-]*:.*)\n)*)", workflow()
        )

        assert checkouts
        assert all("persist-credentials: false" in c for c in checkouts)

    def test_no_one_line_run_holds_what_yaml_reads_as_a_key_or_comment(self):
        # A plain YAML value can't hold ": " or " #"; GitHub then rejects
        # the whole file. Commands with them go in a `run: |` block.
        one_line = re.findall(r"^\s+run: ([^|>\n].*)$", workflow(), re.MULTILINE)

        assert [r for r in one_line if ": " in r or " #" in r] == []
