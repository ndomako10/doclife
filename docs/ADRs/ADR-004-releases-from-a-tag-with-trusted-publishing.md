---
type: adr
project: doclife
tags: [release, pypi, trusted-publishing, provenance, ci]
date: 2026-12-02
date_created: 2026-12-02
date_modified: 2026-12-02
status: Accepted
---

# ADR-004: Releases from a Tag, with Trusted Publishing

## Status
Accepted (2026-12-02)

## Context

doclife is released to PyPI so that repos can install it with
`--require-hashes`, and is used from git by rev as a pre-commit hook
(ADR-003). The first release is 0.1.0
([#4](https://github.com/ndomako10/doclife/issues/4)).

The release has to be repeatable and leave no long-lived secret behind.
PyPI's trusted publishing lets a GitHub Actions job swap a short-lived
OIDC token for an upload token, checked against a publisher registered
on PyPI: this repo, a workflow file and an environment. A pending
publisher for `doclife` is registered with the workflow `release.yml`
and the environment `pypi`. PyPI's docs warn that one "does **not**
create a project or reserve a project's name **until** it is actually
used to publish"
([Creating a PyPI project with a Trusted Publisher](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/)),
so the first release should follow soon after.

The rest of the toolchain is hash-locked (`requirements-dev.txt`), and
CI's actions are pinned by commit SHA.

## Decision

- **Pushing a tag `vX.Y.Z` releases that version,** through
  `.github/workflows/release.yml`. The workflow first checks that the tag
  matches `version` in `pyproject.toml`, and stops if not.
- **The owner prepares a release on `main`:** one commit,
  `chore(release): X.Y.Z`, sets the version and regenerates
  `CHANGELOG.md` with git-cliff. The tag is annotated, and its message is
  that version's changelog section
  (`git cliff --unreleased --tag vX.Y.Z --strip all`), so the release
  notes need no git-cliff in CI. The tag is made with
  `--cleanup=whitespace`: by default git drops message lines that start
  with `#`, which are the section's headings.
- **Build, attest, publish and release are separate jobs,** each with
  only the permissions it needs; the workflow's default is
  `contents: read`. The publish action's README advises to "try to
  separate building from publishing", and to set `id-token: write` "only
  … in the job that does publishing, not globally"
  ([gh-action-pypi-publish](https://github.com/pypa/gh-action-pypi-publish)).
  - **build:** installs the hash-locked toolchain, with `build` added to
    `requirements-dev.in`, and runs `python -m build --no-isolation`, so
    setuptools comes from the lock rather than unhashed from PyPI. It
    uploads the sdist and wheel as an artifact.
  - **attest:** `actions/attest-build-provenance` signs SLSA build
    provenance for both files (`id-token: write`, `attestations: write`),
    which `gh attestation verify` checks.
  - **publish:** in the `pypi` environment, with `id-token: write` only,
    `pypa/gh-action-pypi-publish` uploads the files. With trusted
    publishing it also uploads PEP 740 attestations, "on by default for
    all projects using Trusted Publishing".
  - **release:** creates the GitHub release for the tag
    (`contents: write`), with the files attached and the tag's message as
    its notes. The message is read from the API: gh's option to take
    notes from a tag reads a local clone, and the job has no checkout.
- **The `pypi` environment is limited to `v*` tags and needs the owner's
  approval.** PyPI's docs call an environment "**optional but strongly
  recommended**". Approval is one click, and it means a pushed tag alone
  can't publish.
- **Actions are pinned by commit SHA,** as in CI.

## Open questions

None.

## Alternatives considered

- **An API token stored as a repository secret.** A long-lived secret
  that anyone with write access to the workflows can use, and that has to
  be replaced if it leaks. Trusted publishing needs none.
- **Uploading from the workstation with twine.** Leaves no record of
  what was built from what, and needs a token on the workstation.
- **Building in the publish job.** One job fewer, but every build step
  would run with the token that can publish.
- **Automated releases** (release-please, semantic-release), which bump
  the version and tag from commits. They land version commits on `main`
  between the owner's own commits, and decide when a release happens;
  doclife's releases are few, and the owner decides each one.
- **The version from the tag** (setuptools-scm). No version commit, but
  another build dependency, and the version of a source checkout depends
  on its git history.
- **GitHub's attestation only, or PyPI's only.** PyPI shows its PEP 740
  attestations on the project page; GitHub's are checked with
  `gh attestation verify` against the release's files. Both come from the
  same workflow at no extra cost.

## Consequences

- A release is the owner's commit and tag, then one approval; nothing
  else is done by hand, and no secret is stored.
- `build` joins the hash-locked dev toolchain, and the tool version
  tests cover it.
- Each release's files on PyPI and GitHub carry provenance that names
  this repo, the workflow and the commit.
- The first release creates the `doclife` project on PyPI. Until then,
  the name isn't held.

## Revisions

- 2026-12-02: written.
- 2026-12-02: from the 0.1.0 release, the tag keeps its headings with
  `--cleanup=whitespace`, and the release job reads the tag's message
  from the API.
