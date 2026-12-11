---
type: adr
project: doclife
tags: [lifecycle, review, statuses, supersession, settings]
date_created: 2026-12-04
date_modified: 2026-12-11
status: Accepted
---

# ADR-010: A Document's Lifecycle State

## Status
Accepted (2026-12-11)

## Context

ADR-008 says doclife manages a document's lifecycle, from its birth to
its end, and carries out what people decide rather than deciding
itself. It leaves open how doclife knows where a document is in its
life, and what it does at each stage.

Today a type is reviewed or not, whatever the status of each document.
`review-due` lists a superseded ADR, a rejected proposal or a withdrawn
policy as due, just like a live one, so a repo either reviews documents
nobody uses or turns review off for the whole type. A draft is due from
the day it's written.

Repos end documents in many ways, and each wants something different
done:

- **Rejected:** never in force. Keep it as a record, never review it.
- **Superseded:** replaced. Send readers to the replacement, stop
  reviewing it.
- **Deprecated:** still in force while people move off it. Keep reviewing
  it, perhaps less often.
- **Retired or withdrawn:** no longer in force, nothing replaces it.
  Stop reviewing it.
- **Expired:** an exception or waiver that ends on a date. Warn before
  the date, and flag it once the date has passed.
- **Archived:** moved out of the docs. Already covered by `exclude`.
- **Deleted:** gone. Its number shouldn't be given to a new document.

Each repo names these differently, and has its own set. ADR-001 and
ADR-006 already leave status vocabulary to the repo: no rule names a
status.

Starting reviews on a repo with many documents is its own problem. Every
older document becomes due at once. Going through them takes weeks,
and `check` fails on all of them until someone works through them.

Two kinds of date are easily confused. A review checks that a document is
**accurate**: a rolling clock, and a stale document is still in force.
An expiry date ends a document's **validity**: a fixed date, after which
it's no longer in force.

## Decision

- **The repo decides, per status, whether a document is reviewed.**
  A type's `review` is the default, and its `status` table overrides it
  for a status:

  ```toml
  [types.policy]
  review = true
  review-after-days = 180
  statuses = ["Draft", "Active", "Deprecated", "Retired"]

  [types.policy.status.Draft]
  review = false

  [types.policy.status.Retired]
  review = false
  ```

  doclife builds in no status. "Deprecated" is reviewed here because the
  repo didn't switch it off, not because doclife knows what it means.
- **Only two layers: type and status.** The status overrides the type.
  The table is `status`, singular, beside the `statuses` list it
  refines: `[types.runbook.status.Draft]` reads as "a runbook's status
  Draft", which the README's examples bear out (#49).
  Place and repo layers are left out: a type mostly lives in one folder,
  so a place layer says the same as the type, and a repo-wide switch
  hides which documents are reviewed. Either can be added if a repo needs
  one.
