---
slug: benchmark
date: 2026-12-20
implemented-by: "standard gpt-6-luna (T1 attempts 1–2, T2 attempts 1–2); standard gpt-6-luna effort xhigh (T1 attempt 3); light gpt-6-luna (T2 attempt 3); sub-lead claude-opus-5-5 (two tests, tasks router format)"
verified-by:
  - round: 1
    lane: gemini-3.8-flash-high (verifier)
    checks: gpt-6-luna workers
  - round: 2
    lane: gemini-3.8-flash-high (verifier)
    checks: gpt-6-luna workers
---

# Completion Report — Benchmark Git GPS performance

Written for a hostile reviewer: every claim checkable, no claim without evidence.

## Spec coverage

| Spec item | Origin | Implemented at (file:line) | Validated by |
|-----------|--------|----------------------------|--------------|
| `git-gps bench` subcommand wired in CLI | this run | `src/repo_router/cli.py:79-88` | `test_unknown_mode_is_argument_error`; keyword run below |
| `--modes` subset, default all three, unknown → argument error | this run | `src/repo_router/benchmark.py:218-228` | `test_unknown_mode_is_argument_error` |
| `--out` results file | this run | `benchmark.py:262-266` | `test_results_file_has_exact_spec_keys_and_record_fields` |
| `--compare` loaded and version-checked before routes; four warnings before routes | this run | `benchmark.py:235-253` | `test_compare_warns_before_first_route_and_prints_deltas`, `test_compare_modes_must_be_object_before_routes`, `test_compare_missing_summary_key_prints_not_reported` |
| Task file validation before any route (non-empty, unique ids, non-empty task/expected, files exist) | this run | `benchmark.py:69-97` | `test_validation_matrix_prevents_both_route_functions`, `test_task_validation_names_task_and_problem` |
| Commit mismatch → one warning, continue | this run | `benchmark.py:245-246` | `test_commit_mismatch_warns_once_and_continues` |
| Shipped `benchmarks/tasks/gitgps.json` (15 tasks) | this run | `benchmarks/tasks/gitgps.json` | `test_shipped_gitgps_tasks_validate`; keyword run |
| Shipped `benchmarks/tasks/flask.json` (15 tasks, commit d086db8) | this run | `benchmarks/tasks/flask.json` | keyword run against `~/flask` below |
| Modes keyword / jev / jev-multi (top-k 4, threshold 0.5, max_nodes 20) | this run | `benchmark.py:127-142` | `test_multi_jev_usage_is_counted_once_per_hosted_call_end_to_end` (asserts top_k/threshold); C1 |
| Recording wrapper: forwards decide/decide_many/metadata; timing in `finally`; usage after success | this run | `benchmark.py:20-49` | `test_raising_call_is_timed_recorded_and_next_task_continues` |
| Hosted call = Jev call with ≥1 entry; empty router not counted | this run | `benchmark.py:26-35` | `test_multi_jev_usage_is_counted_once_per_hosted_call_end_to_end` (empty router in tree) |
| Token aliases, total = sum, null unless every call reported, 0 with no calls | this run | `benchmark.py:110-125` | `test_usage_aliases_partial_usage_and_zero_hosted_calls`, `test_single_jev_missing_usage_makes_usage_totals_null`, `test_single_jev_sums_usage_per_call_end_to_end` |
| Per task-mode record fields | this run | `benchmark.py:144-150` | `test_results_file_has_exact_spec_keys_and_record_fields` |
| Per-task exceptions caught, run continues | this run | `benchmark.py:127-143` | `test_raising_call_is_timed_recorded_and_next_task_continues` |
| No key → Jev modes skipped with one line; nothing left → non-zero | this run | `benchmark.py:254-258` | `test_jev_modes_skipped_without_key` |
| Scoring: file_hit, area_hit, root excluded, precision over paths only | this run | `benchmark.py:100-107,145` | `test_precision_uses_paths_not_search_roots_and_area_still_uses_roots`, `test_scoring_excludes_repository_root` |
| `hook_timeout` (jev-multi, > 25 s) | this run | `benchmark.py:150` | read only (no test makes a route take 25 s) |
| Report: header, per-mode numbers, "N of M" notes, "not reported", estimated timeouts, misses, errors, compare section | this run | `benchmark.py:153-216` | keyword run and C1 output below; compare tests |
| Results file keys incl. tasks_sha256, routers_sha256 (skips .git), jev_model, started_at at start | this run | `benchmark.py:60-67,247-265` | `test_results_file_has_exact_spec_keys_and_record_fields` |
| README "Benchmark" section | this run | `README.md:275` | read |
| Routers: root, `benchmarks/`, `benchmarks/tasks/`, `src/repo_router/`, `tests/` | this run | see Routers | `git-gps stale .` → up to date |

## Deviations from plan

None in behaviour. Choices the Spec left open, all logged in PLAN.md's Log:
- Keyword prints tokens and cost as 0 with no "N of M" notes. "N of M routes reported" counts only routes that made hosted calls.
- `--modes` rejects duplicate names.
- The results file's `repository` comes from the task file's `repository` field.

