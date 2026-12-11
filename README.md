# doclife

Frontmatter checks for Markdown docs kept in git: each document carries a
type and its created, modified and last-reviewed dates. A pre-commit hook
stamps the modified date, a checker enforces the rest, and a report lists
documents due for review.

doclife manages a document's lifecycle (created, changed, reviewed,
retired) from its frontmatter and git history, so anyone reading it can
trust what it says about itself: **can I trust this document?** Is it
current, has anyone checked it lately, is it what it says it is, and is
it where it belongs? Stale documentation looks as authoritative as
current documentation until someone follows it; doclife makes it fail as
loudly as a broken test. It fixes what a machine can know, such as
dates, asks people only what needs judgement, and leaves style, links
and prose to the tools built for them. [ADR-008](docs/ADRs/ADR-008-what-doclife-is-for-and-how-it-behaves.md)
says what follows from that.

**Status: alpha.** Until 1.0, new versions mostly add to the settings and
frontmatter fields. A default may still change when the design calls for
it; the changelog marks each such change as breaking and says how to keep
your results
([ADR-002](docs/ADRs/ADR-002-behave-like-git-and-linters.md)).

## What it does

- Checks that each document has the fields its type requires, and that
  each folder holds only the types allowed there. A folder that allows one
  type supplies it, so its documents needn't write `type`.
- Stamps `date_modified` on commit, and fails when a document's date is
  older than its last commit.
- Lists documents whose `last_reviewed` is `never` or older than a set
  period, for policies, runbooks and other documents that go stale, and
  only in the statuses a repo reviews: not a draft, not a retired policy.
  Moving a document into a reviewed status records a review.
- Checks numbered documents such as Architecture Decision Records: ids,
  statuses and the index, and that a status such as `Superseded by
  ADR-007` names a document that exists.
- Checks that a field naming another document, such as a virtual
  machine's `host: rack-server-2`, names one that exists.
- Checks that an index lists each document, such as the README in each
  folder of runbooks, and gives the line to add when one is missing.
- Checks that a type's file names have one form, such as
  `ADR-001-retry-policy.md` or `2026-03-02-database-outage.md`, and, for
  a type that asks, that its H1 does too, such as `# SOP: Replacing a
  card`, and that it has the sections it requires, such as a runbook's
  `## Procedure`.
- Switches any rule off for the repo, for files matching a glob, or with a
  comment in one document's frontmatter.
- Writes problems as text, JSON, or GitHub annotations that show on the
  changed lines of a pull request.
- Explains any rule, with how to fix it and switch it off.

It needs Python 3.11 or newer, and has no other dependencies.

## Install

```bash
pipx install doclife      # or: uv tool install doclife
```

