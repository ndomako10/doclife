---
type: adr
project: doclife
tags: [pre-commit, hooks, supply-chain, installation]
date_created: 2026-12-01
date_modified: 2026-12-11
status: Provisional
---

# ADR-003: Pre-commit Hooks by Rev, or a Hash-Locked Install

## Status
Provisional

## Context

doclife stamps `date_modified` and checks frontmatter on commit, so most
repos will run it as a pre-commit hook
([#5](https://github.com/ndomako10/doclife/issues/5)). pre-commit offers
two ways:

- **By rev.** A repo names doclife's git repo and a `rev`; pre-commit
  reads `.pre-commit-hooks.yaml` there and, for a `language: python` hook,
  runs `pip install .` on that rev in a virtualenv of its own.
- **Local.** A repo installs doclife itself and declares a
  `language: system` hook that runs the installed command.

By rev is one block of YAML and `pre-commit autoupdate` keeps it current.
But pip installs without hashes there: doclife's own code is fixed by the
rev, while its build backend, setuptools, is fetched from PyPI unchecked
to build it. doclife has no runtime dependencies, which keeps the gap to
the build. A repo whose toolchain is hash-locked, installing every tool
with `--require-hashes`, would open it again by adopting the hook.

## Decision

- **Publish `.pre-commit-hooks.yaml`** with two hooks, `doclife-stamp`
  and `doclife-check`. Each runs on staged Markdown files
  (`types: [markdown]`) and is passed their names, so a commit stamps and
  checks only what it changes; `doclife check` still reads every document
  for the checks across documents, such as duplicate ids.
- **Stamp before check.** The order hooks run in is set by a repo's
  `.pre-commit-config.yaml`, not the hooks file, so the README's example
  lists `doclife-stamp` first. A commit that stamps a file fails once, as
  pre-commit fails any hook that changes files; the next attempt passes.
  A clone with doclife's git hooks, below, has no failed first attempt.
- **`doclife install` adds two hooks to the clone's git config** (#43), so
  a commit is stamped on the first try:
  - Before the commit, `doclife stamp --staged` stamps the staged copy.
    git runs hooks from its config before the one in its hooks folder
    (["The default `<hook-name>` from the hookdir is run
    last"](https://git-scm.com/docs/git-hook)), so pre-commit starts on
    a copy already stamped, and the stamp hook there has nothing to do.
  - After it, `doclife stamp --committed` brings the working copy up to
    date.

  Hooks in git's config arrived in git 2.54. An older git ignores them
  without a word, so `install` refuses there. The hooks run the Python
  that ran `install`, by its full path, so a commit doesn't depend on
  `PATH`, and they keep the clone's settings file if it isn't at the top
  of the repo. `doclife uninstall` removes them.

  It's an extra, not a replacement. Both published hooks stay as they
  are: git doesn't let a repo turn on hooks in a clone, so a clone where
  nobody ran `install` still stamps the old way.
- **Document both ways, by rev and local.** By rev is the default in the
  README, with `rev` pinned to a commit SHA
  (`pre-commit autoupdate --freeze`), since a tag can be moved. A repo
  with a hash-locked toolchain installs doclife from PyPI with
  `--require-hashes` alongside its other tools and uses a `language:
  system` hook instead; the README shows that block too.

## Open questions

- **Whether pre-commit can verify the build backend.** If a later
  pre-commit release installs hook repos with hashes, or pip's build
  isolation can take a hash-locked backend, by rev closes the gap and the
  local way is only needed for offline installs. Settled by reading the
  pre-commit and pip release notes when the hooks are first released.

## Alternatives considered

- **Only the hooks file.** Simplest, but leaves hash-locked repos to work
  out the local hook themselves, or to accept the unhashed build.
- **Only a local hook, no hooks file.** Closes the gap for everyone, but
  every repo then needs its own install step and has to keep doclife's
  version current by hand, which most repos won't want.
- **One hook that stamps and checks.** Fewer lines in a repo's config, but
  a repo couldn't run one without the other, such as checking in CI
  without stamping.
- **Stamping only the staged copy in a pre-commit hook** (#43). pre-commit
  compares the working copy with the staged one before and after each
  hook, so it fails every commit the hook stamps.
- **Stamping both copies in a pre-commit hook.** pre-commit sees no
  change and passes. But it has put unstaged changes away as a patch, and
  if one is beside the date, the patch no longer applies: the commit
  fails and the changes are left only in pre-commit's cache.
- **A hook that runs `git add` on what it stamps.** It stages changes
  deliberately left unstaged.
- **A git clean filter that stamps on `git add`.** The working copy is
  never stamped, so tools that read files see old dates.
- **`post-index-change`.** It reports that the staged files changed, and
  can't change them.
- **A wheel with no build step,** so pip needs no backend. pre-commit
  installs a hook repo from its source, not from a wheel, so this isn't
  open to doclife.

## Consequences

- doclife's repo has a `.pre-commit-hooks.yaml`, whose hook ids are part
  of its public interface alongside the settings file and frontmatter
  fields: renaming one breaks repos that use it.
- In a clone with doclife's git hooks, pre-commit sees the working copy
  without the new date as an unstaged change, so it says it put changes
  away and brought them back. A commit another hook refuses leaves the
  staged copy stamped and the working copy not, until the next commit.
- The README carries two hook examples, which must agree with the hooks
  file; the tests check the hooks file against the CLI.

## Revisions

- 2026-12-01: written.
- 2026-12-02: Provisional; both hooks shipped in 0.1.0, and doclife's own
  repo runs them the local way (#40).
- 2026-12-11: `doclife install` adds git hooks that stamp before
  pre-commit runs, so the first commit isn't refused (#43).
