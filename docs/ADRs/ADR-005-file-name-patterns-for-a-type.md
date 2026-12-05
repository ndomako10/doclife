---
type: adr
project: doclife
tags: [settings, file-names, ids, rules]
date_created: 2026-12-02
date_modified: 2026-12-05
status: Provisional
---

# ADR-005: File-Name Patterns for a Type

## Status
Provisional

## Context

A type's `id` (ADR-001) covers only the start of a file name: a prefix and
a run of `N`, followed by `-` or the extension. Many repos name their files
in a fixed form beyond that
([#25](https://github.com/ndomako10/doclife/issues/25)):

- numbered documents with a title part: `ADR-001-retry-policy.md`, not
  `ADR-001-Retry Policy.md`;
- dated records: `2026-03-02-database-outage.md`;
- a fixed prefix and no id: `sop-replace-a-card.md`;
- a title part alone: `naming-conventions.md`.

None of these can be required today. ADR-001 is Accepted, so the form is
added here as a new optional key. Under ADR-002, a new key adds to the
settings rather than changing them, and needs no major version.

The id also turns up outside the file name
([#29](https://github.com/ndomako10/doclife/issues/29)):

- in a frontmatter field as well, such as `doc_id: KB-0012` in
  `KB-0012-printer-setup.md`, where the two can drift apart;
- in a folder's name rather than the file's, where each document of a
  type is a folder's `README.md`: `plans/014-new-network/README.md`, with
  the plan's number in a field such as `plan: 14`.

## Decision

- **A type sets `name`, a pattern for the whole file name less its
  extension.** It uses the same small language as `id`:
  - the type's `id` pattern, which must come first when the type has an
    `id`, and stands for the id;
  - `YYYY-MM-DD`, a real calendar date (`2026-02-30` fails);
  - `*`, the title part, only at the end;
  - anything else, matched as written.

  ```toml
  [types.adr]
  id = "ADR-NNN"
  name = "ADR-NNN-*"       # ADR-001-retry-policy.md

  [types.record]
  name = "YYYY-MM-DD-*"    # 2026-03-02-database-outage.md

  [types.sop]
  name = "sop-*"           # sop-replace-a-card.md

  [types.reference]
  name = "*"               # naming-conventions.md
  ```

- **The title part is a slug:** one or more words of `a-z` and `0-9`,
  joined by single hyphens, with no hyphen at either end. It is not
  compared with the document's H1. Retitling a document would otherwise
  force a rename, which breaks links and splits the file's history.
- **Without `*`, the name is fixed:** `name = "ADR-NNN"` allows
  `ADR-001.md` and nothing longer.
- **Checked when the settings load:** a `name` that doesn't start with the
  type's `id`, a `*` anywhere but the end, or an empty `name` is an error
  naming the key, as an unknown key is.
- **One new rule, DL507 `invalid-name`,** in the DL5xx group with the id
  checks. A file whose id is already wrong gets DL501 only, so one mistake
  isn't reported twice.
- **A type can take its id from its folder, with `id-in = "folder"`.**
  The default is `"file"`. The id is read from the name of the folder the
  document is in, by the same rule as a file name less its extension: the
  id first, then `-`, `.` or nothing. A document in no folder has no id. `name` then checks the folder's name, DL501
  reports a folder name with no id, and the type's `index` looks for the
  folder's name, since every entry would otherwise read `README.md`. Ids
  stay unique within the type (DL502), so a folder holds one document of
  the type; the other documents in it take another type.
- **`id-field` names a frontmatter field that holds the document's id,**
  and needs `id`. **DL510 `id-field-mismatch`**, at the field's line,
  reports a value that isn't the id.
  - Where the `id` pattern is a run of `N` alone, the id is a number, and
    the two are compared as numbers: `plan: 14` matches the folder
    `014-new-network`. Such a field often holds a number from elsewhere,
    such as an issue's, which isn't padded.
  - With a prefix, the value must be the whole id: `KB-12` isn't
    `KB-0012`.
  - A missing field is left to `required` (DL102), and a path with no
    valid id to DL501.

  ```toml
  [types.kb]
  id = "KB-NNNN"
  id-field = "doc_id"      # doc_id: KB-0012 in KB-0012-printer-setup.md

  [types.plan]
  id = "NNN"
  id-in = "folder"         # plans/014-new-network/README.md
  name = "NNN-*"           # checks the folder's name
  id-field = "plan"        # plan: 14
  ```

- **Both are checked when the settings load:** an `id-in` other than
  `"file"` or `"folder"`, or an `id-field` on a type with no `id`, is an
  error naming the key.

## Open questions

- **A length limit on the title part.** `doclife new`
  ([#30](https://github.com/ndomako10/doclife/issues/30)) will build file
  names from titles and needs one to cut long titles at a word. Settled
  with #30; adding an optional key then breaks nothing.
- **Whether a dated name's date must match a frontmatter field,** such as
  `date_created`. Settled by whether an adopting repo asks for it. Left
  out for now: a record's date is often the day of the event, not the
  day the file was written.

## Alternatives considered

- **Separate keys:** a date form of `id`, a `title-part` key and a
  `name-prefix` key. Each is simpler alone, but three keys interact, and
  a fixed prefix with no id needs a key of its own. One pattern reads as
  the file name it describes.
- **Regular expressions.** They can express any form, but a regex for a
  date or a slug is long and easy to get subtly wrong, and settings would
  stop reading like the names they describe. A form the small language
  can't express can be added as a new token later.
- **The title part as the slug of the H1.** Turned down: see the Decision.
  `doclife new` can still build the name from the title, since it only
  needs to produce a name the pattern accepts.
- **A required H1 prefix,** such as `# SOP: `, in the same change. It is
  a pattern for the title, not the file name, with its own key and rule.
  It is tracked in [#42](https://github.com/ndomako10/doclife/issues/42)
  and can reuse this pattern language.
- **A `name` pattern over the whole path,** such as `NNN-*/README`, for
  ids in folders. More to learn and to get right for one case, and `name`
  would then mean two things.
- **Reading the id from the folder whenever the file name has none.**
  Implicit, and a file name missing its id by mistake would quietly take
  the folder's.
- **Comparing an `id-field` as numbers for every pattern.** It would let
  `doc_id: 12` pass for `KB-0012`. Only a pattern with no prefix is a
  plain number.

## Consequences

- A repo can check its file-name conventions with doclife instead of its
  own script.
- The pattern language is now shared by `id` and `name`, so a new token
  affects both. Each new token is a minor version.
- Types with only a `name` join the numbered types' checks (DL5xx), but
  checking one document doesn't need the rest of its type.

## Revisions

- 2026-12-02: written; one `name` pattern, the title part as a slug in
  form only, and the H1 prefix in its own issue.
- 2026-12-02: Provisional; `name` and DL507 are built (#25).
- 2026-12-05: a type's id can come from its folder (`id-in`), and a field
  can be required to hold it (`id-field`, DL510) (#29).
