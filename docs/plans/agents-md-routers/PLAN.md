---
slug: agents-md-routers
status: verifying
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
| 8 | Supersedes 5: drop the "router-path first cell becomes a directory" rule; only skip a row naming the folder's own router file | Wheelchair never writes router paths in the first column (round 1 finding) | review-round-1 |
| 9 | A prose-only root AGENTS.md still gets the ROUTER.md bootstrap, even if subfolders have AGENTS.md tables | Routing starts from a root router; that repo has no AGENTS.md guide at its root | review-round-1 |
| 10 | Every backtick path in a table's first cell becomes its own entry; D3 narrows to paths outside the first column | 39 multi-path cells in wheelchair's machine/ and viewer/ routers would otherwise lose their descriptions | review-round-1 |
| 12 | Brace patterns in a first-cell path (`test/x-{a,b}.test.js`) are skipped and deferred (D5) | Hardening; those files stay reachable through the unlisted fallback | review-round-2 |
| 11 | An AGENTS.md is read only if its resolved path is inside the repository | A symlink out of the repo could send another repo's text to OpenRouter | review-round-1 |

## Spec

All paths are under `src/repo_router/` unless stated. "Router folder" means the folder a
router file sits in. "Usable AGENTS.md" means a folder's `AGENTS.md` that is a regular
file whose fully resolved path (following any symlinks) is inside the repository root,
and whose `parse_agents_router` result has at least one directory or file entry. An
AGENTS.md failing the containment check is never read.

```mermaid
flowchart TD
  F[Folder] --> R{ROUTER.md is a regular file?}
  R -- yes --> P1[parse_router as today]
  R -- no --> A{AGENTS.md regular, inside repo?}
  A -- no --> N[No router: routerless fallback rule]
  A -- yes --> P2[parse_agents_router: first-column paths that exist]
  P2 --> E{Any entries?}
  E -- no --> N
  E -- yes --> D[RouterDocument]
  P1 --> D
  D --> S[Strategy picks entries, plus unlisted fallback]
  S -->|directory| F
  S -->|file| X[Found]
```

### S1. Finding a folder's router (`router.py`)

- Add `load_router(folder: Path, root: Path) -> RouterDocument | None`:
  1. `folder/ROUTER.md` is a regular file → read it (UTF-8) and return `parse_router(...)`.
     Read errors raise `RouterError` as today; parse errors propagate as today.
  2. Else `folder/AGENTS.md` is a regular file whose resolved path is inside `root` → read it and return
     `parse_agents_router(contents, folder, root)` if it has any entry; otherwise `None`.
     An unreadable AGENTS.md (OSError/UnicodeError) is treated as absent (`None`).
  3. Else `None`.
- Add `router_path(folder: Path, root: Path) -> Path | None`: `folder/ROUTER.md` if it is
  a regular file (checked with `is_file()` only, never parsed, so a malformed ROUTER.md
  still counts and keeps today's inspect and repair behaviour); else `folder/AGENTS.md`
  if it is usable; else `None`. `root` is always the real repository root, never the
  folder being checked.
- `read_root_router(repository)` returns the contents of `router_path(root, root)`.
  Missing-directory error unchanged. When it is `None`, raise `RouterError` with
  "ROUTER.md does not exist in repository directory: <root> (and there is no usable
  AGENTS.md)". The message keeps its existing prefix, so existing tests asserting
  "ROUTER.md does not exist" stay valid. `git-gps inspect` therefore prints the AGENTS.md
  when that is the root router.

### S2. Reading AGENTS.md tables (`parser.py`)

Add `parse_agents_router(contents: str, folder: Path, root: Path) -> RouterDocument`.
`purpose` stays empty. It never raises on content.

- A table is a run of consecutive lines whose stripped form starts with `|`. The first
  line is the header and the second must be a separator row (cells made of `-`, `:` and
  spaces); otherwise the run is ignored. Every later line is a data row. Headings and
  section names do not matter: every table in the file is read, in file order.
- Split a row on `|` not preceded by a backslash; drop the empty leading/trailing
  pieces; strip each cell.
- Paths from the first cell: every backtick span (`` `x` ``) in it, in order, each
  becoming its own entry with the same description (wheelchair's `File` tables often
  list two or three files in one cell). With no backtick span: the target of the first
  Markdown link `[text](target)`; else the whole cell. Strip a trailing `#fragment` from a
  link target. Each path below is checked on its own.
