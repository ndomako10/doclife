# Changelog

All notable changes to doclife are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.5.0] - 2026-12-11

### Added

- **frontmatter:** Read lists, with DL105 for a list where one value goes
- **cli:** Add review, recording that documents were checked
- **stamp:** Stamp a commit on the first try, with doclife install
- **Breaking:** **ids:** Report statuses that lead back to their own document, as DL514
  check reports DL514 for documents whose statuses name each other in a cycle. Ignore DL514 to keep the earlier behaviour.
- **new:** Start a document from the settings, with doclife new
## [0.4.0] - 2026-12-11

### Added

- **ids:** Read a type's id from its folder, and check a field holding it
- **ids:** An index file in each folder, and the line to add in DL506
- **places:** A place can fix a field's value, checked by DL206
- **ids:** Reference fields naming another type, and DL511 self-reference
- **body:** Required sections per type, with DL512 and DL513
- **check:** --fix adds missing index entries below a marker

### Fixed

- **frontmatter:** Skip fenced code blocks when finding the H1
## [0.3.0] - 2026-12-05

### Added

- **settings:** Modified-on = "body" dates documents by their body
- **Breaking:** **check:** A type's H1 form, declared in its body table
  DL503 no longer runs for a numbered type without [types.X.body] title; add title = "ADR-NNN*" to keep the old check.
- **Breaking:** **check:** Status entries match whole, with * for more text
  a status must match a statuses entry whole; one with text after the entry, such as "Accepted (2026-12-04)", is DL504 until the entry ends with *, such as "Accepted*".
- **Breaking:** **review:** Review per status, with a period per type
  list's text output gains two columns, status and reviewed (yes, no or -); a script that counts columns must allow them. stamp now writes last_reviewed on a new reviewed document that has none, where check used to report DL401.
- **backfill:** Add the date fields documents are missing, from git
- **review:** Json and markdown output for review-due

### Fixed

- **check:** A document with no frontmatter keeps the type its place supplies
## [0.2.0] - 2026-12-02

### Added

- **cli:** Add next-id, the next free id for a numbered type
- **settings:** A type's name pattern for its file names, as DL507
- **ids:** A status entry can require an id, reported as DL508
- **cli:** Add list, each document's type, label and id for other tools

### Fixed

- **check:** Skip DL304 where a shallow clone can't date a file
## [0.1.0] - 2026-12-02

### Added

- **cli:** Report the installed version
- **settings:** Read and validate a repo's doclife.toml
- **frontmatter:** Read a document's fields with their line numbers
- **checks:** Check the fields each document type needs
- **globs:** Match paths as git's glob pathspecs do
- **settings:** Reject invalid globs and place labels when loading
- **checks:** Check each document's type and label against its place
- **git:** Read each file's last commit date from git
- **settings:** Let a type name the fields that must be dates
- **checks:** Check each document's dates
- **settings:** Require include, the files that are documents
- **files:** Tell documents from other files by include and exclude
- **stamp:** Set date_modified to today, keeping line endings
- **cli:** Add the stamp command
- **git:** List tracked files with git ls-files
- **settings:** Require a review period when a type is reviewed
- **review:** List documents due for review
- **cli:** Add the review-due command with --exit-zero
- **frontmatter:** Find a document's first H1
- **settings:** Give any type an id, statuses and an index
- **ids:** Check ids, statuses and indexes on any type
- **ids:** Take parsed documents and name what the checks read
- **check:** Run every check over a repo's documents
- **cli:** Add the check command
- **Breaking:** **settings:** Spell settings keys in kebab-case
  review_after_days is now review-after-days.
- **rules:** Select rules by code, name or group
- **frontmatter:** Read doclife: ignore comments
- **settings:** Add ignore and per-file-ignores
- **check:** Switch rules off in settings and frontmatter
- **output:** Write diagnostics as text, json or github annotations
- **check:** Add --output-format
- **rules:** Explain each rule
- **cli:** Add the rule command and --config
- **places:** A place that allows one type supplies it
- **hooks:** Publish pre-commit hooks for stamp and check

### Fixed

- **checks:** Skip the place check when no places are set
- **review:** Fail clearly when a reviewed type has no review period
- **ids:** Match an index entry as a whole file name
- **cli:** Write output as UTF-8 on every platform
- **stamp:** Keep a byte order mark when stamping
- **cli:** Read documents that start with a byte order mark
- **check:** Match accented names in either Unicode form
- **git:** Read commit dates from the settings folder
- **output:** Github paths from the repo's top folder
- **git:** Read no commit dates before a repo's first commit
