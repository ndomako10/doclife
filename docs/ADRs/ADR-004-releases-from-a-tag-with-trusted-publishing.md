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

    Before building, it rewrites the README's relative links as links to
    the same files at the tag on GitHub
    ([#38](https://github.com/ndomako10/doclife/issues/38)). The README
    is also the project page on PyPI, which has no repo to resolve a
    relative link against, while on GitHub a relative link follows the
    branch or tag being viewed. So the file in the repo keeps its
    relative links, and each PyPI page links to the files of its own
    release. The rewrite is never committed. Fenced code and code spans
    are left alone. After building, the job reads the description out of
    the sdist and the wheel and fails if any link in it isn't absolute,
    whatever form it was written in. CI runs the same rewrite and check on
    every push, with the commit's SHA in place of a tag, so a link the
    rewrite can't handle fails there before a release is tagged.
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
- **Absolute links in the README, to `blob/main`.** Nothing to rewrite,
  and what is committed is what ships. But every link on GitHub then
  points at `main`, even when a tag is being viewed, and a release's PyPI
  page links to whatever `main` says later.
- **Absolute links in the README, to the release's tag.** Each PyPI page
  links to what shipped, but each release rewrites the links in a
  commit, and on `main` they point at a tag that doesn't exist yet, then
  at an old one.
- **A build plugin that rewrites the links,** such as
  hatch-fancy-pypi-readme. It means another build backend and a build
  dependency from PyPI, which the hash-locked build avoids.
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
- 2026-12-02: reopened to Provisional for #38: the build rewrites the
  README's relative links to the tag on GitHub, and checks the built
  description has none left.
- 2026-12-02: accepted again, with #38 built.
