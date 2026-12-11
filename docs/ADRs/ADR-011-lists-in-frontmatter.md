---
type: adr
project: doclife
tags: [frontmatter, parser, lists, references, rules]
date_created: 2026-12-11
date_modified: 2026-12-11
status: Accepted
---

# ADR-011: Lists in Frontmatter

## Status
Accepted (2026-12-11)

## Context

doclife reads frontmatter as flat `key: value` lines, with no YAML parser,
since it takes only the standard library. ADR-001 turned down checking the
form of values doclife never uses, as that "would start a YAML parser by
the back door".

Reference fields (ADR-006, #55) now use values, and a document often names
more than one: `related: [ADR-003, ADR-007]`, or a block list of `- `
lines. Today the first reaches the checks as the text `[ADR-003, ADR-007]`
and is reported as naming no document, and the second reads as an empty
value with its items skipped
([#58](https://github.com/ndomako10/doclife/issues/58)).

## Decision

- **Lists of plain scalars are read, and nothing deeper.** Two forms:
  - **Flow:** `related: [ADR-003, ADR-007]`. Items are split on commas
    outside quotes, so `["a, b", c]` is two items; each is stripped of
    spaces and quotes, an empty item is dropped, and `[]` is an empty
    list. Every item has the key's line.
  - **Block:** a key with nothing after its colon, followed by `- item`
    lines, indented or not. Each item has its own line, and the list ends
    at the first line that isn't one. A key with no items after it is an
    empty value, as today.

  An item is the text after `- ` or between commas, never read as a map
  or a nested list. A `- note: x` line is an item, not a field named
  `- note`.
- **A field keeps its raw text beside its items.** `Field` gains `items`,
  each a `Field` with its own line, or `None` for a single value. `value`
  is still the text after the colon, so every reader of a single value is
  unchanged.
- **A field that takes one value but holds a list is DL105
  `list-value`,** at the field's line: `'status' is a list; it takes one
  value`. Those fields are `type`, `status`, the date fields and any in a
  type's `dates`, the label field, a type's `id-field`, and the fields a
  place fixes. The field is set aside where documents are parsed, so no
  other check reads it: a list `status` isn't also an unknown status, and
  a required field holding a list isn't also missing.
- **An empty list is missing,** as an empty value is: a required
  `related: []` is DL102.
- **A reference field checks each item,** with DL505 and DL511 at the
  item's line.
- **Other fields may hold lists freely;** doclife doesn't read them.
- **Writing a date field keeps a block list whole.** `stamp` and
  `backfill` place a new field after the last line of the one before it,
  and replacing a date field written as a list replaces its item lines
  too.

## Open questions

None.

## Alternatives considered

- **PyYAML, as an optional dependency.** Reads all of YAML, but doclife
  takes only the standard library, and results would differ with and
  without it installed.
- **A YAML subset with maps and nesting.** The parser by the back door
  ADR-001 warned of; no check needs more than a list of ids.
- **Splitting a flow list on every comma.** Shorter, but breaks a quoted
  item holding a comma, such as a title.
- **Reporting a list in a single-value field from each check.** Each
  check would need its own case, and a list `status` would also be an
  unknown status; setting the field aside once reports it once.

## Consequences

- Reference fields name several documents, each checked.
- `doclife rule` explains DL105.
- A repo that wrote a single value as `[x]` gets DL105 where it got a
  confusing message before.
- The parser still isn't YAML: nested maps, multi-line strings and
  anchors read as text, as before.

## Revisions

- 2026-12-11: written; Provisional, as the build starts with it.
- 2026-12-11: accepted.
