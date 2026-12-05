---
type: adr
project: doclife
tags: [settings, ids, references, statuses, rules]
date_created: 2026-12-02
date_modified: 2026-12-05
status: Provisional
---

# ADR-006: References Between Documents by Id

## Status
Provisional

## Context

A numbered type's ids identify its documents (ADR-001): each file name
starts with one (DL501), and no two documents of a type share one (DL502).
Documents also point at each other by id. Today there is one kind of
reference: an id inside a document's `status`. DL505 checks that each id
found there belongs to a document of the same type.

Nothing says when a reference is required
([#39](https://github.com/ndomako10/doclife/issues/39)). `statuses` lists
what a `status` may start with, so `status: Superseded by a later one`
passes. It starts with `Superseded by`, and DL505 finds no id to check.
A dry run against an adopting repo's own checker found this case.

The vocabulary is the repo's, not doclife's. "Superseded by" is one
repo's ADR wording; another writes "Replaced by RFC-NNNN" or "Duplicate
of INC-NNNN". ADR-001 settles that no rule names a type, and the same
holds for statuses: doclife supplies the checks, and the repo supplies
the words.

The gap is one case of a wider idea, references between documents. Its
layers are:

1. where references can appear: which frontmatter fields hold ids;
2. when a reference is required: a form that must name an id;
3. which type a reference points to: within its own type, or across types;
4. relationships both ways: if ADR-003 is "Superseded by ADR-007", ADR-007
   says "Supersedes ADR-003".

ADR-001 is Accepted, so this design adds to its settings here. Under
ADR-002, it adds rather than changes, and needs no major version.

## Decision

- **References are ids of the type's own pattern, in frontmatter the repo
  names.** doclife reads frontmatter only (ADR-001), so a link in a
  document's body is not a reference. A reference resolves within its own
  type, as DL505 does today.
- **A status entry matches a status whole, in ADR-005's pattern
  language** ([#53](https://github.com/ndomako10/doclife/issues/53)),
  as a type's `name` and `title` do: text as written, `*` at the end for
  any text, and `YYYY-MM-DD` for a real date. An entry without `*`
  allows nothing after it, so `"Active"` doesn't pass `Activated`.
- **A status that matches more than one entry belongs to the one with
  the most fixed text,** the text other than `*`: `"Superseded by
  ADR-NNN*"` over `"Superseded*"`. Only entries ending in `*` can
  overlap, and the order of `statuses` never matters. Nothing reads
  which entry a status belongs to until settings per status
  ([#49](https://github.com/ndomako10/doclife/issues/49), ADR-010).
- **A status entry can require an id, by containing the type's `id`
  pattern.** The pattern stands for one id:

  ```toml
  [types.adr]
  id = "ADR-NNN"
  statuses = ["Proposed", "Accepted", "Rejected", "Superseded by ADR-NNN*"]
  ```

  - `Superseded by ADR-007` passes, and so does `Superseded by ADR-007
    and ADR-009`, through the `*`. DL505 still checks every id the
    status names.
  - `Superseded by a later one` and `Superseded by ADR-7` fail.
  - The placeholder is the type's own `id` value, written exactly, so a
    type without an `id` has none, and "NNN" inside a word is just text.
  - An entry may hold the placeholder once; a second is an error naming
    the key when the settings load.
- **A missing required reference is DL508 `missing-reference`,** at the
  status's line, beside DL505 `unknown-reference`. A status that starts
  with the text before the placeholder but has no id there gets DL508:

  ```
  status 'Superseded by a later one' should name an id: Superseded by ADR-NNN
  ```

  A status that matches no entry's fixed text is still DL504
  `unknown-status`. Each status gets one of the two, never both.
- **Matching whole is a breaking change before 1.0** (ADR-002). Until
  #53, an entry matched the start of a status, so every entry allowed
  any text after it. A repo whose statuses carry more, such as
  `Accepted (2026-12-04)`, adds `*` to that entry, or gets DL504; the
  changelog says so.
- **Built now: the status form (layer 2), under #39.** Layer 1 is
  designed below, under Open questions, and is built when a repo has a
  reference field other than `status`.

## Open questions

- **Which fields hold references (layer 1).** The likely form is a
  `references` key on a type, listing its reference fields, with a
  default of `["status"]` so today's DL505 is unchanged:
  `references = ["status", "supersedes"]`. Every id of the type's
  pattern found in those fields must resolve (DL505). It is built when an
  adopting repo has a field such as `supersedes` or `related`; none does
  today.
- **References across types (layer 3).** An incident record citing an
  ADR needs the id pattern to say which type it points to, and two types
  may share a pattern today. Settled when a repo cites across types, by
  choosing how a shared pattern resolves: refused when the settings load,
  or resolved against every type with that pattern.
- **Relationships both ways (layer 4).** It needs the repo to declare
  pairs of forms that are each other's inverse, such as "Superseded by"
  and "Supersedes". Settled only if a repo asks for it; it is the most
  costly layer, and the one most likely to turn doclife into a document
  graph.

## Alternatives considered

- **doclife knows which statuses need an id,** such as any status that
  starts "Superseded by" or ends in " by". Turned down: it builds one
  repo's ADR wording into the tool, which ADR-001's "no rule names a
  type" rules out.
- **A separate key,** such as `statuses-naming-an-id = ["Superseded by"]`.
  More explicit, but a second list that must agree with `statuses`, and
  it doesn't read like the status it describes. The placeholder uses the
  same pattern language as `id` and `name` (ADR-005), written where the
  form applies.
- **Matching the start of the status,** as before #53. Text after an
  entry needs no `*`, and no repo's results change. Turned down: every
  entry silently allows more text, and one status can match two entries,
  `"Superseded"` and `"Superseded by ADR-NNN"`, so settings per status
  would need an order or a tie-break users must learn.
- **The first matching entry in `statuses` order wins,** or an error when
  two entries can overlap. The first makes reordering the list change
  which documents are reviewed; the second can't be decided from the
  settings alone, and a repo may want `"Superseded*"` beside a more
  specific entry.
- **Reporting a missing id as DL504,** since such a status has none of
  the allowed forms. It needs no new code, but "unknown status" sends the
  reader to the list of statuses, when the fix is to name a document.
  DL508 groups the missing reference with the unresolved one (DL505),
  where layer 1 adds more cases.
- **Reporting it as DL505.** Turned down: DL505 means the id named
  doesn't exist, which is a different fault with a different fix.
  Separate codes can be switched off separately.
- **Reporting a document that names itself,** such as ADR-007
  "Superseded by ADR-007", with the status form. It's one comparison in
  the same check, but beyond what #39 asks, and no adopting repo has hit
  it. Left until someone asks; it would be a new DL5xx reference rule.
- **Building every layer now.** Turned down: no adopting repo has a
  reference field other than `status`, cross-type citations or two-way
  relationships. Each layer adds to the settings, so it can wait for a
  user without breaking anyone.

## Consequences

- The pattern language is used in a fourth place, status entries, after
  `id`, `name` and `title`, with the same `*` and `YYYY-MM-DD`. A token
  added to it later must make sense in all four, or be limited to some.
- An adopting repo replacing its own checker gets this check by rewriting
  its "Superseded by" entry.
- The DL5xx group now covers references as well as ids and indexes:
  DL505 for one that doesn't resolve, DL508 for one that's missing.

## Revisions

- 2026-12-02: written; references by id as the frame, the status form
  built under #39, and DL508 for a missing reference.
- 2026-12-02: Provisional; the status form and DL508 are built (#39). A
  document naming itself moves from Open questions to Alternatives
  considered, left until someone asks.
- 2026-12-05: a status entry matches a status whole, with `*` at the end
  for any text and `YYYY-MM-DD` for a date, and the entry with the most
  fixed text wins an overlap (#53); a breaking change before 1.0.
