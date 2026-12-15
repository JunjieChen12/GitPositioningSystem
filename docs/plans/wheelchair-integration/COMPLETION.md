---
slug: wheelchair-integration
date: 2026-12-15
implemented-by: "T1 standard→standard xhigh (gpt-6-luna); T2 standard→standard xhigh (gpt-6-luna); T3 standard (gpt-6-luna); integration fixes by sub-lead (claude-opus-5-5)"
verified-by:
  - round: 1
    lane: verifier (gemini-3.8-flash-high)
    checks: gpt-6-luna workers (standard / standard xhigh) + sub-lead integration edits
---

# Completion Report — Git GPS for every wheelchair agent

Written for a hostile reviewer: every claim checkable, no claim without evidence.

```yaml
verified-by:
  - round: 1
    lane: verifier (gemini-3.8-flash-high)
    checks: gpt-6-luna workers (standard / standard xhigh) + sub-lead integration edits
```

## Spec coverage

Line numbers are at the commit this report is committed with.

| Spec item | Origin | Implemented at (file:line) | Validated by |
|-----------|--------|----------------------------|--------------|
| S1 `git-gps hook --host … [--scope user]`, stdin event, same output and fail-open rules | this run | src/repo_router/cli.py:35-41 (dispatched before argparse so bad args still exit 0); src/repo_router/hook.py:226-344 | tests/test_hook_wheelchair.py:119, :145; tests/test_codex_hook.py (existing suite unchanged in meaning); smoke `git-gps hook --host bogus` → exit 0 |
| S1 logic moved into package | this run | src/repo_router/hook.py (whole module; `routing_context` :76, `bootstrap_context` :121, `maybe_refresh` :183) | tests/test_codex_hook.py loads the wrapper and exercises the same API |
| S1 thin wrapper: import package (also repo `src`), else `GIT_GPS_EXECUTABLE`/PATH `git-gps hook <args>` with stdin passed through, else one stderr note, exit 0 | this run | .codex/hooks/gitgps_route.py:9-48 | tests/test_hook_wheelchair.py:179 (copied wrapper run with `python -S -I`) |
| S1 executable under `git-gps hook`: `GIT_GPS_EXECUTABLE`, else running `git-gps`, else PATH | this run | src/repo_router/hook.py:300-308 | tests/test_hook_wheelchair.py:230 (uses `GIT_GPS_EXECUTABLE`); smoke below |
| S2 normalisation (`[wc:role]` header, `[wc:assistant]`/`[wc:project-lead]`, `[wc:follow-through]` onward, final `[wc:style]` block, empty → nothing) | this run | src/repo_router/hook.py:57-73, :285-289 | tests/test_hook_wheelchair.py:31, :35, :47 |
| S2 skip `[wc:` / `[card ` after normalising; normalised text sent to route; nothing skipped outside wheelchair | this run | src/repo_router/hook.py:288 | tests/test_hook_wheelchair.py:60, :84, :290 |
| S3 inside wheelchair, no root ROUTER.md → no output, no routing, exit 0 | this run | src/repo_router/hook.py:309-310 | tests/test_hook_wheelchair.py:127; smoke below |
| S4 inside wheelchair: no stale check, no fixer, whatever `--host` | this run | src/repo_router/hook.py:321 | tests/test_hook_wheelchair.py:230 (matrix, inside-wheelchair rows assert no `stale` and no `Popen`) |
| S5 Git GPS hook entry definition | this run | src/repo_router/hook.py:20-21 | tests/test_hook_wheelchair.py:105; tests/test_install_hooks.py:60, :98 (quoted path and legacy `gitgps_route.py` entries replaced, not duplicated) |
| S5 user-level vs repo registration, unreadable/malformed = none | this run | src/repo_router/hook.py:24-54 | tests/test_hook_wheelchair.py:105, :315 |
| S5 repo-local steps aside when user-level registered; `--scope user` always runs; fixer only outside wheelchair with repo registration | this run | src/repo_router/hook.py:267-274, :320-321 | tests/test_hook_wheelchair.py:230 (16-case matrix) |
| S6 `install-hooks` flags and targets (`--claude-dir`/`--codex-dir` replace defaults, else env var, else `~`) | this run | src/repo_router/cli.py:56-60; src/repo_router/install_hooks.py:25-53 | tests/test_install_hooks.py:135, :154, :369 |
| S6 install: remove all Git GPS entries, drop only groups emptied by removal, append `"<abs>" hook --host <h> --scope user`, timeout 120, Codex `statusMessage`; others preserved in order; idempotent | this run | src/repo_router/install_hooks.py:66-103, :168-179 | tests/test_install_hooks.py:27, :60, :98, :301 |
| S6 malformed / non-object (and wrong-type `hooks`/`UserPromptSubmit`) left untouched, error, nonzero, others processed | this run | src/repo_router/install_hooks.py:56-63, :140-160 | tests/test_install_hooks.py:192, :227 |
| S6 `.bak` before change; unchanged file not rewritten | this run | src/repo_router/install_hooks.py:181-189 | tests/test_install_hooks.py:60, :256 |
| S6 `--uninstall` removes only Git GPS entries | this run | src/repo_router/install_hooks.py:161-167 | tests/test_install_hooks.py:256, :227 |
| S6 one line per target; Codex trust reminder; key warning without value, key never written; `/worktrees/` warning; absolute path of running executable | this run | src/repo_router/install_hooks.py:12-22, :117-127, :190-193 | tests/test_install_hooks.py:323, :339, :356, :387, :405, :421 |
| S7 README "Machine-wide install (and wheelchair)" | this run | README.md:94-151; README.md:178-186 (router upkeep scoped to repos with their own hook, outside wheelchair) | scout read against S7 (Log); `grep -n "Machine-wide install" README.md` → 94 |
| S8 tests and validation commands | this run | tests/test_hook_wheelchair.py, tests/test_install_hooks.py, tests/test_codex_hook.py, tests/test_cli.py, tests/conftest.py:9-13 (tmp HOME, no CLAUDE_CONFIG_DIR / CODEX_HOME / WHEELCHAIR_SESSION_TOKEN for every test) | Validation evidence below |
| Constraint: repo `.claude/settings.json` and `.codex/hooks.json` unchanged | this run (unchanged) | — | `git diff main -- .claude/settings.json .codex/hooks.json` → empty |

