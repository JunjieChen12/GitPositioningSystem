---
slug: wheelchair-integration
status: verifying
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
| 13 | Supersedes Decision 4: the user-level hook always runs; a repo-local invocation (no `--scope user`) does nothing when a user-level Git GPS hook is installed for its host | Inside wheelchair the repo hook often never runs (Codex trusts hooks per path, so thread checkouts are untrusted; Claude project leads load only user settings), so the user-level hook must be the one that runs | review-round-1 |
| 14 | The user-level hook runs the stale check and background fixer (outside wheelchair) only in repos that register their own Git GPS hook for that host; elsewhere it never starts the fixer | Keeps plain sessions as today: the current global Codex hook has no `--host`, so no fixer runs outside repos that opted in | review-round-1 |
| 15 | The repo-local wrapper imports the package logic, else delegates to `git-gps hook` (via `GIT_GPS_EXECUTABLE` or PATH) passing stdin through; with neither, it fails open | Keeps copied per-repo hooks working in repos without Git GPS source | review-round-1 |
| 16 | `install-hooks` writes to `$CLAUDE_CONFIG_DIR` / `$CODEX_HOME` when set (else `~/.claude` / `~/.codex`) and accepts repeatable `--claude-dir` / `--codex-dir` for extra accounts | Wheelchair runs other accounts with those variables pointing at separate directories | review-round-1 |
| 17 | After normalising, every prompt starting `[wc:` or `[card ` is skipped (replaces Decision 8's fixed list) | A fixed list missed `[wc:aside control`; any remaining `[wc:` prefix is wheelchair traffic | review-round-1 |
| 18 | The machine-wide hook applies to plain (non-wheelchair) Claude Code and Codex sessions too: routing and bootstrap run there as in a repo-local hook; background fixing follows Decision 14. IDEA.md "What good looks like" updated accordingly | User picked "Yes, everywhere" (card 8d4f0188-e429-4d35-905c-1c10b581cef2) | idea-change |

## Spec

Repo-local hooks in plain Claude Code / Codex sessions behave exactly as today unless a
rule below says otherwise. The machine-wide hook also serves plain sessions (Decision 18). "Inside wheelchair" means the environment variable `WHEELCHAIR_SESSION_TOKEN`
is set and non-empty.

### S1. Packaged hook command
- New CLI subcommand `git-gps hook --host <claude|codex> [--scope user]` reads the hook event JSON on stdin and does what `.codex/hooks/gitgps_route.py` does today (same output, same fail-open rules, same refusal to echo exceptions, prompt or environment), plus the rules below.
- The logic moves into the package (e.g. `src/repo_router/hook.py`).
- `.codex/hooks/gitgps_route.py` stays as a thin wrapper so existing repo-local configs keep working: it runs the package logic if `repo_router` imports (trying the repo's own `src` too); otherwise it runs `<GIT_GPS_EXECUTABLE or git-gps on PATH> hook <its own arguments>`, passing stdin through and relaying stdout; with neither available it prints one stderr note and exits 0. This makes it safe to copy into any repo.
- When run as `git-gps hook`, the executable used for routing is `GIT_GPS_EXECUTABLE` if set, otherwise the running `git-gps` itself (absolute path), otherwise `git-gps` on PATH.

### S2. Which prompts are routed inside wheelchair
- Normalise the prompt first: remove a leading `[wc:role]` header (all text up to and including the first blank line); remove a leading `[wc:assistant]` or `[wc:project-lead]` marker; drop everything from a line that is exactly `[wc:follow-through]` onward; drop a final `[wc:style]` block. If nothing but whitespace is left, do nothing.
- After normalising, a prompt starting with `[wc:` or `[card ` produces no routing and no output.
- Every wheelchair role is routed alike. The normalised text, not the raw prompt, is passed to `git-gps route`.
- Outside wheelchair, the prompt is passed unchanged and nothing is skipped.

### S3. Repos without routers inside wheelchair
- Inside wheelchair, when the repo has no root `ROUTER.md`, the hook prints no bootstrap instructions, runs no routing, and exits 0 (a one-line stderr note is allowed).
- Outside wheelchair, bootstrap behaves exactly as today.

### S4. Router upkeep inside wheelchair
- Inside wheelchair the hook skips the stale check and never launches `git-gps refresh-routers`, whatever `--host` says. Routing still runs against the routers as they are.

### S5. User-level and repo-local hooks together
- "Git GPS hook entry": a `UserPromptSubmit` command hook whose command contains `gitgps_route.py`, or matches the regex `git-gps["']?\s+hook\b`.
- "User-level registration" for a host: the host's user config (`$CLAUDE_CONFIG_DIR/settings.json` or `~/.claude/settings.json`; `$CODEX_HOME/hooks.json` or `~/.codex/hooks.json`) has a Git GPS hook entry with `--scope user`. "Repo registration": the repo's `.claude/settings.json` (claude) or `.codex/hooks.json` (codex) has any Git GPS hook entry. Unreadable or malformed files count as no registration.
- Without `--scope user` (repo-local invocation): if a user-level registration exists for the host, do nothing. Otherwise behave as today (with the wheelchair rules).
- With `--scope user`: always run. Outside wheelchair, run the stale check and background fixer only if the repo has a repo registration for the host (that is the repo's opt-in, as today); otherwise never start the fixer. Bootstrap and routing run as today.

### S6. `git-gps install-hooks`
- `git-gps install-hooks [--host claude|codex|all] [--claude-dir DIR]... [--codex-dir DIR]... [--uninstall]`, default `all`.
- Target directories: for Claude, each `--claude-dir`, or if none is given `$CLAUDE_CONFIG_DIR` if set, else `~/.claude`; file `settings.json`. For Codex, each `--codex-dir`, or `$CODEX_HOME`, else `~/.codex`; file `hooks.json`. A missing file or directory is created; a file that is not a JSON object is left untouched and reported as an error (nonzero exit, other targets still processed).
- Install: removes every Git GPS hook entry (S5 definition) from `UserPromptSubmit` (dropping a group left empty), then adds one group with a command hook `"<absolute git-gps path>" hook --host <host> --scope user`, `timeout` 120, and for Codex `statusMessage` "Routing prompt with Git GPS". All other keys and hooks are preserved in order. Running it twice gives the same file.
- Before changing a file it copies the old version to `<file>.bak`. An unchanged file is not rewritten.
- `--uninstall` removes only Git GPS hook entries.
- Prints one line per target: installed, already up to date, removed, or the error. For each Codex target it installs or changes, it also prints that the hook must be trusted (again) in Codex's `/hooks` menu before it runs, since Codex trust is tied to the command. Warns (without printing any value) when `OPENROUTER_API_KEY` is not set in its own environment, since the new hook no longer sources `~/.bashrc` and relies on the key being in the agent's environment. Never writes the key.
- The absolute git-gps path is the resolved path of the running executable; if it contains `/worktrees/`, print a warning that the install points at a checkout that may be deleted.

### S7. README
- New section "Machine-wide install (and wheelchair)": install from a long-lived checkout, run `git-gps install-hooks` (and once per extra account directory with `--claude-dir` / `--codex-dir`), make `OPENROUTER_API_KEY` available in the agents' environment (e.g. exported in `~/.bashrc`, which wheelchair sessions inherit), trust the hook in Codex's `/hooks` menu.
- Describes the wheelchair behaviour (S2–S4), the S5 rules (repo-local copies step aside once the machine-wide hook is installed; background router fixing only in repos that carry their own hook), and how to refresh routers by hand: `git-gps refresh-routers <repo> --host claude` from a normal checkout, then commit the ROUTER.md changes.
- Says that per-repo copies of `gitgps_route.py` from before this change do not know the step-aside or wheelchair rules: update them to the new wrapper (or remove them) after a machine-wide install.
- Existing per-repo instructions stay.

### S8. Tests and validation
- New tests for: `git-gps hook` parity with the wrapper; wrapper fallback to the executable and fail-open; wheelchair normalisation and skip rules (`[wc:` prefixes including `[wc:aside control`, `[card `, `[wc:role]` brief extraction, follow-through/style stripping, empty remainder); no bootstrap and no stale check/fixer inside wheelchair with `--host` set; unchanged behaviour outside wheelchair for repo-local hooks; S5 matrix (user-level present/absent × repo registration present/absent × inside/outside wheelchair); `install-hooks` install/idempotence (including the quoted absolute path)/backup/uninstall/malformed file/preserving other hooks/`CLAUDE_CONFIG_DIR`, `CODEX_HOME` and `--*-dir` targets, using a temporary HOME.
- Validation commands (run from the repo root with the package installed in a venv):
  - `python -m pytest tests/test_codex_hook.py tests/test_cli.py -q`
  - `python -m pytest tests/test_install_hooks.py -q`
  - `python -m pytest -q`

### Flow

```mermaid
flowchart TD
  P[Prompt arrives] --> S{Hook scope}
  S -- repo-local --> U{User-level Git GPS hook installed?}
  U -- yes --> X[Do nothing]
  U -- no --> W
  S -- user --> W{Inside wheelchair?}
  W -- yes --> N[Normalise prompt]
  N --> K{Starts with wc: or card marker, or empty?}
  K -- yes --> X
  K -- no --> R1{Root ROUTER.md?}
  R1 -- no --> X
  R1 -- yes --> RT[Route, no stale check or fixer]
  W -- no --> R2{Root ROUTER.md?}
  R2 -- no --> B[Bootstrap instructions]
  R2 -- yes --> F{Fixer allowed? repo-local with host, or user scope and repo registers its own hook}
  F -- yes --> SC[Stale check, maybe background fixer] --> RT2[Route]
  F -- no --> RT2
```

The diagram repeats S2–S5: a repo-local hook steps aside once a machine-wide one is installed; inside wheelchair only normalised, non-internal prompts in repos with routers are routed, with no bootstrap or fixer; outside wheelchair bootstrap and routing run, and the fixer runs only where allowed.

### Non-goals
- No change to wheelchair, to Jev routing, or to the refresh/fixer logic outside wheelchair.
- No per-role behaviour.
- Antigravity, Kimi and other agent CLIs are not covered (they do not run these hooks).

## Accepted Risks

| Risk | Why accepted | Round |
|------|--------------|-------|

## Check Once Built

| # | What to check | Round |
|---|---------------|-------|

## Review Rounds

### Round 1 — 2026-12-15

**Lanes:** intent (claude preferred); mechanics (other family); cross-family: yes.

**Input:** `43e61792ceb4d28ade03ebd7070b1661a00029e6`.

**Changed since Round 0:** n/a (initial whole-Spec review)

**Outcome:** unclean. Round 1 question answered (card 8d4f0188, Decision 18).

| Lane | Reported | Finding | Lead verdict | Resolution |
|------|----------|---------|--------------|------------|
| mechanics | blocking | Quoted absolute command breaks `git-gps hook` substring match: install not idempotent, uninstall fails | upheld (major) | S5 regex definition; S8 test |
| mechanics | blocking | Dedupe hands off to old repo hooks lacking wheelchair protections | upheld (major) | Decision 13, S5 flip |
| mechanics | blocking | Non-default Codex accounts use separate CODEX_HOME | upheld (major) | Decision 16, S6 targets |
| mechanics | major | Wrapper breaks when copied to repos without the package | upheld | Decision 15, S1 |
| intent | major | Repo hook often never runs in wheelchair (Codex per-path trust; Claude project leads user settings only), so dedupe kills routing | upheld | Decision 13, S5 |
| intent | major | `--host codex` turns on background fixer in all plain Codex sessions | upheld | Decision 14, S5 |
| intent | minor | User-level Claude hook brings bootstrap/routing to all plain Claude sessions | user-decision | Decision 18 |
| intent | minor | Swapped Codex command no longer sources ~/.bashrc for the key | upheld | S6 warning, S7 |
| intent | minor | Other accounts' config dirs | declined | duplicate of mechanics CODEX_HOME finding |
| intent | minor | `[wc:aside control` not skipped | upheld | Decision 17, S2 |

### Round 2 — 2026-12-15

**Lanes:** intent (claude preferred); mechanics (other family); cross-family: yes.

**Input:** `4c75c5e61255f1f1bc5709c7ee9f44b46f5ae5e6`.

**Changed since Round 1:** (diff `git diff 43e61792ceb4 4c75c5e61255 -- docs/plans/wheelchair-integration/`)
- S1: `--scope user`; wrapper falls back to running `git-gps hook` when the package cannot be imported (Decision 15).
- S2: skip any normalised prompt starting `[wc:` or `[card ` (Decision 17).
- S4: trimmed to the inside-wheelchair rule.
- S5: rewritten — Git GPS hook entry regex, user-level vs repo registration, repo-local steps aside when user-level is installed, fixer only where the repo registers its own hook (Decisions 13, 14).
- S6: target dirs honour `CLAUDE_CONFIG_DIR` / `CODEX_HOME` and `--claude-dir` / `--codex-dir` (Decision 16); API-key warning.
- S7, S8, Non-goals updated to match.
- Decision 18 and IDEA "What good looks like": machine-wide hook serves plain sessions too.

| Lane | Reported | Finding | Lead verdict | Resolution |
|------|----------|---------|--------------|------------|
| mechanics | major | Old copied repo-local scripts lack step-aside and wheelchair rules, so both hooks may run | downgraded (minor) | The only copies on this machine are in this repo, which this change replaces with the new wrapper; a stale copy elsewhere is a one-off the README now covers (S7) |
| intent | minor | After install, Codex needs the changed user hook re-trusted, or this repo gets no routing in plain Codex sessions | upheld | S6 prints a trust reminder per Codex target |

**Outcome:** clean. Found 2, resolved 2.

## Implementation Tasks

| # | Objective | Ownership boundary | Lane | Session id | Validation | Status |
|---|-----------|--------------------|------|-----------|------------|--------|
| T1 | Packaged `git-gps hook`, wrapper, wheelchair rules and S5 step-aside (S1–S5) with hook tests; `tricky` | src/repo_router/hook.py, cli.py, src/repo_router/ROUTER.md, .codex/hooks/gitgps_route.py, tests/test_codex_hook.py, tests/test_cli.py, tests/test_hook_*.py | standard, effort xhigh (gpt-6-luna) — rung 1 | wc-fdceaa5ed210-worker-4 | pytest tests/test_codex_hook.py tests/test_cli.py; pytest -q | done |
| T2 | `git-gps install-hooks` (S6) with tests; runs after T1 | src/repo_router/install_hooks.py, cli.py (wiring), src/repo_router/ROUTER.md, tests/test_install_hooks.py | standard, effort xhigh (gpt-6-luna) — rung 1 | wc-fdceaa5ed210-worker-6 | pytest tests/test_install_hooks.py; pytest -q | done |
| T3 | README machine-wide install section (S7) | README.md | standard (gpt-6-luna) | wc-fdceaa5ed210-worker-3 | pytest -q; grep section | done |

## Log
- 2026-12-15 — Decomposed into T1 (hook), T2 (install-hooks, after T1: shares cli.py and imports `is_gitgps_hook_command`), T3 (README, parallel). Check Once Built: none.
- 2026-12-15 — Removed the inline comment from the `status:` line; the build progress parser needs the bare value. T1 and T3 dispatched.
- 2026-12-15 — T3 attempt 1 (worker-2) sent back after scout read: README omitted that wheelchair repos without ROUTER.md get no routing, misdescribed normalisation and `--claude-dir` targeting, invented a rationale, and the report listed no choices though the diff made several. Attempt 2 (worker-3) on a sharpened brief, same branch, same tier.
- 2026-12-15 — T1 attempt 1 (worker) hit its fails-twice guardrail; self read of the 702-line diff found: `git-gps hook` exits 2 on bad args (would block a Claude prompt), `[wc:style]` stripped from the first occurrence instead of the final block, existing tests read the real ~/.claude config, and the wrapper fallback, parity and S5 matrix tests were missing. Brief rewritten; escalation rung 1: same tier, effort raised to xhigh (worker-4), continuing on the same branch.
- 2026-12-15 — T3: worker didn't report its choices; I listed 5.
- 2026-12-15 — Choice: T3, README placement: new section sits between "Claude Code Hook" and "Router bootstrap by Codex".
- 2026-12-15 — Choice: T3, README install block: adds a `cd /path/to/your/long-lived/GitPositioningSystem` line before pip.
- 2026-12-15 — Choice: T3, README wheelchair rules: normalisation presented as a bullet list.
- 2026-12-15 — Choice: T3, README "Keeping routers up to date": opening changed from "On each prompt" to "In repos that carry their own hook registration, outside wheelchair".
- 2026-12-15 — Choice: T3, README no-router wording: "the hook stays silent" (narrower than S3); I replaced it after merge with wording scoped to wheelchair that allows a stderr note and says outside wheelchair is unchanged.
- 2026-12-15 — T3 accepted (band: scout): attempt 2 merged; pytest -q 294 passed re-run by me. The scout found "For other prompts..." could read as applying outside wheelchair; I fixed that one sentence myself after merge.
- 2026-12-15 — Choice: T1, hook.py registration parsing: only `type: command` entries under `hooks.UserPromptSubmit` groups count as registrations.
- 2026-12-15 — Choice: T1, cli.py: a leading `hook` argument is dispatched to `repo_router.hook.main` before argparse runs (argparse REMAINDER still rejects option-form args); any exception there returns 0.
- 2026-12-15 — Choice: T1, wrapper fallback test: runs the copied wrapper with `python -S -I` so `repo_router` cannot be imported.
- 2026-12-15 — Choice: T1, `[wc:style]`: only the last line exactly `[wc:style]` that starts the text or follows a blank line is cut; earlier mentions survive.
- 2026-12-15 — Choice: T1, tests/conftest.py: the autouse fixture now gives every test a tmp HOME and removes CLAUDE_CONFIG_DIR, CODEX_HOME and WHEELCHAIR_SESSION_TOKEN.
- 2026-12-15 — Choice: T1, step-aside: a repo-local invocation without a valid `--host` cannot step aside and keeps today's behaviour (set in the brief).
- 2026-12-15 — T1 accepted (band: self): attempt 2 (worker-4, standard xhigh) merged; re-run by me: focused 123 passed; full suite 334 passed + 11 subtests with WHEELCHAIR_SESSION_TOKEN set and unset.
- 2026-12-15 — T2 dispatched (worker-5).
- 2026-12-15 — T2 attempt 1 (worker-5) hit its fails-twice guardrail on tests/test_bootstrap.py's API-key source scan; bigger-scout read also found wrong-type `hooks`/`UserPromptSubmit` silently overwritten, pre-existing empty groups dropped, executable resolution dependent on PATH, warnings on uninstall, and a vacuous API-key test plus missing idempotence/order/uninstall cases. Brief rewritten; escalation rung 1: same tier, effort xhigh (worker-6), same branch.
- 2026-12-15 — Choice: T2, install_hooks.py: uninstall leaves an empty `hooks.UserPromptSubmit` list and its `hooks` object in place.
- 2026-12-15 — Choice: T2, install_hooks.py: only entries with `type: command` are matched; the shared `is_gitgps_hook_command` is the only matcher.
- 2026-12-15 — Choice: T2, install_hooks.py: pre-existing empty, non-dict or non-list-`hooks` groups are kept; only groups emptied by the removal are dropped.
- 2026-12-15 — Choice: T2, install_hooks.py: wrong-type (including null) `hooks` / `UserPromptSubmit` give a fixed error line on stdout, target untouched, later targets continue, exit nonzero.
- 2026-12-15 — Choice: T2, install_hooks.py: Codex trust reminder is a generic separate line after `installed`, only when the file was written.
- 2026-12-15 — Choice: T2, install_hooks.py: an empty `OPENROUTER_API_KEY` counts as unset.
- 2026-12-15 — Choice: T2, install_hooks.py: injected executable made absolute with `os.path.abspath`, no existence check; uninstall resolves no executable.
- 2026-12-15 — Choice: T2, install_hooks.py: no git-gps found → `git-gps: error: could not locate git-gps executable`, exit 1, nothing written.
- 2026-12-15 — Choice: T2, install_hooks.py: warnings print before the target lines.
- 2026-12-15 — Choice: T2, install_hooks.py: idempotence compares the serialised text with the raw file, so a hand-formatted equivalent file is rewritten (with .bak) once; the Git GPS group always moves to the end.
- 2026-12-15 — Choice: T2, install_hooks.py: JSON written with indent=2, ensure_ascii=False, trailing newline; target dirs are `expanduser`-ed.
- 2026-12-15 — Choice: T2, install_hooks.py: error reasons: `invalid JSON`, `top-level JSON value must be an object`, `could not process file`, `could not resolve target directory`.
- 2026-12-15 — T2: the report listed 9 choices; the scout found 4 more in the diff (error line formats, warning order, idempotence-by-text/group moves to end, JSON/expanduser details), logged above.
- 2026-12-15 — T2 accepted (band: bigger-scout): attempt 2 (worker-6, standard xhigh) merged; re-run by me: focused 49 passed; full suite 356 passed + 11 subtests with token set and unset. After merge I changed the missing-key warning to name `OPENROUTER_API_KEY` and say the hook does not read ~/.bashrc (S6), and relaxed the source-scan test to allow the name twice in install_hooks.py (one `os.environ.get` presence check + the warning text); 356 passed both ways.
- 2026-12-15 — Integrated build: sub-lead moved Codex `statusMessage` onto the hook entry (was on the group; the existing Codex config on this machine has it on the entry). All tasks done; COMPLETION.md written; status verifying.
- 2026-12-15 — Verification attempt 1 (gemini verifier, not the GPT build family): PASS at 675c6c4, no gaps, 0 rare paths. Project not opted into a full run.
