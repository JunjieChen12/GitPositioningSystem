---
slug: agents-md-routers
status: ready-for-review   # planning | ready-for-review | approved | implementing | verifying | done
created: 2026-12-22
---

# Teach Git GPS to read AGENTS.md routers

**Idea:** `IDEA.md` — read it first. Code map: `MAP.md` and `docs/maps/agents-md-routers.md`.

## Open Questions

None.

## Watch List

| # | Noticed | What needs looking into | Raised to user? | Outcome |
|---|---------|-------------------------|-----------------|---------|

## Decision Log

| # | Decision | Rationale | Source |
|---|----------|-----------|--------|
| 1 | Mode is two-part | User's pick on the mode card | user |
| 2 | Per folder, ROUTER.md wins; AGENTS.md is used only when ROUTER.md is absent | Keeps every ROUTER.md repo exactly as today (IDEA constraint) | defaulted |
| 3 | An AGENTS.md counts as a router only if its tables yield at least one usable entry | Many repos have a prose-only AGENTS.md of agent rules; treating those as routers would silently stop the "create ROUTER.md" bootstrap there | defaulted |
| 4 | The path is taken from a table's first column only; rows whose first cell names no existing path inside the router's folder tree are skipped, never an error | Matches the brief; wheelchair's "Where to go", "Files at the root" and per-folder `File` tables all lead with the path. The root "Layout" table (Kind first) duplicates "Where to go" and is skipped | defaulted |
| 5 | A first-column path whose last part is `AGENTS.md` or `ROUTER.md` in a subfolder becomes a directory entry for that subfolder | Wheelchair sometimes names a child folder by its router path | defaulted |
| 6 | Staleness check, background refresh, README.md-as-router (connectors/), and paths outside the first column move to Deferred | Not needed to route wheelchair; refresh never runs inside wheelchair sessions today (hook.py:389) | defaulted |
| 7 | In a repo whose root router is AGENTS.md, the router-request prompt asks to update the existing AGENTS.md tables in their own format, and never adds the ROUTER.md rule to CONTRIBUTING | IDEA: never ask an AGENTS.md repo to create ROUTER.md; wheelchair's owner declined ROUTER.md | defaulted |

## Spec

All paths are under `src/repo_router/` unless stated. "Router folder" means the folder a
router file sits in. "Usable AGENTS.md" means an `AGENTS.md` regular file in that folder
whose `parse_agents_router` result has at least one directory or file entry.

### S1. Finding a folder's router (`router.py`)

- Add `load_router(folder: Path, root: Path) -> RouterDocument | None`:
  1. `folder/ROUTER.md` is a regular file → read it (UTF-8) and return `parse_router(...)`.
     Read errors raise `RouterError` as today; parse errors propagate as today.
  2. Else `folder/AGENTS.md` is a regular file → read it and return
     `parse_agents_router(contents, folder, root)` if it has any entry; otherwise `None`.
     An unreadable AGENTS.md (OSError/UnicodeError) is treated as absent (`None`).
  3. Else `None`.
- Add `root_router_path(root: Path) -> Path | None`: the file `load_router` would use for
  `root` (ROUTER.md, or a usable AGENTS.md), else `None`.
- `read_root_router(repository)` returns the contents of `root_router_path`. When it is
  `None`, raise `RouterError` with a message naming both: "No ROUTER.md or usable
  AGENTS.md in repository directory: <root>". Missing-directory error unchanged.
  `git-gps inspect` therefore prints the AGENTS.md when that is the root router.

### S2. Reading AGENTS.md tables (`parser.py`)

Add `parse_agents_router(contents: str, folder: Path, root: Path) -> RouterDocument`.
`purpose` stays empty. It never raises on content.

- A table is a run of consecutive lines whose stripped form starts with `|`. The first
  line is the header and the second must be a separator row (cells made of `-`, `:` and
  spaces); otherwise the run is ignored. Every later line is a data row. Headings and
  section names do not matter: every table in the file is read, in file order.
- Split a row on `|` not preceded by a backslash; drop the empty leading/trailing
  pieces; strip each cell.
- Path from the first cell, first match wins: the first backtick span (`` `x` ``); else
  the target of the first Markdown link `[text](target)`; else the whole cell. Strip a
  trailing `#fragment` from a link target.