To run it in pre-commit, see [below](#as-a-pre-commit-hook); pre-commit
installs it for you.

## A document

```markdown
---
type: runbook
date_created: 2026-01-15
date_modified: 2026-03-02
last_reviewed: never
---

# Restoring the database
```

Every document has a `type`, `date_created` and `date_modified`, as
`YYYY-MM-DD` dates. A reviewed document also needs `last_reviewed`: a
date, or `never`. doclife reads the frontmatter's simple `key: value`
lines, and lists of plain values as `[a, b]` or `- ` lines; it isn't a
YAML parser. A field that takes one value, such as `status` or a date,
is reported if it holds a list (DL105).

## Settings

A `doclife.toml` at the repo root says which files are documents and what
rules each type has. doclife finds it by walking up from the current
folder, as git finds `.git`; without one, it stops with an error rather
than guess. A small example:

```toml
include = ["docs/**/*.md"]
exclude = ["**/README.md"]
review-after-days = 365

[[places]]
path = "docs/runbooks/**"
types = ["runbook"]          # one type: documents here needn't write it

[types.runbook]
review = true                # needs last_reviewed; due after 365 days
```

Only `include` is required. Unknown keys and values of the wrong kind are
errors, so a typo can't switch a check off unnoticed.

Where a folder means a field's value, its place can fix it:

```toml
[[places]]
path = "assets/servers/**"
types = ["asset"]
fields = { kind = "server" }  # each document here writes kind: server
```

A document there with `kind: printer` is reported (DL206). The field
stays written in each document, where other tools read it; doclife only
checks it agrees with the folder. A document without it is left to the
type's `required` fields.

`date_modified` moves with any change to the file. With
`modified-on = "body"`, only a change to the text after the frontmatter
counts: `stamp` leaves a file alone when only its frontmatter changed,
such as a new `last_reviewed`, and DL304 dates each document by the last
commit that changed its body, following renames.

doclife reads past the frontmatter only where a type asks, in its
`[types.X.body]` table. There, `title` is the form of the document's H1:

```toml
[types.adr]
id = "ADR-NNN"
[types.adr.body]
title = "ADR-NNN: *"         # "# ADR-001: Retry policy"; "*" alone allows any
```

An H1 that names another document's id is reported whatever the form.
Before 0.3.0, every numbered type's H1 had to start with its id;
`title = "ADR-NNN*"` keeps that check. The pattern is in
[ADR-009](docs/ADRs/ADR-009-a-types-h1-in-its-body-table.md).

The same table can require sections, as `## ` headings:

```toml
[types.runbook.body]
sections = ["Symptoms", "Procedure", "Rollback*"]  # "*": any text after
sections-in-order = true     # those present come in this order
last-section = "Related"     # no ## heading after it
```

Headings are compared whole, ignoring case and trailing spaces, and
other headings may come anywhere. A missing one is DL512, and one out of
order, or after the last section, DL513. Only headings are read, never
the text under them, and headings in fenced code blocks don't count, for
the H1 either.

A type's id can also be held in a frontmatter field, and read from a
folder rather than the file name:

```toml
[types.kb]
id = "KB-NNNN"
id-field = "doc_id"          # doc_id: KB-0012 in KB-0012-printer-setup.md

[types.plan]
id = "NNN"
id-in = "folder"             # plans/014-new-network/README.md
name = "NNN-*"               # the folder's name
id-field = "plan"            # plan: 14; an id with no prefix is a number
```

DL510 reports a field that doesn't hold the id. With `id-in = "folder"`,
`name` and the type's `index` use the folder's name, and each folder holds
one document of the type. See
[ADR-005](docs/ADRs/ADR-005-file-name-patterns-for-a-type.md).

A numbered type's `index` names one file that lists every document of
the type. A type whose documents are spread over folders can instead have
an index file in each folder:

```toml
[types.runbook]
folder-index = "README.md"   # needs no id
```

Each runbook must be linked from the nearest `README.md` in its folder or
above it, and a folder's own `README.md`, when it is a runbook, from the
nearest one above its folder. The topmost is listed by none. Only links
count, by the path they resolve to: `[Backup](db/backup.md)`, with or
without `./`, an `#anchor` or a title, or a reference definition such as
`[backup]: db/backup.md`. A missing one is reported (DL506) with the line
to add, named by the document's H1:

```text
ops/db/restore.md:1:1: DL506 not listed in ops/README.md; add: - [Restore](db/restore.md)
```

A type has `index` or `folder-index`, not both. See
[ADR-001](docs/ADRs/ADR-001-settings-in-a-doclife-toml.md).

`doclife check --fix` adds the missing lines itself, to an index that
says where they go with a marker:

```markdown
# Decisions

<!-- doclife:index -->
- [ADR-001: Retry policy](ADR-001-retry-policy.md)
- [ADR-002: Cache](ADR-002-cache.md)
```

A new line goes after the list below the marker, which runs past blank
lines and an item's indented lines and ends at other text, such as a
heading. Nothing above the marker or already in the list changes, so
sort or describe entries by hand as you like. An index without the
marker is reported as before, and doclife never creates one. `--fix
--diff` shows the change without writing it.

A field can name another document, and the type it names:

```toml
[types.vm]
references = { host = "asset" }       # host: rack-server-2

[types.adr]
references = { supersedes = "adr" }   # supersedes: ADR-003
```

The value names a document of that type by its id, when the type has
one, or else by its file name less `.md` (its folder's name with
`id-in = "folder"`). A value that names no such document is reported
(DL505), as is a document that names itself (DL511). A field can name
several, as a list, each checked at its own line:

```markdown
supersedes: [ADR-003, ADR-004]
host:
  - rack-server-2
  - rack-server-3
```

See [ADR-006](docs/ADRs/ADR-006-references-between-documents-by-id.md).

A type's `statuses` use the same patterns, matched whole:
`statuses = ["Draft", "Active", "Retired*"]` allows `Retired: use the
new runbook` but not `Active (2026-12-04)`. Before 0.3.0, a status had
only to start with an entry; ending the entry with `*` keeps that.

A type's `review` covers each of its statuses, unless the status's own
table says otherwise, and a type can set its own period:

```toml
[types.runbook]
review = true
review-after-days = 90       # over the repo's 365
statuses = ["Draft", "Active", "Retired*"]

[types.runbook.status.Draft] # a statuses entry, exactly
review = false

[types.runbook.status."Retired*"]
review = false
```

A runbook in Draft or Retired isn't due for review and needs no
`last_reviewed`. When a commit moves it to Active, `stamp` sets
`last_reviewed` to today: making it active is someone vouching for it.

To start reviews on a repo that already has documents:

1. Set `review` on a type, and on its statuses, as above.
2. `doclife backfill` writes `last_reviewed: never` on each document
   that's reviewed and has none.
3. `doclife review-due docs/runbooks` shows one folder's backlog.
4. `doclife review docs/runbooks` once they're checked: it sets
   `last_reviewed` to today in each, and refuses a document that isn't
   reviewed, by its type and status, leaving it as it is.

A status that matches no entry is reported (DL504) and nothing more.
Why it works this way is in
[ADR-010](docs/ADRs/ADR-010-a-documents-lifecycle-state.md).

The full format,
with labels, numbered types, statuses, indexes and switching rules off,
is in [ADR-001](docs/ADRs/ADR-001-settings-in-a-doclife-toml.md); a
type's file-name pattern, `name`, is in
[ADR-005](docs/ADRs/ADR-005-file-name-patterns-for-a-type.md), and a
status that must name another document, such as
`"Superseded by ADR-NNN"`, in
[ADR-006](docs/ADRs/ADR-006-references-between-documents-by-id.md).

## Commands

| Command | What it does |
|---|---|
| `doclife check [PATH...]` | Reports problems in the given documents, or in every tracked one. `--output-format text\|json\|github`. `--fix` adds the entries indexes are missing; `--fix --diff` shows them. |
| `doclife stamp PATH...` | Sets `date_modified` to today in the given documents, and `last_reviewed` in each one a change makes reviewed. |
| `doclife install` | Adds git hooks to this clone that stamp each commit. `doclife uninstall` removes them. |
| `doclife backfill [PATH...]` | Adds the date fields documents are missing, from git history: `date_created` from the commit that added the file, `date_modified` today or from the last body change, and `last_reviewed: never` where reviewed. Never changes a value. `--diff` to see what it would add. |
| `doclife review PATH...` | Sets `last_reviewed` to today in the given documents, or those under the given folders, once a person has checked them. Refuses a document that isn't reviewed. |
| `doclife review-due [PATH...]` | Lists documents due for review, under the given files or folders, or every tracked one. `--output-format text\|json\|markdown`: json gives each one's `reason` (`never` or `overdue`), and markdown a checklist for an issue. `--exit-zero` to report without failing. |
| `doclife next-id TYPE` | Prints the next free id for a numbered type, such as `ADR-012`. |
| `doclife new TYPE TITLE` | Starts a document: its folder, file name, frontmatter and H1, from the settings. `--supersedes ID` also sets the status of the one it replaces. See [below](#starting-a-document). |
| `doclife list [PATH...]` | Lists each document's type, label, id, status and whether it's reviewed, for other tools. `--output-format text\|json` |
| `doclife rule CODE\|NAME` | Explains a rule, such as `doclife rule DL304` or `doclife rule modified-before-commit`. |

Each exits 0 when all is well, 1 when it finds problems or documents due
for review, and 2 when it can't run, such as with no `doclife.toml`.
`backfill` exits 1 when it has a date it can't know in a shallow clone,
or with `--diff` when it would add anything. `review` exits 1 when it
refused a document. `check --fix` exits on the
problems it couldn't fix, and `check --fix --diff` exits 1 when it would
change a file.

`next-id` gives one more than the highest id in use, never a gap left by a
deleted document. An id counts as in use in a document of that type in the
working tree, added or not, in the type's index, or on any local or
remote-tracking branch, so two branches don't take the same number. When
the highest is only on another branch, it says which on stderr; stdout is
the id alone, for scripts. It exits 2 when every id the pattern allows is
taken.

`list` describes and never judges: it exits 0 unless it can't run. Each
document gets the values doclife works out for it: its type, its own or
the one its place supplies; its label, the place's or its own; its id
from the file name; its status; and whether it's reviewed, `null` when
doclife can't tell. A document with no frontmatter still gets what its
place supplies. Text is one tab-separated line per document, with `-` for
a value that isn't set:

```text
docs/ADRs/ADR-001-retry.md	adr	public	ADR-001	Accepted	no
docs/runbooks/restore.md	runbook	internal	-	Active	yes
```

The json puts the label values, lowest first, beside the documents, so a
tool can compare two labels without reading `doclife.toml`. A link check
that keeps public pages from linking to internal ones might read it like
this:

```python
import json
import subprocess

listing = json.loads(
    subprocess.run(
        ["doclife", "list", "--output-format", "json"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
)
rank = {label: i for i, label in enumerate(listing["labels"])}
label = {d["path"]: d["label"] for d in listing["documents"]}


def may_link(source: str, target: str) -> bool:
    """A page may link only to pages labelled as open as it, or more."""
    return rank[label[target]] <= rank[label[source]]
```

To switch a rule off in one document, add a comment to its frontmatter:

```markdown
---
# doclife: ignore DL304
type: runbook
---
```

## Starting a document

```console
$ doclife new adr "Retry policy"
docs/ADRs/ADR-012-retry-policy.md
```

`new` writes what the settings already say of the type: the next free
id, the file name, the frontmatter and the H1. The file goes in the
folder of the place that allows the type; `--folder PATH` picks another,
and is needed when several places allow it or none does. A type with
`statuses` starts in the first one, or in `--status STATUS`. Fields only
you can fill in are left out, and `check` names them. It never
overwrites a file.

The body starts with the sections the type requires, or with a template:

```toml
[types.adr.body]
title = "ADR-NNN: *"
template = "docs/templates/adr.md"
```

The template is copied under the H1, so it has no frontmatter or H1 of
its own. In it, `{{id}}`, `{{title}}` and `{{date}}` are filled in. Keep
it out of `include`, or list it in `exclude`, so it isn't checked as a
document.

`--supersedes` replaces a document:

```console
$ doclife new adr "Retry with backoff" --supersedes ADR-012
docs/ADRs/ADR-012-retry-policy.md: status Superseded by ADR-013
docs/ADRs/ADR-013-retry-with-backoff.md
```

The old document's status becomes the type's entry that names an id, such
as `"Superseded by ADR-NNN"`. When several do, pick one with
`--supersedes-status "Superseded by ADR-NNN"`. Documents whose statuses
send readers round in a circle are reported (DL514).

## As a pre-commit hook

Stamp, then check, the Markdown documents each commit changes. List
`doclife-stamp` first: hooks run in the order they're listed.

```yaml
repos:
  - repo: https://github.com/ndomako10/doclife
    rev: v0.4.0  # or a commit SHA: pre-commit autoupdate --freeze
    hooks:
      - id: doclife-stamp
      - id: doclife-check
```

A commit that stamps a file fails once, as pre-commit fails any hook that
changes files; stage the stamped files and commit again, or have each
commit [stamped on the first try](#stamped-on-the-first-try). To have new
documents added to their indexes the same way, give the check hook
`args: [--fix]`.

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

### Stamped on the first try

With git 2.54 or newer and doclife installed on your machine, run this
once in each clone:

```bash
doclife install
```

It adds two hooks to the clone's git config. One stamps the staged
documents before pre-commit starts, and the other brings your working
copy up to date after the commit. Changes you left unstaged stay
unstaged. Keep `doclife-stamp` in `.pre-commit-config.yaml` for clones
where nobody has run this.

pre-commit may say it's stashing unstaged files: that's the new date,
which your working copy doesn't have until the commit is made. The hooks
run the Python that doclife is installed in, so run `doclife install`
again if that moves. `doclife uninstall` removes them.

## In CI

Fetch the full history. DL304 compares each document's `date_modified`
with its last commit, and in a shallow clone, which `actions/checkout`
makes by default, git can't date a file whose last commit is older than
the clone. `check` skips DL304 for those files and says how many on
stderr, so a shallow CI run checks less than it seems to.

```yaml
- uses: actions/checkout@v7  # pin to a commit SHA
  with:
    fetch-depth: 0
- run: pip install doclife  # pin the version, or install with hashes
- run: doclife check --output-format github
```

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for setting up, how changes are
made, and how releases are published. Decisions are in
[docs/ADRs](docs/ADRs/README.md).

## License

[GPL-3.0-or-later](LICENSE). Running doclife on a repo places no terms on
that repo's documents; the license covers doclife itself.
