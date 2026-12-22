---
slug: unlisted-file-fallback
status: verifying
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
| 11 | Supersedes #6: besides the current folder, unlisted children are gathered from every folder between it and a listed entry ("covered folders"), with paths relative to the current folder (`flask/config.py`). Covered folders are not offered as separate entries. | In real routers like Flask's, `src/ROUTER.md` lists nested `flask/...` paths and `src/flask/` has no router; offering only a bare `flask/` folder would rarely be picked and would lose the router's descriptions. | review-round-1 |
| 12 | A router-less folder is entered only if it has at least one eligible file directly in it. | Prevents dead-end walks into folders holding only subfolders or non-text files (e.g. docs of `.rst`), which would give a worse search root than today. | review-round-1 |
| 13 | Unlisted folder paths end in `/`, like router entries. | Consistent trace and prompt text. | review-round-1 |
| 14 | Supersedes #12: a router-less folder is entered only if it has an eligible file and eligible files are at least half of its regular files. | A docs folder of `.rst` pages with one `conf.py` would otherwise be entered and give a worse answer than today's search root. | review-round-2 |
| 15 | A folder with its own router is never a covered folder; it may be offered as an unlisted folder of its parent. Listed paths leaving `D` add no covered folder. | Settles a contradiction between S2 and a test, and keeps the scan inside the router's folder. | review-round-2 |
| 16 | A covered folder is scanned only if its resolved real path stays inside the repository. | A listed path through a symlinked folder could otherwise send names of files outside the repository to a hosted strategy before the existing route-escape check runs. | review-round-3 |

## Spec

### Flow

The diagram repeats S2 and S3.

```mermaid
flowchart TD
    A[At a folder: read its ROUTER.md entries, if any] --> B[Add real files and folders the router does not list,<br/>from this folder and folders its entries point into]
    B --> C{More than 60 added?}
    C -- yes --> D[Drop the added ones; use router entries only]
    C -- no --> E[Strategy picks one entry]
    D --> E
    E --> F{Picked a file?}
    F -- yes --> G[found, or missing_target if it is not there]
    F -- no, a folder --> H{Folder has a ROUTER.md?}
    H -- yes --> A
    H -- no --> I{Has a usable file, at least half its files usable,<br/>and within 60?}
    I -- yes --> A
    I -- no --> J[missing_router: search from that folder]
```

### S1. Where the change lives
All entry gathering is in `src/repo_router/engine.py`, shared by `route_repository` and
`route_repository_multi`. No strategy chooses or filters unlisted entries itself. Add no new
module file. Strategies keep their interfaces.

### S2. Which entries a folder offers
At each folder `D` the router walk visits (the root included), the list given to the strategy is:

1. The entries parsed from `D`'s `ROUTER.md`, as today, in their existing order
   (directories, then files). For a folder with no `ROUTER.md` this part is empty.
2. Then the **unlisted entries** of `D`'s **covered folders**, in the order below.

**Covered folders.** `D` itself, plus every folder that lies strictly between `D` and a listed
entry of `D`'s router (a listed folder counts too when a deeper listed entry lies inside it).
Example: `~/flask/src/ROUTER.md` lists `flask/app.py`, `flask/sansio/` and
`flask/sansio/app.py`, so `src/`, `src/flask/` and `src/flask/sansio/` are covered folders of
`src/`. Covered folders are found from the listed paths alone. Only listed paths whose
`os.path.normpath` stays inside `D` (not absolute, not starting with `..`) count; others add no
covered folder and are handled by the existing route-escape check when picked. A folder that
has its own `ROUTER.md` (other than `D`) is never a covered folder: nothing inside it is
gathered, and it can be offered only as an ordinary unlisted folder of its parent (below).
Covered folders are walked in order: `D` first, then the rest sorted by path.