- Skip a path when it is empty, absolute, contains `..` as a part, contains
  whitespace, `<`, `>`, `*`, `?`, `{` or `}` (brace patterns are Deferred D5), or does not exist at `folder / path` (checked on disk
  without following a final symlink out of `root`: the resolved path must be inside `root`).
- Entry kind:
  - the path names the folder's own `AGENTS.md` or `ROUTER.md` → skipped. A path to a
    subfolder's router file is an ordinary file entry, on purpose (Decision 8).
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
  `RouterDocument` instead of raw contents. Before that, a root that is not a directory
  raises today's "Repository directory does not exist" error; root `None` raises S1's
  missing-router error (callers and CLI exit codes unchanged). Reusing
  `read_root_router` for the root check is fine.
- A directory "has a router" when `load_router` returns a document. Without one, the
  existing routerless rule (`_can_enter_routerless`) applies unchanged, else
  `MISSING_ROUTER`.
- Unlisted fallback (`_scan_folder`, `_unlisted_entries`): `ROUTER.md` stays excluded as
  today; `AGENTS.md` is excluded only when it is that folder's router (usable and no
  ROUTER.md there). A prose-only AGENTS.md stays an ordinary file, counted and offered as
  today. Treat a folder as a router boundary when `router_path(folder, root)` is not
  `None` (replacing the `(folder / "ROUTER.md").is_file()` check), passing the real
  repository root.
- A repository with no usable AGENTS.md anywhere must produce identical results and
  traces to today.

### S4. Hook and bootstrap recognise an AGENTS.md root

- `bootstrap_repository` (`bootstrap.py`): if no root ROUTER.md exists (not even a
  symlink) and the root has a usable AGENTS.md, return
  `{"status": "router_exists", ...}` exactly as for a usable ROUTER.md. A prose-only root
  AGENTS.md changes nothing (still `router_required`), even if subfolders have usable
  AGENTS.md files: routing must start from a root router, so such a repo is not
  "a repository that already has AGENTS.md guides" in IDEA's sense (Decision 9). Existing ROUTER.md handling,
  including the "unusable" error, is unchanged. Bootstrap candidate filtering is unchanged.
- CLI `init` text for `router_exists` becomes "Existing root router is usable; no
  bootstrap required." (ROUTER.md or AGENTS.md). Update the matching test assertion.
- Hook (`hook.py`), where it checks `(repo_root / "ROUTER.md")` (inside-wheelchair skip
  and the bootstrap branch), use `router_path(repo_root, repo_root) is not None` instead, so a
  repo with a usable root AGENTS.md is routed (inside and outside wheelchair sessions) and
  never gets `bootstrap_context`. A root ROUTER.md that exists but is not a regular file
  keeps today's behaviour.
- `router_request_context(repo_root)`: when `router_path(repo_root, repo_root)` is an
  AGENTS.md, return a variant that says the routers are this repo's AGENTS.md files,
  asks to bring their tables up to date (add missing paths, correct or remove moved/gone
  ones, fix stale descriptions) keeping each file's existing headings and table format,
  creates no ROUTER.md, and omits the contributing-guide step and the ROUTER.md format
  block. Keep the read-only-role, secrets, wheelchair-PR and current-agent-only wording.
  ROUTER.md repos and repos with no router get today's text byte-for-byte.
- Background refresh and `git-gps stale` are unchanged (Deferred D1), except that the hook
  skips `maybe_refresh` when the repo has no regular root ROUTER.md (its root router is
  AGENTS.md), so AGENTS.md repos outside wheelchair do not print "router check
  unavailable" on every prompt. Test it in the hook tests.

### S5. Benchmark identity (`benchmark.py`)

`_hash_routers` hashes every file named `ROUTER.md`, and every `AGENTS.md` whose resolved
path is inside the repository (an out-of-repo symlink is skipped, never read) (same ordering and
`.git` exclusion), so editing an AGENTS.md router changes the benchmark identity.

### S6. Repo law and docs

- `CONTRIBUTING.md` requires updating the affected ROUTER.md when files change: update
  `src/repo_router/ROUTER.md` for any new module (none expected) and any changed purpose
  (`router.py`, `parser.py`).
