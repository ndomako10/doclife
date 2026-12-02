"""The release workflow (ADR-004, #4).

YAML isn't in the standard library, so the workflow is read with patterns,
as test_tool_versions does. The tag check is a script, run for real.
"""

import io
import re
import subprocess
import sys
import tarfile
import tomllib
import zipfile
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


LINKS = ROOT / ".github/scripts/readme_links.py"
SOURCE = "https://github.com/example/demo"
PYPROJECT = f'[project]\nname = "demo"\n\n[project.urls]\nSource = "{SOURCE}"\n'


def run_links(folder: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-I", str(LINKS), *args],
        check=False,
        cwd=folder,
        capture_output=True,
        encoding="utf-8",
    )


@pytest.fixture
def project(tmp_path):
    """A folder with a pyproject.toml naming its source repo."""
    (tmp_path / "pyproject.toml").write_text(PYPROJECT, encoding="utf-8")
    return tmp_path


def rewritten(project: Path, readme: str, ref: str = "v1.2.3") -> str:
    (project / "README.md").write_text(readme, encoding="utf-8", newline="")
    assert run_links(project, "absolute", ref).returncode == 0
    return (project / "README.md").read_bytes().decode("utf-8")  # as written


class TestReadmeLinksAbsolute:
    """At release, the README's relative links point at the tag on GitHub,
    since PyPI has no repo to resolve them against (#38)."""

    def test_given_a_relative_link_points_it_at_the_file_at_the_ref(self, project):
        readme = rewritten(project, "See [ADR-001](docs/ADRs/ADR-001-x.md).\n")

        assert (
            readme == f"See [ADR-001]({SOURCE}/blob/v1.2.3/docs/ADRs/ADR-001-x.md).\n"
        )

    def test_given_an_in_page_anchor_points_it_at_the_readme_at_the_ref(self, project):
        readme = rewritten(project, "[Hooks](#as-a-hook)\n")

        assert readme == f"[Hooks]({SOURCE}/blob/v1.2.3/README.md#as-a-hook)\n"

    def test_given_an_image_or_a_reference_definition_rewrites_it_too(self, project):
        readme = rewritten(project, "![logo](img/logo.png)\n\n[ref]: CONTRIBUTING.md\n")

        assert readme == (
            f"![logo]({SOURCE}/blob/v1.2.3/img/logo.png)\n\n"
            f"[ref]: {SOURCE}/blob/v1.2.3/CONTRIBUTING.md\n"
        )

    def test_given_a_link_with_a_title_keeps_the_title(self, project):
        readme = rewritten(project, '[License](LICENSE "GPL")\n')

        assert readme == f'[License]({SOURCE}/blob/v1.2.3/LICENSE "GPL")\n'

    def test_leaves_absolute_links_alone(self, project):
        text = "[a](https://example.com/x) [b](mailto:someone@example.com)\n"

        assert rewritten(project, text) == text

    def test_leaves_fenced_code_and_code_spans_alone(self, project):
        text = "```markdown\n[a](docs/a.md)\n```\n\nUse `[b](docs/b.md)` here.\n"

        assert rewritten(project, text) == text

    def test_keeps_crlf_line_endings(self, project):
        readme = rewritten(project, "[a](docs/a.md)\r\n")

        assert readme.endswith(")\r\n")

    def test_prints_each_link_it_rewrites(self, project):
        (project / "README.md").write_text("[a](docs/a.md)\n", encoding="utf-8")

        result = run_links(project, "absolute", "v1.2.3")

        assert f"docs/a.md -> {SOURCE}/blob/v1.2.3/docs/a.md" in result.stdout


def wheel(folder: Path, description: str) -> Path:
    path = folder / "demo-1.2.3-py3-none-any.whl"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(
            "demo-1.2.3.dist-info/METADATA",
            f"Metadata-Version: 2.4\nName: demo\n\n{description}",
        )
    return path


def sdist(folder: Path, description: str) -> Path:
    path = folder / "demo-1.2.3.tar.gz"
    data = f"Metadata-Version: 2.4\nName: demo\n\n{description}".encode()
    with tarfile.open(path, "w:gz") as archive:
        info = tarfile.TarInfo("demo-1.2.3/PKG-INFO")
        info.size = len(data)
        archive.addfile(info, io.BytesIO(data))
    return path


class TestReadmeLinksCheck:
    """After the build, the description inside each built file has no
    relative link left, in whatever form it was written (#38)."""

    def test_given_only_absolute_links_exits_0(self, project):
        built = wheel(project, f"[a]({SOURCE}/blob/v1/a.md)\n")

        assert run_links(project, "check", str(built)).returncode == 0

    def test_given_a_relative_link_in_a_wheel_exits_1_and_names_it(self, project):
        built = wheel(project, "[a](docs/a.md)\n")

        result = run_links(project, "check", str(built))

        assert result.returncode == 1
        assert built.name in result.stderr
        assert "docs/a.md" in result.stderr

    def test_given_metadata_built_with_crlf_line_endings_still_finds_the_link(
        self, project
    ):
        built = wheel(project, "[a](docs/a.md)\n")
        with zipfile.ZipFile(built) as archive:
            text = archive.read("demo-1.2.3.dist-info/METADATA").decode()
        with zipfile.ZipFile(built, "w") as archive:  # as a Windows build writes
            archive.writestr(
                "demo-1.2.3.dist-info/METADATA", text.replace("\n", "\r\n")
            )

        assert run_links(project, "check", str(built)).returncode == 1

    def test_given_a_relative_link_in_an_sdist_exits_1(self, project):
        built = sdist(project, "[a](docs/a.md)\n")

        assert run_links(project, "check", str(built)).returncode == 1

    @pytest.mark.parametrize(
        "description",
        [
            "[ref]: docs/a.md\n",
            '<a href="docs/a.md">a</a>\n',
            '<img src="img/a.png">\n',
            "[a](#anchor)\n",
        ],
    )
    def test_finds_a_relative_link_in_any_form(self, project, description):
        built = wheel(project, description)

        assert run_links(project, "check", str(built)).returncode == 1

    def test_ignores_links_in_fenced_code(self, project):
        built = wheel(project, "```markdown\n[a](docs/a.md)\n```\n")

        assert run_links(project, "check", str(built)).returncode == 0


class TestCiReadmeLinks:
    """CI makes and checks the same rewrite on every push, so a link it
    can't handle fails before a release is tagged (#38)."""

    def test_rewrites_with_the_commits_sha_then_checks_the_built_wheel(self):
        ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")

        assert 'readme_links.py absolute "$GITHUB_SHA"' in ci
        assert (
            ci.index("readme_links.py absolute")
            < ci.index("pip wheel")
            < ci.index("readme_links.py check dist/*")
        )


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

    def test_build_makes_the_readme_links_absolute_at_the_tag_first(self):
        build = jobs()["build"]

        assert 'readme_links.py absolute "$GITHUB_REF_NAME"' in build
        assert build.index("readme_links.py absolute") < build.index("-m build")

    def test_build_checks_the_built_description_before_uploading(self):
        build = jobs()["build"]

        assert "readme_links.py check dist/*" in build
        assert (
            build.index("-m build")
            < build.index("readme_links.py check")
            < build.index("upload-artifact")
        )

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
