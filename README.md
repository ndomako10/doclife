# doclife

Frontmatter checks for Markdown docs kept in git. doclife answers one
question about each document: **can I trust it?** Is it current, has
anyone checked it lately, is it what it says it is, and is it where it
belongs?

Each document carries a type and its created, modified and
last-reviewed dates. A pre-commit hook stamps the modified date, a
checker enforces the rest, and a report lists the documents due for
review. Stale documentation looks as authoritative as current
documentation until someone follows it; doclife makes it fail as loudly
as a broken test. It fixes what a machine can know, such as dates, asks
people only what needs judgement, and leaves style, links and prose to
the tools built for them
([ADR-008](docs/ADRs/ADR-008-what-doclife-is-for-and-how-it-behaves.md)).

**Status: alpha.** Until 1.0, new versions mostly add to the settings and
frontmatter fields. A default may still change when the design calls for
it; the changelog marks each such change as breaking and says how to keep
your results
([ADR-002](docs/ADRs/ADR-002-behave-like-git-and-linters.md)).

## What it does

- Checks that each document has the fields its type requires, and that
  each folder holds only the types allowed there.
- Stamps `date_modified` on commit, and fails when a document's date is
  older than its last commit.
- Lists documents whose `last_reviewed` is `never` or older than a set
  period, only in the statuses a repo reviews, and records a review when
  a document moves into one.
- Checks numbered documents, such as Architecture Decision Records: ids,
  file names, H1s, statuses, the index, and that `Superseded by ADR-007`
  names a document that exists.
- Checks that a field naming another document, such as a virtual
  machine's `host: rack-server-2`, names one that exists.
- Checks the sections a type requires, such as a runbook's
  `## Procedure`.
- Starts a new document with the next free id, its file name,
  frontmatter, H1 and sections.
- Switches any rule off for the repo, for files matching a glob, or in
  one document.
- Writes problems as text, JSON, or GitHub annotations on the changed
  lines of a pull request, and explains each rule.

It needs Python 3.11 or newer, and has no other dependencies.

## Install

```bash
pipx install doclife      # or: uv tool install doclife
```

In pre-commit, pre-commit installs it for you; see
[below](#as-a-pre-commit-hook).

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
YAML parser.

## Getting started

1. **Write a `doclife.toml`** at the top of the repo. It says which files
   are documents and what each type needs:

   ```toml
   include = ["docs/**/*.md"]
   exclude = ["**/README.md"]
   review-after-days = 365

   [[places]]
   path = "docs/runbooks/**"
   types = ["runbook"]          # one type: documents here needn't write it

   [[places]]
   path = "docs/ADRs/**"
   types = ["adr"]

   [types.runbook]
   review = true                # needs last_reviewed; due after 365 days

   [types.adr]
   id = "ADR-NNN"               # ADR-001-retry-policy.md
   statuses = ["Proposed", "Accepted", "Superseded by ADR-NNN"]
   index = "docs/ADRs/README.md"
   ```

   Only `include` is required. Every key, from labels to required
   sections, is in [docs/settings.md](docs/settings.md).

2. **Fill in the dates** the documents are missing, from git history:

   ```bash
   doclife backfill --diff      # see what it would add
   doclife backfill
   ```

   `date_created` comes from the commit that added each file, and
   reviewed documents get `last_reviewed: never`. It never changes a
   value that's there.

3. **Check, and fix what it reports:**

   ```bash
   doclife check
   doclife rule DL504           # what a rule means, and how to fix it
   ```

   To leave a rule for later, switch it off for the files it affects,
   with `per-file-ignores`; see
   [Switching rules off](docs/settings.md#switching-rules-off).

4. **Add the [pre-commit hooks](#as-a-pre-commit-hook)**, and run
   `doclife install` in your clone so each commit is
   [stamped on the first try](#stamped-on-the-first-try).

5. **Add the check to [CI](#in-ci).**

6. **Start reviews** once the rest passes: `doclife review-due` lists
   the documents due, and `doclife review PATH...` records that someone
   has checked them. See [Reviews](#reviews).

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
| `doclife new TYPE TITLE` | Starts a document: its folder, file name, frontmatter and H1, from the settings. See [below](#starting-a-document). |
| `doclife list [PATH...]` | Lists each document's type, label, id, status and whether it's reviewed, for other tools. `--output-format text\|json` |
| `doclife rule CODE\|NAME` | Explains a rule, such as `doclife rule DL304` or `doclife rule modified-before-commit`. |

Each exits 0 when all is well, 1 when it finds problems or documents due
for review, and 2 when it can't run, such as with no `doclife.toml`.
`backfill` exits 1 when it has a date it can't know in a shallow clone,
or with `--diff` when it would add anything. `review` exits 1 when it
refused a document. `check --fix` exits on the problems it couldn't fix,
and `check --fix --diff` exits 1 when it would change a file.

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
doclife can't tell. Text is one tab-separated line per document, with
`-` for a value that isn't set:

```text
docs/ADRs/ADR-001-retry.md	adr	public	ADR-001	Accepted	no
docs/runbooks/restore.md	runbook	internal	-	Active	yes
```

The json puts the [label](docs/settings.md#labels) values, lowest first,
beside the documents, so a tool can compare two labels without reading
`doclife.toml`. A link check that keeps public pages from linking to
internal ones might read it like this:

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

## Reviews

A type with `review = true` is reviewed in each of its statuses, unless
a status says otherwise:

```toml
[types.runbook]
review = true
review-after-days = 90       # over the repo's 365
statuses = ["Draft", "Active", "Retired*"]

[types.runbook.status.Draft]
review = false
```

A Draft runbook needs no `last_reviewed` and is never due. When a commit
moves it to Active, `stamp` sets `last_reviewed` to today: making it
active is someone vouching for it.

To start reviews on a repo that already has documents:

1. Set `review` on a type, and on its statuses, as above.
2. `doclife backfill` writes `last_reviewed: never` on each document
   that's reviewed and has none.
3. `doclife review-due docs/runbooks` shows one folder's backlog.
4. `doclife review docs/runbooks` once they're checked: it sets
   `last_reviewed` to today in each, and refuses a document that isn't
   reviewed, by its type and status, leaving it as it is.

Why it works this way is in
[ADR-010](docs/ADRs/ADR-010-a-documents-lifecycle-state.md).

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

The body starts with the sections the type requires, or with a
[template](docs/settings.md#body), in which `{{id}}`, `{{title}}` and
`{{date}}` are filled in.

`--supersedes` replaces a document:

```console
$ doclife new adr "Retry with backoff" --supersedes ADR-012
docs/ADRs/ADR-012-retry-policy.md: status Superseded by ADR-013
docs/ADRs/ADR-013-retry-with-backoff.md
```

The old document's status becomes the type's entry that names an id, such
as `"Superseded by ADR-NNN"`. When several do, pick one with
`--supersedes-status "Superseded by ADR-NNN"`.

## As a pre-commit hook

Stamp, then check, the Markdown documents each commit changes. List
`doclife-stamp` first: hooks run in the order they're listed.

```yaml
repos:
  - repo: https://github.com/ndomako10/doclife
    rev: v0.5.0  # or a commit SHA: pre-commit autoupdate --freeze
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

## Upgrading

[CHANGELOG.md](CHANGELOG.md) lists each version's changes. A change
that alters results is marked breaking, with how to keep the old
ones.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for setting up, how changes are
made, and how releases are published. Decisions are in
[docs/ADRs](docs/ADRs/README.md).

## License

[GPL-3.0-or-later](LICENSE). Running doclife on a repo places no terms on
that repo's documents; the license covers doclife itself.
