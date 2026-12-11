---
type: adr
project: doclife
tags: [purpose, scope, behaviour, rules, settings]
date_created: 2026-12-03
date_modified: 2026-12-11
status: Accepted
---

# ADR-008: What doclife Is For, and How It Behaves

## Status
Accepted (2026-12-11)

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

The one check that read a body, DL503, showed the cost of an assumption
built in. It required a numbered type's H1 to start with the file's id.
A repo whose numbered documents have plain titles, such as
`KB-0012-docker-basics.md` titled `# Docker Basics`, got DL503 on every
one and had to switch it off for the folder. A built-in opinion about
how people title documents became noise.

A failure goes the other way in
[#45](https://github.com/ndomako10/doclife/issues/45): a document with no
frontmatter dropped out of the id, index and H1 checks, so with DL101
switched off it passed everything.

The name says what the tool was meant to be: a manager of a document's
life. A first version of this ADR stated the purpose as trust alone,
"can I trust this document?". That is a question asked when a document
is read, and as a scope test it favoured checking and left out the two
ends of a document's life: starting a document in its type's shape
([#30](https://github.com/ndomako10/doclife/issues/30)) and retiring
one, which nothing covers yet. It also said doclife writes only the date
fields, which kept it from carrying out decisions people had already
made. A tool that only reports adds work, and gets switched off as
surely as one that reports too much.

The tools around doclife set the edges. Content is covered well:
markdownlint for structure and style, Vale for prose, lychee for links.
Lifecycle tools exist for ADRs alone (adr-tools, log4brains), each with
its own numbering. Document management systems (Confluence, SharePoint,
Backstage) manage a lifecycle, but outside git, with workflows, people
and servers. What's missing is a lifecycle for any type of document,
kept in git and enforced in CI.

## Decision

- **doclife manages a document's lifecycle — created, changed, reviewed,
  retired — from its frontmatter and git history, so anyone reading it
  can trust what it says about itself.** The lifecycle is what it
  manages; "can I trust this document?" is the question that makes it
  matter. Is it current, has anyone checked it lately, is it what it
  says it is, is it where it belongs, and is it still in force?
  Documentation goes stale silently: a stale runbook looks as
  authoritative as a current one until someone follows it. doclife makes
  that fail as loudly as a broken test, and does the work of keeping the
  record true, so keeping it costs people nothing.
- **Its domain is the document's record:** what a document says about
  itself, not its content and not the process or people around it.
  - **Identity:** its type, id, file name and place, and its H1, the
    title readers see.
  - **Time:** when it was created, last changed and last reviewed.
  - **State:** its status, whether that status is reviewed, and the
    documents its status names (ADR-010).
  - **Membership:** the type's index that lists it.
- **The scope test places each request in one of three rings.**
  - **Core: done fully, with checks and commands.** Anything about the
    record that needs what only doclife knows: the document's type, id,
    place, label or history.
  - **Edge: opt-in, declared in the type's `body` table, structure
    only.** Where the record appears in the body: the H1's form
    (ADR-009), required headings (#31), and the starting body of a new
    document, copied from a template (#30). A type without a `body` table
    is never read past its frontmatter. Placeholders in a template are
    limited to values from the record, such as its id, title and today's
    date: a substitution, not a template language. Treating the body as
    opaque text, as `modified-on = "body"` does, isn't reading it, and
    reading another file a type names, such as its `index`, is the same
    kind of opt-in.
  - **Outside: left to other tools, which take what doclife knows from
    its output.** Prose, style and links (Vale, markdownlint, lychee);
    rich templating (Hygen or Plop, fed by `doclife next-id`); workflows,
    approvals and allowed status transitions; people, owners and
    notifications; publishing and rendering. `doclife list` (ADR-007)
    and `review-due`'s formats
    ([#32](https://github.com/ndomako10/doclife/issues/32)) are how they
    get it: a scheduled job turns `review-due` into an issue, and doclife
    never opens one itself.
- **It never decides; it carries out what's decided.** doclife writes
  the record, in the forms its settings declare, when a value is known
  from git or the settings, or when a person gives the decision on the
  command line. It never rewrites prose, and never moves a file, which
  would break links it doesn't own. Each stage has a command:
  - **Birth:** `new` writes the id, file name, folder, frontmatter, H1
    and template body (#30).
  - **Adoption:** `backfill` gives older documents their dates from git
    ([#44](https://github.com/ndomako10/doclife/issues/44)).
  - **Change:** `stamp` sets `date_modified` on commit
    ([#43](https://github.com/ndomako10/doclife/issues/43)).
  - **Membership:** `check --fix` adds the entry an index is missing,
    the line DL506 names, after a marker the repo puts in the index
    ([#57](https://github.com/ndomako10/doclife/issues/57)). The entry
    is a fact doclife already checks, not prose: an index file is the
    repo's own text, so doclife writes into it only below the marker,
    which is the repo's say-so, adds lines without changing any, and
    writes no description. A generated index, or one doclife keeps in
    order, stays out: arranging an index is a person's call.
  - **Review:** `review` sets `last_reviewed` once a person has checked
    a document, and `stamp` sets it when a person moves a document into
    a status the repo reviews.
  - **End:** `new --supersedes` replaces a document and sets the old
    one's status to name the new one. Any other end is a status a person
    sets, and the repo's settings say whether it's still reviewed.

  How each stage works is in ADR-010.

  Diagnostics are for judgement: whether a document is still accurate,
  which type it is, which document replaces it. A diagnostic with a
  mechanical fix is a sign the fix belongs in a command.
- **Hard limits.** doclife works offline, depends only on Python's
  standard library, keeps no state but git and the files, and runs no
  code named in `doclife.toml` (ADR-002). A request that breaks one is
  outside, whatever ring it would otherwise be in.
- **Never cry wolf.** A false report costs more than a missed one: once
  people switch rules off by habit, the tool stops working. Where doclife
  can't know, it skips the check and says how many it skipped, as DL304
  does in a shallow clone (ADR-002). A check that can run still runs: a
  document without frontmatter keeps the type its place supplies, as
  ADR-001 says and `doclife list` already gives it (ADR-007), so it stays
  in the checks that need only its path, file name and type (#45): its
  place (DL201), its id and file name (DL501, DL507), a duplicate id
  (DL502), its H1 where its type has a `title` (DL503, DL509; ADR-009)
  and its index (DL506). Its id also counts as taken when the next free
  one is chosen. Checks on fields it doesn't have, such as dates, labels
  and statuses, stay quiet behind DL101: adding frontmatter is the one
  fix for all of them, so reporting each would be noise. A document's
  type is worked out once, its own or its place's, and every command
  reads that.
- **The repo's conventions, not doclife's.** The repo says what its types
  are, where they live, how they're numbered and titled, what statuses
  mean and which of them are reviewed. doclife enforces what the
  repo wrote. Its own opinions are limited to what it is: the fixed
  fields, and that dates and reviews must be true (ADR-001). No check on
  a body runs by default: DL503 checks a type's H1 only when the type
  declares a `title` (#42, ADR-009), a breaking change before 1.0
  (ADR-002).
- **Settings describe documents, not rules.** A key says what a document
  is or has, such as "its H1 holds its id"; the rules follow from it. No
  key names a rule code, so a rule can be renumbered or split without
  breaking a repo's settings. Switching rules off (`ignore`,
  `per-file-ignores`) is the exception, and the only place codes appear.
- **Adopting it is gradual; leaving it is free.** A repo can start with
  one folder and switch rules on over time, and documents written before
  doclife get their dates from git (#44). doclife writes only plain
  frontmatter, so a repo that stops using it loses nothing.
- **Decay is visible, not only errors.** The checks catch an untrue
  record at commit time; `review-due` catches documents nobody has
  looked at, which pass every check. It is core, not an extra.

## Open questions

None. How a document's state is kept, the question this ADR left open
while it was reopened, is ADR-010's.

## Alternatives considered

- **Trust alone as the purpose,** "can I trust this document?", as this
  ADR first said. A sharp limit against becoming a prose linter, but a
  reading-time question: it left starting and retiring documents outside
  a tool named for their whole life. The limit stays, as the scope test's
  "only doclife knows".
- **Writing only the date fields,** as this ADR first said. Safe, but it
  left people to do by hand what doclife already knew how to do, such as
  recording a review or a supersession. In git every write is a diff a
  person reviews and can undo; what makes a write risky is touching
  prose or deciding for someone, and both stay ruled out.
- **Generating whole indexes,** or rewriting the list below the marker
  in order. A tidy index, but it takes the file's arrangement and any
  text a person wrote beside an entry out of their hands; adding the
  missing line is all a failing DL506 needs.
- **A document management system:** workflows, allowed transitions,
  owners and notifications. It would duplicate tools built for that, need
  state and a network, and report false problems whenever a repo
  legitimately reopens a decision.
- **Moving retired documents to an archive folder.** Tidy, but moving a
  file breaks links in prose doclife doesn't own. A repo that wants an
  archive declares it as a place, the place checks report a document in
  the wrong one, and a person moves it.
- **No body checks at all.** DL503 and the H1 checks would go, with #31
  and #42 left to other tools fed by `doclife list`. The smallest core,
  but some claims a document makes are in its body, such as the id in
  its title, and only doclife can check those.
- **Plugins:** a type names a Python module that checks its body. Fully
  open-ended, but it runs code named in `doclife.toml`, makes a plugin
  interface part of the public one before 1.0, and is more than the
  requests so far need.
- **A general documentation linter,** checking style, links and prose
  too. Those tools exist and do it better, and each overlap is two tools
  disagreeing about one file.
- **Built-in checks on by default,** as DL503 was before ADR-009.
  Convenient where the convention matches, noise where it doesn't, which
  is the failure "never cry wolf" rules out.
- **Keeping DL503's default until 1.0,** with a type that has no `body`
  table checked as before. No repo's results change on upgrade, but the
  built-in assumption stays for every release before 1.0, and changing
  it at 1.0 is the same break, only later and with more repos using it.

## Consequences

- New requests are placed in a ring before they're designed, and an ADR
  for one says why it belongs there.
- DL503 stopped running for a numbered type without a `body` table. A
  repo that wants its H1s checked adds one (#42); the release notes say
  how.
- #45 is fixed as a case of "a check that can run still runs".
- The README opens with the purpose, the lifecycle and the trust it
  gives.
- #30 gets its template body back, as a key in the type's `body` table,
  with placeholders limited to the record.
- ADR-010 settles a document's lifecycle state: which statuses are
  reviewed, recording reviews, supersession, and expiry later.
- `check --fix` writes index entries; it is the one write `check`
  makes, and only where a repo has put the marker (#57).
- Three questions this ADR raised first are left to issues, each placed
  in a ring when it's designed: required sections (#31, edge),
  switched-off rules made visible
  ([#47](https://github.com/ndomako10/doclife/issues/47), core), and
  fixed field names getting in the way of adoption
  ([#48](https://github.com/ndomako10/doclife/issues/48), core). If one
  changes a principle here, it reopens this ADR.

## Revisions

- 2026-12-03: written.
- 2026-12-03: DL503 stops running by default, as a breaking change
  before 1.0 (ADR-002); keeping it until 1.0 is turned down.
- 2026-12-04: for #45, which checks run without frontmatter, and the
  type worked out once for every command.
- 2026-12-04: Provisional; #45 is the first build under it.
- 2026-12-04: the H1 checks in the `body` table are ADR-009's (#42).
- 2026-12-04: open questions moved to #31, #47 and #48; accepted.
- 2026-12-04: reopened: the purpose is the lifecycle, with trust as what
  it gives; the scope test covers each stage, and the end of life is an
  open question.
- 2026-12-04: the record as the domain, the scope test's three rings,
  "never decides; carries out what's decided" in place of writing only
  the date fields, a command per stage, and the hard limits.
- 2026-12-04: the lifecycle state moves to ADR-010: per-status review
  replaces a way to say which statuses retire a document, and
  `new --supersedes` replaces a `retire` command; the open question
  closes.
- 2026-12-04: accepted again.
- 2026-12-08: reopened for #57: `check --fix` adds missing index entries below a marker, as the membership stage.
- 2026-12-11: accepted again.
