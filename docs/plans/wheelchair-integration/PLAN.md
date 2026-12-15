---
slug: wheelchair-integration
status: ready-for-review   # planning | ready-for-review | approved | implementing | verifying | done
created: 2026-12-15
---

# Git GPS for every wheelchair agent

**Idea:** `IDEA.md` — read it first. Map: `MAP.md`.

## Open Questions

## Watch List

| # | Noticed | What needs looking into | Raised to user? | Outcome |
|---|---------|-------------------------|-----------------|---------|
| W1 | Wheelchair may type an agent's first message as `[wc:role] Role: <role>\nRead <prompt file> before responding:` (machine/service.js:2828) with the brief in the file, not the message | Decide how a brief delivered this way gets routed, so "all roles" actually reaches workers/reviewers on every provider | no | Settled by agent: Decision 10 |

## Decision Log

Append-only. A reversal is a new entry superseding the old, never an edit.

| # | Decision | Rationale | Source |
|---|----------|-----------|--------|
| 1 | Mode is thorough | User picked Thorough on the mode question | user |
| 2 | Machine-wide install is a CLI command (`git-gps install-hooks`) that idempotently adds or updates the Git GPS `UserPromptSubmit` entry in `~/.claude/settings.json` and `~/.codex/hooks.json` with the right `--host`, preserving other settings and hooks, and replacing the existing host-less Codex Git GPS entry | One repeatable step is the "one install step" IDEA.md asks for; hand-editing JSON is error-prone | defaulted |
| 3 | The hook logic ships inside the installed package (run as `git-gps hook --host <host>`), so the machine-wide hook does not depend on a repo checkout path; `.codex/hooks/gitgps_route.py` stays as a thin wrapper for repo-local use | Wheelchair deletes thread checkouts; the earlier install broke for exactly this reason | defaulted |
| 4 | When a repo also carries its own Git GPS hook, the user-level hook does nothing in that repo so routing runs once | Avoid double routing calls and double context | defaulted |
| 5 | A wheelchair session is detected by `WHEELCHAIR_SESSION_TOKEN` being set; the role comes from the tmux session name `wc-<12 hex>-<role>[-<n>]`; unknown role is treated as the most restricted (read-only) role | Both are present in every wheelchair session today; failing safe avoids writes | defaulted |
| 6 | Outside wheelchair the hook behaves exactly as now | IDEA.md "What good looks like" | defaulted |
| 7 | Inside wheelchair the hook never runs the stale check and never starts the background router fixer; routers are refreshed by the user outside wheelchair (`git-gps refresh-routers <repo> --host <host>` or a plain Claude/Codex session) | User picked "Don't fix them in wheelchair" (card 4028f7cb); only option that never leaves uncommitted ROUTER.md edits in thread checkouts | user |
| 8 | Every wheelchair role gets routing; the hook skips wheelchair's internal traffic (prompts starting `[wc:from `, `[wc:context `, `[wc:follow-update`, `[wc:init]`, `[card `) | User picked "All of them" (card 4799f680) | user |
| 9 | Inside wheelchair, a repo with no usable root ROUTER.md gets no bootstrap instructions and no routing; the hook stays silent (at most a one-line stderr note). Routers are created outside wheelchair or by a thread asked to do it | User picked "Skip routing until they exist" (card 921cf3c2); keeps each PR about one thing | user |
| 10 | Prompt text is normalised before the skip rules: a leading `[wc:role]` header (everything up to the first blank line) is removed and the rest is the task; a leading `[wc:assistant]` or `[wc:project-lead]` marker is removed; anything from a line `[wc:follow-through]` onward, and a final `[wc:style]` block, is dropped | Wheelchair's Codex, Gemini and Kimi adapters send `[wc:role] ...\n\n<brief>` while Claude sends the brief bare (wheelchair connectors/codex/machine.js:630, kimi/machine.js:550, claude/machine.js:386); this routes the real task on every provider and keeps bookkeeping out of the routing query | defaulted |
| 11 | Supersedes the role part of Decision 5: the role is not needed, because Decisions 7–9 apply to every wheelchair session alike. Wheelchair is detected only by a non-empty `WHEELCHAIR_SESSION_TOKEN` | Simpler; no tmux parsing | defaulted |
| 12 | `install-hooks` writes the absolute path of the installed `git-gps` into the hook command, backs up each file it changes to `<file>.bak`, and has `--uninstall` to remove only Git GPS entries. It never stores the API key; the key still comes from the environment | Survives missing PATH and deleted checkouts; reversible; no secrets on disk | defaulted |

## Spec

Plain Claude Code / Codex sessions behave exactly as today unless a rule below says
otherwise. "Inside wheelchair" means the environment variable `WHEELCHAIR_SESSION_TOKEN`
is set and non-empty.

### S1. Packaged hook command
- New CLI subcommand `git-gps hook --host <claude|codex>` reads the hook event JSON on stdin and does what `.codex/hooks/gitgps_route.py` does today (same output, same fail-open rules, same refusal to echo exceptions, prompt or environment).
- The logic moves into the package (e.g. `src/repo_router/hook.py`). `.codex/hooks/gitgps_route.py` stays, as a thin wrapper that runs the same logic, so existing repo-local configs keep working. It must still work when run with plain `python3` from a repo that has no installed package on `sys.path`: it adds the repo's `src` to the path if `repo_router` cannot be imported, and fails open otherwise.
- When run as `git-gps hook`, the executable used for routing is `GIT_GPS_EXECUTABLE` if set, otherwise the running `git-gps` itself (absolute path), otherwise `git-gps` on PATH.

