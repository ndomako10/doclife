---
type: adr
project: doclife
tags: [purpose, scope, behaviour, rules, settings]
date: 2026-12-03
date_created: 2026-12-03
date_modified: 2026-12-04
status: Accepted
---

# ADR-008: What doclife Is For, and How It Behaves

## Status
Accepted (2026-12-04)

## Context

doclife's decisions so far are about mechanics: where its settings live
(ADR-001), how it behaves on the command line (ADR-002), and what it
tells other tools (ADR-007). None says what it is for, so each new
request is decided on its own
([#46](https://github.com/ndomako10/doclife/issues/46)).

Two open requests show the cost. A check that a type's H1 starts with a
fixed prefix ([#42](https://github.com/ndomako10/doclife/issues/42)) and
one that a type has required sections
([#31](https://github.com/ndomako10/doclife/issues/31)) would both have
doclife read the body of every document of a type. ADR-001 already put
required sections outside doclife, as rules about one repo's content, so
the decisions disagree.

The one check that reads a body today, DL503, shows the cost of an
assumption built in. It requires a numbered type's H1 to start with the
file's id. A repo whose numbered documents have plain titles, such as
`KB-0012-docker-basics.md` titled `# Docker Basics`, gets DL503 on every
one and has to switch it off for the folder. A built-in opinion about
how people title documents became noise.

A failure goes the other way in
[#45](https://github.com/ndomako10/doclife/issues/45): a document with no
frontmatter drops out of the id, index and H1 checks, so with DL101
switched off it passes everything.

## Decision

- **doclife answers one question: can I trust this document?** Is it
  current, has anyone checked it lately, is it what it says it is, and is
  it where it belongs? Documentation goes stale silently: a stale runbook
  looks as authoritative as a current one until someone follows it.
  doclife makes that fail as loudly as a broken test. Every rule traces
  back to metadata that is missing or untrue: a `date_modified` git
  contradicts, a `last_reviewed` long past, a `status` naming an id that
  doesn't exist, two documents with one id, a type in the wrong folder.
  Whether a document is well written or well formatted is not doclife's
  question.
- **The scope test.** A rule or setting belongs in doclife when it checks
  whether a document's claims about itself are true, and it needs what
  only doclife knows: the document's type, id, place, label or history.
  A check a general Markdown tool can make without that knowledge belongs
  to that tool: heading levels and style to markdownlint, links to a link
  checker such as lychee, prose to Vale.
- **Fix what's mechanical; ask only what needs a human.** What a machine
  can know, doclife sets: `stamp` writes `date_modified`, a backfill
  fills dates from git
  ([#44](https://github.com/ndomako10/doclife/issues/44)), and a new
  document starts with correct frontmatter
  ([#30](https://github.com/ndomako10/doclife/issues/30)). Diagnostics are
  for judgement: whether a document is still accurate, which type it is,
  which document a status should name. A diagnostic with a mechanical fix
  is a sign the fix belongs in a command.
- **Never cry wolf.** A false report costs more than a missed one: once
  people switch rules off by habit, the tool stops working. Where doclife
  can't know, it skips the check and says how many it skipped, as DL304
  does in a shallow clone (ADR-002). A check that can run still runs: a
  document without frontmatter keeps the type its place supplies, as
  ADR-001 says and `doclife list` already gives it (ADR-007), so it stays
  in the checks that need only its path, file name and type (#45): its
  place (DL201), its id and file name (DL501, DL507), a duplicate id
  (DL502), its H1 where its type has a `title` (DL503, DL509; ADR-009)
  and its index (DL506). Its id also counts as
  taken when the next free one is chosen. Checks on fields it doesn't
  have, such as dates, labels and statuses, stay quiet behind DL101:
  adding frontmatter is the one fix for all of them, so reporting each
  would be noise. A document's type is worked out once, its own or its
  place's, and every command reads that.
- **The repo's conventions, not doclife's.** The repo says what its types
  are, where they live, how they're numbered, what statuses mean and how
  they're titled. doclife enforces what the repo wrote. Its own opinions
  are limited to what it is: the fixed fields, and that dates and reviews
  must be true (ADR-001).
- **It reads frontmatter, file names, git and its settings. It reads a
  body only where a type asks.** Checks on a document's body are declared
  in the type, in a `body` table; a type without one is never read past
  its frontmatter. DL503 moves there: it checks a type's H1 only when
  the type declares one, so a numbered type without a `body` table is no
  longer checked. Before 1.0 that change of default is allowed, as a
  breaking change the changelog marks (ADR-002). The keys the table
  holds are decided where they're needed, starting with the H1 (#42,
  ADR-009),
  and each passes the scope test. Treating the body as opaque text, as
  `modified-on = "body"` does, isn't reading it. Reading another file a
  type names, such as its `index`, is the same kind of opt-in.
- **It writes only the fields it owns,** the date fields, and never edits
  a body. A new document is written from what its type declares (#30).
- **Settings describe documents, not rules.** A key says what a document
  is or has, such as "its H1 holds its id"; the rules follow from it. No
  key names a rule code, so a rule can be renumbered or split without
  breaking a repo's settings. Switching rules off (`ignore`,
  `per-file-ignores`) is the exception, and the only place codes appear.
- **It sits beside other tools, not over them.** It behaves as ADR-002
  says: meaningful exit codes, output CI and editors read, quiet when all
  is well, fast enough for every commit, offline, and no state but git
  and the files. Other tools take what doclife knows from `doclife list`
  (ADR-007), rather than doclife hosting their rules. No code runs from
  `doclife.toml`.
- **Adopting it is gradual; leaving it is free.** A repo can start with
  one folder and switch rules on over time, and documents written before
  doclife get their dates from git (#44). doclife writes only plain
  frontmatter, so a repo that stops using it loses nothing.
- **Decay is visible, not only errors.** The checks catch untrue
  metadata at commit time; `review-due` catches documents nobody has
  looked at, which pass every check. It is core, not an extra.

## Open questions

None.

## Alternatives considered

- **No body checks at all.** DL503 and the H1 checks would go, with #31
  and #42 left to other tools fed by `doclife list`. The smallest core,
  but some claims a document makes are in its body, such as the id in
  its title, and only doclife can check those.
- **Plugins:** a type names a Python module that checks its body. Fully
  open-ended, but it runs code named in `doclife.toml`, makes a plugin
  interface part of the public one before 1.0, and is more than the
  requests so far need. A `body` table can gain such a key later without
  breaking anything.
- **A general documentation linter,** checking style, links and prose
  too. Those tools exist and do it better, and each overlap is two tools
  disagreeing about one file.
- **Built-in checks on by default,** as DL503 was before ADR-009. Convenient where
  the convention matches, noise where it doesn't, which is the failure
  "never cry wolf" rules out.
- **Keeping DL503's default until 1.0,** with a type that has no `body`
  table checked as today. No repo's results change on upgrade, but the
  built-in assumption stays for every release before 1.0, and changing
  it at 1.0 is the same break, only later and with more repos using it.

## Consequences

- New requests are measured against the purpose and the scope test
  before they're designed, and an ADR for one says how it passes.
- DL503 stops running for a numbered type without a `body` table. A
  repo that wants its H1s checked adds one (#42); the release notes say
  how.
- #45 is fixed as a case of "a check that can run still runs".
- The README opens with the purpose.
- Three questions this ADR raised are left to issues, each measured
  against the scope test when it's designed:
  - **Required sections**
    ([#31](https://github.com/ndomako10/doclife/issues/31)). ADR-001 left
    them to each repo, but a type-aware version may pass as a `body` key,
    depending on who needs it and whether markdownlint can do it per
    folder.
  - **Rules switched off are invisible**
    ([#47](https://github.com/ndomako10/doclife/issues/47)). A run that
    ignores rules for many files looks the same as a clean one. A summary
    of what's switched off would keep "keep decay visible" true of
    doclife's own settings.
  - **Fixed field names and adoption**
    ([#48](https://github.com/ndomako10/doclife/issues/48)). A repo that
    already writes `created:` and `updated:` must rename them before
    doclife can check it. The fixed names stay until repos adopting
    doclife show it's a problem.
  If one changes a principle here, it reopens this ADR.

## Revisions

- 2026-12-03: written.
- 2026-12-03: DL503 stops running by default, as a breaking change
  before 1.0 (ADR-002); keeping it until 1.0 is turned down.
- 2026-12-04: for #45, which checks run without frontmatter, and the
  type worked out once for every command.
- 2026-12-04: Provisional; #45 is the first build under it.
- 2026-12-04: the H1 checks in the `body` table are ADR-009's (#42).
- 2026-12-04: open questions moved to #31, #47 and #48; accepted.
