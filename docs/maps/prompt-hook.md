# Prompt hook map

Checked commit: `09238d0f63f374b13cb5a1a541a05acd7e08c9e4`
Files: `.codex/hooks/gitgps_route.py`, `.codex/hooks.json`, `.claude/settings.json`, `src/repo_router/hook.py`

The checked-in Codex and Claude `UserPromptSubmit` configs discover the Git root, invoke `.codex/hooks/gitgps_route.py --host <codex|claude>`, swallow failures, and set a 120-second wrapper timeout (`.codex/hooks.json:2-13`, `.claude/settings.json:2-13`). `.codex/hooks/gitgps_route.py` is a compatibility wrapper that delegates to `repo_router.hook.main`, falling back to `git-gps hook` with a 30-second timeout if importing `repo_router.hook` fails (`.codex/hooks/gitgps_route.py:25-52`).

```text
prompt event -> check GIT_GPS_FIXER / host / user-scope step-aside
  -> validate prompt/cwd -> normalize wheelchair prompt if WHEELCHAIR_SESSION_TOKEN set
  -> find Git root (3s timeout) -> router request? print instructions
  -> no root router: silent in wheelchair, else print bootstrap instructions
  -> refresh allowed? stale check (10s) + maybe background fixer
  -> route --strategy jev --multi --top-k 4 --threshold 0.5 --json (25s timeout)
  -> validate JSON status/paths -> print context
  -> failure: diagnostic on stderr or silent; exit 0
```

`hook.py` exits immediately when `GIT_GPS_FIXER=1` (`hook.py:289-290`). Inside Wheelchair (`WHEELCHAIR_SESSION_TOKEN` set), it strips wrapper markers, skips `[wc:`/`[card ` prompts, skips silently when root `ROUTER.md` is missing, and disables background refresh (`hook.py:347-354,377-390`). When refresh is allowed, `maybe_refresh` runs `git-gps stale . --json` (10s timeout) and `git rev-parse --git-path gitgps` (3s timeout) before spawning `refresh-routers` detached (`hook.py:245-282`).

Routing executes `[executable, "route", ".", prompt, "--strategy", "jev", "--multi", "--top-k", "4", "--threshold", "0.5", "--json"]` with a 25-second timeout (`hook.py:395-399`). `routing_context` validates the JSON response: stdout at most 65,536 bytes, `status` must be in the hardcoded `STATUSES` set (`found`, `no_match`, `missing_router`, `missing_target`, `max_depth`, `cycle`, `budget_exceeded`), paths non-empty and at most 240 chars with no control characters, relative and inside `repo_root`, existing files for `relevant_paths` and existing dirs for `search_roots`, max 16 per section, and no secret env values echoed (`hook.py:15-17,104-142`). Failures never echo exception text, subprocess stderr, prompt or environment (`hook.py:406-411`).

Not inspected: machine-level `~/.codex/hooks.json` or Claude settings, runtime behavior of Codex/Claude outside repo configs, `install_hooks.py`, and full contents of `tests/test_codex_hook.py` / `tests/test_hook_wheelchair.py` beyond lines referenced in the map.
