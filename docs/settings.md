# Settings

Every key `doclife.toml` takes, and the rules `doclife check` reports.
The [README](../README.md) shows how to start; this page is the reference.
Why each part works as it does is in the [ADRs](ADRs/README.md).

- [The file](#the-file)
- [An example](#an-example)
- [Top-level keys](#top-level-keys)
- [Globs](#globs)
- [Labels](#labels)
- [Places](#places)
- [Types](#types)
- [Switching rules off](#switching-rules-off)
- [Rules](#rules)

## The file

doclife finds `doclife.toml` by walking up from the current folder, as git
finds `.git`; the nearest one wins. Its folder is where every path in it
starts, and what doclife checks. Without one, doclife stops with an error
rather than guess at rules nobody chose.

Keys are kebab-case. An unknown key, at any level, is an error, and so is
a value of the wrong kind, so a typo can't switch a check off unnoticed.
Each error names the full key, such as `places[0].types`.

## An example

```toml
include = ["**/*.md"]
exclude = ["**/README.md", "templates/**"]
review-after-days = 365
modified-on = "body"
ignore = ["DL304"]

[label]
field = "classification"
values = ["public", "internal"]       # lowest first

[[places]]
path = "docs/ADRs/**"
types = ["adr"]                       # one type: documents here needn't write it

[[places]]
path = "assets/servers/**"
types = ["asset"]
label = "internal"
fields = { kind = "server" }

[types.adr]
id = "ADR-NNN"
name = "ADR-NNN-*"
required = ["status"]
statuses = ["Proposed", "Accepted", "Rejected", "Superseded by ADR-NNN"]
index = "docs/ADRs/README.md"

[types.adr.body]
title = "ADR-NNN: *"
sections = ["Context", "Decision", "Consequences"]
sections-in-order = true
template = "templates/adr.md"

[types.runbook]
review = true
review-after-days = 90
statuses = ["Draft", "Active", "Retired*"]
folder-index = "README.md"

[types.runbook.status.Draft]
review = false

[types.asset]
required = ["kind"]

[types.vm]
references = { host = "asset" }

[per-file-ignores]
"docs/archive/**" = ["DL3", "DL4"]
```

## Top-level keys

| Key | Value | Default | |
|---|---|---|---|
| `include` | globs | required | The files that are documents. |
| `exclude` | globs | none | Files to leave out of `include`. |
| `review-after-days` | integer, 1 or more | none | How old `last_reviewed` may get before a reviewed document is due. Needed when any type is reviewed and sets no period of its own. |
| `modified-on` | `"any"` or `"body"` | `"any"` | What moves `date_modified`. `"body"`: only a change to the text after the frontmatter, so recording a review leaves the date alone. `stamp` and DL304 both follow it, across renames. |
| `ignore` | rules | none | Rules switched off everywhere. See [Switching rules off](#switching-rules-off). |
| `[label]` | table | none | See [Labels](#labels). |
| `[[places]]` | list of tables | none | See [Places](#places). |
| `[types.NAME]` | table per type | none | See [Types](#types). |
| `[per-file-ignores]` | glob = rules | none | See [Switching rules off](#switching-rules-off). |

Every document needs `type`, `date_created` and `date_modified`, as
`YYYY-MM-DD` dates, whatever the settings say.

## Globs

Globs read as git's pathspec glob: `*` doesn't cross a `/`, and a pattern
is anchored at the settings' folder. So `*.md` is the top folder's
Markdown files and `**/README.md` every README. A leading `**/` matches in
any folder, a trailing `/**` everything inside, and `/**/` zero or more
folders; any other `**` is an error.

## Labels

```toml
[label]
field = "classification"
values = ["public", "internal"]
```

A label is one field that sorts documents, such as how widely they may
be shared. Both keys are required. `values` are listed lowest first:
`doclife list --output-format json` passes the order on, so a tool can
tell that a public page mustn't link to an internal one.

With a `[label]`, each document needs the field (DL203), with one of the
values (DL204), unless its place sets the label. Without one, no label is
checked.

## Places

```toml
[[places]]
path = "docs/runbooks/**"
types = ["runbook"]
label = "internal"
fields = { team = "platform" }
```

A place says what may live in a folder. Places are opt-in: with none, no
document is out of place. With any, each document must match one (DL201),
and the first whose `path` matches is its place.

| Key | Value | |
|---|---|---|
| `path` | glob | Required. The files the place covers. |
| `types` | type names | Required. The types allowed there (DL202). A place with one type supplies it: its documents needn't write `type`. |
| `label` | a label value | Sets the label for the documents there, which must leave the field out (DL205). Needs a `[label]`. |
| `fields` | field = value | Values the folder fixes, such as `kind = "server"`. Each document still writes the field, where other tools read it, and doclife checks it agrees (DL206); a missing one is left to the type's `required`. Can't name `type` or the label's field. |

## Types

`[types.NAME]` sets the rules for documents whose `type` is `NAME`. A
type named in a place or a document needs no table: without one, it has
only the fields every document needs. A type that `references` points to
needs one, even an empty `[types.NAME]`.

| Key | Value | |
|---|---|---|
| `required` | field names | Fields each document must have, not empty (DL102). |
| `dates` | field names | Fields that must be real `YYYY-MM-DD` dates whenever they're set (DL302). |
| `review` | boolean | Documents need `last_reviewed`, a date or `never` (DL401), and are due for review when it's older than the period. See [Review](#review). |
| `review-after-days` | integer, 1 or more | This type's period, over the repo's. |
| `statuses` | patterns | The forms `status` may take. See [Statuses](#statuses). |
| `[types.NAME.status."ENTRY"]` | table | `review = true` or `false` for documents in one status. |
| `id` | id pattern | Documents are numbered. See [Ids and file names](#ids-and-file-names). |
| `name` | name pattern | The form of each file name. |
| `id-in` | `"file"` or `"folder"` | Where the id is: the file name (default) or its folder's name. |
| `id-field` | field name | A field that holds the document's id. Needs `id`. |
| `index` | path | One file listing every document of the type. Needs `id`. See [Indexes](#indexes). |
| `folder-index` | file name | An index in each folder instead, such as `README.md`. Not with `index`. |
| `references` | field = type | Fields that name a document of another type. See [References](#references). |
| `[types.NAME.body]` | table | Rules for the H1 and sections. See [Body](#body). |

### Ids and file names

```toml
[types.adr]
id = "ADR-NNN"                 # ADR-001-retry-policy.md
name = "ADR-NNN-*"

[types.plan]
id = "NNN"
id-in = "folder"               # plans/014-new-network/README.md
name = "NNN-*"                 # the folder's name
id-field = "plan"              # plan: 14
```

An `id` is an optional prefix and a run of `N`, one per digit. Each file
name starts with an id of that form (DL501), and no two documents of the
type share one (DL502). `doclife next-id` and `doclife new` give the next
free one.

A `name` is the form of the whole file name, less `.md`: the type's id
first, `YYYY-MM-DD` for a real date, `*` for the title part (lowercase
words joined by single hyphens), and anything else as written (DL507). A
type without an id can have a name too, such as `YYYY-MM-DD-*` for
incident records.

With `id-in = "folder"`, the id and the name are the folder's, and each
folder holds one document of the type. `id-field` names a field that must
hold the id (DL510); an id with no prefix is a number there, so `14` is
`014`.

### Statuses

```toml
[types.runbook]
statuses = ["Draft", "Active", "Retired*"]

[types.adr]
statuses = ["Proposed", "Accepted", "Superseded by ADR-NNN"]
```

A `status` must match one entry whole (DL504). In an entry, `*` at the
end allows any text after it, so `Retired*` takes `Retired: use the new
runbook`; `YYYY-MM-DD` stands for a real date. An entry that holds the
type's id pattern needs an id there (DL508) that belongs to an existing
document (DL505) other than this one (DL511), and following those ids
must never lead back where it started (DL514).

### Review

```toml
[types.runbook]
review = true
review-after-days = 90
statuses = ["Draft", "Active", "Retired*"]

[types.runbook.status.Draft]
review = false

[types.runbook.status."Retired*"]
review = false
```

A type's `review` covers each of its statuses, unless a status's own
table says otherwise. The table names a `statuses` entry exactly, and
`review` is required in it. Here a runbook in Draft or Retired needs no
`last_reviewed` and is never due. When a commit moves a document into a
reviewed status, `stamp` sets `last_reviewed` to today.

A reviewed type needs a period: its own `review-after-days` or the
repo's.

### Indexes

`index` names one file that must name each document of the type by its
file name, anywhere in its text (DL506). `folder-index` names a file in
each folder instead: each document must be linked from the nearest one
in its folder or above it, and a folder's own index file, when it is of
the type, from the nearest one above its folder. Only links count, by
the path they resolve to.

DL506 gives the line to add. `doclife check --fix` adds it, to an index
that has a marker where the list starts:

```markdown
<!-- doclife:index -->
- [ADR-001: Retry policy](ADR-001-retry-policy.md)
```

New lines go at the end of the list below the marker. An index without
the marker is reported, never changed.

### References

```toml
[types.vm]
references = { host = "asset" }       # host: rack-server-2

[types.adr]
references = { supersedes = "adr" }   # supersedes: [ADR-003, ADR-004]
```

Each field names a document of the given type (DL505): by its id when
the type has one, or else by its file name less `.md`, or its folder's
name with `id-in = "folder"`. A field can hold a list. A document can't
name itself (DL511). `status` can't be a reference: `statuses` covers
it.

### Body

doclife reads past the frontmatter only where a type has a body table.

```toml
[types.adr.body]
title = "ADR-NNN: *"
sections = ["Context", "Decision", "Rollback*"]
sections-in-order = true
last-section = "Consequences"
template = "templates/adr.md"
```

| Key | Value | |
|---|---|---|
| `title` | pattern | The form of the first H1: the type's id first if the pattern starts with it, `YYYY-MM-DD` a real date, `*` at the end any text (DL509). With an id, an H1 that names another document's id is reported (DL503). Without a `title`, no H1 is read. |
| `sections` | patterns | `## ` headings each document must have (DL512), compared whole, ignoring case and trailing spaces; `*` at the end allows any text. |
| `sections-in-order` | boolean | The `sections` present come in the order listed (DL513). Needs `sections`. |
| `last-section` | pattern | A required section with no `## ` heading after it (DL512, DL513). If also listed in `sections`, it is reported missing only once. |
| `template` | path | The body `doclife new` starts a document with, under the H1. `{{id}}`, `{{title}}` and `{{date}}` are filled in. Keep it out of `include`. |

Only headings are read, never the text under them, and headings in
fenced code blocks don't count.

## Switching rules off

A rule is named by its code (`DL304`), its name
(`modified-before-commit`) or its group (`DL3`, every DL3xx rule).
For the whole repo:

```toml
ignore = ["DL304"]
```

For files matching a glob:

```toml
[per-file-ignores]
"docs/archive/**" = ["DL3", "DL4"]
```

For one document, a comment in its frontmatter, naming one rule or
several, separated by spaces or commas:

```markdown
---
# doclife: ignore DL304, DL512
type: runbook
---
```

A name that matches no rule is an error in the settings, and DL104 in a
comment.

## Rules

`doclife rule CODE` explains each one, with what to do about it.

| Code | Name | Reports |
|---|---|---|
| DL101 | no-frontmatter | A document with no frontmatter block. |
| DL102 | missing-field | A field the type's `required` lists, missing or empty. |
| DL103 | missing-type | No `type`, and no place to supply one. |
| DL104 | unknown-rule | An ignore comment naming no rule. |
| DL105 | list-value | A list in a field that takes one value, such as `status` or a date. |
| DL201 | no-place | A document no place covers, when there are places. |
| DL202 | type-not-allowed | A type its place doesn't allow. |
| DL203 | missing-label | No label field, when the place doesn't set it. |
| DL204 | unknown-label | A label value not in the label's `values`. |
| DL205 | label-set-by-place | A label field written where the place sets it. |
| DL206 | place-value-mismatch | A field that disagrees with the value its place fixes. |
| DL301 | missing-date | `date_created` or `date_modified` missing or empty. |
| DL302 | invalid-date | A date field that isn't a real `YYYY-MM-DD` date. |
| DL303 | created-after-modified | `date_created` after `date_modified`. |
| DL304 | modified-before-commit | `date_modified` older than the file's last commit. |
| DL401 | missing-last-reviewed | A reviewed document with no `last_reviewed`. |
| DL402 | invalid-last-reviewed | `last_reviewed` neither a real date nor `never`. |
| DL403 | reviewed-in-future | `last_reviewed` after today. |
| DL501 | invalid-id | A file or folder name that doesn't start with the type's id. |
| DL502 | duplicate-id | Two documents of a type with one id. |
| DL503 | title-id-mismatch | An H1 that names another document's id, or lacks its own. |
| DL504 | unknown-status | A status that matches no `statuses` entry. |
| DL505 | unknown-reference | An id or reference that names no document. |
| DL506 | not-in-index | A document its index doesn't list. |
| DL507 | invalid-name | A file name not of the type's `name` form. |
| DL508 | missing-reference | A status whose entry needs an id, without one. |
| DL509 | title-mismatch | An H1 missing, or not of the type's `title` form. |
| DL510 | id-field-mismatch | An `id-field` that doesn't hold the document's id. |
| DL511 | self-reference | A document that names itself. |
| DL512 | missing-section | A required `## ` section missing. |
| DL513 | section-out-of-order | Sections out of order, or one after the last section. |
| DL514 | status-cycle | Statuses whose ids lead back where they started. |

Codes never change and are never reused; a removed rule leaves a gap
([ADR-002](ADRs/ADR-002-behave-like-git-and-linters.md)).