## Routers

- `ROUTER.md`: lists `benchmarks/`.
- `benchmarks/ROUTER.md` (new): says the folder holds task sets, and that the flask routers exist only in the local `~/flask` checkout, untracked.
- `benchmarks/tasks/ROUTER.md` (new): lists both task files.
- `src/repo_router/ROUTER.md`: lists `benchmark.py`.
- `tests/ROUTER.md`: lists `test_benchmark.py`.

## Validation evidence

There is no `python` binary on this machine, so every command ran as `PYTHONPATH=src python3 -m ...` on Python 3.14.4. The integrated build is at `f6a14ff`.

`python3 -m pytest -q`:
```
433 passed, 20 subtests passed in 1.55s
```

`git-gps bench . benchmarks/tasks/gitgps.json --modes keyword --out <tmp>/bench.json`, exit 0:
```
keyword: 15 tasks; file-hit 0.0%; area-hit 0.0%; median 0.000s; slowest 0.000s; median strategy share 21.9%; hosted calls 0; total tokens 0; average cost 0.000000; total cost 0.000000; estimated hook timeouts 0; errors 0
```
(Keyword scores 0% on this repo. Its single route stops at the root or at a top-level file. That result is a measurement, not a bug.)

The same command with `--compare <tmp>/bench.json` prints a `routers_sha256` warning (the tasks router changed between the runs) and `earlier -> now` lines, such as `- file_hit_pct: 0.0% -> 0.0%`.

Flask keyword run, `git-gps bench ~/flask benchmarks/tasks/flask.json --modes keyword`, exit 0:
```
keyword: 15 tasks; file-hit 26.7%; area-hit 53.3%; ...; errors 0
```
`git -C ~/flask status --short` before and after shows only `?? ROUTER.md`, `?? src/ROUTER.md`, `?? tests/ROUTER.md`, so `~/flask` was not modified.

### Check Once Built

**C1 (sub-lead-owned): pass.** This was a paid run on a two-task copy of `benchmarks/tasks/gitgps.json`: `git-gps bench . <tmp>/two.json --modes jev,jev-multi --out <tmp>/c1.json`, exit 0, at commit 2538d1c.
```
jev: 2 tasks; file-hit 100.0%; area-hit 100.0%; median 0.193s; slowest 0.237s; median strategy share 99.2%; hosted calls 5; total tokens 3645 (2 of 2 routes reported); average cost 0.000064 (2 of 2 routes reported); total cost 0.000129 (2 of 2 routes reported); estimated hook timeouts 0; errors 0

jev-multi: 2 tasks; file-hit 100.0%; area-hit 100.0%; average precision 25.0% (2 of 2 routes returned a file); median 0.268s; slowest 0.283s; median strategy share 98.4%; hosted calls 7; total tokens 10379 (2 of 2 routes reported); average cost 0.000191 (2 of 2 routes reported); total cost 0.000381 (2 of 2 routes reported); estimated hook timeouts 0; errors 0
```
Per record:
```
parse-router-entries jev:       calls 2, input 1350, output 295, total 1645, cost 5.67e-05
parse-router-entries jev-multi: calls 4, input 5498, output 812, total 6310, cost 0.000230916
route-nested-areas jev:         calls 3, input 1718, output 282, total 2000, cost 7.2156e-05
route-nested-areas jev-multi:   calls 3, input 3585, output 484, total 4069, cost 0.00015057
```
The run made non-zero hosted calls, used non-zero tokens and reported a cost (OpenRouter returned `usage.cost`).

## Known gaps / residual risks

- Python 3.10 was not run locally (only 3.14 is installed). The code avoids 3.11+ features on a read, and CI runs 3.10–3.13.
- No test asserts the "N of M routes reported" notes for the Jev modes. The C1 output above shows them working.
- `hook_timeout` has no test that crosses 25 s. It is a one-line comparison (`benchmark.py:150`).
- The expected-file labels are judgement calls. Two rounds of review corrected them, and they are plain JSON the user can edit.

## Remediation rounds

### Remediation 1 (after verification attempt 1, `ff3e50f`)

Gap: the jev-multi report crashed with a `TypeError` when no route returned a file, because average precision was None. That also stopped `--out` from being written.
Fix (R1, light gpt-6-luna): `src/repo_router/benchmark.py:193` now prints "average precision not reported (N of M routes returned a file)". The test `test_multi_jev_failure_without_file_reports_missing_precision` runs jev-multi with a `decide_many` that raises, then asserts exit 0, the text above, the error, and that the `--out` file was written.
`PYTHONPATH=src python3 -m pytest -q`: `434 passed, 20 subtests passed in 1.66s`.

Verification attempt 2 (gemini-3.8-flash-high) checked `7cacfd7`: PASS. The verifier re-ran both repros for the gap and confirmed they are fixed. 434 tests pass. No full-run section applies, because this project has no `Test picker and full run` heading.