## Deviations from plan

- `git-gps hook` is dispatched before argparse (cli.py:35-41) rather than as an ordinary subparser, so that bad or missing hook arguments return 0 instead of argparse's exit 2, which a Claude `UserPromptSubmit` hook treats as "block the prompt". The subparser is still declared so `--help` lists it.
- A repo-local invocation with no valid `--host` cannot know its host, so it never steps aside and keeps today's behaviour (S5 is per host).
- `tests/test_bootstrap.py::test_only_jev_runtime_reads_openrouter_key` now allows `install_hooks.py` to name `OPENROUTER_API_KEY`, limited to one `os.environ.get` presence check plus the warning text, because S6 requires that warning.
- Sub-lead integration edits after merging worker branches (all in the Log): README sentence scoped to wheelchair; missing-key warning names the variable and the `~/.bashrc` reason; Codex `statusMessage` moved from the group onto the hook entry, matching the existing Codex config shape on this machine.

## Routers

- `src/repo_router/ROUTER.md`: added `hook.py` and `install_hooks.py`; the `cli.py` line now mentions hook events and install-hooks. `git-gps stale .` → "Routers are up to date."
- Root `ROUTER.md`: unchanged (no new top-level directory).

## Validation evidence

Run in a fresh venv (`python3 -m venv … && pip install -e . pytest`) at the integrated feature branch, after the last code commit:

```text
$ python -m pytest tests/test_codex_hook.py tests/test_cli.py -q
84 passed in 0.28s
$ python -m pytest tests/test_install_hooks.py -q
22 passed in 0.07s
$ python -m pytest -q
356 passed, 11 subtests passed in 1.25s
$ WHEELCHAIR_SESSION_TOKEN=x python -m pytest -q
356 passed, 11 subtests passed in 1.24s
$ git-gps stale .
Routers are up to date.
```

(The first three ran with `WHEELCHAIR_SESSION_TOKEN` unset; the hook's wheelchair tests live in tests/test_hook_wheelchair.py and run in the full suite.)

End-to-end smoke with a temporary HOME and a fake `git-gps` (`GIT_GPS_EXECUTABLE`) that logs its argv:

```text
== install
<tmp>/home/.claude/settings.json: installed
<tmp>/home/.codex/hooks.json: installed
Trust this hook again in Codex's /hooks menu.
exit 0
<tmp>/home/.claude/settings.json: already up to date
  "command": "\"<venv>/bin/git-gps\" hook --host claude --scope user", "timeout": 120
== repo-local wrapper, user-level installed (expect nothing)
exit 0                                   (no output, no executable call)
== user scope outside wheelchair (repo registers its claude hook)
Git GPS routing context: …
log: stale . --json / route . fix the readme …
== user scope inside wheelchair, "[wc:from x] hi"
exit 0, log empty
== inside wheelchair, "[wc:role] Role: worker\nRead x\n\nfix the readme\n\n[wc:style]\nbe brief"
Git GPS routing context: …
log: route . fix the readme …           (no stale; normalised task only)
== inside wheelchair, repo without ROUTER.md
exit 0, no output
== outside wheelchair, repo without ROUTER.md
Git GPS bootstrap required.
== git-gps hook --host bogus
Git GPS hook: unknown --host; background router refresh disabled.  (routes, exit 0)
== uninstall
<tmp>/home/.claude/settings.json: removed
<tmp>/home/.codex/hooks.json: removed
```

Check Once Built: the plan has no rows.

## Known gaps / residual risks

- A hook command is written with the path in plain double quotes; a git-gps path containing `"`, `$` or a backtick would make a bad command (S6 dictates this format; real install paths do not contain these).
- The output-secret guard in `routing_context` rejects a routing reply that contains the value of any `*TOKEN*` environment variable; inside wheelchair that includes `WHEELCHAIR_SESSION_TOKEN`, whose real value is a long random string, so a collision is not expected.
- Config writes are not atomic; a `.bak` is taken before each change.
- Codex re-trust and the API key in agents' environments remain manual steps (printed by install-hooks and documented in the README).
- Not run against a live Claude Code or Codex session; behaviour is covered by tests and the smoke above.

## Verification

Attempt 1 (commit 675c6c45aa41cf18a282362270ea42cdfa0b59da): VERDICT PASS, no gaps. The verifier re-ran all three S8 commands with WHEELCHAIR_SESSION_TOKEN set and unset (84 / 22 / 356 + 11 subtests passed each way) and repeated an isolated install/hook/uninstall smoke run. No repo full-run applies (no AGENTS.md `Test picker and full run`).

## Remediation rounds

None.