- Skip the row when the path is empty, absolute, contains `..` as a part, contains
  whitespace, `<`, `>`, `*` or `?`, or does not exist at `folder / path` (checked on disk
  without following a final symlink out of `root`: the resolved path must be inside `root`).
- Entry kind:
  - last part is `AGENTS.md` or `ROUTER.md` and its parent is not `folder` itself →
    `DirectoryEntry(<parent relative to folder> + "/", description)` (Decision 5);
    a row naming the folder's own router file is skipped.
  - path ends with `/` or is an existing directory → `DirectoryEntry(path with exactly one
    trailing "/", description)`.
  - otherwise → `FileEntry(path, description)`.
- Description: the remaining cells joined with " — ", as written (Markdown kept); a cell
  that is only `—` or `-` is dropped. Empty description is allowed.
- Duplicate paths (after normalising the trailing `/`): keep the first; append the later
  row's description to it with " — ".

### S3. Traversal uses `load_router` (`engine.py`)

- `route_repository` and the multi-route function call `load_router(root, root)` for the
  root and `load_router(target, root)` for each entered directory, carrying the
  `RouterDocument` instead of raw contents. Root `None` → `RouterError` with S1's message
  (callers and CLI exit codes unchanged).
- A directory "has a router" when `load_router` returns a document. Without one, the
  existing routerless rule (`_can_enter_routerless`) applies unchanged, else
  `MISSING_ROUTER`.
- Unlisted fallback (`_scan_folder`, `_unlisted_entries`): exclude both `ROUTER.md` and
  `AGENTS.md` from unlisted file entries, and treat a folder as a router boundary when it
  has a ROUTER.md or a usable AGENTS.md (replace the `(folder / "ROUTER.md").is_file()`
  check with a helper that uses `root_router_path(folder)`).
- ROUTER.md repositories must produce identical results and traces to today.

### S4. Hook and bootstrap recognise an AGENTS.md root

- `bootstrap_repository` (`bootstrap.py`): if no root ROUTER.md exists (not even a
  symlink) and the root has a usable AGENTS.md, return
  `{"status": "router_exists", ...}` exactly as for a usable ROUTER.md. A prose-only
  AGENTS.md changes nothing (still `router_required`). Existing ROUTER.md handling,
  including the "unusable" error, is unchanged. Bootstrap candidate filtering is unchanged.
- CLI `init` text for `router_exists` becomes "Existing root router is usable; no
  bootstrap required." (ROUTER.md or AGENTS.md). Update the matching test assertion.
- Hook (`hook.py`), where it checks `(repo_root / "ROUTER.md")` (inside-wheelchair skip
  and the bootstrap branch), use `root_router_path(repo_root) is not None` instead, so a
  repo with a usable root AGENTS.md is routed (inside and outside wheelchair sessions) and
  never gets `bootstrap_context`. A root ROUTER.md that exists but is not a regular file
  keeps today's behaviour.
- `router_request_context(repo_root)`: when `root_router_path(repo_root)` is an
  AGENTS.md, return a variant that says the routers are this repo's AGENTS.md files,
  asks to bring their tables up to date (add missing paths, correct or remove moved/gone
  ones, fix stale descriptions) keeping each file's existing headings and table format,
  creates no ROUTER.md, and omits the contributing-guide step and the ROUTER.md format
  block. Keep the read-only-role, secrets, wheelchair-PR and current-agent-only wording.
  ROUTER.md repos and repos with no router get today's text byte-for-byte.
- Background refresh and `git-gps stale` are unchanged (Deferred D1).

### S5. Benchmark identity (`benchmark.py`)

`_hash_routers` hashes every file named `ROUTER.md` or `AGENTS.md` (same ordering and
`.git` exclusion), so editing an AGENTS.md router changes the benchmark identity.

### S6. Repo law and docs

- `CONTRIBUTING.md` requires updating the affected ROUTER.md when files change: update
  `src/repo_router/ROUTER.md` for any new module (none expected) and any changed purpose
  (`router.py`, `parser.py`).
- README: in the ROUTER.md section, add two or three lines saying Git GPS also reads a
  folder's AGENTS.md tables when it has no ROUTER.md, with the first-column rule.

### S7. Tests (all new tests use deterministic strategies, no network)