- README: in the ROUTER.md section, add two or three lines saying Git GPS also reads a
  folder's AGENTS.md tables when it has no ROUTER.md, with the first-column rule. Also
  update every README statement that says a root `ROUTER.md` is required so it says "a
  root `ROUTER.md`, or an `AGENTS.md` with path tables": the Usage intro, the
  inside-wheelchair hook paragraph ("a repo without a root `ROUTER.md` gets no bootstrap
  and no routing"), and the router-request section (say that in an AGENTS.md repo the
  agent updates the AGENTS.md tables and no contributing-guide rule is added).

### S7. Tests (all new tests use deterministic strategies, no network)

- `tests/test_parser.py`: `parse_agents_router` on fixtures covering: backtick path;
  several backtick paths in one first cell → one entry each, same description;
  link-only first cell (`[guide](docs/guide.md)` → file entry); the folder's own
  `AGENTS.md` named in a row → skipped;
  directory with trailing `/`; existing directory without `/`; file; non-existent path
  skipped; `docs/plans/<slug>/` skipped; Kind-first table row skipped; `—` cell dropped
  from description; table without separator ignored; prose-only file → no entries;
  duplicate path merged; escaped `\|` inside a cell.
- `tests/test_router.py`: `load_router` precedence (both present → ROUTER.md), prose-only
  AGENTS.md → `None`, root error message when neither (existing tests unchanged), an
  `AGENTS.md` symlink pointing outside the repository → never read, treated as absent;
  `router_path` returns a malformed ROUTER.md without parsing it.
