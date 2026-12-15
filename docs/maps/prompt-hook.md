# Prompt hook map

Checked commit: `afba5c06e1d779f5542462e95a96ae1a7af52192`
Files: `.codex/hooks/gitgps_route.py`, `.codex/hooks.json`, `.claude/settings.json`

The checked-in Codex and Claude `UserPromptSubmit` wrappers discover the Git root, invoke the shared script with host values `codex` / `claude`, and swallow failures (`.codex/hooks.json:2-13`, `.claude/settings.json:2-13`). The script resolves `cwd` from event data and chooses `GIT_GPS_EXECUTABLE` or PATH `git-gps` (`.codex/hooks/gitgps_route.py:211-227`). Missing root `ROUTER.md` causes same-turn bootstrap instructions (`:228-233`); otherwise a valid `--host` enables a staleness check and possible background fixer, before Jev multi-routing with top-k 4, threshold .5 and a 25-second timeout (`:237-250`). Wrapper timeout is 120 seconds (`.codex/hooks.json:7-9`).

```text
prompt event -> validate prompt/cwd -> find Git root -> resolve executable
  -> no root router: print bootstrap instructions
  -> host provided: stale check -> maybe background fixer
  -> route -> validate JSON/paths -> print context
  -> failure: diagnostic or empty output; exit 0
```

There is no wheelchair detection or role behavior: `[wc:` prompts are not skipped, and the script does not inspect `WHEELCHAIR_SESSION_TOKEN` or tmux names. The existing machine `~/.codex/hooks.json` was inspected read-only: its global hook sources `~/.bashrc` and invokes `/usr/bin/python3 /home/junjie/GitPositioningSystem/.codex/hooks/gitgps_route.py` without `--host`. Thus it routes prompts but does not run stale checks or start router refresh. Its shell `|| true` and the Python hook's fail-open handling keep routing failures from blocking the prompt.

Bootstrap instructions direct the current agent to create useful routers then route the original task, and prohibit general external model/API use and recursive coding-agent launches (`.codex/hooks/gitgps_route.py:64-117`). `GIT_GPS_FIXER=1` exits before reading stdin (`:169-171`). Hook failures do not echo exception text, subprocess stderr, prompt or environment (`:253-258`). Output validation rejects unsafe/escaping paths, caps content/path size and retains at most 16 existing paths per section (`:19-60`).

Tests cover event validation, root/executable selection, routing arguments/timeouts, bootstrap without writes, fail-open handling, Codex/Claude host flags, fixer marker, host-absent behavior and background refresh suppression (`tests/test_codex_hook.py:22-68,70-215,217-312,314-390`). They do not test wheelchair-specific behavior because none is implemented.

Not inspected: runtime behavior of Codex/Claude beyond repository configurations and tests; machine-level Claude settings.
