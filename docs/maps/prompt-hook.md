# Prompt hook map

Checked commit: `562f4a60b1b1048a9142f46e7349a4221c8a75de`
Files: `.codex/hooks/gitgps_route.py`, `.codex/hooks.json`, `.claude/settings.json`

The Codex and Claude `UserPromptSubmit` command wrappers both find the Git root, run the shared Python hook, and swallow wrapper errors (`.codex/hooks.json:2-13`, `.claude/settings.json:2-13`). The hook ignores malformed/empty event data, discovers the root with a 3-second timeout, and prints bootstrap instructions when the root `ROUTER.md` is absent (`.codex/hooks/gitgps_route.py:118-153`). Otherwise it invokes `git-gps route` with the prompt unchanged as one argv element, Jev multi-routing, top-k 4 and threshold .5, with a 25-second timeout (`.codex/hooks/gitgps_route.py:157-161`). Both wrappers allow 120 seconds total (`.codex/hooks.json:7-9`).

```text
prompt event -> validate prompt/cwd -> find Git root (3s)
  -> missing root ROUTER.md: print same-turn bootstrap instructions
  -> present: git-gps route (25s) -> validate JSON/paths -> print context
  -> any failure -> diagnostic or empty output; exit 0
```

Bootstrap output directs the current agent to inspect source, create root and useful nested routers, honor ignores/secrets/generated/binary exclusions, then route the original task (`.codex/hooks/gitgps_route.py:62-115`). It explicitly prohibits external general model/API calls and recursively launching Codex/Claude (`:107-111`); no cheap-model repair mechanism currently exists. Root discovery and routing failures are fail-open and exception text, subprocess stderr, prompt and environment are not echoed (`:168-173`). Output validation caps response at 65,536 chars and paths at 240 chars, rejects absolute/escaping/control-character paths, keeps only existing files/directories, deduplicates and caps each section at 16 (`:17-59`). If any inherited environment value with KEY/TOKEN/SECRET/PASSWORD/CREDENTIAL in its variable name appears in rendered context, output is rejected (`:55-58`).

Tests mock subprocesses and cover routing argv/timeouts, fail-open behavior, missing-router instructions/no writes, malformed and escaping response paths, returned secret paths, 16-entry bound, Codex config and shared Claude config (`tests/test_codex_hook.py:1-3,53-71,92-111,125-205,220-227,275-297`).

Not inspected: runtime behavior of Codex/Claude beyond the repository configs and tests.
