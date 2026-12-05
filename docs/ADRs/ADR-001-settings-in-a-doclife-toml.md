---
type: adr
project: doclife
tags: [settings, configuration, toml]
date_created: 2026-11-27
date_modified: 2026-12-05
status: Accepted
---

# ADR-001: Each Repo's Rules in a `doclife.toml`

## Status
Accepted (2026-12-05)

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
- **Frontmatter, not links.** doclife reads each document's frontmatter,
  its first H1 and the index that lists it. It doesn't follow links
  between documents or paths named elsewhere in the repo: links are a link
  checker's job, such as lychee's, or a repo's own tooling's. Rules that
  need links are out of scope. A `folder-index` reads the links in index
  files only to find which documents they list, never to check where
  they lead.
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
- **A place that allows one type supplies it.** A document there with no
  `type`, or an empty one, takes the place's type, and every rule of that
  type applies to it, as if it were written. A `type` the document writes
  is kept and checked against the place (DL202). A place with several
  types supplies nothing, so DL103 still applies there. It's the default,
  not a per-place setting: the folder already says what its documents
  are, and writing `type` in each one repeats it. It was settled before
  0.1.0, because making it the default later would change results for
  existing settings (ADR-002).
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
- **A place can fix other fields' values** (#54), such as
  `fields = { kind = "server" }` on `assets/servers/**`, where the folder
  means a value. A document there whose field holds another value is
  reported (DL206), at the field's line. The place checks the value and
  doesn't supply it: the field stays written in the document, where other
  tools read it. A missing field is left to the type's `required` and
  DL102. Values are strings, and a place's `fields` can't name `type`,
  which its `types` sets, or the label's field, which its `label` sets,
  or be empty; each is an error when the settings load.
- **A place's label stays separate from its fields.** The label is
  supplied, and a document must leave it out (DL205); a fixed field is
  written, and checked. One setting with both meanings, or the label
  moved to the second, would change what existing settings mean. `list`
  shows the label but not fixed fields: any field can be one, and its
  value is in the document.
- **Rules switched off in settings are checked when they load.** `ignore`
  and `per-file-ignores` take rule codes, names and groups (ADR-002); one
  that names no rule is an error, as an unknown key is, since a typo would
  otherwise leave the rule on without anyone noticing.
- **Review is by type, and by status within it** (ADR-010). A type's
  `review` is the default; a `[types.X.status."ENTRY"]` table sets
  `review` for the documents whose status belongs to that `statuses`
  entry, and must name one exactly. A type can set its own
  `review-after-days`, over the repo's. A type with a reviewed status and
  no period, its own or the repo's, is an error, as is a period below
  one day.
- **No rule names a type.** ADRs are one repo's numbered type; RFCs,
  incident records and runbooks are others. A type sets `id`, a prefix and
  a run of `N`, one per digit (`ADR-NNN`, `RFC-NNNN`): file names start
  with the id, ids are unique within the type, and the H1 has the form
  the type's `title` gives, if it has one (ADR-009). `statuses` lists
  the forms a `status` may take, each matched whole, with `*` at the end
  for any text (ADR-006), and an id named in a status must exist.
  `index` names a file that lists every document of the type, and needs
  an `id`.
