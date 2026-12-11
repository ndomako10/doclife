"""Each rule's explanation, as `doclife rule` prints it (ADR-002).

Markdown, under the same headings for every rule, as `ruff rule` shows its
rules. How to switch a rule off is the same for all of them, so `explain`
adds it rather than each entry.
"""

from doclife.rules import (
    CREATED_AFTER_MODIFIED,
    DUPLICATE_ID,
    ID_FIELD_MISMATCH,
    INVALID_DATE,
    INVALID_ID,
    INVALID_LAST_REVIEWED,
    INVALID_NAME,
    LABEL_SET_BY_PLACE,
    LIST_VALUE,
    MISSING_DATE,
    MISSING_FIELD,
    MISSING_LABEL,
    MISSING_LAST_REVIEWED,
    MISSING_REFERENCE,
    MISSING_SECTION,
    MISSING_TYPE,
    MODIFIED_BEFORE_COMMIT,
    NO_FRONTMATTER,
    NO_PLACE,
    NOT_IN_INDEX,
    PLACE_VALUE_MISMATCH,
    REVIEWED_IN_FUTURE,
    SECTION_OUT_OF_ORDER,
    SELF_REFERENCE,
    STATUS_CYCLE,
    TITLE_ID_MISMATCH,
    TITLE_MISMATCH,
    TYPE_NOT_ALLOWED,
    UNKNOWN_LABEL,
    UNKNOWN_REFERENCE,
    UNKNOWN_RULE,
    UNKNOWN_STATUS,
    Rule,
)


def explain(rule: Rule) -> str:
    """The rule's page: its code and name, explanation, and how to switch
    it off."""
    return f"""# {rule.code} {rule.name}

{EXPLANATIONS[rule]}
## Switching it off

For the whole repo, in doclife.toml:

```toml
ignore = ["{rule.code}"]
```

For files matching a glob:

```toml
[per-file-ignores]
"docs/archive/**" = ["{rule.code}"]
```

For one document, a comment in its frontmatter:

```markdown
---
# doclife: ignore {rule.code}
---
```
"""


