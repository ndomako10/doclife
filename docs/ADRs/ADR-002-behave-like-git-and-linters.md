---
type: adr
project: doclife
tags: [cli, diagnostics, exit-codes, rule-codes, output-format]
date_created: 2026-12-01
date_modified: 2026-12-11
status: Accepted
---

# ADR-002: Behave Like Git and Linters on the Command Line

## Status
Accepted (2026-12-11)

## Context

doclife runs where linters run: as a pre-commit hook, as a CI step, and by
hand in a terminal. The original checker printed `path: message` lines and
had its own flags (`--stamp`, `--review-due`, `--next-id`). That was enough
for one repo whose owner knew the tool. For a tool other repos adopt, every
convention it invents is one more thing a user has to learn, and one more
thing an editor, a CI system or a script can't parse
([#9](https://github.com/ndomako10/doclife/issues/9)).

The tools it sits beside have settled the same questions, mostly the same
way:

| Question | ruff | markdownlint-cli2 | lychee | git |
|---|---|---|---|---|
| Exit codes | 0 clean, 1 violations, 2 config, CLI or internal error | 0 no errors, 1 errors, 2 "a problem or failure" | 0 success, 1 runtime or config error, 2 link failures, 3 config file errors | |
| Rule identity | Code (`F401`); names accepted in preview | Code (`MD013`) and alias (`line-length`), either in config | | |
| Turning rules off | `select`, `ignore`, `per-file-ignores`; `# noqa: F401`, `# ruff: noqa` | Config per folder; `<!-- markdownlint-disable MD013 -->` | Excludes by URL pattern | |
| Output formats | full, concise, json, junit, github, gitlab, sarif and others | default, json, junit, sarif and others | compact, detailed, json, junit, markdown | |
| Which files | Skips gitignored files by default | Globs | Paths and URLs given | Tracked files |
| Settings | Nearest `ruff.toml`/`pyproject.toml` | A file per folder, merged | `lychee.toml` in the current folder, or `--config` | `.git` found by walking up |

Sources, read 2026-12-01:
[ruff linter](https://docs.astral.sh/ruff/linter/),
[ruff settings](https://docs.astral.sh/ruff/settings/),
[markdownlint-cli2](https://github.com/DavidAnson/markdownlint-cli2),
[markdownlint](https://github.com/DavidAnson/markdownlint),
[lychee](https://github.com/lycheeverse/lychee),
[pre-commit](https://pre-commit.com/),
[GitHub workflow commands](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-commands).

The [Command Line Interface Guidelines](https://clig.dev/) cover the same
ground: "Map the non-zero exit codes to the most important failure modes",
"Send output to `stdout`", "Send messaging to `stderr`", and "Have
machine-readable output where it does not impact usability." They shaped
where each kind of output goes, below.

## Decision

- **Subcommands, as git has.** `doclife check [PATH...]` reports problems.
  `doclife stamp PATH...` sets `date_modified` in the documents named,
  and `last_reviewed` in each one a change makes reviewed (ADR-010). It
  needs at least one path: it rewrites files, so it touches only what
  it's told to, and pre-commit always passes the staged files. `doclife review-due [PATH...]` lists
  documents due for review, among those under the paths given, or every
  tracked one. `doclife rule CODE|NAME` explains a rule, as
  `ruff rule` does: a Markdown page saying what the rule checks, why, an
  example, how to fix it and how to switch it off. It reads no settings,
  so it works outside a repo. `--version` stays a top-level flag.
- **`stamp --staged` and `stamp --committed` are for git hooks** (#43),
  and take no paths: each finds its own documents from git.
  - `--staged`, before a commit, stamps the staged copy of each document
    the commit changes and leaves the working copy alone. What changed
    is judged by the staged copy against `HEAD`. In a commit that ends a
    merge, a document the same as on the branch merged in isn't stamped.
  - `--committed`, after a commit, copies the dates the commit's change
    set from `HEAD` into the working copy, and into the staged copy,
    which a commit by path leaves with the old date. It copies the
    committed date, not today's, so a commit that runs past midnight
    leaves every copy the same.
  - Each edits only the date lines of its copy, keeping that copy's line
    endings and byte order mark, so changes left unstaged stay so.
  - With no settings file, as on a branch from before the repo used
    doclife, both do nothing and exit 0, so they never block a commit
    there.
- **`install` and `uninstall` set up those hooks in a clone** (#43,
  ADR-003). A second `install` changes nothing.
- **`backfill` adds the dates a document is missing, from git history**
  (#44). `doclife backfill [--diff] [PATH...]` covers the documents named,
  or every tracked one, and adds only fields that aren't there: it never
  changes a value, so a second run changes nothing. A document with no
  frontmatter gets a block. It writes only the date fields (ADR-008), and
  keeps line endings and a byte order mark, as `stamp` does. The dates:
  - `date_created`: the date of the commit that added the file, following
    renames. One `git log` over the whole history finds every file's,
    rather than one `git log --follow` per file.
  - `date_modified`: today, or with `modified-on = "body"` the last commit
    that changed the body (ADR-005).
  - `last_reviewed`: `never`, only in a document that's reviewed
    (ADR-010).
  - A file with no commit yet: today for both dates.
  - A file added by a shallow clone's boundary commit has no date git can
    know. If it needs one, it's reported on stderr and left as it is.

  git is asked only about documents missing a date, so a run over a repo
  that has them all reads no history.

  Each field added is reported on stderr, as `stamp` reports
  (`docs/a.md: date_created 2026-01-05`). `--diff` prints a unified diff
  on stdout and writes nothing, as ruff's does.
- **`check --fix` fixes what it can, as ruff's does** (#57). Only DL506
  is fixable: a document missing from its index gets the line its
  message names, `- [H1 text](path.md)`, added below a
  `<!-- doclife:index -->` marker in the index, after the list that
  starts there. An index without the marker, or a missing index file, is
  left alone and still reported, with a note on stderr. A diagnostic
  carries its fix, so `--fix` never parses messages. A fix is a line
  to add below an index's marker, the one kind there is; a later
  fixable rule adds its own kind. Fixed problems aren't reported; each
  line added is, on stderr (`docs/ADRs/README.md: added - [...](...)`),
  and the exit code is for the problems left. `--fix --diff` prints a
  unified diff and writes nothing, exiting 1 when it would change a
  file, as ruff's does; `--diff` without `--fix` is a usage error. The
  file keeps its line endings and byte order mark, as `stamp` keeps
  them. In pre-commit, `args: [--fix]` on the check hook is enough:
  pre-commit fails a run that changed a file, so the change is staged.
- **`review` records that documents were checked** (#50).
  `doclife review PATH...` sets `last_reviewed` to today in each
  document, and only that field, keeping line endings and a byte order
  mark as `stamp` does. It needs at least one path, as `stamp` does. A
  path may be a folder: every tracked document under it, after `include`
  and `exclude`, so a backlog can be worked one folder at a time where
  the shell doesn't expand `*.md`. `review-due` takes the same paths. It
  refuses, writing nothing to that file, a document that isn't reviewed
  by its type and status (ADR-010), one with no frontmatter or type, and
  a path that isn't a document doclife checks, each on stderr with the
  reason, and exits 1 if it refused any; the rest are recorded. Each
  recorded document is reported on stderr, as `stamp` and `backfill`
  report (`docs/a.md: last_reviewed 2026-12-11`), one already reviewed
  today included. It has no `--output-format`: it writes files and
  reports what it did.
- **`new` starts a document** (#30). `doclife new TYPE TITLE` writes the
  file and prints its path. It works out each part from the settings:
  - **The folder:** the one the place that allows TYPE names, up to the
    place's first wildcard. `--folder PATH` picks another, and is needed
    when no place allows the type or several do. A path that `check`
    would then report, as outside its places or not a document, is
    refused.
  - **The name:** the next free id, as `next-id` finds it, in the type's
    `name` pattern, or else `ID-title-part` or `title-part`. The title
    part is TITLE in lowercase words joined by hyphens, without accents.
    With `id-in = "folder"` that names the folder, and the file in it is
    the type's `folder-index`, or else `README.md`.
  - **The frontmatter:** `type`, unless the place supplies it; the id
    field; the fields the place fixes; the status; both dates, today;
    and `last_reviewed`, today, when the document is reviewed (ADR-010).
    Other fields the type requires are the author's, and `check` names
    them.
  - **The status,** for a type with `statuses`: `--status`, or else the
    first entry. An entry that isn't a whole status, such as one naming
    an id, needs `--status`.
  - **The H1 and body:** the type's `title` with the id, today and TITLE
    filled in, or just TITLE; then the type's `template` (ADR-009).

  It never overwrites a file, and a refusal exits 2 having written
  nothing. It doesn't edit an index: `check --fix` does that.
- **`new --supersedes ID` also ends the document it replaces** (ADR-010),
  by setting its status. `--supersedes-status ENTRY` names the status
  entry to use, as the settings write it, when several name an id.
- **Run from anywhere in the repo.** Settings are found as ADR-001 says;
  `--config PATH` names a file instead, on each command that reads
  settings (`check --config PATH`, as ruff takes it). Paths in a file named
  that way are relative to its folder, as they are in a found one. Paths in output are relative to the
  current folder, as git and ruff print them, with `/` on every platform.
- **Which files.** Paths given on the command line are checked, as a
  pre-commit hook passes them. With none, the files are git's tracked
  files (`git ls-files`), so anything gitignored is never checked. Either
  way, `include` and `exclude` from the settings then apply. Outside a git
  repo, doclife exits 2: the date checks need git's history. Checks across
  documents, such as duplicate ids, still read every tracked document of
  the type when paths are given, and report only on the paths given.
  An accented name may come from git composed (NFC) or decomposed (NFD);
  globs, index entries and paths in settings match it in either form, and
  output shows it as git gives it.
- **Diagnostics have a place and a rule.** Each problem is a path, a line,
  a column, a rule and a message. Text output is one line each, in the form
  editors and CI problem matchers already parse:

  ```text
  docs/ADRs/ADR-004-retry.md:1:1: DL102 'status' missing (required for type adr)
  ```

  A problem with no line of its own, such as a missing field, points at
  line 1, the frontmatter's opening `---`.
- **Rules have a code and a name.** Codes are `DL` and three digits,
  grouped by hundreds: `DL1xx` frontmatter fields, `DL2xx` places and
  labels, `DL3xx` dates, `DL4xx` review, `DL5xx` ids and indexes. Names are kebab-case
  (`missing-field`). Settings and comments take either, and a prefix
  (`DL3`) takes a whole group. A code is never reused: a removed rule
  leaves a gap. Within a group, codes were given in the order the checks
  were ported and are fixed from 0.1.0; a new rule takes the next free
  code in its group.
- **Every rule is on unless switched off.** doclife has few rules, all
  about the settings a repo chose, so there is no `select`. Rules are
  switched off with `ignore = [...]` for the repo, `[per-file-ignores]` by
  glob, or a comment line in a document's frontmatter:

  ```yaml
  ---
  type: policy
  # doclife: ignore DL401
  ---
  ```

  The frontmatter parser already skips comment lines, so the comment
  changes no field. A document with no frontmatter can only be excused by
  settings. A comment names one or more rules, separated by commas or
  spaces, and applies to its own document only, including in checks across
  documents. A group is `DL` and one digit; `DL40` is no group. An unknown
  rule in settings stops doclife (exit 2); in a comment it's a problem,
  `DL104 unknown-rule`, at the comment's line. Ignores apply to `check`:
  `review-due` is a report, and a type leaves it with `review = false`.
- **After 0.1.0, changes add rather than alter.** A repo's results
  shouldn't change because it upgraded doclife. So a new rule fires only
  for a setting that asks for it, such as a type listing the fields or
  sections it needs. New behaviour comes as a new setting, option or
  command, and a default changes only to fix a bug. Before 1.0 a default
  may also change when doclife's design calls for it, such as a built-in
  check becoming one a type asks for (ADR-008), as semantic versioning
  allows in a minor release there. Each such change is a breaking commit
  (`!` or a `BREAKING CHANGE:` footer), so the changelog marks it, and
  the release notes say what a repo does to keep its results. From 1.0,
  only a major version changes a default.
- **Exit codes as ruff's.** `0`: no problems, or none left after ignores.
  `1`: problems found. `2`: doclife couldn't run, such as missing or
  invalid settings, not a git repo, or bad arguments (argparse already
  exits 2 for those). `stamp` exits 0 when it ran, whether or not it
  changed a file; pre-commit already fails a run in which a hook modified
  files.
  `backfill` exits 0 when it ran, as `stamp` does, and 1 when it
  couldn't date a file in a shallow clone, or with `--diff` when it would
  change one, so CI can require that nothing is missing.
  `review-due` exits 1 when any document is due, so a scheduled CI job
  fails and notifies someone; `--exit-zero` lists them and exits 0, as
  ruff's flag does, for a person running it by hand. It still exits 2
  when doclife couldn't run.
- **A shallow clone is checked with the dates git can know.** In a
  shallow clone, such as `actions/checkout` makes by default, git shows
  each boundary commit (listed in `.git/shallow`) as adding every file,
  so a file whose last commit is a boundary has no known commit date. It
  is left out of the checks that need one (DL304), as an uncommitted file
  is; files changed after the boundary keep their real dates. `check`
  runs every other rule, exits as usual, and says on stderr how many
  documents it couldn't date and that a full history
  (`fetch-depth: 0`) checks them.
- **Output formats.** `--output-format text` (default), `json` (a list of
  objects with `path`, `line`, `column`, `code`, `name`, `message`) and
  `github` (`::error file=…,line=…,col=…,title=DL102::…` annotations),
  for `check`. Text and json show paths from the current folder; github
  shows them from the repo's top folder, wherever the settings file is,
  since GitHub places an annotation by its path in the repository, and
  escapes `%`, line breaks and, in the path,
  `:` and `,` as workflow commands require. The count of problems stays on
  stderr in every format, so stdout is only the diagnostics.
  `review-due` takes `--output-format text` (default), `json` and
  `markdown` (#32). json is a list of objects with `path`,
  `last_reviewed` (a date, or null), `days` since it (or null) and
  `reason`: `never` when it has no review date, `overdue` when its review
  is older than the period, and later `expired` (ADR-010). Each document
  is listed once, with its most urgent reason, so a tool never has to
  work it out. markdown is a checklist line per document,
  `- [ ] [path](path) (last reviewed: 2025-03-02)` or `(never reviewed)`,
  for a scheduled job to put in an issue. Its paths are from the repo's
  top folder, as github's are, since a link in an issue is read from
  there; the link text escapes `[`, `]` and `\`, and the link
  percent-encodes what a URL can't hold, such as spaces.
  Diagnostics and reports go to stdout; a summary line and doclife's own
  errors go to stderr. Both are UTF-8 on every platform, whatever the
  locale, so paths read the same in a terminal, a pipe or a CI log.

## Open questions

None.

## Alternatives considered

- **lychee's exit codes** (1 for a runtime error, 2 for failures). Turned
  down: Python's argparse exits 2 for a usage error, so 1 for "doclife
  failed" would split doclife's own failures across two codes. ruff and
  markdownlint-cli2 agree on 0/1/2.
- **Names only, as lychee and markdownlint's aliases read.** Easier to
  read in a settings file, but long in every output line, and a code
  survives a rule being renamed. Taking either, as markdownlint does,
  keeps both.
- **The name in each text line.** Readable, but a trailing `[name]` is
  one more thing a problem matcher has to strip. The name is in json
  output and `doclife rule`.
- **`select` as well as `ignore`, as ruff has.** ruff has hundreds of
  rules and turns on a subset; doclife has a few dozen, all on.
- **Line-level suppression**, as `# noqa` is. doclife's problems are about
  a document's fields, not a line of code; a missing field has no line to
  put a comment on. File-level covers every case.
- **A frontmatter field for suppression** (`doclife_ignore:`). Turned
  down: frontmatter fields are the public interface (ADR-001), and the
  comment form needs no new field.
- **Flags on one command** (`doclife --stamp`), as the original had.
  Turned down: subcommands each get their own help and options, and git
  users expect them.
- **sarif and junit output** for code-scanning and test dashboards. Not
  built for 0.1.0: text, json and github cover a terminal, scripts and
  pull requests. Adding a format later breaks nothing, so it waits until
  someone needs one.
- **Exit 2 in a shallow clone** until the full history is fetched.
  Turned down: every other rule can still run, and a CI job that checks
  nothing until its checkout is changed costs more than one that checks
  DL304 only where git knows the date. The pre-commit hook, run with
  the full history, still checks every date.
- **Backfilling with an option on `stamp`** (`stamp --backfill`).
  Turned down: `stamp` sets today's date in the files it's given, on
  every commit; `backfill` reads history once, across a whole repo, and
  never changes a value. One command doing both needs each option to say
  which it means.
- **`--dry-run` or `-n`, as git and rsync have**, listing what would
  change. Turned down for `--diff`: the diff shows each line it would
  add, and ruff and black users know the flag and its exit code.
- **`review` skipping a path that isn't a document,** as `stamp` does.
  Turned down: `stamp` gets every staged file from pre-commit, but a
  person names the paths for `review`, and one silently left alone
  would look recorded.
- **`new` writing in the current folder** when it can't tell where a
  type goes. Turned down: run from the wrong folder, it makes a document
  in the wrong place, and the place checks may not catch it.
- **`new` writing empty lines for the other required fields.** Turned
  down: an empty field looks filled in at a glance, and `check` already
  names each one.
- **A command for the hooks to call, apart from `stamp`.** Turned down:
  each sets the same fields by the same rules, in another copy of the
  document, and git users know `--staged`.
- **A separate `doclife fix` command,** or a hook of its own. One more
  command to learn, where ruff and markdownlint users expect `--fix` on
  the checker, and the fix needs the same reading the check does.
- **`git log --follow` per file** for created dates, as `file_history`
  runs for `modified-on = "body"`. Turned down: one process per document,
  each walking the whole history, where one pass over the history dates
  them all. `--follow` also takes a single path.

## Consequences

- Checks return diagnostics, not messages, so the frontmatter parser
  records each field's line.
- The settings format gains `ignore` and `per-file-ignores`; ADR-001's
  format grows by those keys.
- Rule codes and names, the text format, the json fields and the exit
  codes join the settings file and frontmatter fields as public interface.
  Once 1.0 is out, changing any of them is a major version.
- `doclife rule` needs each rule's explanation in the package, the way
  ruff carries its rule docs. They live in a Python module rather than
  Markdown files, so nothing extra has to be packaged, and a test fails
  when a rule is added without one.

## Revisions

- 2026-12-01: written.
- 2026-12-01: `stamp` requires paths (#3).
- 2026-12-01: `review-due` exits 1 when anything is due, with `--exit-zero` (#3).
- 2026-12-01: `DL5xx` covers ids and indexes on any type, not ADRs (#3).
- 2026-12-01: given paths limit what `check` reports, not what it reads
  (#10).
- 2026-12-01: stdout and stderr are always UTF-8 (#11).
- 2026-12-01: names match in either Unicode normalization form (#14).
- 2026-12-01: how ignores read and apply, and DL104 (#15).
- 2026-12-01: what each output format shows and where (#16).
- 2026-12-01: what `rule` prints, and where `--config` goes (#17).
- 2026-12-01: github paths are from the repo's top folder (#21).
- 2026-12-01: open questions settled: rule numbers fixed from 0.1.0;
  sarif and junit wait for a need (#18).
- 2026-12-01: after 0.1.0, new rules and behaviour come behind a setting,
  option or command, and defaults change only for bugs (#27).
- 2026-12-02: reopened to Provisional for #41: in a shallow clone, files
  whose last commit is a boundary have no commit date, and stderr says
  how many.
- 2026-12-02: accepted again, with #41 built.
- 2026-12-03: reopened to Provisional for #46: before 1.0, a default may
  change when the design calls for it, as a breaking commit the changelog
  marks (ADR-008).
- 2026-12-04: accepted.
- 2026-12-05: reopened to Provisional for #49: `stamp` also sets
  `last_reviewed` when a document becomes reviewable (ADR-010).
- 2026-12-05: accepted again.
- 2026-12-05: reopened to Provisional for #44: `doclife backfill` adds
  the date fields a document is missing, from git history, with `--diff`
  to show what it would add.
- 2026-12-05: `review-due` gains json and markdown output, with a
  `reason` for each document (#32).
- 2026-12-05: accepted again.
- 2026-12-08: reopened to Provisional for #57: `check --fix` and `--fix --diff`.
- 2026-12-11: accepted again.
- 2026-12-11: reopened to Provisional for #50: `review PATH...`, and paths for `review-due`.
- 2026-12-11: accepted again.
- 2026-12-11: reopened to Provisional for #43: `stamp --staged` and
  `--committed`, and `install` and `uninstall`.
- 2026-12-11: accepted again.
- 2026-12-11: reopened to Provisional for #30: `new`.
- 2026-12-11: accepted again.