- **A type's documents can be indexed folder by folder** instead
  ([#56](https://github.com/ndomako10/doclife/issues/56)).
  `folder-index = "README.md"` names the index file: each document is
  listed by the one in its own folder, or the nearest one above it. A
  document that is itself a folder's index file is listed by the nearest
  one above its folder, and the topmost is listed by none. A type sets
  `index` or `folder-index`, not both, and needs no `id` for it.
  - **Listed means linked.** An inline link or a reference definition
    whose target, read from the index file's folder, less any `#anchor`
    and with `%` escapes decoded, is the document's path. A link to a
    folder is a link to its index file. A name alone doesn't count, since
    names such as `design.md` repeat from folder to folder. `index` keeps
    looking for the file name anywhere in its text.
  - **DL506 reports a document no index file lists,** and one with no
    index file in its folder or above.
- **DL506 gives the line to add,** for either kind of index:
  `- [ADR-003: Cache](ADR-003-cache.md)`. The link text is the document's
  first H1, or its file name when it has none, with brackets and
  backslashes escaped; the target is its path from the index file's
  folder, URL-quoted. doclife never writes it (ADR-008).
- **`modified-on` says what moves `date_modified`,** for the whole repo
  ([#28](https://github.com/ndomako10/doclife/issues/28)). `"any"`, the
  default, is how doclife has always worked: any change to the file.
  With `"body"`, only a change to what the document says counts, and
  editing only its frontmatter, such as recording a review in
  `last_reviewed`, leaves the date alone. Otherwise one edit to every
  document's header would reset every modification date at once. The
  body is everything after the frontmatter, or the whole file when it
  has none; line endings don't count. It's one setting for the repo, not
  one per type, so `date_modified` means one thing in a repo.
  - **`stamp`** compares each file's body with its body at `HEAD`, and
    leaves the file alone when they match. A new file always counts as
    changed. `HEAD`, not the staged copy: in the pre-commit hook the
    working copy is what's staged, and a body edit already staged must
    still count. A change that makes a document reviewed still sets
    `last_reviewed` (ADR-010).
  - **DL304** looks further back only for a document whose
    `date_modified` is older than its last commit, the one it would flag
    under `"any"`. It then takes the date of the newest commit that
    changed the body, comparing each commit's version with its parent's,
    and the file's first commit counts. A merge is left out, so a change
    merged from a branch is dated by the commit that made it, not by the
    merge. git reads those versions in one process, so most documents
    cost nothing more. In a shallow clone, a body last changed at the
    clone's boundary can't be dated, and is skipped as under `"any"`.
  - **A rename that keeps the body is no change.** Both read the history
    across renames with git's rename detection, so moving documents into
    new folders doesn't reset their dates.

The format as built; keys are added as the checks are ported:

```toml
include = ["**/*.md"]
exclude = ["**/README.md", "templates/**", "website/**"]
review-after-days = 365
modified-on = "body"              # or "any", the default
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

[[places]]
path = "assets/servers/**"
types = ["asset"]
fields = { kind = "server" }      # each document writes kind: server

[types.policy]
review = true
review-after-days = 180           # over the repo's 365
statuses = ["Draft", "Active", "Retired*"]

[types.policy.status.Draft]       # names a statuses entry exactly
review = false

[types.adr]
required = ["date"]
dates = ["date"]                  # a YYYY-MM-DD date whenever set
id = "ADR-NNN"                    # file names start with it, such as ADR-001-retry.md
statuses = ["Proposed", "Accepted", "Rejected", "Superseded by ADR-NNN*"]
index = "docs/ADRs/README.md"     # lists every ADR

[types.runbook]
folder-index = "README.md"        # each folder's README.md lists its runbooks

[per-file-ignores]
"docs/archive/**" = ["DL3", "DL4"] # a code, a name or a group
```

## Open questions

None.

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
- **Checking links to missing pages,** as the original did. Turned down:
  lychee and other link checkers already do it, and do it better.
- **A rule that a page may not link to one with a higher label,** as the
  original had, built into doclife. No link checker can do this alone,
  since only doclife knows the labels. Turned down as built in: doclife
  would need to read links in Markdown bodies, skipping code spans and
  fenced blocks and handling reference links and HTML, which means writing
  part of a Markdown parser with the standard library. The harm also shows
  at publishing time, where a site generator's link checks often catch
  it. Taking links from a link checker in a format doclife defines was
  considered too ([#22](https://github.com/ndomako10/doclife/issues/22)):
  resolving paths, filtering targets, and keeping a format and a recipe
  for each link checker would bring link handling into doclife under
  another name. A repo that wants the rule builds it from its link
  checker's output and doclife's resolved labels, which `doclife list`
  will give ([#23](https://github.com/ndomako10/doclife/issues/23)).
- **Checking that docs paths named in code or config still exist,** as
  the original did. Turned down: it isn't about documents' frontmatter,
  and which strings count as a docs path, and which are placeholders,
  differs by repo, so it's guesswork or a settings section of its own.
  Adding it later wouldn't break anything.
- **Exactly one H1 in each document,** as the original checked. Left to
  markdownlint, whose MD025 rule already does it, the same way links are
  left to a link checker. doclife reads the first H1 only to match it
  against the file's id.
- **Checking that a field such as `aliases` holds a list.** Left to the
  tooling that reads the field. doclife's frontmatter reader takes each
  value as a string on purpose (it isn't YAML), so checking the form of a
  value it never uses would start a YAML parser by the back door.
- **`modified-on` per type,** so ADRs could track any change while notes
  track the body. Turned down: one field would mean two things in the
  same repo.
- **Finding each document's last body change in one walk of `git log
  -p`.** Simpler to explain, but it reads every version of every document
  on every check, and telling frontmatter from body in a patch depends on
  where the frontmatter ended in each version.
- **A rename as a new file** under `"body"`. Simpler, but moving
  documents into folders would reset every date it moved.
- **`index = "nearest"`** for a folder-by-folder index. One key, but a
  keyword would share its values with file paths.
- **Finding a document's name anywhere in a folder's index,** as `index`
  does. Simpler, but a name such as `design.md` in one folder's index
  would count for another folder's `design.md`.

## Consequences

- Every repo that uses doclife has one more file at its root.
- The settings file and the frontmatter fields are doclife's public
  interface. Once 1.0 is out, renaming a key is a major version.
- Porting the checks ([#3](https://github.com/ndomako10/doclife/issues/3))
  starts with reading and validating this file.
- A repo moving from the original checker keeps its link checks in its
  own tooling, or moves them to a link checker. Until `doclife list`
  (#23), a label rule there needs its own copy of the folder labels.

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
- 2026-12-01: open questions settled: no link checks or cited paths in
  doclife; a repo's own label rule reads doclife's labels (#18, #23).
- 2026-12-01: one H1 and list-valued fields left to markdownlint and a
  repo's own tooling.
- 2026-12-01: a place that allows one type supplies it, by default (#27).
- 2026-12-02: reopened to Provisional for #28: `modified-on = "body"`
  lets frontmatter-only edits leave `date_modified` alone, in `stamp` and
  DL304, across renames.
- 2026-12-02: the merge question settled by the tests: DL304 compares
  each commit with its parent, not with the newest version dated by
  `date_modified`, so merges are left out and a branch's change keeps
  its own date.
- 2026-12-05: reopened to Provisional for #53: a status matches a
  `statuses` entry whole, with `*` for any text after it (ADR-006). The
  H1 line follows ADR-009.
- 2026-12-05: accepted again.
- 2026-12-05: reopened to Provisional for #49: a type's `status` tables
  and its own `review-after-days` (ADR-010).
- 2026-12-05: accepted again.
- 2026-12-05: reopened to Provisional for #56: `folder-index`, an index
  file per folder, matched by links; DL506 gives the line to add.
- 2026-12-05: a place's `fields` fix a field's value, checked by DL206,
  for #54; the label stays separate.
- 2026-12-05: accepted again.
