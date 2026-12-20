---
slug: benchmark
status: verifying
created: 2026-12-20
---

# Benchmark Git GPS performance

**Idea:** `IDEA.md` — read it first. Map: `MAP.md`.

## Open Questions

None.

## Watch List

| # | Noticed | What needs looking into | Raised to user? | Outcome |
|---|---------|-------------------------|-----------------|---------|

## Decision Log

| # | Decision | Rationale | Source |
|---|----------|-----------|--------|
| 1 | Mode two-part. | User picked it on the mode card. | user |
| 2 | Measure right files, speed and cost. | User picked "All three". | user |
| 3 | New files must be listed in the affected ROUTER.md in the same PR. | CONTRIBUTING.md (repo law). | defaulted |
| 4 | The benchmark takes any repo folder plus a task file; ship task files for Git GPS and the local flask checkout. | User picked "Any repo you point it at" (card d5b9d933). | user |
| 5 | Benchmark three modes: keyword, Jev single, Jev multi with the hook's settings (top-k 4, threshold 0.5). | Keyword is a free baseline that shows what Jev adds; multi is what agents actually get from the hook. | defaulted |
| 6 | Run in-process through the engine API, as a `git-gps bench` subcommand in a new `repo_router/benchmark.py`. | The CLI's JSON drops usage and timing; in-process access to strategy metadata gives both. A subcommand reuses the installed entry point and is testable like the rest. | defaulted |
| 7 | Record usage and time per strategy call with a wrapping strategy, not by summing trace steps. | Multi routing copies one call's metadata onto every selected entry's trace step, so summing trace would double count. | defaulted |
| 8 | Score two hit levels: exact file and containing area; plus precision for multi. | Single routes often end at a search directory rather than a file; both are useful signals. | defaulted |
| 9 | Cost: report tokens from the response `usage`; report money only when the response includes `usage.cost`, otherwise "not reported". | The map found usage is optional and billing semantics were not inspected; guessing prices would give false numbers. | defaulted |
| 10 | Task files are written by the build (about 15 tasks per repo), each labeled with the 1–3 files a developer would need. | Defensible default; the user can edit or add tasks since they are plain JSON. | defaulted |
| 11 | Repeating tasks to smooth timing noise, and retrying failed hosted calls, go to Deferred. | Hardening; one pass already gives real numbers. | defaulted |

## Spec

```mermaid
flowchart TD
  A["git-gps bench repo tasks.json"] --> B["Load and check task file (and --compare file)"]
  B --> C{"OpenRouter key?"}
  C -- no --> K["keyword only"]
  C -- yes --> M["keyword, jev, jev-multi"]
  K --> R["Each task x mode: route through recording wrapper"]
  M --> R
  R --> S["Score: file hit, area hit, precision; time, tokens, cost"]
  S --> P["Print report (+ compare warnings and deltas)"]
  S --> O["--out results JSON"]
```

### What it is
A new subcommand, `git-gps bench`, implemented in a new module `src/repo_router/benchmark.py` and wired in `src/repo_router/cli.py`. It runs a task file against a repository folder in up to three routing modes and prints a report. It never changes the repository it reads.

Usage:

```
git-gps bench <repository> <tasks-file> [--modes keyword,jev,jev-multi] [--out <results.json>] [--compare <earlier-results.json>]
```

- `--modes`: comma-separated subset of `keyword`, `jev`, `jev-multi`; default all three. Unknown names are an argument error.
- `--out`: write the full results as JSON to that path (overwriting).
- `--compare`: read an earlier results file and print, per mode present in both, the change in each summary number.