- **A status key names a `statuses` entry exactly,** such as
  `[types.adr.status."Superseded by ADR-NNN*"]`. A document's status
  belongs to the entry it matches whole, or, when it matches several,
  to the one with the most fixed text (ADR-006, #53). A key that names
  no entry is a settings error, so a typo can't switch review back on
  unnoticed. Each status table sets `review`, for now: it's the table's
  only key, and an empty table says nothing.
- **A type can set its own review period.** `review-after-days` on a
  type overrides the repo's, so policies can be yearly and runbooks
  quarterly. Any type with a reviewed status needs a period, its own or
  the repo's, of at least one day.
- **One answer to "is this document reviewed?"** One function works it
  out from the type and the status: yes, no, or can't tell. Every
  command asks it: `check` (whether `last_reviewed` is required),
  `review-due`, `stamp`, `backfill`, `new`, `review` and `list`.
  - A document with no status, or a type with no `statuses`, takes the
    type's `review`.
  - A status that matches no entry can't be told. Nothing is required of
    the document, it isn't listed as due, and becoming reviewable doesn't
    fire. DL504 is the one report: guessing would add a second report of
    the same mistake, or hide it.
- **`list` shows the answer,** so a tool needn't work it out again
  (ADR-007): each entry gains `status`, as written, and `reviewed`,
  `true`, `false` or `null` when doclife can't tell. Text adds them as
  two more columns, with `yes`, `no` or `-`.
- **Becoming reviewable is a review.** Moving a document into a status
  the repo reviews is someone vouching for it, as approving a policy
  is its review. So when a commit moves a document from a status that
  isn't reviewed to one that is, or creates it already reviewable,
  `stamp` sets `last_reviewed` to today, and `new` does the same.
  - It fires only on a change to the document. A change to
    `doclife.toml` that makes a type reviewable is a change to the
    settings: nobody vouched for those documents, so `backfill` gives
    them `never`.
  - An edit to a document that's already reviewed isn't a review, nor
    is a move between two reviewed statuses, such as Active to
    Deprecated.
  - When the old status names no entry in the settings any more, such
    as after a status is renamed, doclife can't tell, and does nothing.
  - When the same change sets `last_reviewed` itself, the person's value
    stays.
  - `stamp` compares the document with its text at HEAD. A new file
    gets `last_reviewed` only when it has none.
  - With `modified-on = "body"`, a status change still sets
    `last_reviewed`, although it leaves `date_modified` alone: a status
    lives in the frontmatter, and a review isn't a change to the body.

  doclife doesn't approve anything. It records the result of a status a
  person set: no sign-off, no reviewer, no allowed transitions.
- **Reviews start gradually on an existing repo,** with commands, not
  settings:
  1. Set `review` on a type, with its statuses as the repo wants.
  2. `doclife backfill` writes `last_reviewed: never` on each document
     that's reviewed and has no `last_reviewed`.
  3. `doclife review-due PATH...` shows the backlog one folder at a time.
  4. `doclife review PATH...` records a review once a person has checked
     the documents: it sets `last_reviewed` to today and prints each one.
     It refuses a document that isn't reviewed, rather than writing a
     date nothing reads.
- **A document is ended by replacing it, or by a status a person sets.**
  `doclife new TYPE TITLE --supersedes ID` writes the new document,
  and sets the old one's status to the type's status entry that names
  an id, such as `Superseded by ADR-012`. It refuses, and writes
  nothing, when:
  - the old document doesn't exist, or is of another type;
  - the type has no status entry that names an id, or has several and
    `--supersedes-status` doesn't pick one;
  - the old document has no status to set, or its status already names
    a successor;
  - the new file's path exists.

  It doesn't write "Supersedes ADR-003" in the new document: `list` can
  work that out from the old document. It doesn't edit the index either
  (ADR-008).
  Any other end, such as Retired or Rejected, is a status a person sets
  by hand. Whether that status is reviewed comes from the settings, so
  no `retire` command is needed.
- **A cycle is DL514 `status-cycle`,** reported for each document in it,
  at its status, with the way round:
  `status leads back to this document: ADR-003 -> ADR-007 -> ADR-003`.
  A document that names itself is left to DL511.
- **Chains are followed, not flagged.** ADR-003 superseded by ADR-007,
  superseded in turn by ADR-012, is normal. Only a broken chain is
  reported: a missing id (DL505), or a cycle, such as two documents that
  each name the other. Whether a successor was itself rejected would
  need doclife to know what "rejected" means, so it isn't checked.
- **Expiry waits, and comes with "in force".** An expiry date needs a
  way to say which statuses are in force, so that a document past its
  date in such a status is an untrue record. That check gets reported,
  and a person sets Expired or renews the document. Both come together
  in a later issue. There's no rule such as "don't review expired
  documents": per-status `review` already covers it.

## Open questions

None.

## Alternatives considered

- **Hard-coding which statuses end a document,** such as Superseded,
  Rejected and Retired. Simple, but it's doclife's vocabulary, not the
  repo's, and it gets Deprecated wrong: still in force, still reviewed.
- **A per-type list of statuses that retire a document,** as ADR-008
  first said. It names one idea, "retired", and a repo still needs
  another setting for a status that's in force but not reviewed, such as
  Draft. Per-status `review` says what the repo actually wants to happen.
- **Review by place or for the whole repo,** as more layers. Places
  mostly repeat the type, and more layers make it harder to tell why a
  document is or isn't reviewed. Left out until a repo needs one.
- **A `retire` command.** Ending a document by hand is a status change
  a person can make in an editor; only supersession has values doclife
  can fill in (the successor's id). `new --supersedes` covers that.
- **Asking for `doclife review` after each activation.** Accurate, but
  two steps for one decision, and people forget the second. Setting the
  status already says what `review` would.
- **A rule that expired documents aren't reviewed.** It overlaps with
  per-status review and builds in a status. Expiry instead makes an
  in-force document past its date an untrue record.
- **Starting reviews with a made-up date,** such as today, on every
  existing document. `check` passes at once, but it hides the backlog
  behind a claim nobody made.

## Consequences

- [#49](https://github.com/ndomako10/doclife/issues/49) (0.3.0) adds
  per-status `review`, the per-type `review-after-days`, the one
  function that answers "is this document reviewed?", and `stamp`'s
  activation rule. It fixes `review-due` listing documents whose status
  isn't reviewed. `list` gains each document's status and whether it's
  reviewed (ADR-007).
- `backfill` ([#44](https://github.com/ndomako10/doclife/issues/44))
  waits on it, so it writes `never` only where a review is due.
- `review-due`'s json
  ([#32](https://github.com/ndomako10/doclife/issues/32)) gives each
  document a `reason`: `never` or `overdue` now, and `expired` once
  expiry is added.
- [#50](https://github.com/ndomako10/doclife/issues/50) adds
  `doclife review PATH...` and `review-due PATH...`.
- [#30](https://github.com/ndomako10/doclife/issues/30) gains
  `--supersedes`, and a check for a cycle of documents that name each
  other comes with it.
- Expiry with "in force"
  ([#51](https://github.com/ndomako10/doclife/issues/51)), and keeping a
  deleted document's number from being reused
  ([#52](https://github.com/ndomako10/doclife/issues/52)), wait until a
  repo needs them.
- Every command that writes a field gets its name from one place, so
  that letting a repo use its own field names
  ([#48](https://github.com/ndomako10/doclife/issues/48)) touches only
  the settings.
- `reviewed_by`, owners and approvers stay outside: a repo that wants
  them lists them in `required`.

## Revisions

- 2026-12-04: written, from ADR-008's open question on review and
  retirement.
- 2026-12-05: a status belongs to the entry it matches whole, the one
  with the most fixed text when several match (#53).
- 2026-12-05: Provisional, as #49 starts: a status that matches no
  entry can't be told, `list` gains `status` and `reviewed`, each
  status table sets `review`, and activation runs whatever
  `modified-on` says.
- 2026-12-05: the table stays `status`: the README's examples read
  clearly (#49).
- 2026-12-11: what `review` prints is settled in ADR-002 for #50: a line per document on stderr, as `stamp` reports, and no `--output-format`.
- 2026-12-11: for #30, `--supersedes-status` picks the entry, and a cycle
  is DL514.
- 2026-12-11: accepted.
