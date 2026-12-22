---
slug: unlisted-file-fallback
date: 2026-12-22
implemented-by: "T1 standard (gpt / gpt-6-luna, 2 attempts); T2 light (gpt / gpt-6-luna); sub-lead claude-opus-5-5"
verified-by:
  - round: 1
    lane: gemini / gemini-3.8-flash-high
    checks: gpt / gpt-6-luna
  - round: 2
    lane: gemini / gemini-3.8-flash-high
    checks: gpt / gpt-6-luna
---

# Completion Report — Route to files the routers don't list

Written for a hostile reviewer: every claim checkable, no claim without evidence. Line numbers are at the build tip `1ad3f57`.

## Spec coverage

| Spec item | Origin | Implemented at (file:line) | Validated by |
|-----------|--------|----------------------------|--------------|
| S1 All gathering in engine.py, shared, no new module | this run | `src/repo_router/engine.py:17-85` helpers; used at `:146` (single) and `:259` (multi) | whole suite; no new module file in `git diff --stat` |
| S2 Covered folders, unlisted entries, listed matching, eligibility, containment, scandir, cap 60 | this run | `engine.py:48-77` (`_unlisted_entries`: normpath listed set, prefix walk stops at a routed or escaping folder, `D` first then sorted, folders then files, empty description, trailing `/`, cap); `engine.py:23-45` (`_scan_folder`: symlink/dot/egg-info/ROUTER.md/`_safe_path` on repo-relative path/suffix filters, `OSError` → nothing); `engine.py:17-20` (`_eligible_file`) | `tests/test_engine.py`: `test_unlisted_sibling_is_offered_after_listed_entries` (S7 #2), `test_covered_folder_files_are_offered_at_current_level` (#3), `test_router_boundary_and_entries_with_router` and `test_nested_router_boundary_stops_covered_walk` (#4), `test_unlisted_eligibility_filters` (#5), `test_symlinked_covered_folder_does_not_expose_outside_files` (#5b), `test_cap_drops_all_unlisted_entries` and `test_sixty_unlisted_entries_are_offered` (#6), `test_unlisted_directory_path_has_trailing_slash` (#9), `test_safe_path_checks_repository_relative_child`; `tests/test_multi.py`: `test_unlisted_escape_path_adds_no_covered_folder` (#4b) |
| S3 Walking into a router-less folder; missing_target first (Decision 10) | this run | `engine.py:80-85` (`_can_enter_routerless`: containment, ≥1 eligible file, eligible ≥ half of non-dot regular files, uncapped count ≤ 60); single `engine.py:181-198`; multi `engine.py:294-310` | `test_routerless_folder_with_usable_file_can_be_entered`, `test_listed_parent_folder_then_unlisted_file_routes` (#1), `test_routerless_folder_with_only_subfolder_stays_missing_router` and `test_single_routerless_mostly_rst_dead_end` (#7 single), `test_routerless_dead_end_search_root_in_multi` (#7 multi), `test_routerless_61_files_is_missing_router` and `..._multi` (#6), `test_missing_listed_folder_is_missing_target` and `test_single_missing_target_precedes_depth_limit` (#10), `test_routerless_file_returns_path_in_multi` (#12), `test_strategy_cannot_invent_entries` (#12, unchanged) |
| S4 Jev and Laya render empty description | this run | `src/repo_router/jev.py:89` (decide_many), `jev.py:155` (decide), `src/repo_router/laya.py:84` | `tests/test_jev.py:77`, `tests/test_jev.py:87`, `tests/test_laya.py:90` (#11) |
| S5 Statuses, JSON shape, trace, hook unchanged; complete routers give identical entries | this run | no change to `RouteStatus`, `hook.py`, `benchmark.py` (`git diff c0b7a9b..1ad3f57 --stat`) | `test_complete_router_entries_are_passed_unchanged` (#8); `tests/test_codex_hook.py`, `tests/test_hook_wheelchair.py` pass |
| S6 Docs | this run | `README.md:71`; `src/repo_router/ROUTER.md:17` | read |
| S7 Existing-test updates | this run | `tests/test_multi.py` `test_branch_stops_preserve_partial_results` (missing_router case now FOUND with `static/script.js`; empty case deletes `script.js`; cycle case's router lists `script.js`), `test_cycle_tracking_is_per_branch` (root now also offers routed `shared/`); `test_engine.py` and `test_cli.py` backend `missing_router` cases unchanged | suite |
| S8 Validation commands | this run | — | below |

## Deviations from plan

None. Choices not dictated by the Spec, all logged in PLAN.md: the S3 ratio counts every non-dot, non-symlink regular file (including ones rejected by name or suffix); the router-less cap counts files and folders before the cap is applied.

## Routers

`src/repo_router/ROUTER.md`: the `engine.py` line now says it also offers unlisted files and folders (repo law, CONTRIBUTING.md: a file's purpose changed). No files were added, moved or deleted.

## Validation evidence

At `1ad3f57`, venv `~/GitPositioningSystem/.venv/bin/python` with `PYTHONPATH=src`:

- `python -m pytest tests/test_engine.py tests/test_multi.py tests/test_cli.py tests/test_jev.py tests/test_laya.py tests/test_decision.py tests/test_codex_hook.py tests/test_hook_wheelchair.py tests/test_benchmark.py -q` → `378 passed, 20 subtests passed in 2.38s`
- `python -m pytest -q` → `466 passed, 24 subtests passed in 3.31s`
- Bench smoke plus Check Once Built #1, at commit 1ad3f57 (only plan files changed after it): `python -m repo_router bench ~/flask benchmarks/tasks/flask.json --modes keyword,jev-multi`. My `--out` named a folder, so the JSON write failed after both modes finished; the routes and the printed summary are complete:

```text
gitgps_commit: 1ad3f571645f7fbdd82b4c5003239b2256a25414
keyword: 15 tasks; file-hit 20.0%; area-hit 60.0%; median 0.003s; slowest 0.005s; ...; estimated hook timeouts 0; errors 0
jev-multi: 15 tasks; file-hit 53.3%; area-hit 53.3%; average precision 30.5% (11 of 15 routes returned a file); median 0.184s; slowest 0.275s; median strategy share 98.2%; hosted calls 31; retries 0; total tokens 64780 (15 of 15 routes reported); average cost 0.000155; total cost 0.002324; estimated hook timeouts 0; errors 0
```

### Check Once Built

| # | Owner | Result |
|---|-------|--------|
| 1 | sub-lead | **Passed.** jev-multi on ~/flask with benchmark settings (`top_k=4, threshold=0.5, max_nodes=20`), all 15 tasks, including routes through `src/` and `tests/`: 31 hosted calls, 0 errors (so no payload error), 0 retries, slowest route 0.275s (limit 25s), estimated hook timeouts 0. |

## Known gaps / residual risks

- Unlisted entries come from the filesystem with no `.gitignore` check (Decision 7). A large untracked but eligible folder could add noise, up to the 60-entry cap.
- The keyword file-hit rate is unchanged at 20%. Keyword scores unlisted entries on path words only, as S4 intends. The paid comparison (S9) is the lead's job.
- ~/flask was not modified: `git -C ~/flask status` shows only its three existing untracked `ROUTER.md` files.

## Remediation rounds

### Remediation 1 (verification attempt 1, gemini-3.8-flash-high, FAIL with 2 gaps)

Gaps: S7 #4b (the escape test didn't check what was offered) and S7 #5 (the filter test lacked the symlink and `__pycache__/` cases). Both are test-only; the verifier confirmed the production code correct. Fixed by T3 (light, gpt-6-luna):
- `tests/test_multi.py` `test_unlisted_escape_path_adds_no_covered_folder`: the repository is a subfolder, with `outside.py` and `other.py` beside it. A recording strategy asserts that the root offers exactly `["../outside.py"]`, and the `RouterError` is still raised.
- `tests/test_engine.py` `test_unlisted_eligibility_filters`: adds `__pycache__/x.py` and a symlink `link.py`; still offers exactly `["listed.py", "config.py"]`.
- `python -m pytest -q` on the merge: `466 passed, 24 subtests passed in 2.99s`.

### Verification attempt 2: PASS (gemini-3.8-flash-high, commit ae79e11)

All of S1–S8, repo law and both Remediation 1 items re-checked. Full suite 466 passed; keyword bench errors 0; Check Once Built #1 passed again (31 hosted calls, 0 errors, slowest 0.325s, estimated hook timeouts 0). No rare paths were accepted. The repository has no `Test picker and full run` heading, so there is no full run.
