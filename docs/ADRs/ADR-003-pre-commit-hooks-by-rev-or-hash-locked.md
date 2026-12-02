---
type: adr
project: doclife
tags: [pre-commit, hooks, supply-chain, installation]
date: 2026-12-01
date_created: 2026-12-01
date_modified: 2026-12-02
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
- **A wheel with no build step,** so pip needs no backend. pre-commit
  installs a hook repo from its source, not from a wheel, so this isn't
  open to doclife.

## Consequences

- doclife's repo has a `.pre-commit-hooks.yaml`, whose hook ids are part
  of its public interface alongside the settings file and frontmatter
  fields: renaming one breaks repos that use it.
- The README carries two hook examples, which must agree with the hooks
  file; the tests check the hooks file against the CLI.

## Revisions

- 2026-12-01: written.
- 2026-12-02: Provisional; both hooks shipped in 0.1.0, and doclife's own
  repo runs them the local way (#40).
