---
type: adr
project: doclife
tags: [settings, configuration, toml]
date: 2026-11-27
date_created: 2026-11-27
date_modified: 2026-12-01
status: Provisional
---

# ADR-001: Each Repo's Rules in a `doclife.toml`

## Status
Provisional

## Context

doclife is extracted from a checker that ran in one repo, with that repo's
rules as constants in the code: which folders hold documents, which types
each folder allows, which types must be reviewed and how often, and where
the ADRs are. To check a second repo, those rules have to come from the
repo being checked ([#2](https://github.com/ndomako10/doclife/issues/2)).

Reading the original's constants sorts them three ways:

| In the original | Here |
|---|---|
| The documents folder, a templates folder that's skipped, `README.md` indexes that are skipped | Settings: which files are checked |
| Each folder's allowed types, and whether the folder or the document sets its sensitivity label | Settings: places |
| The label's field name and values (one repo calls it `visibility`, another wants `classification` with different levels) | Settings |
| Types that need `last_reviewed`, and the review period (365 days) | Settings |
| A field only one type needs (ADRs need a decision `date`); a file name pattern only one type has | Settings, by type |
| ADR numbering, the ADR index and the allowed statuses | Settings, by type: any numbered type can have them |
| Required sections on wiki pages, links between wiki topics, a generated A-Z index, aliases, a list of pages being migrated | Stays in the original repo: rules about one repo's content |
| The date format, the frontmatter syntax, how the stamp hook writes `date_modified`, the check that it isn't older than the last commit | Fixed in doclife: these are what doclife is |

The repos it's meant for include ones that aren't Python projects, such as
note stores. doclife has no runtime dependencies, and Python 3.11 reads TOML
with `tomllib` from the standard library.

## Decision

- **A `doclife.toml` at the repo root holds the rules.** It's found by
  walking up from the current folder, as git finds `.git`; the nearest
  one wins. Its folder is where every path in it starts, and what doclife
  checks, even when that folder is below the repo's top folder; git's
  paths and commit dates are read from that folder too.
- **No file is an error, not a set of defaults.** A repo that hasn't said
  what its rules are gets a message saying so, not a check against rules it
  never chose.
- **Keys are kebab-case** (`review-after-days`), as the newer
  TOML-configured linters and CI tools spell them: ruff, the model for
  ADR-002, writes `per-file-ignores` and `line-length`, as do black, uv,
  typos, Cargo and GitHub Actions. Snake_case mostly comes from tools whose
  settings started in `setup.cfg` or `ini` files. Frontmatter fields such
  as `date_created` are the documents' data, not settings, and keep their
  names.
- **Unknown keys are an error,** at every level. A misspelled key would
  otherwise switch a check off without anyone noticing.
- **Values are checked by type,** and a boolean is not accepted as a
  number. Each error names the file and the full key, such as
  `places[0].types`.
- **Required keys:** `include`, a place's `path` and `types`, the label's
  `field` and `values`. Everything else is optional. `include` has no default: a repo says which files are its
  documents, as it says everything else.
- **Places are an ordered list, and the first match wins.** The original
  matched the longest folder prefix; an ordered list does the same when
  it's written most specific first, and also covers files at the repo root.
  Places are opt-in, as the label is: with no `[[places]]`, no document
  is out of place, and each sets its own label.
- **Globs read as git's pathspec `glob` magic**
  ([gitglossary](https://git-scm.com/docs/gitglossary)): "wildcards in the
  pattern will not match a / in the pathname". Patterns are anchored at the
  repo root, so `*.md` is the root's Markdown files and `**/README.md` is
  every README. A leading `**/` matches in all folders, a trailing `/**`
  everything inside, `/**/` zero or more folders; any other `**` is an
  error when the settings load. doclife translates patterns itself, since
  `fnmatch` lets `*` cross folders and `glob.translate` arrived in 3.13.
- **A place's label must be one of the label values,** and a place can only
  set one when there's a `[label]` table.
- **Rules switched off in settings are checked when they load.** `ignore`
  and `per-file-ignores` take rule codes, names and groups (ADR-002); one
  that names no rule is an error, as an unknown key is, since a typo would
  otherwise leave the rule on without anyone noticing.
- **A reviewed type needs a review period.** A type with `review = true`
  and no `review-after-days` is an error, as is a period below one day.
- **No rule names a type.** ADRs are one repo's numbered type; RFCs,
  incident records and runbooks are others. A type sets `id`, a prefix and
  a run of `N`, one per digit (`ADR-NNN`, `RFC-NNNN`): file names start
  with the id, ids are unique within the type, and the H1 starts with the
  file's id. `statuses` lists what a `status` may start with, and an id
  named in a status must exist. `index` names a file that lists every
  document of the type, and needs an `id`.

The format as built; keys are added as the checks are ported:

```toml
include = ["**/*.md"]
exclude = ["**/README.md", "templates/**", "website/**"]
review-after-days = 365
ignore = ["DL304"]                # rules switched off everywhere

[label]
field = "classification"
values = ["public", "internal"]   # lowest first

[[places]]
path = "docs/ADRs/**"
types = ["adr"]                   # no label: the document sets it

[[places]]
path = "*.md"
types = ["policy", "plan", "reference"]
label = "internal"

[types.policy]
review = true

[types.adr]
required = ["date"]
dates = ["date"]                  # a YYYY-MM-DD date whenever set
id = "ADR-NNN"                    # file names start with it, such as ADR-001-retry.md
statuses = ["Proposed", "Provisional", "Accepted", "Rejected", "Deprecated", "Superseded by"]
index = "docs/ADRs/README.md"     # lists every ADR

[per-file-ignores]
"docs/archive/**" = ["DL3", "DL4"] # a code, a name or a group
```

## Open questions

- **Link checks.** The original also fails a link to a missing page, and a
  link from a page to one with a higher label. Dead links are what link
  checkers such as lychee already do; the label rule isn't. Settled by
  deciding whether doclife takes the label rule only.
- **Paths cited outside the docs.** The original checks that every docs
  path named in code or config still exists. Useful, but not about
  frontmatter. Settled with the link question.

## Alternatives considered

- **`[tool.doclife]` in `pyproject.toml`.** The usual place for a Python
  tool's settings. Turned down as the only place: a repo of notes has no
  `pyproject.toml`, and in a repo that has one it mixes document rules into
  a package's build file.
- **Either file, with one taking precedence** (as ruff reads `ruff.toml` or
  `pyproject.toml`). More flexible, but two places to look and a rule for
  which wins. Adding `pyproject.toml` later is backwards compatible, so it
  can wait for someone to need it.
- **YAML.** Familiar from frontmatter, but needs a parser that isn't in the
  standard library, which would be doclife's first runtime dependency.
- **Command-line flags.** Too many rules, and they'd be repeated in every
  hook and CI step.

## Consequences

- Every repo that uses doclife has one more file at its root.
- The settings file and the frontmatter fields are doclife's public
  interface. Once 1.0 is out, renaming a key is a major version.
- Porting the checks ([#3](https://github.com/ndomako10/doclife/issues/3))
  starts with reading and validating this file.

## Revisions

- 2026-11-27: written.
- 2026-11-30: Provisional; reading and validating the file is built (#3).
- 2026-12-01: Decision records what the build settled: type checks,
  required keys, nearest file wins.
- 2026-12-01: glob rules settled by the tests for places: git's pathspec
  `glob` magic, anchored at the root; place labels checked at load.
- 2026-12-01: types gain `dates`, the fields that must be a date when set.
- 2026-12-01: `include` is required; a default of `**/*.md` was considered
  and turned down.
- 2026-12-01: a reviewed type needs `review_after_days`.
- 2026-12-01: the `[adr]` table becomes `id`, `statuses` and `index` on
  any type, so no rule names ADRs; this settles ADR numbering.
- 2026-12-01: places are opt-in; with none, no document is out of place
  (#10).
- 2026-12-01: keys are kebab-case; `review_after_days` becomes
  `review-after-days` (#19).
- 2026-12-01: `ignore` and `per-file-ignores`, checked at load (#15).
- 2026-12-01: a settings file below the repo's top folder works (#20).