- `tests/test_parser.py`: `parse_agents_router` on fixtures covering: backtick path;
  link-only cell (`[AGENTS.md](protocol/AGENTS.md)` in first column → `protocol/` dir);
  directory with trailing `/`; existing directory without `/`; file; non-existent path
  skipped; `docs/plans/<slug>/` skipped; Kind-first table row skipped; `—` cell dropped
  from description; table without separator ignored; prose-only file → no entries;
  duplicate path merged; escaped `\|` inside a cell.
- `tests/test_router.py`: `load_router` precedence (both present → ROUTER.md), prose-only
  AGENTS.md → `None`, root error message when neither.
- `tests/test_engine.py`: a fixture tree shaped like wheelchair — root AGENTS.md with a
  "Where to go" table (`machine/`, `viewer/`, `protocol/` with router links, a `—` row,
  a `<slug>` row) and a Kind-first Layout table; `machine/AGENTS.md` and
  `viewer/AGENTS.md` with `File | Role` tables (viewer listing `app/x.js` into a
  routerless subfolder); `protocol/AGENTS.md` listing `app/` and
  `protocol/app/AGENTS.md` with a three-column table. With a strategy that picks by
  path, single-route reaches `machine/service.js`, `viewer/app/x.js` and
  `protocol/app/lead.md`; multi-route reaches all three in one call. No ROUTER.md exists
  in the fixture. Also: AGENTS.md is never offered as an unlisted entry, and a subfolder
  with a usable AGENTS.md is a fallback boundary.
- `tests/test_bootstrap.py`, `tests/test_cli.py`, hook tests: usable root AGENTS.md →
  `router_exists` / no bootstrap context / routing runs; prose-only AGENTS.md → today's
  bootstrap; router-request context for an AGENTS.md repo contains no "Create a root
  ROUTER.md" and no CONTRIBUTING step; ROUTER.md repo text unchanged.
- `tests/test_benchmark.py`: AGENTS.md change alters the router hash.

### Validation commands

```sh
python -m pytest tests -q
python -m pytest tests/test_parser.py tests/test_router.py tests/test_engine.py -q
```

Manual check (needs an OpenRouter key; record the output, not graded as pass/fail on
exact paths): `git-gps route /home/junjie/wheelchair "Where is the lead role protocol?" --multi --trace`
reaches a path under `protocol/app/`; `git-gps route /home/junjie/wheelchair "Where are machine service hooks?" --trace`
reaches `machine/`. Read-only against wheelchair.

### Non-goals

- No change to wheelchair or its files.
- No ROUTER.md behaviour change; no new dependencies; no new router format.
- Items in Deferred.

## Deferred

| # | Item | Why it can wait | Source | Notes for the follow-up |
|---|------|-----------------|--------|-------------------------|
| D1 | Staleness check and background refresh for AGENTS.md routers | Refresh never runs in wheelchair sessions (hook.py:389); wheelchair agents already keep AGENTS.md current | planning | `staleness.py:107-144` requires root ROUTER.md; `refresh.py:32-54` grants edit only on ROUTER.md. Follow-up must keep AGENTS.md table format when editing |
| D2 | README.md as a folder's router when a parent row links to it (wheelchair `connectors/`) | connectors/ still reachable through the routerless fallback; not in the done criteria | planning | Root "Where to go" row: `connectors/` with `[README.md](connectors/README.md)` in column 2 |
| D3 | Paths outside the first column and multi-path cells (wheelchair root "Layout" and "Executable" rows) | Same folders are listed in "Where to go" | planning | — |

## Accepted Risks

| Risk | Why accepted | Round |
|------|--------------|-------|

## Check Once Built

| # | What to check | Round |
|---|---------------|-------|

## Review Rounds

### Round 1 — 2026-12-22

**Lanes:** intent (pending); mechanics (pending); cross-family: pending.

**Input:** `b8483a3` Spec. **State:** reserved.

**Changed since Round 0:** n/a (initial whole-Spec review)

| Lane | Reported | Finding | Lead verdict | Resolution |
|------|----------|---------|--------------|------------|

## Implementation Tasks

| # | Objective | Ownership boundary | Lane | Session id | Validation | Status |
|---|-----------|--------------------|------|-----------|------------|--------|

## Log
