"""The toolchain's own consistency: versions pinned in two places agree."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CI = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
PRE_COMMIT = (ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8")
LOCK = (ROOT / "requirements-dev.txt").read_text(encoding="utf-8")


class TestToolVersions:
    def test_when_ci_and_pre_commit_both_run_ruff_they_use_one_version(self):
        locked = re.findall(r"^ruff==(\S+)", LOCK, re.MULTILINE)
        assert len(locked) == 1
        assert locked == re.findall(r"/ruff-pre-commit\n\s+rev: v(\S+)", PRE_COMMIT)

    def test_when_ci_and_pre_commit_both_run_gitleaks_they_use_one_version(self):
        in_ci = re.findall(r"GITLEAKS_VERSION: (\S+)", CI)
        assert len(in_ci) == 1
        assert in_ci == re.findall(r"/gitleaks\n\s+rev: v(\S+)", PRE_COMMIT)


WORKFLOWS = "".join(
    p.read_text(encoding="utf-8")
    for p in sorted((ROOT / ".github/workflows").glob("*.yml"))
)


class TestPythonInstalls:
    @pytest.mark.parametrize("command", re.findall(r"pip install .*", WORKFLOWS))
    def test_when_a_workflow_installs_python_packages_nothing_unpinned_is_downloaded(
        self, command
    ):
        from_lock = "--require-hashes --only-binary :all:" in command
        local_only = "--no-index --no-deps" in command
        assert from_lock or local_only


class TestWorkflowLinters:
    """actionlint and zizmor check the workflows (#35)."""

    def test_when_ci_and_pre_commit_both_run_actionlint_they_use_one_version(self):
        in_ci = re.findall(r"ACTIONLINT_VERSION: (\S+)", CI)
        assert len(in_ci) == 1
        assert in_ci == re.findall(r"/actionlint\n\s+rev: v(\S+)", PRE_COMMIT)

    def test_ci_checks_actionlint_against_a_sha256_before_running_it(self):
        assert re.search(r"ACTIONLINT_SHA256: [0-9a-f]{64}\n", CI)
        assert '"${ACTIONLINT_SHA256}  ${archive}" | sha256sum --check' in CI

    def test_pre_commit_builds_actionlint_from_source_not_a_docker_image(self):
        assert re.search(
            r"/actionlint\n\s+rev: \S+\n\s+hooks:\n\s+- id: actionlint\n", PRE_COMMIT
        )

    def test_zizmor_comes_from_the_hash_lock(self):
        assert re.search(r"^zizmor==\S+ \\\n\s+--hash=sha256:", LOCK, re.MULTILINE)
        assert "zizmor-pre-commit" not in PRE_COMMIT
        assert re.search(
            r"- id: zizmor\n(?:\s+\w+:.*\n)*?\s+entry: \./\.venv/Scripts/zizmor",
            PRE_COMMIT,
        )

    def test_ci_runs_zizmor_over_the_workflows(self):
        assert re.search(r"^\s+zizmor .*\.github/workflows", CI, re.MULTILINE)
