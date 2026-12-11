---
type: adr
project: doclife
tags: [settings, body, titles, sections, ids, rules]
date_created: 2026-12-04
date_modified: 2026-12-11
status: Accepted
---

# ADR-009: A Type's H1 and Sections, in Its `body` Table

## Status
Accepted (2026-12-11)

## Context

Some types start their H1 with a fixed prefix, such as
`# SOP: Replacing a card`, and doclife can't require it
([#42](https://github.com/ndomako10/doclife/issues/42)). The one check on
an H1 today, DL503, requires a numbered type's H1 to start with the
file's id, for every numbered type. A repo whose numbered documents have
plain titles, such as `KB-0012-docker-basics.md` titled
`# Docker Basics`, gets DL503 on every one.

ADR-008 settles the frame: doclife reads a document's body only where its
type asks, in a `body` table, and DL503 stops running by default, as a
breaking change before 1.0 (ADR-002). This ADR settles what the table
says about the H1, and what DL503 checks once a type asks.

Two claims an H1 can make are doclife's to check under ADR-008's scope
test, as both need what only doclife knows: that it has the form the
type declares, and, for a numbered type, that an id it names is the
file's own. An H1 that names another document's id is untrue whatever
form the repo chose.

Some types also need certain sections: a runbook without a procedure,
or a postmortem without its timeline, isn't the record the type
promises ([#31](https://github.com/ndomako10/doclife/issues/31)).
markdownlint's MD043 (`required-headings`) can require headings, but
one list applies per config file, so per folder, not per type, and it
demands the whole list, so a document can't add headings of its own
without a `*` between each. Which headings a document needs depends on
its type, which only doclife knows: the edge ring of ADR-008's scope
test, structure only.

## Decision

- **A type declares its H1 with `title`, in its `body` table.** It uses
  ADR-005's pattern language:
  - the type's `id` pattern, which stands for this file's id, and may
    only come first;
  - `YYYY-MM-DD`, a real calendar date;
  - `*`, any text, including none, only at the end;
  - anything else, matched as written.

  ```toml
  [types.adr]
  id = "ADR-NNN"
  [types.adr.body]
  title = "ADR-NNN: *"     # "# ADR-001: Retry policy"

  [types.kb]
  id = "KB-NNNN"
  [types.kb.body]
  title = "*"              # any H1; an id in it must be the file's own

  [types.sop.body]
  title = "SOP: *"         # "# SOP: Replacing a card"
  ```

  `*` is any text, not ADR-005's slug: an H1 is prose. A `title` without
  `*` is the whole H1.
- **The pattern decides whether the id is required.** A `title` that
  starts with the id requires it. One that doesn't leaves it out of the
  form, so `title = "*"` on a numbered type lets an H1 name the id or
  not.
- **An H1 that names another id is always reported.** For a numbered
  type with a `title`, an H1 that starts with an id of the type's
  pattern that isn't the file's own is DL503, whatever the pattern:
  `# KB-0013: Docker Basics` in `KB-0012-docker-basics.md` fails even
  with `title = "*"`.
- **DL503 `title-id-mismatch` keeps id problems:** the H1 names another
  id, or leaves out an id the `title` requires. It runs only for a type
  with a `title`; without a `body` table, no H1 is read (ADR-008).
- **A new rule, DL509 `title-mismatch`, reports the form:** an H1 that
  doesn't match the `title`, such as a missing `SOP: ` prefix, or no H1
  at all. An H1 whose id is wrong or missing gets DL503 only, and a file
  whose name has no valid id gets DL501 only, so one mistake isn't
  reported twice, as with DL501 and DL507.
- **The H1 is the first line starting with `# ` after the frontmatter,**
  outside fenced code blocks, with trailing spaces ignored. A block
  opens at a line of three or more backticks or tildes and closes at a
  line of the same character at least as long, as CommonMark has it, so
  a `# comment` in a shell example isn't taken for the H1
  ([#59](https://github.com/ndomako10/doclife/issues/59)). A document
  without frontmatter is checked by the type its place supplies (#45).
- **Checked when the settings load:** an empty `title`, a `*` anywhere
  but the end, the id anywhere but the start, or an unknown key in the
  `body` table is an error naming the key.
- **A type requires sections with `sections`, in its `body` table.**
  Each entry is a `## ` heading's text, in `title`'s pattern language
  without the id: as written, `YYYY-MM-DD` a real date, and `*` at the
  end for any text after it. Headings are compared whole, ignoring case and
  trailing spaces, and only `## ` lines outside fenced code blocks
  count. Other headings may come anywhere.

  ```toml
  [types.runbook.body]
  sections = ["Symptoms", "Procedure", "Rollback*"]
  sections-in-order = true
  last-section = "Related"
  ```

- **DL512 `missing-section`** reports each required heading the
  document lacks, once each, at the H1's line, or line 1 without an H1:
  `no "## Procedure" section`.
- **`sections-in-order = true`** (off by default) requires the
  `sections` present to come in the order listed. **DL513
  `section-out-of-order`** reports the first heading out of place, once
  per document: `## Symptoms should come before ## Procedure`. A
  missing heading is left to DL512, so one mistake isn't reported
  twice.
- **`last-section`** names a heading the document must end with, such as
  `Related`. Missing, it is DL512; present but followed by another `## `
  heading, it is DL513: `## Related should be the last section`. It may
  be listed in `sections` or not.
- **Only the headings are read,** never the text under them: an empty
  section passes. What a section says is prose, outside the scope test.
- **Checked when the settings load:** an empty `sections`, an empty or
  repeated entry, a `*` anywhere but the end, or `sections-in-order`
  without `sections` is an error naming the key.
- **`template` names the file a new document's body starts from** (#30).
  `doclife new` copies it under the H1, from a path relative to the
  settings file:

  ```toml
  [types.runbook.body]
  template = "docs/templates/runbook.md"
  ```

  `{{id}}`, `{{title}}` and `{{date}}` become the document's id, its
  title and today's date. Nothing else is read in it, so other braces
  stay as they are. The file holds no frontmatter or H1, as `new`
  writes those. A type with no `template` starts with its required
  sections as empty headings, less any final `*`.
- **`new` fills a `title` in** with the id, today's date, and the
  document's title for `*`. When `*` comes straight after a letter or
  digit, as in `ADR-NNN*`, `: ` goes between.
- **The migration is one line.** `title = "ADR-NNN*"` checks what DL503
  checked before: the H1 starts with the file's id. The release notes
  give it for each numbered type that wants today's check.

## Open questions

None.

## Alternatives considered

- **A separate `title-id = "required" | "optional"` key.** Explicit, but
  two keys would describe one heading and could disagree, and "optional"
  would need its own rule for a wrong id. Reporting a wrong id always,
  and letting the pattern say whether the id is required, needs one key.
- **`title` as a key on the type, outside a `body` table.** Shorter, but
  ADR-008 keeps everything that reads a body in one table, so a type
  without one is never read past its frontmatter.
- **A DL6xx group for body checks,** with DL503 renumbered. `ignore =
  ["DL6"]` would switch off every body check, but renumbering is a
  second breaking change, and body checks are opt-in already.
- **`*` as ADR-005's slug.** Matches file names, but an H1 is prose, with
  capitals, spaces and punctuation.
- **Required section text, such as a non-empty section or a field
  under a heading.** Closer to the record, but that reads prose, which
  ADR-008 leaves to other tools.
- **One `sections` key whose order always counts.** Simpler, but many
  repos want the headings without caring how they're arranged, and a
  separate switch costs one boolean.
- **Leaving required headings to markdownlint's MD043.** Already
  exists, but it is configured per folder and demands the whole heading
  list, not per type with other headings free.
- **A template for the whole file,** frontmatter included. doclife would
  have to merge it with the fields it writes, and the settings already
  say what those are.
- **A template language,** with conditions and prompts. Tools such as
  Hygen do that, fed by `doclife next-id` (ADR-008).
- **Comparing the H1's text with the file name's title part.** ADR-005
  turned this down for names: retitling would force a rename.

## Consequences

- DL503 stops running for numbered types without a `body` table, a
  breaking change the changelog marks; a repo keeps today's check with
  `title = "ADR-NNN*"` (ADR-008, ADR-002).
- A repo whose numbered documents have plain titles writes `title = "*"`
  and drops DL503 from `per-file-ignores`, and still has wrong ids
  caught.
- `doclife rule` explains DL509, and DL503's explanation changes.
- The `body` table has `title`, `sections`, `sections-in-order`,
  `last-section` and `template`; more are added only as they pass ADR-008's scope test.
- `doclife rule` explains DL512 and DL513. A repo that used MD043 for a
  folder of one type can move the list to the type and keep markdownlint
  for style.
- DL503 and DL509 no longer misfire on a `# ` line in a code block
  before the H1.

## Revisions

- 2026-12-04: written.
- 2026-12-04: Provisional; the build starts.
- 2026-12-04: accepted.
- 2026-12-07: reopened for #31: required sections, their order and a last section; headings in fenced code blocks don't count (#59).
- 2026-12-08: accepted again.
- 2026-12-11: reopened to Provisional for #30: `template`, and how `new` fills in a `title`.
- 2026-12-11: accepted again.