### S2. Which prompts are routed inside wheelchair
- Normalise the prompt first: remove a leading `[wc:role]` header (all text up to and including the first blank line); remove a leading `[wc:assistant]` or `[wc:project-lead]` marker; drop everything from a line that is exactly `[wc:follow-through]` onward; drop a final `[wc:style]` block. If nothing but whitespace is left, do nothing.
- After normalising, a prompt starting with `[wc:from `, `[wc:context `, `[wc:follow-update`, `[wc:init]` or `[card ` produces no routing and no output.
- Every wheelchair role is routed alike. The normalised text, not the raw prompt, is passed to `git-gps route`.
- Outside wheelchair, the prompt is passed unchanged and nothing is skipped.

### S3. Repos without routers inside wheelchair
- Inside wheelchair, when the repo has no root `ROUTER.md`, the hook prints no bootstrap instructions, runs no routing, and exits 0 (a one-line stderr note is allowed).
- Outside wheelchair, bootstrap behaves exactly as today.

### S4. Router upkeep inside wheelchair
- Inside wheelchair the hook skips the stale check and never launches `git-gps refresh-routers`, whatever `--host` says. Routing still runs against the routers as they are.
- Outside wheelchair, the stale check and background fixer behave exactly as today.

### S5. One hook per prompt
- A hook invoked from a user-level config passes `--scope user` (written by `install-hooks`). With `--scope user`, if the repo's own config for that host already registers Git GPS (`.claude/settings.json` for `claude`, `.codex/hooks.json` for `codex`, any `UserPromptSubmit` command containing `gitgps_route.py` or `git-gps hook`), the hook does nothing.
- An unreadable or malformed repo config counts as not registering Git GPS.

### S6. `git-gps install-hooks`
- `git-gps install-hooks [--host claude|codex|all] [--uninstall]`, default `all`.
- Targets `~/.claude/settings.json` (Claude) and `~/.codex/hooks.json` (Codex). A missing file or parent directory is created; a file that is not a JSON object is left untouched and reported as an error (nonzero exit, other host still processed).
- Install: removes every `UserPromptSubmit` hook entry whose command contains `gitgps_route.py` or `git-gps hook` (dropping a group left empty), then adds one group with a command hook `"<absolute git-gps path>" hook --host <host> --scope user`, `timeout` 120, and for Codex `statusMessage` "Routing prompt with Git GPS". All other keys and hooks are preserved in order. Running it twice gives the same file.
- Before changing a file it copies the old version to `<file>.bak`. An unchanged file is not rewritten.
- `--uninstall` removes only the Git GPS entries described above.
- Prints one line per host: installed, already up to date, removed, or the error. Never prints environment values; never writes `OPENROUTER_API_KEY`.
- The absolute git-gps path is the resolved path of the running executable; if it lives inside a git worktree under a path containing `/worktrees/`, print a warning that the install points at a checkout that may be deleted.

### S7. README
- New section "Machine-wide install (and wheelchair)": install from a long-lived checkout, run `git-gps install-hooks`, make `OPENROUTER_API_KEY` available to agents (e.g. exported in `~/.bashrc`), trust the hook in Codex's `/hooks` menu.
- Describes the wheelchair behaviour (S2–S4) and how to refresh routers by hand: `git-gps refresh-routers <repo> --host claude` from a normal checkout, then commit the ROUTER.md changes.
- Existing per-repo instructions stay.

### S8. Tests and validation
- New tests for: `git-gps hook` parity with the wrapper; wheelchair normalisation and skip rules (each prefix, `[wc:role]` brief extraction, follow-through/style stripping, empty remainder); no bootstrap and no stale check/fixer inside wheelchair with `--host` set; unchanged behaviour outside wheelchair; `--scope user` dedupe; `install-hooks` install/idempotence/backup/uninstall/malformed file/preserving other hooks, using a temporary HOME.
- Validation commands (run from the repo root with the package installed in a venv):
  - `python -m pytest tests/test_codex_hook.py tests/test_cli.py -q`
  - `python -m pytest tests/test_install_hooks.py -q`
  - `python -m pytest -q`

### Non-goals
- No change to wheelchair, to Jev routing, or to the refresh/fixer logic outside wheelchair.
- No per-role behaviour.

## Accepted Risks

| Risk | Why accepted | Round |
|------|--------------|-------|

## Check Once Built

| # | What to check | Round |
|---|---------------|-------|

## Review Rounds

### Round 1 — 2026-12-15

**Lanes:** intent (claude preferred); mechanics (other family); cross-family: yes.

**Input:** `43e61792ceb4d28ade03ebd7070b1661a00029e6`. **State:** reserved.

**Changed since Round 0:** n/a (initial whole-Spec review)

| Lane | Reported | Finding | Lead verdict | Resolution |
|------|----------|---------|--------------|------------|

## Implementation Tasks

| # | Objective | Ownership boundary | Lane | Session id | Validation | Status |
|---|-----------|--------------------|------|-----------|------------|--------|

## Log
