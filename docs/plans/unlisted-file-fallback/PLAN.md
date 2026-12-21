---
slug: unlisted-file-fallback
status: ready-for-review   # planning | ready-for-review | approved | implementing | verifying | done
created: 2026-12-21
---

# Route to files the routers don't list

**Idea:** `IDEA.md` — what this is for and why, in plain language. Read it first; it is
the north star this plan serves. Goal and Constraints live there, not here.

**Map:** `MAP.md`.

## Open Questions

None.

## Watch List

| # | Noticed | What needs looking into | Raised to user? | Outcome |
|---|---------|-------------------------|-----------------|---------|

## Decision Log

Append-only. A reversal is a new entry superseding the old, never an edit.

| # | Decision | Rationale | Source |
|---|----------|-----------|--------|
| 1 | Mode: thorough. | User picked it on the mode question. | user |
| 2 | Unlisted files are judged by their path and name only; file contents are never read. | IDEA.md "Not doing" excludes reading code files; names like `config.py` already carry the signal. | defaulted |
| 3 | Every strategy (keyword, Jev, Laya, multi-route Jev) receives the same added entries; no strategy-specific logic. | The engine builds the entry list before calling any strategy (MAP.md §3), so one change covers all. | defaulted |
| 4 | No new route status. A file reached through a disk-filled entry is `found`; a router-less folder with nothing usable on disk still ends as `missing_router`. | A new status would need the hook's hardcoded status list changed (MAP.md §4) and gives the user nothing. | defaulted |
| 5 | Fill both gaps: a listed folder with no `ROUTER.md` gets its real children offered, and a folder with a router also gets its unlisted real children offered, after the listed entries. | Covers all 5 unreachable Flask tasks; Jev still sees which entries the router describes. | user (card 036229d0) |
| 6 | Only immediate children of the current folder are added (files and subfolders), never deeper paths. A deeper unlisted file is reached by picking its unlisted parent folder, which costs one extra hop. | One simple rule for both gaps; no recursive scan on every prompt. | defaulted |
| 7 | Eligible children come from the filesystem with the bootstrap filters (no git subprocess): skip symlinks, dot-names, `ROUTER.md`, `*.egg-info`, anything `bootstrap._safe_path` rejects; files must have a `bootstrap.TEXT_SUFFIXES` suffix or be `Dockerfile`/`Makefile`/`Procfile`. | Reuses the repo's existing safe-path rules (as `staleness.py` does); a git call per folder would add latency to every prompt. | defaulted |
| 8 | If a folder has more than 60 eligible unlisted children, none are added and that folder behaves as today. | Keeps each Jev request small and predictable; huge flat folders are rare in source trees. | defaulted |
| 9 | Unlisted entries carry an empty description; Jev and Laya show them as "not described in the router". Keyword scores them on path words only. This narrows #3: the entries are the same for every strategy, only Jev and Laya render the empty description differently. | Tells Jev which entries are curated without adding words that keyword scoring would match. | defaulted |
| 10 | Single-route now returns `missing_target` (not `missing_router`) when a listed folder does not exist, matching multi-route. | The fallback must not scan a missing folder; aligning with multi-route is the obvious behaviour (MAP.md §1). | defaulted |

## Spec

### S1. Where the change lives
All entry gathering is in `src/repo_router/engine.py`, shared by `route_repository` and
`route_repository_multi`. No strategy chooses or filters unlisted entries itself. Add no new
module file. Strategies keep their interfaces.

### S2. Which entries a folder offers
At each folder the router walk visits (the root included), the list given to the strategy is:

1. The entries parsed from that folder's `ROUTER.md`, as today, in their existing order
   (directories, then files). For a folder with no `ROUTER.md` this part is empty.
2. Then that folder's **eligible unlisted children**, folders first, then files, each sorted
   by name. Each is a `DirectoryEntry` or `FileEntry` whose `path` is the child's name
   (relative to the folder, like router entries) and whose `description` is `""`.

A child of folder `D` is **eligible** when all of these hold:
- it is a regular file or a directory, and not a symlink (`is_symlink()` false);
- its name does not start with `.`, is not `ROUTER.md`, and a directory's name does not end
  in `.egg-info`;
- `bootstrap._safe_path(<child path relative to the repository root>)` is true (this already
  skips `SKIP_DIRS` such as `node_modules`, `__pycache__`, `build`, and secret-like names);
- a file's suffix (lower-cased) is in `bootstrap.TEXT_SUFFIXES`, or its name is
  `Dockerfile`, `Makefile` or `Procfile`.

A child is **unlisted** when no router entry of `D` points at it directly: compare
`os.path.normpath(entry.path)` (a trailing `/` removed) with the child's name. A router entry
naming a deeper path (`flask/app.py`) does not list its parent (`flask/`), so `flask/` is still
offered as an unlisted folder.

Children are read with one `os.scandir` of `D`; no git command runs and no file is opened.
If listing `D` fails with `OSError`, it has no unlisted children.

**Cap:** if `D` has more than 60 eligible unlisted children, it contributes none (part 2 is
empty) and behaves exactly as today.

### S3. Walking into a folder that has no router
When the strategy picks a directory entry (listed or unlisted) at target `T`:
- `T` does not exist or is not a directory → `missing_target` with search root = the current
  folder. Single-route currently returns `missing_router` here; change it to match multi-route
  (Decision 10).
- The cycle, `max_depth` and (multi) node-budget checks run as today, unchanged and in the
  same order.