EXPLANATIONS: dict[Rule, str] = {
    NO_FRONTMATTER: """\
## What it checks

That a document starts with a frontmatter block: a `---` line, its fields,
and a closing `---`. A document is any file `include` matches and `exclude`
doesn't.

## Why

Most checks read the frontmatter. A document without it has no type,
dates or owner for anyone to read. The checks that need only its path,
file name and the type its place supplies still run: its place, its id,
its H1 and its index.

## Example

```markdown
# Retry policy

Retry three times, then give up.
```

## How to fix

Add the block at the top:

```markdown
---
type: policy
date_created: 2026-06-01
date_modified: 2026-06-01
---
# Retry policy
```

If the file isn't a document, add it to `exclude`.
""",
    MISSING_FIELD: """\
## What it checks

That each field the document's type lists in `required` is present and
not empty.

## Why

A type's required fields are what the repo decided every document of that
type must say, such as who owns it.

## Example

With `required = ["owner"]` under `[types.plan]`:

```markdown
---
type: plan
date_created: 2026-06-01
date_modified: 2026-06-01
---
```

## How to fix

Add the field with a value, such as `owner: sam`. If the type no longer
needs it, take it out of `required`.
""",
    MISSING_TYPE: """\
## What it checks

That the document has a type: a `type` field that isn't empty, or a
place that allows only one type, which supplies it to the documents in
that place that don't set one.

## Why

The type decides which fields, dates, places and reviews apply to the
document. Without one, none of a type's rules apply to it.

## Example

```markdown
---
date_created: 2026-06-01
date_modified: 2026-06-01
---
```

## How to fix

Add the document's type, such as `type: plan`, matching a table under
`[types]` when the type has rules of its own. Or, when every document in a
folder has the same type, give the folder a place that allows only that
type.
""",
    UNKNOWN_RULE: """\
## What it checks

That each rule a `# doclife: ignore` comment names is a rule code (DL401),
a name (missing-last-reviewed) or a group (DL4).

## Why

A typo would leave the rule switched on without anyone noticing. The same
mistake in doclife.toml stops doclife before it checks anything.

## Example

```markdown
---
# doclife: ignore DL999
type: plan
---
```

## How to fix

Correct the code or name; `doclife rule CODE` shows each rule. Remove the
comment if nothing needs switching off.
""",
    LIST_VALUE: """\
## What it checks

That a field that takes one value doesn't hold a list: `type`, `status`,
`date_created`, `date_modified`, `last_reviewed` and a type's `dates`, the
label field, a type's `id-field`, and the fields a place fixes. A list is
`[a, b]` after the colon, or `- ` lines under the key. The field is
checked for nothing else while it holds a list.

## Why

doclife reads one value from these fields. Read as text, `[Draft, Final]`
would be an unknown status and `[2026-01-05]` an invalid date, hiding
what's wrong.

## Example

```markdown
---
type: plan
status: [Draft, Final]
---
```

## How to fix

Keep one value, such as `status: Draft`. A field meant to hold several,
such as related documents, belongs in a type's `references` or in a field
doclife doesn't read.
""",
    NO_PLACE: """\
## What it checks

When doclife.toml has `[[places]]`, that each document's path matches one
of them.

## Why

Places say what belongs where. A document outside every place is in a
folder nobody planned for. With no places at all, this isn't checked.

## Example

With places for `docs/ADRs/**` and `*.md`, a document at
`drafts/idea.md`.

## How to fix

Move the document into a place, or add a `[[places]]` entry whose `path`
matches it.
""",
    TYPE_NOT_ALLOWED: """\
## What it checks

That the document's type is one of the `types` of the first place whose
`path` matches it.

## Why

It keeps each folder to the kinds of document it's meant for, such as only
ADRs in `docs/ADRs/`.

## Example

With `path = "docs/ADRs/**"` and `types = ["adr"]`, a document at
`docs/ADRs/rollout.md` with `type: plan`.

## How to fix

Move the document to a place that allows its type, correct its type, or
add the type to the place's `types`.
""",
    MISSING_LABEL: """\
## What it checks

When doclife.toml has a `[label]`, that each document has the label's
field, unless its place sets the label for it.

## Why

A label such as a classification says who may read the document. A
document without one leaves that unsaid.

## Example

With `field = "classification"` and `values = ["public", "internal"]`:

```markdown
---
type: plan
---
```

## How to fix

Add the field with one of the values, such as `classification: internal`,
or set `label` on the document's place.
""",
    UNKNOWN_LABEL: """\
## What it checks

That the label field's value is one of the label's `values`.

## Why

A value outside the list, such as a typo or a retired level, means nothing
to readers or to tools that act on the label.

## Example

With `values = ["public", "internal"]`, a document with
`classification: secret`.

## How to fix

Use one of the values, or add the new one to `values`, which run lowest
first.
""",
    LABEL_SET_BY_PLACE: """\
## What it checks

That a document leaves out the label field when its place sets the label.

## Why

The place decides the label for every document in it. A copy in one
document can drift from it, and then the two disagree.

## Example

With `label = "internal"` on the place for `*.md`, a document at
`plan.md` with `classification: public`.

## How to fix

Remove the field from the document. If documents in that place need
labels of their own, remove `label` from the place instead.
""",
    PLACE_VALUE_MISMATCH: """\
## What it checks

That a field a place fixes, with `fields = { kind = "server" }`, holds
that value in each document under the place. A document without the
field is left to the type's `required` fields (DL102).

## Why

The folder a document is in already says the value. When the folder and
the field disagree, one of them is wrong, and tools that read the field
see a different answer from people browsing the folders.

## Example

With `fields = { kind = "server" }` on the place for
`assets/servers/**`, a document there with `kind: printer`.

## How to fix

Correct the field, or move the document to the folder its value belongs
in.
""",
    MISSING_DATE: """\
## What it checks

That every document has `date_created` and `date_modified`, and that
neither is empty.

## Why

They tell a reader how old the document is and when it last changed.

## Example

```markdown
---
type: plan
date_created: 2026-06-01
---
```

## How to fix

Add the missing date as YYYY-MM-DD. `doclife stamp PATH` sets
`date_modified` to today.
""",
    INVALID_DATE: """\
## What it checks

That `date_created`, `date_modified` and each field the type lists in
`dates` is a YYYY-MM-DD date that exists, whenever it's set.

## Why

One format sorts and compares the same everywhere. `01/06/2026` reads as
January or June depending on who reads it, and `2026-02-30` isn't a day.

## Example

```markdown
---
type: plan
date_created: 01/06/2026
date_modified: 2026-02-30
---
```

## How to fix

Write the date as YYYY-MM-DD, such as `2026-06-01`.
""",
    CREATED_AFTER_MODIFIED: """\
## What it checks

That `date_created` isn't after `date_modified`.

## Why

A document can't change before it exists. The dates are usually swapped,
or one has a typo.

## Example

```markdown
---
date_created: 2026-06-15
date_modified: 2026-06-01
---
```

## How to fix

Correct whichever date is wrong.
""",
    MODIFIED_BEFORE_COMMIT: """\
## What it checks

That `date_modified` isn't older than the date of the file's last git
commit. A file not yet committed isn't checked, nor, in a shallow clone,
one whose last commit is older than the clone's history: git can't date
it there, and `check` says on stderr how many it skipped. In CI, fetch
the full history (`fetch-depth: 0` with `actions/checkout`) to check
them.

With `modified-on = "body"` in `doclife.toml`, only commits that changed
the body, the text after the frontmatter, count, so a commit that only
records a review in `last_reviewed` doesn't make `date_modified` stale.
A merge doesn't count: a change merged from a branch has the date of the
commit that made it.

## Why

A stale `date_modified` tells readers the document hasn't changed when it
has.

## Example

A document last committed on 2026-06-15 with `date_modified: 2026-03-02`.

## How to fix

Run `doclife stamp PATH`, or run it as a pre-commit hook so that every
commit stamps the documents it changes.
""",
    MISSING_LAST_REVIEWED: """\
## What it checks

That a reviewed document has a `last_reviewed` field: a date, or
`never`. A document is reviewed when its type has `review = true`,
unless its status's table under `[types.X.status]` says otherwise; a
status that matches no `statuses` entry is left to DL504.

## Why

`doclife review-due` lists documents by this field. Without it, a document
never comes up for review.

## Example

With `review = true` under `[types.policy]`:

```markdown
---
type: policy
---
```

## How to fix

`doclife stamp`, as the pre-commit hook runs it, sets `last_reviewed` to
today when a commit moves a document into a reviewed status, or adds a
reviewed one. Otherwise add `last_reviewed: never` until the document is
first reviewed, then the
date of each review.
""",
    INVALID_LAST_REVIEWED: """\
## What it checks

That `last_reviewed` is a YYYY-MM-DD date that exists, or `never`.

## Why

`doclife review-due` can't tell when a document is due from anything else.

## Example

```markdown
---
type: policy
last_reviewed: last spring
---
```

## How to fix

Write the date of the last review as YYYY-MM-DD, or `never`.
""",
    REVIEWED_IN_FUTURE: """\
## What it checks

That `last_reviewed` isn't after today.

## Why

A future date keeps the document off the `doclife review-due` list for
longer than its review period.

## Example

`last_reviewed: 2027-01-01`, checked in 2026.

## How to fix

Write the date the review actually happened.
""",
    INVALID_ID: """\
## What it checks

For a type with an `id`, such as `ADR-NNN`, that each file name starts with
an id of that form, followed by `-` or the extension. Each `N` is one
digit. With `id-in = "folder"`, the name of the folder the document is in
starts with the id instead, followed by `-` or nothing.

## Why

Ids make numbered documents easy to cite and keep them in order.

## Example

With `id = "ADR-NNN"`: `docs/ADRs/retry.md` or `docs/ADRs/ADR-1-retry.md`.

## How to fix

Rename the file to start with its id, such as `ADR-001-retry.md`.
""",
    DUPLICATE_ID: """\
## What it checks

That no two documents of a type share an id.

## Why

A citation such as "ADR-007" must point to one document. Two documents
usually share an id when two branches took the same next number.

## Example

`ADR-007-retry.md` and `ADR-007-cache.md`.

## How to fix

Renumber the later document, and update anything that cites it.
""",
    TITLE_ID_MISMATCH: """\
## What it checks

For a type with an `id` and a `title` in its `[types.X.body]` table, that
the first H1 after the frontmatter names no id of the type but the file's
own, and starts with the file's id when the `title` does, as in
`title = "ADR-NNN: *"`. Without a `title`, no H1 is read.

## Why

Readers see the title; links and citations use the file name. They drift
apart when a document is renumbered or copied. An H1 naming another
document's id is untrue whatever form the repo chose, so even
`title = "*"` reports it.

## Example

`ADR-002-cache.md` with the title `# ADR-001: Cache`; or, with
`title = "ADR-NNN: *"`, the title `# Cache`.

## How to fix

Make the title name the file's id: `# ADR-002: Cache`.
""",
    TITLE_MISMATCH: """\
## What it checks

For a type with a `title` in its `[types.X.body]` table, that the
document has an H1 after its frontmatter, and that the H1, less trailing
spaces, has that form. The type's id comes first if the `title` starts
with it, `YYYY-MM-DD` is a real date, `*` at the end is any text,
including none, and anything else is matched as written. An H1 whose id
is wrong or missing is reported as DL503 instead, and a file whose name
has no valid id as DL501.

## Why

Titles in one form read alike in a list, and say what kind of document
each one is.

## Example

With `title = "SOP: *"`: `# Replacing a card`. With
`title = "ADR-NNN: *"`: `# ADR-001 Retry`, which lacks the `: `.

## How to fix

Retitle the document to the type's form, such as
`# SOP: Replacing a card`.
""",
    UNKNOWN_STATUS: """\
## What it checks

For a type with `statuses`, that the `status` field has the form of one
of them, matched whole. An entry is in the pattern language of a type's
`name`: `*` at the end allows any text after it, so `Retired*` matches
`Retired: use the new runbook` but `Active` doesn't match `Activated`,
and `YYYY-MM-DD` stands for a real date. An entry that holds the type's
id pattern, such as `Superseded by ADR-NNN`, needs an id in that place;
a status with its text but no id is DL508 instead.

## Why

A fixed set of statuses tells every reader where a document stands, and
lets tools sort by it.

## Example

With `statuses = ["Proposed", "Accepted"]`, a document with
`status: Approved`, or with `status: Accepted (2026-12-04)`.

## How to fix

Use one of the statuses, or add the new one to `statuses`. If the
status's form is right but has text after it, end the entry with `*`,
such as `"Accepted*"`.
""",
    UNKNOWN_REFERENCE: """\
## What it checks

For a type with an `id`, that each id named in a document's `status`
belongs to a document of that type. For a type with `references`, such
as `references = { host = "asset" }`, that each field's value names a
document of the type it points to: by its id when that type has one,
else by its file name less `.md`, or its folder's name with
`id-in = "folder"`.

## Why

`Superseded by ADR-009` sends readers to ADR-009, and `host:
rack-server-2` to the page for that server; each has to exist.

## Example

`status: Superseded by ADR-009` when no ADR-009 is in the repo, or
`host: rack-server-9` when no asset is named that.

## How to fix

Correct the value, or add the document it names. A field holds one
reference; a YAML list there is read as its text.
""",
    MISSING_REFERENCE: """\
## What it checks

For a type with an `id`, that a status whose entry in `statuses` holds the
id pattern, such as `Superseded by ADR-NNN`, names an id in that place.
An entry without the id pattern needs no id.

## Why

`Superseded by a later one` tells readers a document is out of date but
not where to go instead. Naming the id makes the status a link DL505 can
check.

## Example

With `statuses = ["Accepted", "Superseded by ADR-NNN"]`:
`status: Superseded by a later one`, or `status: Superseded by ADR-7`.

## How to fix

Name the document that replaced it, such as `Superseded by ADR-007`.
""",
    NOT_IN_INDEX: """\
## What it checks

For a type with an `index`, that the index file names each document of
the type by its file name, or by its folder's name with
`id-in = "folder"`.

For a type with a `folder-index`, such as `README.md`, that the nearest
index file in the document's folder or above it links to the document. A
folder's own index file is linked from the nearest one above its folder,
and the topmost needs no link. A link counts by the path it resolves to;
the name in plain text, or a link to another file of the same name, does
not.

## Why

Readers browse the index. A document missing from it is hard to find.

## Example

With `index = "docs/ADRs/README.md"`, an `ADR-003-cache.md` the README
never mentions. With `folder-index = "README.md"`, an `ops/db/restore.md`
when `ops/db/` has no README and `ops/README.md` doesn't link to
`db/restore.md`.

## How to fix

Add the line the message gives to the index it names, such as
`- [ADR-003: Cache](ADR-003-cache.md)`. The link is named by the
document's H1, or by its file name when it has none; reword it as you
like.

Or put `<!-- doclife:index -->` in the index, above its list of
documents, and run `doclife check --fix`: it adds each missing line
after that list, and changes nothing else in the file. A missing index
file isn't created.
""",
    INVALID_NAME: """## What it checks

For a type with a `name`, such as `ADR-NNN-*` or `YYYY-MM-DD-*`, that each
file name, less its extension, has that form. The type's id comes first,
`YYYY-MM-DD` is a real date, `*` is the title part, and anything else is
matched as written. The title part is lowercase letters and digits, in
words joined by single hyphens. With `id-in = "folder"`, the pattern is
for the name of the folder the document is in. A file whose id is wrong
is reported as DL501 instead.

## Why

Names in one form sort together, read alike in links, and don't need
quoting in a shell or escaping in a URL.

## Example

With `name = "ADR-NNN-*"`: `ADR-001-Retry Policy.md`. With
`name = "YYYY-MM-DD-*"`: `2026-02-30-outage.md`, which has no such date.

## How to fix

Rename the file to the type's form, such as `ADR-001-retry-policy.md`,
and update the links to it.
""",
    SELF_REFERENCE: """\
## What it checks

That no document names itself: in a field its type's `references`
names, or as an id in its `status`.

## Why

A reference sends readers to another document. One to itself, such as
ADR-007 "Superseded by ADR-007", is usually a copy-and-paste slip, and
leaves the reader where they started.

## Example

`supersedes: ADR-007` in `ADR-007-cache.md`.

## How to fix

Name the document that was meant.
""",
    ID_FIELD_MISMATCH: """\
## What it checks

For a type with an `id-field`, that the field holds the document's id:
the one its file name starts with, or, with `id-in = "folder"`, its
folder's name. With a prefix, such as `KB-NNNN`, the value must be the
whole id. With none, such as `NNN`, the id is a number and the two are
compared as numbers, so `14` is `014`. A missing field is left to
`required`, and a path with no valid id to DL501.

## Why

A field that repeats the id lets tools read it without parsing paths, but
the two drift apart when a document is renumbered or copied.

## Example

With `id = "KB-NNNN"` and `id-field = "doc_id"`: `doc_id: KB-0013` in
`KB-0012-printer-setup.md`, or `doc_id: 12`.

## How to fix

Set the field to the document's id, such as `doc_id: KB-0012`, or rename
the file if the field is right.
""",
    MISSING_SECTION: """\
## What it checks

For a type with `sections` or `last-section` in its `body` table, that
the document has a `## ` heading for each. Headings are compared whole,
ignoring case and trailing spaces; an entry ending in `*` matches any
text after it. Headings in fenced code blocks don't count, and only the
headings are read, so an empty section passes. Reported once for each
missing heading, at the H1.

## Why

A type promises certain sections, such as a runbook's procedure or a
postmortem's timeline. A document without one isn't the record the type
promises, and readers looking for that section won't find it.

## Example

With `sections = ["Symptoms", "Procedure"]`: a runbook with
`## Symptoms` and `## Steps`, but no `## Procedure`.

## How to fix

Add the heading, or rename the one that holds that section.
""",
    SECTION_OUT_OF_ORDER: """\
## What it checks

With `sections-in-order = true`, that the type's `sections` the document
has come in the order listed; other headings may come between them. With
`last-section`, that no `## ` heading follows that section. Reported once
per document, at the first heading out of place. A missing section is
left to DL512.

## Why

Records of one type read alike when their sections come in the same
order, and a closing section such as `Related` is where readers look
for links last.

## Example

With `sections = ["Symptoms", "Procedure"]` and
`sections-in-order = true`: `## Procedure` before `## Symptoms`. With
`last-section = "Related"`: `## Notes` after `## Related`.

## How to fix

Move the section to its place in the order, or move the last section to
the end.
""",
    STATUS_CYCLE: """\
## What it checks

For a type with an id, that following the ids statuses name never leads
back to where it started. Each document in the cycle is reported, with
the way round. A chain that ends is fine, however long; a document that
names itself is left to DL511.

## Why

A status such as `Superseded by ADR-007` sends readers to the document
that replaced this one. In a cycle every document sends them on, so none
of them is the one in force.

## Example

`ADR-003` with `status: Superseded by ADR-007`, and `ADR-007` with
`status: Superseded by ADR-003`.

## How to fix

Find the document that's in force and set its status to say so.
""",
}