**Unlisted entries.** For each covered folder `C`, each **eligible** immediate child of `C`
that is neither a listed entry of `D`'s router nor itself a covered folder. A child folder
with its own `ROUTER.md` is therefore offered as an unlisted folder unless it is listed. Within `C`:
folders first, then files, each sorted by name. Each becomes a `DirectoryEntry` or
`FileEntry` with an empty `description` and a `path` relative to `D`, written like router
entries: `config.py`, `flask/config.py`; a directory path ends in `/` (`flask/json/`).
So at `~/flask/src/`, the strategy sees the 11 described entries and then the unlisted
entries of `src/flask/` (`flask/config.py`, `flask/logging.py`, `flask/sessions.py` and the
rest) and of `src/flask/sansio/` (`flask/sansio/README.md`); `src/flask/` itself is not offered
as a separate folder.

**Listed** means the normalized path matches: compare `os.path.normpath` of the router entry's
path (trailing `/` removed) with the child's path relative to `D`.

**Eligible child** — all of these hold:
- it is a regular file or a directory, and not a symlink (`is_symlink()` false);
- its name does not start with `.`, is not `ROUTER.md`, and a directory's name does not end
  in `.egg-info`;
- `bootstrap._safe_path(<child path relative to the repository root>)` is true (this already
  skips `SKIP_DIRS` such as `node_modules`, `__pycache__`, `build`, and secret-like names);
- a file's suffix (lower-cased) is in `bootstrap.TEXT_SUFFIXES`, or its name is
  `Dockerfile`, `Makefile` or `Procfile`.

**Containment:** before scanning a covered folder `C`, resolve it (`Path.resolve()`); if the
result is not inside the resolved repository root, `C` contributes nothing (a symlinked folder
pointing outside the repository is never listed). A picked target `T` needs no new check: the
existing route-escape check already rejects it before S3 runs.

Children are read with one `os.scandir` per covered folder; no git command runs and no file
is opened. A covered folder that does not exist or cannot be listed (`OSError`) contributes
nothing.

**Cap:** if `D`'s unlisted entries (across all its covered folders) number more than 60,
none are added (part 2 is empty) and `D` behaves exactly as today.

### S3. Walking into a folder that has no router
When the strategy picks a directory entry (listed or unlisted) at target `T`:
- `T` does not exist or is not a directory → `missing_target` with search root = the current
  folder. Single-route currently returns `missing_router` here; change it to match multi-route
  (Decision 10).
- The cycle, `max_depth` and (multi) node-budget checks run as today, unchanged and in the
  same order.
- `T` has a `ROUTER.md` → descend as today.
- `T` has no `ROUTER.md`, at least one eligible **file** directly in it, eligible files make up
  at least half of the regular files directly in it (names starting with `.` not counted), and
  `T`'s unlisted entries are within the cap → descend: `T` becomes the current folder with an empty router part
  (its only covered folder is `T`), depth and `visited` update as for any descent, and routing
  continues with `T`'s unlisted entries (its eligible files and subfolders).
- Otherwise (no `ROUTER.md`, and no eligible file directly in it, mostly ineligible files such
  as a docs folder of `.rst` pages with a `conf.py`, or over the cap) →
  `missing_router` with search root `T`, as today.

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
- `README.md`, in the "ROUTER.md" section: a short paragraph saying that, at each router,
  Git GPS also offers real files and subfolders the router does not list, both in its own
  folder and in the subfolders its entries point into, and walks into a picked folder with no
  router when it has a usable file and at least half its files are usable. These are marked as not described and judged by
  name only; more than 60 such entries at one folder means none are added.
