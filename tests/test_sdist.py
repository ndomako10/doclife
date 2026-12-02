"""What the source distribution holds (#34).

The sdist is what the wheel is built from, so it holds the package and
the files that describe it. Tests stay in the repo: they need its git
fixture and files the sdist doesn't carry.
"""

import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def sdist_names(tmp_path_factory) -> set[str]:
    """Each file in a freshly built sdist, from its top folder."""
    out = tmp_path_factory.mktemp("dist")
    subprocess.run(
        [sys.executable, "-m", "build", "--sdist", "--no-isolation", "--outdir", out],
        cwd=ROOT,
        check=True,
        capture_output=True,
    )
    [archive] = out.glob("*.tar.gz")
    with tarfile.open(archive) as sdist:
        return {name.split("/", 1)[1] for name in sdist.getnames() if "/" in name}


def tracked(folder: str) -> set[str]:
    listed = subprocess.run(
        ["git", "ls-files", folder],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    return set(listed.stdout.split())


class TestSdist:
    def test_holds_no_tests(self, sdist_names):
        assert [n for n in sdist_names if n.startswith("tests")] == []

    def test_holds_every_tracked_module_of_the_package(self, sdist_names):
        assert tracked("src/doclife") <= sdist_names

    def test_holds_the_files_that_describe_the_package(self, sdist_names):
        assert {"pyproject.toml", "README.md", "LICENSE", "PKG-INFO"} <= sdist_names
