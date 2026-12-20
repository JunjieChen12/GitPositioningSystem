---
slug: benchmark
status: ready-for-review   # planning | ready-for-review | approved | implementing | verifying | done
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
- Ship `benchmarks/tasks/gitgps.json` (about 15 tasks against this repo) and `benchmarks/tasks/flask.json` (about 15 tasks against `~/flask` at its current HEAD, recorded in `commit`). Tasks are written like real requests to an agent ("Add a test that the hook skips prompts without a root router"), each labeled with the 1–3 files a developer would need to open, spread across the repo's areas. The flask routers exist only in that local checkout; `benchmarks/ROUTER.md` says so.

### Running a mode
For each task, in file order, each selected mode runs once:
- `keyword`: `route_repository(repo, task, KeywordRoutingStrategy())`.
- `jev`: `route_repository(repo, task, JevRoutingStrategy())`.
- `jev-multi`: `route_repository_multi(repo, task, JevRoutingStrategy(), top_k=4, threshold=0.5, max_nodes=20)` (the prompt hook's settings).
- `max_depth` is the engine default (10).
- Strategies are wrapped by a recording strategy that forwards `decide`/`decide_many` and `decision_metadata`, and per call records elapsed time (`time.perf_counter`) and the strategy's `usage` from `decision_metadata()` after the call. Each hosted call is counted once.
- Per task-mode record: `id`, `mode`, `status`, returned `paths` (single: `[path]` if found, else `[]`), `search_roots` (single: `[search_root]`), `total_seconds` (whole route), `strategy_seconds` (sum of recorded calls), `calls`, `prompt_tokens`, `completion_tokens`, `total_tokens`, `cost` (sum of `usage.cost` when every call reported one, else null), `file_hit`, `area_hit`, `precision` (multi only, else null), `error` (string or null).
- Any exception from routing (Jev errors, `RouterError`, network errors) is caught per task: the record gets `error` set, counts as a miss, and the run continues.
- If no OpenRouter key is available (`openrouter_api_key()` returns None), the Jev modes are skipped with one line saying so; keyword still runs. If no mode is left to run, exit non-zero.

### Scoring
- `file_hit`: some returned path equals an expected file.
- `area_hit`: `file_hit`, or some returned path or search root is a directory that contains an expected file (repo root `""`/`.` does not count).
- `precision` (jev-multi): of returned paths plus search roots, the share that equal or contain an expected file; 0 when none returned.

### Report (stdout)
A header with repository path, task file, Git GPS commit (`git rev-parse HEAD` of the Git GPS checkout when readable, else "unknown") and date. Then per mode: tasks run, file-hit %, area-hit %, average precision (multi), median and slowest `total_seconds`, median strategy share of time, total calls, total tokens, total cost or "not reported", error count. Then a list of misses (task id, mode, what was returned) and errors. With `--compare`, a section per shared mode showing earlier → now for each summary number.

### Results file
`--out` JSON: `{"version": 1, "repository", "tasks_file", "gitgps_commit", "repository_commit", "started_at", "modes": {<mode>: <summary numbers>}, "records": [<per task-mode record>]}`. `--compare` accepts only `version` 1; otherwise exit non-zero with a clear message.

### Docs and routers (repo law)
- README: a short "Benchmark" section with the command, what each number means, and that Jev modes cost money.
- Update `ROUTER.md` (new `benchmarks/` directory), add `benchmarks/ROUTER.md` (tasks folder) and `benchmarks/tasks/ROUTER.md` (each task file), and list `benchmark.py` in `src/repo_router/ROUTER.md` and `test_benchmark.py` in `tests/ROUTER.md`.

### Tests
New `tests/test_benchmark.py`, no network (fake strategies and temporary router trees as in existing tests): task-file validation errors; file/area hit and precision scoring; usage counted once per call for multi routing; per-task error is recorded and the run continues; Jev modes skipped without a key; results file written and `--compare` output; the shipped `benchmarks/tasks/gitgps.json` loads and validates against this repo.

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

## Review Rounds

### Round 1 — 2026-12-20

**Lanes:** intent lens (claude preferred); mechanics lens (other family); cross-family: yes.

**Input:** `f622b1d`. **State:** reserved.

**Changed since Round 0:** n/a (initial whole-Spec review)

| Lane | Reported | Finding | Lead verdict | Resolution |
|------|----------|---------|--------------|------------|

## Implementation Tasks

| # | Objective | Ownership boundary | Lane | Session id | Validation | Status |
|---|-----------|--------------------|------|-----------|------------|--------|

## Log
