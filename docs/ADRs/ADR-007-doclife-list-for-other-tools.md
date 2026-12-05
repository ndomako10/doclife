---
type: adr
project: doclife
tags: [cli, output, json, labels, interface]
date_created: 2026-12-02
date_modified: 2026-12-05
status: Provisional
---

# ADR-007: `doclife list`, What doclife Knows, for Other Tools

## Status
Provisional (reopened for #49; first accepted 2026-12-02)

## Context

ADR-001 keeps doclife out of links: a link checker or a repo's own tooling
checks them. Some of those checks need what doclife works out about each
document, such as "a public page may not link to an internal one", which
needs each page's label
([#23](https://github.com/ndomako10/doclife/issues/23)). Today such a tool
has two ways to get it:

- keep its own copy of the places and label values, which drifts from
  `doclife.toml` the first time one changes and the other doesn't; or
- read `doclife.toml` and the frontmatter itself, which reimplements
  doclife: places matched with git-style globs, a type a place supplies,
  labels set by a place or by the document, Unicode name forms, and byte
  order marks.

ADR-002 is Accepted and sets how the commands behave; a new command adds
to it here.

## Decision

- **A new command:** `doclife list [--config PATH] [--output-format
  text|json] [PATH...]`. With no paths it lists every tracked document, as
  `check` does; with paths, the documents among them. `check` keeps its
  output to problems only.
- **It describes, it doesn't judge.** It reads the settings and the
  frontmatter, reports no problems, and exits 0, or 2 when doclife can't
  run (ADR-002). A label that isn't one of the values is listed as
  written; reporting it is `check`'s job (DL204).
- **Each document's entry holds the values doclife resolves,** which a
  consumer can't easily read for itself:
  - `path`: from the current folder, as `check` shows it;
  - `type`: the document's own, or the one its place supplies;
  - `label`: the place's, or else the document's own field;
  - `id`: from the file name, for a type with an `id`;
  - `status`: as the document writes it;
  - `reviewed`: whether the document is reviewed, from its type and
    status (ADR-010), or `null` with no known type or a status that
    matches no entry.

  A value that isn't set gives `null`. A document with no frontmatter
  still gets what its place supplies, a type and a label: a page in a
  public folder is public whether or not it has frontmatter, and a link
  check needs to know. Documents are listed by path.
- **json is an object,** with the label values in order beside the
  documents, so a consumer can compare two labels without reading
  `doclife.toml`:

  ```json
  {
    "labels": ["public", "internal"],
    "documents": [
      {"path": "docs/ADRs/ADR-001-retry.md", "type": "adr",
       "label": "public", "id": "ADR-001", "status": "Accepted",
       "reviewed": false},
      {"path": "docs/runbooks/restore.md", "type": "runbook",
       "label": "internal", "id": null, "status": null, "reviewed": true}
    ]
  }
  ```

  `labels` is lowest first, as the settings write them, or `null` with no
  `[label]` table. New top-level keys or entry fields can be added later
  without breaking a consumer; renaming or removing one is a major version
  after 1.0 (ADR-002).
- **text is one line per document, tab-separated:** path, type, label,
  id, status and reviewed (`yes` or `no`), with `-` for a value that isn't
  set and no header line. It reads in a terminal and works with `cut`,
  `awk` and `grep`. New columns go at the end; before 1.0 that's still a
  breaking change, for a script that counts the columns.

## Open questions

None.

## Alternatives considered

- **More fields in `check`'s json.** Turned down: `check` reports
  problems, and a document with none would have to appear anyway, which
  changes what its output means.
- **A bare json array,** the same shape as `check`'s. Turned down: the
  label order would have to come from `doclife.toml`, and nothing could
  be added at the top level later without a major version.
- **Every frontmatter field,** such as the dates, `last_reviewed` and
  `status`. Turned down for now: they are plain frontmatter that any reader
  gets as written, and each field joins the public interface. Adding them
  later breaks nothing.
- **A readable sentence per document** as the text output. Nicer to read,
  but awkward to process in scripts, and the json covers tools that parse.

## Consequences

- A repo's link check reads labels from `doclife list` instead of keeping
  its own copy, so the rule lives in `doclife.toml` alone.
- The json keys and the text columns join the public interface (ADR-002).
- `check` and `list` find a document's place, and the type it supplies,
  through the same functions, so they can't disagree about either. Each
  reads the label from that place in its own code: `check` needs the
  branches to report DL203 to DL205, and `list` only the value. A change
  to how labels resolve updates both.

## Revisions

- 2026-12-02: written; a new command, the resolved values, json as an
  object with the label order, and tab-separated text.
- 2026-12-02: provisional, with the command built; Consequences now says
  which resolution `check` and `list` share.
- 2026-12-05: reopened to Provisional for #49: each entry gains `status`
  and `reviewed` (ADR-010).
