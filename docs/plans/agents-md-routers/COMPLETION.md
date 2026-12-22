---
slug: agents-md-routers
date: 2026-12-22
implemented-by: "T1: standard gpt-6-luna (attempt 1), standard gemini-3.8-flash-high (attempt 2), light gemini-3.8-flash-low (attempt 3); T2: standard gemini-3.8-flash-high (attempt 1), light gemini-3.8-flash-low (attempt 2); sub-lead claude-opus-5-5"
verified-by:
  - round: 1
    lane: verifier gemini-3.8-flash-high (GPT requested, unavailable)
    checks: "standard/light gemini-3.8-flash-high/low (final T1 and T2 code); T1 attempt 1 gpt-6-luna"
---

# Completion Report — Teach Git GPS to read AGENTS.md routers

Written for a hostile reviewer: every claim checkable, no claim without evidence.
Checked commit: the commit that adds this file (code tip `cd117d6`). Tests run with
`PYTHONPATH=src` (no repo venv; CI installs the package with `pip install -e .`).

## Spec coverage

| Spec item | Origin | Implemented at (file:line) | Validated by |
|-----------|--------|----------------------------|--------------|
| S1 `load_router` (ROUTER.md first; contained, regular AGENTS.md with ≥1 entry; unreadable → None) | this run | `src/repo_router/router.py:55`, containment `router.py:29` | `tests/test_router.py` (precedence, prose-only → None, out-of-repo symlink never read — proven to fail with containment removed) |
| S1 `router_path` (ROUTER.md by `is_file()` only, else usable AGENTS.md) | this run | `src/repo_router/router.py:41` | `tests/test_router.py` (malformed ROUTER.md that `parse_router` rejects is still returned) |
| S1 `read_root_router` (missing-directory error kept; message keeps "ROUTER.md does not exist" prefix + "(and there is no usable AGENTS.md)") | this run | `src/repo_router/router.py:12` | existing `tests/test_router.py` message tests unchanged and passing |
| S2 `parse_agents_router` (tables need separator row; `\|` escaping; every backtick span / first link with `#fragment` stripped / whole cell; skip rules incl. `{}` (D5), `..`, absolute, whitespace, nonexistent, outside root, own router file; dir vs file; description join dropping `—`/`-`/empty cells; duplicate merge) | this run | `src/repo_router/parser.py:71` (row split `parser.py:86`) | `tests/test_parser.py` (all S7 cases incl. Kind-first table, standalone dir without `/`, no-closing-pipe row, NUL byte, `./` merge) |
| S3 traversal via `load_router` (single and multi route) | this run | `src/repo_router/engine.py:135,191` (single), `:235,256-260,304-311` (multi; nested ROUTER.md read at queue time, parsed at pop, as on main) | `tests/test_engine.py` wheelchair-shaped fixture (single route reaches `machine/service.js`, `viewer/app/x.js`, `protocol/app/lead.md`; multi reaches all three), `tests/test_multi.py` (unreached malformed nested router; unreadable nested router raises at queue time after 1 strategy call) |
| S3 unlisted fallback: AGENTS.md excluded only when it is the folder's router; boundary = `router_path(folder, root)` | this run | `src/repo_router/engine.py:41,62` | `tests/test_engine.py` (router AGENTS.md never offered; usable-AGENTS.md subfolder is a boundary; prose-only AGENTS.md in ROUTER.md-only fixture still offered and counts for routerless eligibility) |
| S3 identical behaviour for repos without usable AGENTS.md | this run | — | all 466 pre-existing tests pass unchanged; bigger-scout code comparison against main (multi-route read timing restored in T1 attempt 3) |
| S4 bootstrap: usable root AGENTS.md → `router_exists`; prose-only → `router_required`; ROUTER.md handling unchanged | this run | `src/repo_router/bootstrap.py:123` | `tests/test_bootstrap.py:153,179,187,195,204`; live: `bootstrap_repository('/home/junjie/wheelchair')` → `router_exists` |
| S4 CLI `init` text | this run | `src/repo_router/cli.py:109` | `tests/test_bootstrap.py:167`, `tests/test_cli.py` |
| S4 hook: router checks use `router_path`; non-regular root ROUTER.md keeps today's behaviour | this run | `src/repo_router/hook.py:408-412` | `tests/test_hook_wheelchair.py:521,540,560,614`, `tests/test_codex_hook.py:499,512` |
| S4 hook: `maybe_refresh` skipped without regular root ROUTER.md | this run | `src/repo_router/hook.py:425` | `tests/test_hook_wheelchair.py:540`, `tests/test_codex_hook.py:499` |
| S4 `router_request_context` AGENTS.md variant; ROUTER.md / no-router text byte-for-byte | this run | `src/repo_router/hook.py:191` | `tests/test_hook_wheelchair.py:485` (snapshot of pre-change output; scout confirmed it equals main's output), `:494` (variant has no "Create a root ROUTER.md", no CONTRIBUTING step) |
| S5 `_hash_routers` includes contained AGENTS.md; out-of-repo symlink skipped unread | this run | `src/repo_router/benchmark.py:89-109` | `tests/test_benchmark.py` (AGENTS.md change alters hash; out-of-repo symlink skipped); scout experiment: ROUTER.md-only repo hash byte-identical to main |
| S6 repo law: `src/repo_router/ROUTER.md` updated for parser/router/engine purpose change | this run | `src/repo_router/ROUTER.md` (parser.py, router.py, engine.py lines) | diff review |
| S6 README (ROUTER.md section incl. first-column rule; Usage intro; inside-wheelchair paragraph; router-request section) | this run | `README.md:48,88,150-156,179-182` | diff review against S6 |
| S7 tests | this run | listed above | 498 passed |
| Manual live-route check | this run | — | see Validation evidence |

## Deviations from plan

None in behaviour. Choices the Spec left open are logged in PLAN.md's Log (`Choice: T1 …`,
`Choice: T2 …`). Notable: tables inside fenced code blocks are read; Markdown links with a
title or angle brackets are skipped; the AGENTS.md router-request steps are copied from
`_ROUTER_STEPS`, not shared.