- `T` has a `ROUTER.md` → descend as today.
- `T` has no `ROUTER.md` but has at least one eligible child under S2 (with the cap) →
  descend: `T` becomes the current folder with an empty router part, depth and `visited`
  update as for any descent, and routing continues with `T`'s unlisted children.
- `T` has no `ROUTER.md` and no eligible children (or is over the cap) → `missing_router`
  with search root `T`, as today.

A picked file entry (listed or unlisted) behaves as today: `found` if it is a file,
otherwise `missing_target`.

Multi-route keeps its rule that a strategy can only return supplied entries, and counts nodes
as today (an extra hop through a router-less folder is one more node).

### S4. How strategies see unlisted entries
- **Jev** (`jev.py`, both `decide` and `decide_many`) and **Laya** (`laya.py`): where they
  build `"<kind> <path>: <description>"`, an entry with an empty description renders as
  `"<kind> <path>: not described in the router"`. Entries with a description render exactly
  as today.
- **Keyword** (`decision.py`): unchanged; an empty description simply adds no description
  hits.
- Router-parsed entries always have a non-empty description (the parser requires one), so
  an empty description means "unlisted".

### S5. What does not change
- Route statuses, JSON output shape, trace format and the prompt hook (`hook.py`), including
  its status list and limits.
- Routing in a folder whose router lists every eligible child directly: the entry list given
  to the strategy is identical to today's.
- `ROUTER.md` files are never written.
- The benchmark and its scoring.

### S6. Docs
- `README.md`, in the "ROUTER.md" section: a short paragraph saying routing also offers a
  folder's real files and subfolders that its router does not list (and folders with no router),
  marked as not described, using names only; folders with more than 60 such entries are not
  expanded.
- `src/repo_router/ROUTER.md`: update the `engine.py` description so it also mentions offering
  unlisted files and folders (repo law: a file's purpose changed).

### S7. Tests
Update the tests that encode the old stop (MAP.md §7):
- `tests/test_engine.py` deleted-router case (~218-224): if the fixture folder still has
  eligible children, assert routing now continues into them; keep a separate case where the
  router-less folder has no eligible children and still returns `missing_router`.
- `tests/test_cli.py` (~252-272): same adjustment for the CLI output, keeping one
  `missing_router` case.
- `tests/test_multi.py` (~261-289): `static/script.js` is now reachable when `static/ROUTER.md`
  is deleted; assert that, and keep a no-eligible-children `missing_router` case.
- Any other test whose exact entry list, node count or trace changes because a fixture folder
  holds unlisted children: update the expectation, or make the fixture's router list them
  directly when the test is about something else.

Add tests (keyword strategy or a stub strategy; no network):
1. Router-less folder: root lists `pkg/` (no `pkg/ROUTER.md`); `pkg/config.py` exists; a task
   about config routes `found` to `pkg/config.py`.
2. Unlisted sibling: a folder's router lists `app.py` only; `config.py` exists beside it; the
   strategy receives both, listed first, and can return `config.py`.
3. Nested listing does not list the parent: root router lists `flask/app.py` only; the root's
   entries include unlisted folder `flask`.
4. Eligibility filters: a symlink, a dot-file, `ROUTER.md`, `__pycache__/`, `x.egg-info/`,
   a `.png` file and a secret-like name (e.g. `.env`, `id_rsa`) are not offered.
5. Cap: a folder with 61 eligible unlisted files adds none (router-less → `missing_router`);
   with 60 it adds all 60.
6. Unchanged when complete: a folder whose router lists every eligible child gives the
   strategy exactly the parsed entries.
7. Single-route: a listed folder that does not exist returns `missing_target`.
8. Jev and Laya rendering: an entry with an empty description renders
   `not described in the router`; a described entry renders unchanged (both Jev methods).
9. Multi-route: a router-less folder's file is returned in `paths`, and a strategy returning
   an entry that was not supplied is still dropped.

### S8. Validation commands
Run from the repository root with the project's virtual environment:
- `python -m pytest tests/test_engine.py tests/test_multi.py tests/test_cli.py tests/test_jev.py tests/test_laya.py tests/test_decision.py tests/test_codex_hook.py tests/test_hook_wheelchair.py tests/test_benchmark.py -q`
- `python -m pytest -q` (the whole suite; it is small and has no paid calls).
- Free benchmark smoke check (no API key needed), if `~/flask` exists:
  `python -m repo_router bench ~/flask benchmarks/tasks/flask.json --modes keyword` completes
  with `errors 0`.

### S9. Measuring the result (lead, after the build; not a gate)
The lead reruns the paid benchmark exactly as on 2026-12-21 (`--modes keyword,jev,jev-multi
--repeat 3` on Flask and on this repository) with `--compare` against those results and
reports the change to the user.

### Non-goals
Reading file contents, editing routers, recursive scans below the current folder, git-aware
ignore rules, benchmark scoring changes.

## Accepted Risks

| Risk | Why accepted | Round |
|------|--------------|-------|

## Review Rounds

### Round 1 — 2026-12-21

**Lanes:** intent: claude / opus-5-5; mechanics: gemini / 3.8-flash-high; cross-family: yes.

**Input:** `57ffad4`. **State:** reserved.

**Changed since Round 0:** n/a (initial whole-Spec review)

| Lane | Reported | Finding | Lead verdict | Resolution |
|------|----------|---------|--------------|------------|

## Implementation Tasks

| # | Objective | Ownership boundary | Lane | Session id | Validation | Status |
|---|-----------|--------------------|------|-----------|------------|--------|

## Log