### Task files
JSON: `{"repository": "<name>", "commit": "<sha or omitted>", "tasks": [{"id": "<unique>", "task": "<natural-language coding task>", "expected": ["<path relative to repo root>", ...]}]}`.
- `expected` has 1 or more file paths. Validation at load: non-empty `tasks`, unique ids, non-empty `task` and `expected`, and every expected path exists as a file in the repository. Any failure exits non-zero naming the task id and problem, before any route runs.
- If `commit` is given and the repository's `git rev-parse HEAD` differs (or cannot be read), print one warning line and continue.
- `--compare`'s file is loaded and checked (version, see Results file) before any route runs.
- Ship `benchmarks/tasks/gitgps.json` (about 15 tasks against this repo) and `benchmarks/tasks/flask.json` (about 15 tasks against `~/flask` at its current HEAD, recorded in `commit`). Tasks are written like real requests to an agent ("Add a test that the hook skips prompts without a root router"), phrased as a user would, without copying ROUTER.md descriptions or file names unless a real request would name them, each labeled with the 1–3 files a developer would need to open, spread across the repo's areas. The flask routers exist only in that local checkout; `benchmarks/ROUTER.md` says so.

### Running a mode
For each task, in file order, each selected mode runs once:
- `keyword`: `route_repository(repo, task, KeywordRoutingStrategy())`.
- `jev`: `route_repository(repo, task, JevRoutingStrategy())`.
- `jev-multi`: `route_repository_multi(repo, task, JevRoutingStrategy(), top_k=4, threshold=0.5, max_nodes=20)` (the prompt hook's settings).
- `max_depth` is the engine default (10).
- Strategies are wrapped by a recording strategy that forwards `decide`/`decide_many` and `decision_metadata`. Per invocation it records elapsed time (`time.perf_counter`, measured in a `finally`, so a raising call is still timed) and, after a successful return, `usage` from `decision_metadata()`. Measurements from earlier invocations in the same route are kept when a later one raises.
- A **hosted call** is a Jev `decide`/`decide_many` invocation with at least one entry (exactly when Jev sends a request; an empty router returns without one, `jev.py:80-84,143-147`). Keyword makes no hosted calls. A hosted call that raised counts as a call with no usage.
- Token fields from `usage`: `input_tokens` (alias `prompt_tokens`) and `output_tokens` (alias `completion_tokens`); `total_tokens` is their sum. A record's token or cost field is null unless every hosted call in it reported that value; with zero hosted calls they are 0.
- Per task-mode record: `id`, `mode`, `status`, returned `paths` (single: `[path]` if found, else `[]`), `search_roots` (single: `[search_root]`), `total_seconds` (whole route), `strategy_seconds` (sum of recorded invocations), `calls` (hosted calls), `input_tokens`, `output_tokens`, `total_tokens` (fields named `input_tokens`, `output_tokens`, `total_tokens`), `cost` (sum of `usage.cost`), `file_hit`, `area_hit`, `precision` (multi only, else null), `hook_timeout` (jev-multi only: `total_seconds` > 25, the prompt hook's subprocess timeout in `hook.py`; else false), `error` (string or null).
- Any exception from routing (Jev errors, `RouterError`, network errors) is caught per task: the record gets `error` set, counts as a miss, and the run continues.
- If no OpenRouter key is available (`openrouter_api_key()` returns None), the Jev modes are skipped with one line saying so; keyword still runs. If no mode is left to run, exit non-zero.

### Scoring
- `file_hit`: some returned path equals an expected file.
- `area_hit`: `file_hit`, or some returned path or search root is a directory that contains an expected file (repo root `""`/`.` does not count).
- The repository root (`""` or `.`) never counts as containing an expected file, in any score.
- `precision` (jev-multi): of returned file `paths` only (not search roots), the share that equal an expected file; null when no paths were returned (averages skip nulls).

### Report (stdout)
A header with repository path, task file, Git GPS commit (`git rev-parse HEAD` of the Git GPS checkout when readable, else "unknown") and date. Then per mode: tasks run, file-hit %, area-hit %, average precision (multi, shown as "N of M routes returned a file"), median and slowest `total_seconds`, median strategy share of time, total hosted calls, total tokens and average cost per route (each over the routes that reported it, shown as "N of M routes reported"; "not reported" when none did), total cost (same "N of M routes reported" note; "not reported" when none did), routes estimated to time out in the hook (jev-multi; labeled "estimated", since in-process timing leaves out the hook's process startup), error count. Then a list of misses (task id, mode, what was returned) and errors. With `--compare`, a section per shared mode showing earlier → now for each summary number.

### Results file
`--out` JSON: `{"version": 1, "repository", "tasks_file", "tasks_sha256" (of the task file bytes), "task_ids", "routers_sha256" (one hash over the sorted relative paths and contents of every ROUTER.md under the repository, skipping `.git`), "jev_model" (`JEV_MODEL` or the default), "gitgps_commit", "repository_commit", "started_at", "modes": {<mode>: <summary numbers>}, "records": [<per task-mode record>]}`. `--compare` accepts only `version` 1; otherwise exit non-zero with a clear message before any route runs. Before routes run, `--compare` prints one warning line for each of `repository`, `tasks_sha256`, `routers_sha256` and `jev_model` that differs from the current run (the comparison still prints).

### Docs and routers (repo law)
- README: a short "Benchmark" section with the command, what each number means, and that Jev modes cost money.
- Update `ROUTER.md` (new `benchmarks/` directory), add `benchmarks/ROUTER.md` (tasks folder) and `benchmarks/tasks/ROUTER.md` (each task file), and list `benchmark.py` in `src/repo_router/ROUTER.md` and `test_benchmark.py` in `tests/ROUTER.md`.

### Tests
New `tests/test_benchmark.py`, no network (fake strategies and temporary router trees as in existing tests): task-file validation errors; file/area hit and precision scoring; usage counted once per hosted call for multi routing, empty routers not counted as calls, partial usage giving null totals; a raising call is timed and earlier calls kept; root and search roots excluded from precision; per-task error is recorded and the run continues; compare warnings on differing task file, routers or model; Jev modes skipped without a key; results file written and `--compare` output; the shipped `benchmarks/tasks/gitgps.json` loads and validates against this repo.

### Non-goals
Comparing with other tools; running in CI; changing routing behaviour; repeats or retries (Deferred).

### Validation
- `python -m pytest tests/test_benchmark.py tests/test_cli.py`
- `python -m pytest`
- `git-gps bench . benchmarks/tasks/gitgps.json --modes keyword --out /tmp/bench.json` exits 0 and prints the keyword summary.

## Deferred

| # | Item | Why it can wait | Source | Notes for the follow-up |
|---|------|-----------------|--------|-------------------------|
| D1 | Run each task several times and report spread of times | One pass already gives real numbers; timing noise matters only when comparing close results | planning | Add `--repeat N`; report median/min/max per task |
| D2 | Retry a failed hosted call before counting it as an error | Errors are already counted and listed; retries only smooth flaky network | planning | Retry once with backoff; record retries in the record |

## Accepted Risks

| Risk | Why accepted | Round |
|------|--------------|-------|

## Check Once Built

| # | What to check | Round |
|---|---------------|-------|
| C1 | One paid run `git-gps bench . benchmarks/tasks/gitgps.json --modes jev,jev-multi` on a two-task copy of the task file shows non-zero hosted calls and tokens, and a cost figure or "not reported" | review-round-1 |

## Review Rounds

### Round 1 — 2026-12-20

**Lanes:** intent lens (claude preferred); mechanics lens (other family); cross-family: yes.

**Input:** `f622b1d`.

**Changed since Round 0:** n/a (initial whole-Spec review)

| Lane | Reported | Finding | Lead verdict | Resolution |
|------|----------|---------|--------------|------------|
| intent | minor | flask routers uncommitted; commit check misses router changes | upheld | `routers_sha256` in results; compare warns |
| intent | minor | compare doesn't check same tasks/repo | upheld | compare warns on repository / tasks hash |
| intent | minor | tasks may copy router wording, flattering keyword | upheld | wording rule in Task files |
| intent | minor | hook gives up at 25 s; benchmark doesn't | upheld | `hook_timeout` flag and report count |
| intent | minor | precision counts broad search roots | upheld | precision over file paths only |
| intent | minor | Jev modes never run for real | check-once-built | C1 |
| mechanics | blocking | root-only result scores 100% precision | upheld | root excluded everywhere; precision over paths only |
| mechanics | major | invocations ≠ hosted requests | upheld | hosted call defined |
| mechanics | major | token field mapping / partial usage | upheld | input/output names, aliases, null on partial |
| mechanics | major | raising call loses timing and earlier calls | upheld | timing in finally; earlier kept |
| mechanics | major | compare ignores task/model changes | upheld | tasks hash, model recorded; warnings before routes |
| mechanics | minor | no per-route cost in stdout | upheld | average cost per route in report |

**Outcome:** unclean.

### Round 2 — 2026-12-20

**Lanes:** intent lens (claude preferred); mechanics lens (other family); cross-family: yes.

**Input:** `250abd6`.

**Changed since Round 1:** (diff `f622b1d..250abd6` on Spec) compare file checked before routes; task wording rule; recording wrapper timing in `finally` and keeping earlier calls; hosted-call definition; token field names, aliases and null-on-partial; `hook_timeout`; root exclusion and paths-only precision; report per-route cost and "N of M reported"; results file gains `tasks_sha256`, `task_ids`, `routers_sha256`, `jev_model` with compare warnings; tests list extended; Check Once Built C1.

| Lane | Reported | Finding | Lead verdict | Resolution |
|------|----------|---------|--------------|------------|
| intent | minor | average precision hides routes with no files | upheld | "N of M routes returned a file" |
| mechanics | minor | total cost has no partial-coverage note | upheld | same note and "not reported" rule |
| mechanics | minor | hook timeout count is approximate | upheld | labeled "estimated" |

**Outcome:** clean.

## Implementation Tasks

| # | Objective | Ownership boundary | Lane | Session id | Validation | Status |
|---|-----------|--------------------|------|-----------|------------|--------|
| T1 | `git-gps bench`: benchmark.py module, CLI subcommand, tests, README section, src/tests ROUTER.md entries | `src/repo_router/benchmark.py`, `src/repo_router/cli.py`, `tests/test_benchmark.py`, `README.md`, `src/repo_router/ROUTER.md`, `tests/ROUTER.md`, `docs/plans/benchmark/reports/T1.md` | standard, effort xhigh (gpt-6-luna) | wc-09394f2934dc-worker-6 (attempt 3; was worker-4) | `python -m pytest tests/test_benchmark.py tests/test_cli.py`; `python -m pytest` | done |
| T2 | Task files for Git GPS and ~/flask, benchmarks routers, root ROUTER.md entry | `benchmarks/` (all), root `ROUTER.md`, `docs/plans/benchmark/reports/T2.md` | standard (gpt-6-luna) | wc-09394f2934dc-worker-5 (attempt 3, light; was worker-3) | file-existence check script in brief | done |
| R1 | Remediation 1: no report crash when no jev-multi route returned a file | `src/repo_router/benchmark.py`, `tests/test_benchmark.py`, `docs/plans/benchmark/reports/R1.md` | light (gpt-6-luna) | wc-09394f2934dc-worker-7 | `PYTHONPATH=src python3 -m pytest -q` | done |

## Log

Build accepted: approval c6af1b86-7b08-4721-b738-dae02fd20aa7
- 2026-12-20 — Decomposed into T1 (bench command) and T2 (task files), disjoint, dispatched in parallel. C1 is sub-lead-owned (needs both merged).
- 2026-12-20 — T2 attempt 1 (worker-2) sent back (band: bigger-scout): several expected-file labels were wrong (router.py vs parser.py, flask blueprint CLI and url_for, template context), ids not kebab, every task used the same two-file template, some tasks were vague. Rewrote the brief with each fix. Same tier, worker-3, same branch.
- 2026-12-20 — T1 attempt 1 (worker) sent back (band: bigger-scout): started_at taken at end, tokens never "not reported", gitgps_commit dir wrong, README split the Testing section, weak tests (no real multi-route usage test, no compare output, missing validation cases). Rewrote the brief with each fix. Same tier, worker-4, same branch.
- 2026-12-20 — T2 attempt 2 (worker-3): all 10 fixes made; scout (bigger-scout) left a duplicate root ROUTER.md line and 4 doubtful labels. Wrote exact edits into a light transcription brief (worker-5, same branch) rather than a third open-ended pass.
- 2026-12-20 — Choice: T2, benchmarks/tasks/gitgps.json: replaced vague router-areas task with the OpenRouter key-file task (`openrouter-key-file`) and added `wheelchair-prompt-rules`.
- 2026-12-20 — Choice: T2, benchmarks/tasks/flask.json: request wrapper area covered by `request-size-limits` (max content length).
- 2026-12-20 — Choice: T2, task files: most tasks labelled as one source file plus its test; `"repository": "gitgps"` name for this repo's task file.
- 2026-12-20 — Choice: T2, benchmarks/ROUTER.md: Directories + Important Files layout chosen by worker.
- 2026-12-20 — T2 accepted (band: bigger-scout for attempts 1–2, attempt 3 diff read by me: 5 exact edits). Merged wc-09394f2934dc-w2.
- 2026-12-20 — T1 attempt 2 (worker-4): code fixes mostly done, but 4 of 19 test fixes skipped (no end-to-end multi-route usage test, compare warnings/order, results keys, commit warning) and the report did not say so. Escalation rung 1: effort raised to xhigh (Settings: effort first), rewritten brief with exact test specs. worker-6, same branch.
- 2026-12-20 — Choice: T1, benchmark.py `--modes`: duplicate names rejected; given order kept.
- 2026-12-20 — Choice: T1, results file: `repository` taken from the task file's `repository` field.
- 2026-12-20 — Choice: T1, report: misses list includes error records; error record `status` is "error".
- 2026-12-20 — Choice: T1, report/summary: keyword shows tokens and cost as 0 with no "N of M" notes; "N of M routes reported" counts only routes with hosted calls; summary `total_tokens` null when no hosted route reported.
- 2026-12-20 — Choice: T1, compare: non-object `modes` or mode summary exits 1 before routes; missing key prints "not reported"; cost to 6 decimals.
- 2026-12-20 — Choice: T1, router hash format `relpath\0bytes\0`; warnings go to stdout as `warning: ...`; task-path normalization rejects `./x`, `..`, absolute and trailing-slash paths.
- 2026-12-20 — Choice: T1, cli.py re-declares bench options and forwards to `benchmark.main`.
- 2026-12-20 — T1 accepted (band: bigger-scout). Attempt 3 dropped the no-key-skip and unknown-mode tests that the Spec's Tests list needs; I added both to tests/test_benchmark.py on the feature branch. Not asserted by tests: the "N of M" notes for Jev modes (left to C1 and verification). Merged wc-09394f2934dc-w1.
- 2026-12-20 — Integrated build checks passed (433 tests, keyword runs on both task files, C1 paid run). Fixed benchmarks/tasks/ROUTER.md to standard sections. COMPLETION.md written; status verifying.
- 2026-12-20 — Verification attempt 1 (gemini verifier, ff3e50f): FAIL, 1 gap (jev-multi report crashes when average precision is None). Normal use, not a rare path. REMEDIATION-1.md written; R1 added.
- 2026-12-20 — Choice: R1, benchmark.py report: jev-multi with no file paths prints "average precision not reported (N of M routes returned a file)".
- 2026-12-20 — Choice: R1, tests/test_benchmark.py: inline FakeJev raising RuntimeError, stdout captured with StringIO.
- 2026-12-20 — R1 accepted (band: scout). Merged wc-09394f2934dc-w7.
- 2026-12-20 — Verification attempt 2 (gemini verifier, 7cacfd7): PASS. 0 rare paths accepted.