## Routers

- `src/repo_router/ROUTER.md`: `engine.py`, `parser.py` and `router.py` entries now say they
  handle AGENTS.md tables too. No files were added, moved or removed. The `hook.py`,
  `bootstrap.py`, `benchmark.py` and `cli.py` descriptions are still accurate, so they are unchanged.
- Root `ROUTER.md`: unchanged (no new top-level paths).

## Validation evidence

```
$ PYTHONPATH=src python3 -m pytest tests -q
498 passed, 26 subtests passed in 2.93s
$ PYTHONPATH=src python3 -m pytest tests/test_parser.py tests/test_router.py tests/test_engine.py -q
50 passed, 4 subtests passed in 0.13s
```
Baseline before the build: 466 passed, 24 subtests.

Manual check (OpenRouter key present; read-only against wheelchair; wheelchair `git status`
identical before and after — its pre-existing `viewer/app/succession.js` edits are not ours):

```
$ PYTHONPATH=src python3 -m repo_router route /home/junjie/wheelchair "Where is the lead role protocol?" --multi --trace
route trace:
. -> protocol/ (0.51)
. -> README.md (0.37)
. -> docs/ (0.36)
protocol -> app/ (0.69)
protocol -> app/project-lead.md (0.45)
protocol -> app/assistant.md (0.38)
protocol/app -> repo-law.md (0.62)
protocol/app -> realism.md (0.58)
protocol/app -> cards.md (0.56)

status: found
relevant paths:
- README.md
- protocol/app/project-lead.md
- protocol/app/assistant.md
- protocol/app/repo-law.md
- protocol/app/realism.md
- protocol/app/cards.md
search roots:
- docs

$ PYTHONPATH=src python3 -m repo_router route /home/junjie/wheelchair "Where are machine service hooks?" --trace
route trace:
. -> machine/
machine -> service.js

status: found
path: machine/service.js
search_root: machine
```
Both reach the expected area (`protocol/app/`, `machine/`) through AGENTS.md alone. The
first does not pick `protocol/app/lead.md` itself; per the Spec this check is recorded, not
graded on exact paths.

Check Once Built: none in the plan.

## Known gaps / residual risks

- A root `ROUTER.md` that is a directory: background refresh outside wheelchair is now skipped
  (`hook.py:425`), where main called it. S4 asks for both "keep today's behaviour" and "skip
  refresh without a regular ROUTER.md"; the second won. Needs a broken setup to hit.
- A dangling root `ROUTER.md` symlink next to a usable AGENTS.md: the hook routes via
  AGENTS.md, while `git-gps init` reports the ROUTER.md unusable (each follows its existing
  rule). Needs a broken setup to hit.
- `router_path` and `load_router` each parse an AGENTS.md; the root may be parsed several
  times per route (no caching). Performance only.
- The multi-route queue type annotation in `engine.py` omits `str` (cosmetic).
- Deferred D1, D2, D3, D5 are not built (see PLAN.md Deferred).

## Remediation rounds

None. Verification attempt 1 (commit c792bae): PASS, no gaps, 0 rare paths accepted.
