# doclife

Frontmatter checks for Markdown docs kept in git: each document carries a
type and its created, modified and last-reviewed dates. A pre-commit hook
stamps the modified date, a checker enforces the rest, and a report lists
documents due for review.

**Status: pre-alpha.** Nothing is released yet. It is being extracted from
a checker that has run in one repo for some time, and is built for a small
number of repos first.

## What it will do

- Check that each document has the fields its type requires, and that
  each folder holds only the types allowed there. A folder that allows one
  type supplies it, so its documents needn't write `type`.
- Stamp `date_modified` on commit, and fail when a document's date is older
  than its last commit.
- List documents whose `last_reviewed` is `never` or older than a set
  period, for policies, runbooks and other documents that go stale.
- Check numbered documents such as Architecture Decision Records: ids,
  statuses and the index.
- Switch any rule off for the repo, for files matching a glob, or with a
  comment in one document's frontmatter.
- Write problems as text, JSON, or GitHub annotations that show on the
  changed lines of a pull request:
  `doclife check --output-format github`.
- Explain any rule, with how to fix it and switch it off:
  `doclife rule DL304` or `doclife rule modified-before-commit`.

Each repo's folders, types and periods go in a settings file. It has no
runtime dependencies beyond Python 3.11 or newer.

## As a pre-commit hook

Stamp, then check, the Markdown documents each commit changes. List
`doclife-stamp` first: hooks run in the order they're listed.

```yaml
repos:
  - repo: https://github.com/ndomako10/doclife
    rev: <commit SHA>  # pre-commit autoupdate --freeze
    hooks:
      - id: doclife-stamp
      - id: doclife-check
```

A commit that stamps a file fails once, as pre-commit fails any hook that
changes files; stage the stamped files and commit again.

pre-commit installs a hook repo with pip, without hashes, fetching
doclife's build backend from PyPI. A repo whose tools are installed with
`--require-hashes` can install doclife the same way and run it as a local
hook instead ([ADR-003](docs/ADRs/ADR-003-pre-commit-hooks-by-rev-or-hash-locked.md)):

```yaml
repos:
  - repo: local
    hooks:
      - id: doclife-stamp
        name: doclife stamp
        entry: doclife stamp
        language: system
        types: [markdown]
      - id: doclife-check
        name: doclife check
        entry: doclife check
        language: system
        types: [markdown]
```

## Development

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/Scripts/python.exe --require-hashes -r requirements-dev.txt
uv pip install --python .venv/Scripts/python.exe --no-deps --no-build-isolation -e .
pre-commit install
.venv/Scripts/python.exe -m pytest
```

On Linux or macOS, the venv's programs are in `.venv/bin/`.

`requirements-dev.txt` is compiled with hashes from `requirements-dev.in`;
the command is in its header. Decisions are in [docs/ADRs](docs/ADRs/README.md).

A release is a `chore(release): X.Y.Z` commit that sets the version and
regenerates `CHANGELOG.md` with git-cliff, then an annotated tag `vX.Y.Z`
whose message is that version's changelog section. Pushing the tag runs
`.github/workflows/release.yml`, which waits for the owner's approval
before publishing to PyPI
([ADR-004](docs/ADRs/ADR-004-releases-from-a-tag-with-trusted-publishing.md)).

## License

[GPL-3.0-or-later](LICENSE). Running doclife on a repo places no terms on
that repo's documents; the license covers doclife itself.
