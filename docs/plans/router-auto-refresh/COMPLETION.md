---
slug: router-auto-refresh
date: 2026-12-15
implemented-by: "standard / gpt-6-luna (T1, T2 attempt 1, T3 attempt 1); light / gpt-6-luna (T2 attempt 2, T3 attempts 2-4, T4; T3 attempt 4 at effort high); sub-lead: claude-opus-5-5"
verified-by:
  - round: 1
    lane: gemini / gemini-3.8-flash-high (top tier)
    checks: gpt / gpt-6-luna (standard and light)
---

# Completion Report — Keep routers up to date, fixed by the cheapest model

Written for a hostile reviewer: every claim checkable, no claim without evidence.

## Spec coverage

| Spec item | Origin | Implemented at (file:line) | Validated by |
|-----------|--------|----------------------------|--------------|
| S1 Hook starts fixer detached on stale, returns at once, routes as today | this run | `.codex/hooks/gitgps_route.py:126-166` (`maybe_refresh`, `Popen` at :162 with `start_new_session=True`), routing unchanged below it | `tests/test_codex_hook.py` (spawn on stale, routing argv unchanged); real end-to-end run (Check Once Built #1 below) |
| S1 `GIT_GPS_FIXER=1` → hook does nothing | this run | `.codex/hooks/gitgps_route.py:170-171` | `tests/test_codex_hook.py` (marker test, plus real-process test `test_script_entry_point_is_silent_when_fixer_marker_is_set`) |
| S1 No root router → bootstrap unchanged, no check | this run (ordering) / pre-existing (bootstrap) | `.codex/hooks/gitgps_route.py` bootstrap branch before the refresh call | existing bootstrap tests in `tests/test_codex_hook.py` still pass |
| S2 Missing entries in reachable routers; listed dir without router not a finding | this run | `src/repo_router/staleness.py:107-145` (`_reachable`, cycle guard, in-repo containment), `:147-160` (missing) | `tests/test_staleness.py` |
| S2 New paths: candidates from `git ls-files` + check-ignore, `_safe_path`, `TEXT_SUFFIXES`/Dockerfile/Makefile/Procfile, no symlinks, no content reads, only at reachable routed levels, not already listed | this run | `src/repo_router/staleness.py:47-95` (`_git_candidates`), `:161-180` (new) | `tests/test_staleness.py` (incl. `.env.production.json`, `service-account.json`, `Makefile`, orphan router, no content reads) |
| S2 Local and fast | this run | no model/network in `staleness.py` | T1 report: `stale . --json` ≈0.08 s on this repo |
| S3 Snapshot at `$(git rev-parse --git-path gitgps)/snapshot.json`, atomic; first run writes it and reports no new | this run | `src/repo_router/staleness.py:18-45`, `:161-165` | `tests/test_staleness.py` (first-run snapshot) |
| S3 Runner captures candidates at start, writes snapshot only on exit 0 | this run | `src/repo_router/refresh.py:104` (capture), `:126-127` (write on 0) | `tests/test_refresh.py` |
| S4 `git-gps refresh-routers <repo> --host` CLI | this run | `src/repo_router/cli.py:42-44`, `:107-` | `tests/test_refresh.py`; `--host bogus` exits 2 |
| S4 Lock `fixer.lock`, 15-minute abandonment, quiet exit when held, released on every path | this run | `src/repo_router/refresh.py:78-93` (`_take_lock`), `:100-101`, `finally` near :135 | `tests/test_refresh.py` |
| S4 Model: `GIT_GPS_FIXER_MODEL`, else `haiku` / `CODEX_FIXER_MODEL = "gpt-6-luna"` | this run | `src/repo_router/refresh.py:13-24` | `tests/test_refresh.py`; real Codex run accepted `gpt-6-luna` |
| S4 Exact claude and codex argv, env `GIT_GPS_FIXER=1`, cwd root, 10-minute timeout | this run | `src/repo_router/refresh.py:26-36`, `:119-125` | `tests/test_refresh.py` (exact argv, incl. `--permission-mode dontAsk` and `--tools`) |
| S4 Missing CLI → one-line diagnostic, non-zero, recorded | this run | `src/repo_router/refresh.py:28` (`shutil.which`), status 127 | `tests/test_refresh.py` |
| S4 Prompt: findings, ROUTER.md only, minimal edits, significant new paths only, no secrets, nothing else | this run | `src/repo_router/refresh.py:38-59` | `tests/test_refresh.py::test_prompt_mentions_findings_and_scope`; real Claude and Codex runs |
| S4 Run memory: re-check after every run, `last-run.json` with hash of REMAINING findings, time, exit status; hook skips same hash < 1 h | this run | `src/repo_router/refresh.py:107-133`; hook `.codex/hooks/gitgps_route.py:120-124` (hash), `:146-152` (skip) | `tests/test_refresh.py` (remaining-findings hash after success and failure); `tests/test_codex_hook.py` (same hash < 1 h skip, > 1 h and changed hash spawn) |
| S5 `--host claude` / `--host codex` in configs; script parses and validates it | this run | `.claude/settings.json:8`, `.codex/hooks.json:8`; `.codex/hooks/gitgps_route.py:172-198`, entry point `:262` `main(sys.argv[1:])` | `tests/test_codex_hook.py` (config strings, unknown host, real-process `--host bogus`, runpy `__main__` passes `--host claude` to Popen) |
| S5 Order: marker → root → bootstrap → `stale --json` (10 s) → maybe spawn → route | this run | `.codex/hooks/gitgps_route.py:127` (stale, timeout 10), `main` | `tests/test_codex_hook.py` |
| S5 Fail-open with short stderr diagnostic; stdout unchanged; stderr-only spawn note | this run | `.codex/hooks/gitgps_route.py` (`maybe_refresh` wrapped in its own `try/except`) | `tests/test_codex_hook.py` (stale non-zero / timeout / bad JSON / Popen raising → routing still runs); real runs: stdout 0 bytes |
| S6 README: background refresh, files under `.git`, `GIT_GPS_FIXER_MODEL`, `--host`, uncommitted router edits and `git status` | this run | `README.md:120-138` ("Keeping routers up to date") | read against S6 by the T2 scout |
| Validation: four pytest commands | this run | — | pasted below |

No Prior Work items existed.

## Deviations from plan

- None from the Spec's behaviour. Claude Code 2.1.347 prints a notice that the `Write(ROUTER.md)` and `Write(**/ROUTER.md)` allow rules are ignored for file checks, because `Edit(...)` rules cover all file-editing tools. The Spec's argv is kept as written; the notice lands in `fixer.log` only. The real runs confirm that writes to router files (including a new nested router) are allowed and writes to other files are denied.
- The hook's `findings_hash` takes `(missing, new)` lists, not a dict. It hashes the same canonical JSON as `staleness.findings_hash`, so both produce the same hash.

## Routers

- `src/repo_router/ROUTER.md`: now lists `staleness.py` and `refresh.py`, and the `cli.py` description names the staleness check and background refresh (T4).
- The root `ROUTER.md`, `src/ROUTER.md` and the tests are unchanged: no new top-level folder, and `tests/` has no router of its own.

## Validation evidence

Run on the integrated branch (`PYTHONPATH=src` so this worktree's code is the one tested; the venv's editable install points at the main checkout):

```
$ python -m pytest tests/test_codex_hook.py
62 passed in 0.21s
$ python -m pytest tests/test_staleness.py
6 passed in 0.13s
$ python -m pytest tests/test_refresh.py
13 passed in 0.30s
$ python -m pytest
294 passed, 11 subtests passed in 1.06s
```

### Check Once Built #1 (sub-lead-owned, integrated build)

Scratch git repo whose root `ROUTER.md` lists `src/`, a deleted `gone/` and `notes.txt`. `git-gps` was a wrapper running this branch's code. The hook was run through the exact command string from `.claude/settings.json` (`... gitgps_route.py --host claude`), with `OPENROUTER_API_KEY` unset so routing fails open quickly.

```
--- stale before:
{"missing": [{"router": "ROUTER.md", "entry": "gone/"}], "new": []}
exit=0 stdout_bytes=0
Git GPS hook: routers are out of date; refreshing them in the background.
Git GPS hook: routing unavailable; continuing.
{"exit_status":0,"findings_hash":"49510c78…","finished_at":1797297211.95}
-- gone/ — data loaders           (removed from the root ROUTER.md; no other file edited)
--- stale after:
{"missing": [], "new": []}
```

Result: **pass**. The root `ROUTER.md` itself was edited, so the allow pattern matches the root file, and the next `stale --json` shows no missing finding.

Also checked with real runs:

- **Claude permissions** (haiku, Spec flags, `dontAsk`):
  - an edit to the root `ROUTER.md` was applied;
  - an edit to `notes.txt` was denied;
  - a new nested `src/ROUTER.md` was created.
- **New folder** (Claude): a new top-level `loaders/` was reported as `new`. The fixer added `- loaders/ — data loaders; csv_loader.py reads CSV files into lists of rows`, `stale` was clean afterwards, and a further prompt started no fixer (same-findings skip).
- **Codex** (`refresh-routers --host codex`, codex-cli 0.169.1, `gpt-6-luna`), after the prompt fix:
  - the model was accepted and the runner exited 0;
  - `gone/` was removed and `- loaders/ — CSV file loading` added;
  - valid entries were untouched;
  - `stale` was clean afterwards.

## Known gaps / residual risks

- Accepted Risks added during the build (rare paths):
  - a hand-corrupted `last-run.json` (not an object, or a future `finished_at`) stops the hook from starting a fixer;
  - a hand-corrupted `snapshot.json` makes `stale` print a traceback (it still exits 1, and the hook fails open).
- Minor, not fixed:
  - `last-run.json` is not written when the staleness check itself raises inside the runner. The hook's own `stale` call fails first in that case, so no fixer starts.
  - An OSError writing the first snapshot (a read-only `.git`) surfaces as a traceback with a non-zero exit; the hook fails open.
  - Test gaps: no assertion on the hook's byte-identical stdout, and thin tests for runner statuses 124/126.
- The Codex fixer is limited to `ROUTER.md` only by its prompt (an existing Accepted Risk).

## Verification

Attempt 1 (commit `ece2768`): VERDICT PASS, no gaps. The verifier re-ran all four validation commands (62, 6, 13 and 294 passed) and re-ran Check Once Built #1 end to end with a real haiku fixer: pass.

## Remediation rounds

None.