- `tests/test_engine.py`: a fixture tree shaped like wheelchair — root AGENTS.md with a
  "Where to go" table (`machine/`, `viewer/`, `protocol/` with router links, a `—` row,
  a `<slug>` row) and a Kind-first Layout table; `machine/AGENTS.md` and
  `viewer/AGENTS.md` with `File | Role` tables (viewer listing `app/x.js` into a
  routerless subfolder); `protocol/AGENTS.md` listing `app/` and
  `protocol/app/AGENTS.md` with a three-column table. With a strategy that picks by
  path, single-route reaches `machine/service.js`, `viewer/app/x.js` and
  `protocol/app/lead.md`; multi-route reaches all three in one call. No ROUTER.md exists
  in the fixture. Also: AGENTS.md is never offered as an unlisted entry, and a subfolder
  with a usable AGENTS.md is a fallback boundary. In a ROUTER.md-only fixture with a
  prose-only `AGENTS.md` in a routerless folder, that AGENTS.md is still offered as an
  unlisted file and still counts toward routerless eligibility.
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
| D5 | Brace patterns in a path (`test/comparison-{a,b}.test.js` in wheelchair's machine/ and viewer/ routers) | Those test files stay reachable through the unlisted fallback, without descriptions | review-round-2 | Expand one non-nested `{a,b}` group per span |
| D3 | Paths outside a table's first column (wheelchair root "Layout" table) | Same folders are listed in "Where to go" | planning | Multi-path first cells were pulled into the Spec in round 1 |

## Accepted Risks

| Risk | Why accepted | Round |
|------|--------------|-------|

## Check Once Built

| # | What to check | Round |
|---|---------------|-------|

## Review Rounds

### Round 1 — 2026-12-22

**Lanes:** intent: claude / claude-opus-5-5; mechanics: gpt / gpt-6.2-sol; cross-family: yes.

**Input:** `b8483a3` Spec. **Outcome:** unclean.

**Changed since Round 0:** n/a (initial whole-Spec review)

| Lane | Reported | Finding | Lead verdict | Resolution |
|------|----------|---------|--------------|------------|
| intent | minor | Multi-path first cells lose all but the first path | upheld | S2 takes every backtick span; D3 narrowed (Decision 10) |
| intent | minor | Router-path-in-first-column rule serves no real wheelchair row | upheld | Dropped (Decision 8) |
| intent | minor | Prose-only root AGENTS.md with folder tables still asked to create ROUTER.md | upheld | Stated as intended (Decision 9, S4) |
| mechanics | blocking | Excluding every AGENTS.md from fallback changes ROUTER.md repos | upheld | Exclude only a usable AGENTS.md that is the folder's router (S3) |
| mechanics | blocking | Root `None` path loses missing-directory error; existing message tests break | upheld | Directory check first; message keeps "ROUTER.md does not exist" prefix (S1, S3) |
| mechanics | blocking | AGENTS.md symlink outside repo could leak text to OpenRouter | upheld | Containment check before reading (S1, Decision 11) |
| mechanics | minor | Root router lookup must not parse ROUTER.md | upheld | `router_path` uses `is_file()` only (S1) |
| mechanics | minor | Boundary helper used folder as root | upheld | `router_path(folder, root)` always takes real root (S1, S3) |
| mechanics | minor | README statements still say root ROUTER.md required | upheld | S6 lists them |

### Round 2 — 2026-12-22

**Lanes:** intent: claude / claude-opus-5-5; mechanics: gpt / gpt-6.2-sol; cross-family: yes.

**Input:** `5d0f6fb` Spec. **Outcome:** clean.

**Changed since Round 1:** S1 (containment for AGENTS.md; `router_path` replaces `root_router_path`, no parsing of ROUTER.md; error message keeps "ROUTER.md does not exist" prefix); S2 (every backtick path in the first cell; router-path-in-first-column rule dropped); S3 (root directory check first; AGENTS.md excluded from fallback only when it is the folder's router; boundary uses real root; "identical results" scoped to repos with no usable AGENTS.md); S4 (prose-only root AGENTS.md stays bootstrap, Decision 9); S6 (README statements to update); S7 (matching tests); Decisions 8–11; D3 narrowed. Diff: `git diff b8483a3 5d0f6fb -- docs/plans/agents-md-routers/PLAN.md`.

| Lane | Reported | Finding | Lead verdict | Resolution |
|------|----------|---------|--------------|------------|
| intent | minor | Brace-pattern spans silently skipped | upheld | Skipped explicitly; deferred as D5 (Decision 12) |
| intent | minor | First-column path to a subfolder AGENTS.md becomes a file entry | upheld | Stated as intended in S2 |
| mechanics | blocking | S5 hashing reads out-of-repo AGENTS.md symlink targets | downgraded to minor | Only a SHA-256 digest is stored and nothing is sent anywhere, so no content leaks; today's ROUTER.md hashing already follows symlinks. Fixed anyway: S5 skips out-of-repo AGENTS.md |
| intent (out of scope note) | minor | Hook's background refresh in an AGENTS.md repo outside wheelchair prints "router check unavailable" every prompt | upheld | S4: skip `maybe_refresh` without a regular root ROUTER.md |

## Implementation Tasks

| # | Objective | Ownership boundary | Lane | Session id | Validation | Status |
|---|-----------|--------------------|------|-----------|------------|--------|
| T1 | S1, S2, S3 and their S7 tests: `load_router`/`router_path` in router.py, `parse_agents_router` in parser.py, engine traversal and fallback | src/repo_router/router.py, parser.py, engine.py, src/repo_router/ROUTER.md, tests/test_parser.py, tests/test_router.py, tests/test_engine.py, tests/test_multi.py | light (gemini-3.8-flash-low; attempts 1-2 standard gpt-6-luna, gemini-3.8-flash-high) | wc-6748c1d882f5-worker-3 | `PYTHONPATH=src python3 -m pytest tests -q` | done |
| T2 | S4, S5, S6 and their S7 tests: bootstrap, CLI init text, hook routing/bootstrap/refresh skip, router-request variant, benchmark hash, README | src/repo_router/bootstrap.py, cli.py, hook.py, benchmark.py, src/repo_router/ROUTER.md, README.md, tests/test_bootstrap.py, tests/test_cli.py, tests/test_hook_wheelchair.py, tests/test_codex_hook.py, tests/test_benchmark.py | light (gemini-3.8-flash-low; attempt 1 standard gemini-3.8-flash-high) | wc-6748c1d882f5-worker-5 | `PYTHONPATH=src python3 -m pytest tests -q` | done |

## Log

Build accepted: approval 5e216fa1-1ad1-4641-bcab-e7cb1d88a48a
- 2026-12-22 — Decomposed into T1 (core) then T2 (callers, docs); T2 depends on T1's `router_path`, so they run in sequence. Tests run with `PYTHONPATH=src` (no venv; baseline 466 passed).
- 2026-12-22 — T1 attempt 1 (gpt-6-luna) sent back after bigger-scout read: last-cell drop in row split, NUL-byte crash, eager nested-router parse in multi-route, vacuous containment test, missing S7 cases, one false report claim. Rung: rewritten brief, same tier (first failure); same branch via --replaces.
- 2026-12-22 — T1 attempt 2 (gemini-3.8-flash-high): all 16 fixes verified by bigger-scout (containment test proven to fail without the check). One gap, caused by my attempt-2 brief: multi-route now reads nested ROUTER.md at pop instead of at queue time (non-UTF-8 nested router: extra strategy call before the error). Attempt 3: Light transcription brief restoring queue-time read; not an escalation (brief defect, not worker defect).
- 2026-12-22 — Choice: T1, parser.py row split: drops only an empty leading and an empty trailing piece; empty interior cells are dropped from the description.
- 2026-12-22 — Choice: T1, parser.py paths: normalised with `Path(path.rstrip("/")).as_posix()`; `.`, `./`, `///`, `./AGENTS.md` skipped; `./a.py` merges with `a.py`.
- 2026-12-22 — Choice: T1, parser.py: a path ending in `/` that is not a directory is skipped; directory check inside the OSError/RuntimeError/ValueError guard.
- 2026-12-22 — Choice: T1, parser.py: merged duplicates keep the first entry's kind and path; output split into directories then files, each in first-seen order; a path repeated within one cell repeats its description.
- 2026-12-22 — Choice: T1, parser.py: tables inside fenced code blocks are read; links with a title or in angle brackets, and backtick paths with `#fragment`, are skipped.
- 2026-12-22 — Choice: T1, router.py: read errors labelled ROUTER.md or AGENTS.md by filename; `_contained_agents` treats OSError/RuntimeError during resolve as absent; `router_path` and `load_router` each parse AGENTS.md (no caching).
- 2026-12-22 — Choice: T1, engine.py: a routerless target gets an empty RouterDocument; multi-route keeps the root's loaded document in the queue, nested ROUTER.md read at queue time and parsed at pop, AGENTS.md loaded at pop; queue type annotation left as `RouterDocument | None` though it now also holds `str` (cosmetic).
- 2026-12-22 — T1 accepted (band: bigger-scout): merged wc-6748c1d882f5-w1 at 80d32d3 after three attempts; 476 passed on the feature branch.
- 2026-12-22 — T2 attempt 1 (gemini-3.8-flash-high): bigger-scout found no blocking defects (benchmark hash byte-identical for ROUTER.md-only repos by experiment; legacy router-request text equals main). README lines ~150-155 misstate the AGENTS.md behaviour; attempt 2 is a Light transcription fix on the same branch. Two edge cases noted for COMPLETION residual risks (a directory at root ROUTER.md now skips refresh outside wheelchair; dangling root ROUTER.md symlink plus usable AGENTS.md: hook routes, init reports unusable).
- 2026-12-22 — Choice: T2, hook.py `main`: when root ROUTER.md exists but is not a regular file, `router_path` is not consulted (today's skip/no-bootstrap kept), and `maybe_refresh` is skipped.
- 2026-12-22 — Choice: T2, hook.py `router_request_context`: wording of the 7-step AGENTS.md variant (forbids creating ROUTER.md, keeps existing headings and table format, secrets step names AGENTS.md); steps copied from `_ROUTER_STEPS`, not shared; asks to update each existing AGENTS.md's tables, never to create new ones.
- 2026-12-22 — Choice: T2, benchmark.py `_hash_routers`: non-file AGENTS.md skipped; OSError/RuntimeError on resolve treated as outside; ROUTER.md and AGENTS.md sorted together by repo-relative POSIX path (hash for ROUTER.md-only repos verified identical to main); every contained AGENTS.md hashed, including prose-only ones.
- 2026-12-22 — Choice: T2, src/repo_router/ROUTER.md left unchanged (module purposes still accurate; scout agreed).
- 2026-12-22 — Choice: T2, tests/test_hook_wheelchair.py: hard-coded snapshot of the pre-change router-request text for byte-for-byte checks.
- 2026-12-22 — T2 accepted (band: bigger-scout): merged wc-6748c1d882f5-w4 at 14f90a4 after two attempts (attempt 2 README wording, checked against the brief text); 498 passed on the feature branch.
- 2026-12-22 — Integrated checks: 498 passed; manual live routes reached protocol/app/ and machine/service.js. Status verifying; verification attempt 1 with one verifier on gpt and one on gemini (the two families that built).
- 2026-12-22 — Verification attempt 1: GPT unavailable at start ("Could not use gpt; using gemini"); one verifier on gemini-3.8-flash-high, slot 2 omitted.
- 2026-12-22 — Verification attempt 1 PASS on c792bae (gemini verifier, no gaps, 0 rare paths). Project has no `Test picker and full run` heading, so no full run applies.
