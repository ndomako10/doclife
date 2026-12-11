# Contributing to doclife

## Setting up

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/Scripts/python.exe --require-hashes -r requirements-dev.txt
uv pip install --python .venv/Scripts/python.exe --no-deps --no-build-isolation -e .
pre-commit install
.venv/Scripts/doclife.exe install
.venv/Scripts/python.exe -m pytest
```

On Linux or macOS, the venv's programs are in `.venv/bin/`.
`doclife install` needs git 2.54 or newer; without it, a commit that
stamps an ADR is refused once.

## How changes are made

- **An issue first.** Each change that isn't trivial has a GitHub issue,
  and its commits refer to it (`refs #N`, `closes #N`).
- **Tests first.** Write a failing test, then the code that makes it
  pass. Test names read as a specification: the class names the unit, and
  the test name gives the condition and the outcome, such as
  `test_given_an_empty_log_returns_nothing`.
- **Invented fixtures.** Test documents are made up for the test, never
  copied from a real repo.
- **Docs with the change.** A new or changed setting or rule updates
  [docs/settings.md](docs/settings.md) in the same change, and a new
  command or workflow the README.
- **No runtime dependencies.** doclife uses only the standard library, so
  installing it adds nothing to a repo's supply chain.
- **Conventional Commits**, one commit per `type(scope)`, such as
  `fix(git): ...` or `docs(readme): ...`. A pre-commit hook checks the
  subject.
- **Decisions in ADRs.** A choice between reasonable alternatives, or one
  that would be costly to reverse, gets a record in
  [docs/ADRs](docs/ADRs/README.md). doclife checks them itself, by the
  rules in [doclife.toml](doclife.toml): the pre-commit hooks set
  `date_modified` on each ADR a commit changes, then check every ADR's
  frontmatter, its file name, its status and its row in the index. CI
  runs the same check on every push. Run
  `doclife new adr "TITLE"` to start one, with the next number.

## Toolchain

- `requirements-dev.txt` is compiled with hashes from
  `requirements-dev.in` by uv; the command is in its header. CI installs it
  with `--require-hashes`.
- GitHub Actions are pinned by commit SHA. actionlint and zizmor check the
  workflows, in pre-commit and in CI.

## Versions and the changelog

Versions follow [Semantic Versioning](https://semver.org/). The settings
file format and the frontmatter fields are doclife's public interface:
once 1.0 is out, changing either is a major version. Until then, changes
mostly add to them; one that changes a default or a repo's results is a
breaking commit (`feat!:` or a `BREAKING CHANGE:` footer), which the
changelog marks, released as a minor version
([ADR-002](docs/ADRs/ADR-002-behave-like-git-and-linters.md)).

`CHANGELOG.md` is generated from the commits by
[git-cliff](https://git-cliff.org/) (`cliff.toml`), not edited by hand.

## Releases

A release is a `chore(release): X.Y.Z` commit that sets the version and
regenerates `CHANGELOG.md`, then an annotated tag `vX.Y.Z` whose message
is that version's changelog section. Pushing the tag runs
`.github/workflows/release.yml`, which builds and attests the package and
waits for the maintainer's approval before publishing to PyPI
([ADR-004](docs/ADRs/ADR-004-releases-from-a-tag-with-trusted-publishing.md)).

The README is also the project page on PyPI. Link to the repo's files
with relative links, as on GitHub: the build rewrites them to the files at
the tag (`.github/scripts/readme_links.py`), and CI fails on any link it
can't rewrite.