- `src/repo_router/ROUTER.md`: update the `engine.py` description so it also mentions offering
  unlisted files and folders (repo law: a file's purpose changed).

### S7. Tests
Existing tests that encode the old stop (MAP.md §7):
- `tests/test_engine.py` (~218-224) and `tests/test_cli.py` (~252-272): the router-less
  `backend/` holds only the `auth/` folder and no eligible file, so these still return
  `missing_router` under S3. Keep them as they are.
- `tests/test_multi.py` parametrized router-removal test (~261-289): in the `missing_router`
  case, `static/script.js` is now reachable; assert it is returned. In the `empty` case
  (router overwritten with no entries), delete `static/script.js` in that case's setup so the
  test still checks `no_match` for a folder with nothing to offer.
- Any other test whose exact entry list, node count or trace changes because a fixture folder
  holds unlisted children: update the expectation, or make the fixture's router list them
  directly when the test is about something else. Never drop a status case.

Add tests (keyword strategy or a stub strategy; no network):
1. Router-less folder: root lists `pkg/` (no `pkg/ROUTER.md`); `pkg/config.py` exists; a stub
   strategy picking `pkg/` then `config.py` routes `found` to `pkg/config.py`.
2. Unlisted sibling: a folder's router lists `app.py` only; `config.py` exists beside it; the
   strategy receives both, listed first, and can return `config.py`.
3. Covered folder: root router lists `flask/app.py` and `flask/json/` only; `flask/config.py`,
   `flask/json/tag.py` exist. Root entries are the two listed ones then `flask/config.py`;
   `flask/` is not offered; `flask/json/tag.py` is not offered at the root.
4. Covered folder with its own router: root lists `lib/a.py` only, `lib/ROUTER.md` and
   `lib/b.py` exist. Root entries are `lib/a.py` then the unlisted folder `lib/`; `lib/b.py` is
   not offered at the root.
4b. A listed `../outside.py` adds no covered folder, and picking it still raises the existing
   route-escape `RouterError`.
5. Eligibility filters: a symlink, a dot-file, `ROUTER.md`, `__pycache__/`, `x.egg-info/`,
   a `.png` file and a secret-like name (e.g. `id_rsa`) are not offered.
5b. Containment: root lists `ext/a.py` where `ext` is a symlink to a folder outside the
   repository holding `config.py`; the root offers only the listed `ext/a.py`.
6. Cap: 61 eligible unlisted entries add none (router-less → `missing_router`); 60 add all 60.
7. Dead ends, each for both `route_repository` and `route_repository_multi`: a router-less
   folder holding only a subfolder, and one holding `conf.py` plus three `.rst` files, return
   `missing_router` with that folder as search root (multi: in `search_roots` and `branches`).
8. Unchanged when complete: a folder whose router lists every eligible child directly gives
   the strategy exactly the parsed entries.
9. Directory paths: an unlisted folder is offered with a trailing `/`.
10. Single-route: a listed folder that does not exist returns `missing_target`.
11. Jev and Laya rendering: an entry with an empty description renders
   `not described in the router`; a described entry renders unchanged (both Jev methods).
12. Multi-route: a router-less folder's file is returned in `paths`, and a strategy returning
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
reports to the user the change in file-hit rate, median and slowest route time, and
estimated hook timeouts.

### Non-goals
Reading file contents, editing routers, scanning folders other than the covered folders and a router-less target, git-aware
ignore rules, benchmark scoring changes.

## Accepted Risks

| Risk | Why accepted | Round |
|------|--------------|-------|

## Check Once Built

| # | What to check | Round |
|---|---------------|-------|
| 1 | Routing `~/flask` with `jev-multi` (benchmark settings) for a task reaching `src/` (which now carries the unlisted files of `src/flask/`) and `tests/` (28 entries): OpenRouter accepts each request without a payload error, and no route takes over 25 seconds (`estimated hook timeouts 0`). | 1 |

## Review Rounds

### Round 1 — 2026-12-21

**Lanes:** intent: claude / opus-5-5; mechanics: gemini / 3.8-flash-high; cross-family: yes.

**Input:** `57ffad4`. **Outcome:** unclean.

**Changed since Round 0:** n/a (initial whole-Spec review)

| Lane | Reported | Finding | Lead verdict | Resolution |
|------|----------|---------|--------------|------------|
| intent | major | Covered-by-nested-paths folder (`src/flask/`) is offered only as one bare folder; headline Flask files stay hard to reach | upheld | Decision 11; S2 rewritten (covered folders); S7 test 3/4 |
| intent | minor | Spec does not check the "no noticeable slowdown" goal | upheld | S9 reports time and hook timeouts |
| intent | minor | Router-less folders with only subfolders cause dead-end walks | upheld | Decision 12; S3; S7 test 7 |
| mechanics | minor | Trailing `/` on unlisted folder paths unsettled | upheld | Decision 13; S2; S7 test 9 |
| mechanics | minor | `test_multi` `empty` case would lose its `no_match` check | upheld | S7 names the fix |
| mechanics | minor | `test_cli` adjustment unclear | upheld | With Decision 12 those tests stay `missing_router`; S7 says keep them |
| mechanics | minor | Larger requests vs payload limits and the 25 s hook timeout | check-once-built | Check Once Built #1 |

### Round 2 — 2026-12-21

**Lanes:** intent: claude; mechanics: not claude; cross-family: yes.

**Input:** `77df80a`. **Outcome:** unclean.

**Changed since Round 1:** S2 rewritten around "covered folders" (unlisted children of folders between the current folder and its listed entries, paths relative to the current folder, folders with trailing `/`); S3 enters a router-less folder only if it has an eligible file directly in it; S7 tests revised (keep `test_engine`/`test_cli` `missing_router` cases, fix `test_multi` `empty` case, new tests 3, 4, 7, 9); S9 also reports time and hook timeouts; Non-goals wording; Decisions 11–13; Check Once Built #1.

| Lane | Reported | Finding | Lead verdict | Resolution |
|------|----------|---------|--------------|------------|
| intent | major | One eligible file (`conf.py`) lets routing enter a mostly-`.rst` docs folder, worse than today | upheld | Decision 14; S3; S7 test 7 |
| intent | minor | README paragraph describes the old shape | upheld | S6 rewritten |
| mechanics | major | S2 and test 4 contradict on a between-folder with its own router | upheld | Decision 15; S2; S7 test 4 |
| mechanics | minor | Flask example miscounts entries and misses `sansio/README.md`; listed folders as covered folders unclear | upheld | S2 example and covered-folder wording |
| mechanics | minor | `..` listed paths could make the scan leave the folder | upheld | Decision 15; S2; S7 test 4b |
| mechanics | minor | Multi-route `missing_router` coverage could be lost | upheld | S7 test 7 runs for both |

### Round 3 — 2026-12-21

**Lanes:** intent: claude; mechanics: not claude; cross-family: yes.

**Input:** `4b2fc56`. **Outcome:** unclean.

**Changed since Round 2:** S2 covered-folder wording (listed folders with deeper listed entries are covered; folders with their own router are never covered but may be offered as an unlisted folder; listed paths leaving `D` add no covered folder; Flask example corrected); S3 entry rule now also needs eligible files to be at least half of the folder's regular files; S6 README paragraph; S7 tests 4, 4b, 7; Decisions 14–15.

| Lane | Reported | Finding | Lead verdict | Resolution |
|------|----------|---------|--------------|------------|
| intent | minor | S6 README wording narrower than S3 (listed only, "most", "per router") | upheld | S6 reworded |
| mechanics | major | Covered folder reached through a symlink can expose names of files outside the repository to hosted strategies | upheld | Decision 16; S2 containment; S7 test 5b |
| mechanics | minor | Same S6 wording mismatch | upheld | Duplicate of the intent finding; S6 reworded |

### Round 4 — 2026-12-22

**Lanes:** intent: claude; mechanics: not claude; cross-family: yes.

**Input:** `bea59ab`. **Outcome:** clean.

**Changed since Round 3:** S2 gains a containment rule (a covered folder, and a router-less S3 target, is scanned only if its resolved path stays inside the repository; Decision 16); S6 README wording matches S3 ("a picked folder", "at least half", "at one folder"); S7 adds test 5b.

| Lane | Reported | Finding | Lead verdict | Resolution |
|------|----------|---------|--------------|------------|
| intent | minor | Containment sentence about the S3 target is unreachable and clashes with the escape check | upheld | S2 now says the existing escape check covers `T` |
| intent | minor | S6 README omits the "at least one usable file" condition | upheld | S6 reworded |
| mechanics | minor | Test 5b's file name is already filtered, so the test can't catch a missing containment check | upheld | Test 5b uses `config.py` |

## Implementation Tasks

| # | Objective | Ownership boundary | Lane | Session id | Validation | Status |
|---|-----------|--------------------|------|-----------|------------|--------|
| T1 | tricky: engine offers unlisted files/folders and walks router-less folders (S1-S3, S5-S7 except test 11) | src/repo_router/engine.py, src/repo_router/ROUTER.md, README.md, tests/ except test_jev.py/test_laya.py | standard (gpt-6-luna) | wc-c3d8e12b8f66-worker-3 | S8 pytest commands + keyword bench smoke | done |
| T2 | Jev and Laya render empty descriptions as "not described in the router" (S4, S7 test 11) | src/repo_router/jev.py, src/repo_router/laya.py, tests/test_jev.py, tests/test_laya.py | light (gpt-6-luna) | wc-c3d8e12b8f66-worker-2 | pytest tests/test_jev.py tests/test_laya.py | done |
| T3 | Remediation 1: complete S7 tests #4b and #5 (REMEDIATION-1.md) | tests/test_engine.py, tests/test_multi.py | light (gpt-6-luna) | wc-c3d8e12b8f66-worker-4 | pytest -q plus mutation checks | done |

## Log

- 2026-12-22 — Decomposed into T1 (engine, Standard, tricky) and T2 (Jev/Laya rendering, Light); disjoint, run in parallel. Check Once Built #1 is sub-lead-owned (needs merged build and the API key).
- 2026-12-22 — T2 accepted (band: scout): jev.py both methods and laya.py render empty descriptions as 'not described in the router'; 3 payload tests; tests re-run, 37 passed. Worker reported choices: none; scout listed none beyond the brief's literal change.
- 2026-12-22 — T1 attempt 1 sent back (band: self, tricky): the router-less cap check can never fail; folders inside a routed folder are still gathered; `_safe_path` gets only the child's name, not its repo-relative path; single-route checks for a missing folder after the cycle and depth checks; listed paths aren't normpath'd; S7 tests 1, 4, 4b, 6 (part), 7 (single), 8 and 12 are missing. Brief rewritten (same tier, no escalation); attempt 2 is wc-c3d8e12b8f66-worker-3 on the same branch. Attempt 1's choice (S3 ratio counts every non-dot regular file) is consistent with the Spec.
- 2026-12-22 — T1 accepted (band: self, tricky): attempt 2 fixed all six named defects and added S7 tests 1, 4, 4b, 6, 7, 8 and 12 plus checks for defects 3 and 4; I re-ran the suite: 463 passed.
- 2026-12-22 — Choice: T1, engine.py S3 ratio: counts every non-dot, non-symlink regular file directly in the folder, including files rejected by the name or suffix filters.
- 2026-12-22 — Choice: T1, engine.py cap for a router-less target: the 60 limit counts every unlisted entry before the cap (files and folders), via an `apply_cap=False` flag on `_unlisted_entries`.
- 2026-12-22 — Choice: T1, tests/test_multi.py: the cycle case's router now lists `script.js` so the case still tests the cycle; `test_cycle_tracking_is_per_branch` expects 3 found branches because root now offers the unlisted routed folder `shared/`.
- 2026-12-22 — All tasks done; integrated checks and Check Once Built #1 passed (COMPLETION.md). Status → verifying.
- 2026-12-22 — Verification attempt 1 (gemini-3.8-flash-high): FAIL, 2 gaps, both missing S7 test cases (#4b, #5); production code confirmed correct; no rare paths. Check Once Built #1 passed again. Remediation 1 → T3.
- 2026-12-22 — T3 accepted (band: scout): the escape test now records the offered entries and asserts only `../outside.py`; the filter test adds `__pycache__/` and a symlink child. The suite passes on the merge (466 passed, 24 subtests passed in 2.99s). The worker's temporary code changes didn't make the tests fail because the code has more than one guard for each case (for `..`: the normpath check, the containment check and `_safe_path`; for symlinks: `is_symlink` and `is_file(follow_symlinks=False)`). I confirmed on a scratch copy that the escape test still passes with all three `..` guards removed, because `_safe_path` rejects it. The tests check the outcome, which is what the gaps asked for. Worker choices: none; scout listed only trivial test-style choices.
- 2026-12-22 — Verification attempt 2 (gemini-3.8-flash-high): PASS at ae79e11. 0 rare paths. Build result sent to the lead.
