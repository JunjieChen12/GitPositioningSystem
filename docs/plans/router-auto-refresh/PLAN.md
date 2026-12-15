---
slug: router-auto-refresh
status: verifying
created: 2026-12-15
# adopted-from: <path>   # only when adopted from an external document; omit otherwise
---

# Keep routers up to date, fixed by the cheapest model

**Idea:** `IDEA.md` — what this is for and why, in plain language. Read it first; it is
the north star this plan serves. Goal and Constraints live there, not here, so they don't
get buried as this file grows.

## Open Questions

Ordered by leverage; discussed one at a time. A settled question moves to the Decision
Log and is deleted from here.

_None open._

## Watch List

Things noticed that need looking into — not yet decisions for the user. Written down the
moment they're spotted so they can't be forgotten, surfaced to the user one line at a
time as they appear, and emptied before Stage 1 exits.

Each item ends up settled by the agent (noted in the Log), promoted to an Open Question,
promoted to a Constraint or Accepted Risk, or waved off by the user.

| # | Noticed | What needs looking into | Raised to user? | Outcome |
|---|---------|-------------------------|-----------------|---------|
| 1 | The fixer's own prompt fires the same UserPromptSubmit hook | Must not recurse | no | Settled: Decision 5 (env marker) |
| 2 | Two prompts in quick succession | Must not start two fixers at once | no | Settled: Decision 6 (lock) |
| 3 | Hook must know whether it runs under Codex or Claude Code | To pick the right CLI | no | Settled: Decision 7 (`--host` argument) |

## Decision Log

Append-only. A reversal is a new entry superseding the old, never an edit.

| # | Decision | Rationale | Source |
|---|----------|-----------|--------|
| 1 | The hook itself launches the cheap fixer agent in the background; the user's prompt is routed without waiting, and the fix applies from the next prompt. README's "no nested process" rule changes accordingly. | Only way the main model spends no tokens and no reliance on the main agent following an instruction. (card f3b6d5e6) | user |
| 2 | Out of date = a router lists a path that no longer exists, OR a new folder or source file has appeared that no router mentions (git-ignored, generated, binary and secret files excluded). | User wants new code described, not just dead entries removed. (card b16d4fd3) | user |
| 3 | "New" is judged against a snapshot of the repo's file list saved after the last refresh, kept under the git directory (not committed). With no snapshot, the hook saves one and triggers nothing. | Routers list only important files, so "any unlisted file" would fire on every prompt; a snapshot catches only what was added since. | defaulted |
| 4 | Default fixer model: `haiku` under Claude Code, the smallest model the Codex CLI accepts under Codex; `GIT_GPS_FIXER_MODEL` overrides both. | Cheapest by default; names change over time. (card ca02423f) | user |
| 5 | The fixer runs with `GIT_GPS_FIXER=1` in its environment; the hook exits immediately (no check, no routing, no output) when it is set. | Stops the fixer's own prompt re-triggering the hook. | defaulted |
| 6 | One fixer at a time per repository, via a lock file under the git directory; a lock older than 15 minutes is treated as abandoned. | Avoids duplicate fixers from back-to-back prompts. | defaulted |
| 7 | The hook configs pass `--host claude` (`.claude/settings.json`) or `--host codex` (`.codex/hooks.json`); with no or unknown `--host`, no fixer is started. | The event payload alone does not reliably name the tool. | defaulted |
| 8 | After a failed fix, the same set of findings is not retried for 1 hour; a changed set of findings may start a fixer at once. | Stops a broken fixer costing tokens on every prompt. | defaulted |
| 9 | Supersedes 8: after EVERY fixer run (success or failure) the runner records the findings hash and time; the hook skips starting a fixer while the current findings hash matches the last run's and less than 1 hour has passed. | A fixer that exits 0 but leaves a finding would otherwise rerun on every prompt. | review-round-1 |
| 10 | A new path counts only when its parent directory has a `ROUTER.md` (it sits at a routed level); paths under a listed directory without its own router are already covered by that entry. The fixer adds entries only for significant paths and may leave a router unchanged. | Routers list important files, not every file; avoids bloat and near-constant fixer runs. | review-round-1 |
| 11 | Refines 2 and 10: a new path counts only at a routed level whose `ROUTER.md` is reachable from the root, and the fixer may leave insignificant new files out. New folders under a listed folder that has no router of its own (e.g. under `tests/`) are not findings. | Keeps routers to important paths, matching IDEA's "new major folder or file". | review-round-2 |
| 12 | After each run the runner re-runs the staleness check and records the hash of the findings that REMAIN; the hook's 1-hour skip compares against that. | A partial fix would otherwise change the hash and trigger an immediate rerun. | review-round-2 |

## Spec

A plan with visible work lists its agreed mockups under “Mockups” (path, screen/state, size) instead of describing the look in prose.

The settled design, grown as decisions land. Bar: a fresh agent with no conversation
history can implement from this section alone — behavior, boundaries, edge cases,
non-goals, and concrete validation commands.

A Mermaid diagram of the flow belongs here, added by Stage 2 at approval — not while the
Spec is still churning. See `protocol/diagrams.md`.

```mermaid
flowchart TD
  P[User sends a prompt] --> M{GIT_GPS_FIXER set?}
  M -- yes --> X[Hook does nothing]
  M -- no --> R{Root ROUTER.md?}
  R -- no --> B[Bootstrap instructions, as today]
  R -- yes --> S[Local check: missing entries, new paths at routed levels]
  S -- stale, not skipped by last-run, lock free --> F[Start cheap fixer in background]
  S -- fresh or skipped --> T
  F --> T[Route the prompt as today]
  F -.-> W[Fixer edits ROUTER.md files only]
  W -.-> U[Re-check; save snapshot on success; record remaining findings]
```

### S1. Who fixes stale routers
- When the staleness check (S2) finds anything, the hook starts the fixer (S4) as a detached background process and returns at once. The current prompt is then routed exactly as today, with the routers as they are; the fix helps from a later prompt.
- With `GIT_GPS_FIXER=1` in the environment the hook does nothing and prints nothing (Decision 5).
- No root `ROUTER.md`: unchanged bootstrap behaviour; no staleness check, no fixer.

### S2. What counts as out of date
- **Missing:** an entry in any router reachable from the root (following listed directories that have a `ROUTER.md`) whose resolved path does not exist. A listed directory that exists but has no `ROUTER.md` is not a finding (routers may list plain directories).
- **New:** a directory or file present now but absent from the snapshot (S3) whose parent directory contains a `ROUTER.md` reachable from the root by the same walk used for Missing (Decisions 10, 11). Candidates come from `git ls-files --cached --others --exclude-standard` (directories derived from file paths), filtered by path and name rules only: files must pass `bootstrap._safe_path` (every component; includes `SKIP_DIRS`, `.env*`, `SECRET_NAME`, key/cert suffixes, `service-account`) and have a suffix in `TEXT_SUFFIXES` or be named `Dockerfile`, `Makefile` or `Procfile` (as `inspect_repository` does, `bootstrap.py:76`); directories must pass `_safe_path`; symlinks are excluded. No file contents are read by the check. `ROUTER.md` files themselves are never "new".
- New paths already mentioned by some router (as an entry) are not findings.
- The check is local: no model, network or API key. When nothing is stale it adds well under one second on this repository.

### S3. Snapshot
- Stored at `$(git rev-parse --git-path gitgps)/snapshot.json`: the sorted candidate path list, written atomically. Never committed.
- No snapshot: write one from the current tree and report nothing new (missing-path findings still count).
- The fixer runner captures the candidate list when it starts and writes it as the new snapshot only if the fixer exits 0. New paths the fixer judged insignificant and left out are thereby dropped on purpose (Decision 10).

### S4. The fixer runner
- Lives in the package as `git-gps refresh-routers <repo> --host <claude|codex>` (the hook spawns `"$GIT_GPS_EXECUTABLE" refresh-routers ...` detached, stdin/stdout/stderr to a log file `$(git rev-parse --git-path gitgps)/fixer.log`, overwritten each run).
- Takes the lock (Decision 6) at `<gitgps dir>/fixer.lock` or exits quietly if held. Releases it on every exit path.
- Model: `GIT_GPS_FIXER_MODEL`, else `haiku` (claude) or the Codex default constant `CODEX_FIXER_MODEL` (worker picks the smallest model the installed Codex CLI accepts and records the name in README).
- Commands (run in the repo root, env includes `GIT_GPS_FIXER=1`, 10-minute timeout then kill):
  - claude: `claude -p <prompt> --model <model> --permission-mode dontAsk --tools Read,Glob,Grep,Edit,Write --allowedTools "Read,Glob,Grep,Edit(ROUTER.md),Write(ROUTER.md),Edit(**/ROUTER.md),Write(**/ROUTER.md)"` (only those tools exist; edits outside router files are denied regardless of the user's default permission mode)
  - codex: `codex exec -m <model> --sandbox workspace-write <prompt>`
- If the CLI is not on PATH, log a one-line diagnostic and exit non-zero (recorded like any run for Decision 9).
- Prompt: lists the findings (missing entries with the router that lists them; new paths), says to edit only `ROUTER.md` files, to remove or correct missing entries, add entries only for significant new folders/files (leaving a router unchanged is fine), describing them by reading them (concise functional descriptions, router format as in the existing bootstrap text), add nested routers only for major new directories, never read or summarize secrets, and to do nothing else.
- Run memory (Decisions 9, 12): after every run the runner re-runs the staleness check and writes `<gitgps dir>/last-run.json` with the hash of the remaining findings, a timestamp and the exit status. The hook skips starting a fixer when the current findings hash matches and less than 1 hour has passed.

### S5. Hook wiring
- `.claude/settings.json` and `.codex/hooks.json` add `--host claude` / `--host codex` to the script call; the script accepts and validates it (Decision 7).
- Order in the hook: env marker check → root discovery → (no root router: bootstrap as today) → staleness check via `git-gps stale <repo> --json` (a new CLI subcommand returning `{"missing": [...], "new": [...]}`) → maybe spawn fixer → route as today.
- Any failure in the check or spawn is swallowed with a short stderr diagnostic; routing still runs (fail-open). The stale check shares the existing 25-second budget concept: give it its own 10-second timeout.
- Hook stdout is unchanged: starting a fixer prints nothing to stdout (stdout becomes the main model's context and must not prompt it to fix routers itself); a one-line note goes to stderr only.

### S6. Docs
- README: replace the "no nested process" wording with how background refresh works, the snapshot/lock/log location under `.git`, `GIT_GPS_FIXER_MODEL`, `--host`, that router edits appear as uncommitted changes for the user to review and commit, and that an agent committing everything will include them (`git status` shows them).

### Non-goals
- Detecting a file whose behaviour changed but whose path did not.
- Blocking or delaying the current prompt for a fix.
- Changing bootstrap for repos without a root router.

### Validation
- `python -m pytest tests/test_codex_hook.py` (hook: env marker, `--host`, spawn on stale, no spawn when fresh, same-findings skip after any run, no stdout on spawn, fail-open, unchanged routing argv)
- `python -m pytest tests/test_staleness.py` (new: missing entries, new files/dirs vs snapshot only at reachable routed levels, `_safe_path` exclusions incl. `.env.production.json` and `service-account.json`, new `Makefile` counted, orphan router ignored, no content reads, first-run snapshot, `stale --json` output)
- `python -m pytest tests/test_refresh.py` (new: lock, CLI command lines per host with mocked subprocess, model override, snapshot written only on success, last-run record of remaining findings after success and failure, claude argv includes `--permission-mode dontAsk` and `--tools`, missing CLI)
- `python -m pytest` (whole suite still passes)

## Deferred

Optional; present only in the lighter modes.

| # | Item | Why it can wait | Source | Notes for the follow-up |
|---|------|-----------------|--------|-------------------------|

## Accepted Risks

Real issues consciously not fixed, each with the reason. Part of the spec, not review
scaffolding — an implementer should read these, and later review rounds must not
re-raise them. Rare paths per `protocol/app/realism.md` land here in every mode, with round
`review-round-N`, `verification-N` or `lead-check`.

| Risk | Why accepted | Round |
|------|--------------|-------|
| The background fixer may edit a `ROUTER.md` that the user or main agent is editing at the same moment. | Rare path: needs a concurrent hand edit of the same router within the fixer's short run; Claude's Edit also fails rather than overwrite on a mismatch. | review-round-1 |
| Under Claude, `dontAsk` still honours allow rules from the user's or project's own settings, so a broad `Edit`/`Write` allow could let the fixer edit non-router files. | Rare path: needs a broad allow rule AND the cheap model disobeying its router-only instructions; edits show as uncommitted changes. | review-round-3 |
| The hook treats a `last-run.json` that is valid JSON but not an object, or has a future `finished_at`, as a check failure / recent run, so no fixer starts until it is replaced. | Rare path: the runner only writes the contract's object with `time.time()`; needs a hand-corrupted file or a clock jump. | verification-0 (T3 acceptance) |
| `git-gps stale` prints a traceback (still exit 1) for a snapshot.json that is valid JSON but not a list of strings. | Rare path: the runner only writes a sorted list of strings; needs a hand-corrupted file. The hook fails open on any non-zero exit. | verification-0 (T1 acceptance) |
| Under Codex, the fixer is kept to `ROUTER.md` files only by its prompt (`workspace-write` sandbox allows any file). | Codex CLI offers no per-path write limit; edits show as uncommitted changes the user reviews. | review-round-1 |

## Check Once Built

Review findings only the built code can settle, per `protocol/app/realism.md`. Record each
row as a scenario and observable expected outcome drawn from the Spec. Applicable rows are
validated by the assigned task or by the sub-lead on the integrated build, and verifiers
check them against the built code in Full and Quick. A listed row is settled for later
review rounds and stays as review history.

| # | What to check | Round |
|---|---------------|-------|
| 1 | Root `ROUTER.md` lists a deleted directory; a prompt under `--host claude` starts the fixer. Expected: the root `ROUTER.md` itself is edited (the allow pattern matches the root file) and the next `git-gps stale --json` shows no missing finding. | review-round-3 |

## Review Rounds

At most eight numbered rounds per thread. Commit `**Input:**` and `**State:** reserved`
before dispatching the first reviewer. Persist `**Outcome:** clean` or `**Outcome:** unclean`
with triage (superseding `**State:** reserved`), or `**State:** abandoned` when discarding
a round's reports for a reopened plan.

### Round 1 — 2026-12-15

**Lanes:** intent: claude / opus; mechanics: gpt / gpt-6.1-terra; cross-family: yes.

**Input:** `a0e2aaf`. **Outcome:** unclean.
<!-- Replace **State:** reserved with **Outcome:** clean | unclean on triage, or **State:** abandoned if discarded. -->

Written for every round, including one where the table below stays empty. The table gets a row
per finding, so a clean round would otherwise leave no record of which gate ran — which is the
round where knowing it matters most.

<!-- Before any round has completed: whole Spec in scope. After a completed round: list what changed since the last completed round's Input (saved before/after Spec reference or explicit diff, including changes in abandoned briefs and after-approval edits; for legacy plans without recorded refs, an explicit changed-sections diff from saved history). -->

**Changed since Round N-1:** n/a (initial whole-Spec review)

| Lane | Reported | Finding | Lead verdict | Resolution |
|------|----------|---------|--------------|------------|
| mechanics | major | Snapshot advances for new paths the fixer did not address | downgraded (minor) | With Decision 10 the fixer may skip insignificant paths, so dropping them is intended; S3 now says so |
| mechanics | major | Fixer may overwrite concurrent router edits | accepted-risk (rare path) | Accepted Risks row |
| mechanics | major | Content filter reads only 1,800 bytes; fixer may read secrets | declined | Same prompt-level boundary as existing bootstrap (`gitgps_route.py:77-79`, README); the fixer is a local agent like the main one; the check no longer reads contents (I5) |
| intent | major | Missing finding left by a successful fixer reruns every prompt | upheld | Decision 9; S4 run memory |
| intent | major | Every new file counts; routers bloat, fixer runs constantly | upheld | Decision 10; S2 New, S4 prompt |
| intent | minor | Stdout notice nudges main model to fix routers | upheld | S5: stderr only |
| intent | minor | Fixer tools wider than ROUTER.md | upheld | S4 claude tools scoped; Codex in Accepted Risks |
| intent | minor | Content reads slow the per-prompt check | upheld | S2: path/name rules only |
| intent | minor | Router edits swept into unrelated commits | upheld | S4 changed-router list; S6 README note |

Reported severity is the reviewer's opinion; the lead verdict
(`upheld`/`downgraded`/`declined`/`accepted-risk`/`check-once-built`/`user-decision`) is what gates the
exit. Downgrades and declines cite evidence.

### Round 2 — 2026-12-15

**Lanes:** intent: claude; mechanics: not claude; cross-family: yes.

**Input:** `dfb5cd8`. **Outcome:** unclean.

**Changed since Round 1** (diff `a0e2aaf..dfb5cd8`, Spec and Decision Log): Decisions 9 and 10 added; S2 "New" limited to routed levels with path/name-only filtering; S3 note on dropped insignificant paths; S4 Claude tools scoped to ROUTER.md, run memory after every run with changed-router list, prompt allows leaving routers unchanged; S5 no stdout on spawn; S6 README notes; Validation lines updated; two Accepted Risks rows.

| Lane | Reported | Finding | Lead verdict | Resolution |
|------|----------|---------|--------------|------------|
| mechanics | blocking | New-path filter omits bootstrap's `.env.*`/`service-account` exclusions | upheld | S2 uses `_safe_path` (verified `bootstrap.py:40-51`) |
| mechanics | major | Parent router may be unreachable from root | upheld | Decision 11; S2 reachable only |
| mechanics | minor | Partial fix changes hash, immediate rerun | upheld | Decision 12; S4 remaining findings |
| intent | minor | `--allowedTools` does not restrict under user's default permission mode | upheld | S4 adds `--permission-mode dontAsk --tools` |
| intent | minor | Decision 10 silently narrows Decision 2 | upheld | Decision 11 "Refines 2"; user told |
| intent | minor | Changed-router hash list is unneeded machinery | upheld | Cut; README points to `git status` |

### Round 3 — 2026-12-15

**Lanes:** intent: claude; mechanics: not claude; cross-family: yes.

**Input:** `13b1b46`. **Outcome:** clean.

**Changed since Round 2** (diff `dfb5cd8..` this round's input, Spec and Decision Log): Decisions 11, 12; S2 New uses `_safe_path` + `TEXT_SUFFIXES` and reachable routers only; S4 claude command adds `--permission-mode dontAsk --tools`; S4 run memory records remaining findings, changed-router list removed; S6 README note simplified; Validation lines updated.

| Lane | Reported | Finding | Lead verdict | Resolution |
|------|----------|---------|--------------|------------|
| mechanics + intent | blocking / minor | New `Dockerfile`/`Makefile`/`Procfile` never counted | downgraded (minor) | Three filenames missed, not a wrong build; S2 adds them (`bootstrap.py:76`) |
| mechanics | major | `dontAsk` honours user/project allow rules | accepted-risk (rare path) | Accepted Risks row |
| intent | minor | `**/ROUTER.md` may not match the root router | check-once-built | Check Once Built #1; S4 also adds `Edit(ROUTER.md)`/`Write(ROUTER.md)` |

## Prior Work

Parts of the Spec already built before this plan reached Stage 3 — adopted from outside
with work already done, or left behind by an implementation run that died partway.

Stage 3 does not re-implement `pre-existing` items and does not touch their code. Stage 4
verifies them exactly as rigorously as everything else: this code has never been through
the gate, so skipping it would leave the least-trustworthy part of the change as the only
part nobody checked.

Ambiguous evidence means **not done**. A wrong "done" is a silent hole; a wrong "not done"
costs a worker one look.

| Spec item | State | Evidence (file:line) | Confidence |
|-----------|-------|----------------------|------------|
|           | pre-existing / partial | | high / low |

`partial` items are implemented by Stage 3 — the brief names what exists so the worker
completes it instead of restarting it.

## Implementation Tasks

Filled by Stage 3. One row per worker brief.

| # | Objective | Ownership boundary | Lane | Session id | Validation | Status |
|---|-----------|--------------------|------|-----------|------------|--------|
| T1 | Staleness check module and `git-gps stale` (S2, S3) | `src/repo_router/staleness.py`, `stale` in `cli.py`, `tests/test_staleness.py` | standard / gpt-6-luna | wc-bb8182f543de-worker | `pytest tests/test_staleness.py`; `pytest` | done |
| T3 | Hook: env marker, `--host`, stale check, background fixer start, fail-open (S1, S5) | `.codex/hooks/gitgps_route.py`, `.codex/hooks.json`, `.claude/settings.json`, `tests/test_codex_hook.py` | light / gpt-6-luna (attempt 4, effort high; attempt 1 standard / gpt-6-luna) | wc-bb8182f543de-worker-6 | `pytest tests/test_codex_hook.py`; `pytest` | done |
| T2 | Fixer runner `git-gps refresh-routers`, README (S3, S4, S6); after T1 | `src/repo_router/refresh.py`, `refresh-routers` in `cli.py`, `tests/test_refresh.py`, `README.md` | light / gpt-6-luna (attempt 2; attempt 1 standard / gpt-6-luna) | wc-bb8182f543de-worker-7 | `pytest tests/test_refresh.py`; `pytest` | done |
| T4 | List `staleness.py` and `refresh.py` in the package router | `src/repo_router/ROUTER.md` | light / gpt-6-luna | wc-bb8182f543de-worker-8 | parse check; `pytest` | done |

Session id = the `thread_id` of a `codex exec` lane, so remediation can resume it.

## Log

Free-form running notes: deviations discovered mid-implementation, scope events,
anything a future session needs that fits nowhere above.

- 2026-12-15 — Build started. Decomposed into T1, T3 (parallel, disjoint) and T2 (after T1; shares `cli.py`). Shared contracts (stale JSON shape, findings hash, gitgps files) fixed in each brief. CODEX_FIXER_MODEL = `gpt-6-luna`: smallest current model in codex-cli 0.169.1's `~/.codex/models_cache.json` ("Fast and affordable model for easier tasks"); `gpt-5.6-luna` is marked legacy.
- 2026-12-15 — Check Once Built #1 owner: sub-lead, on the integrated build (real `claude -p` haiku run on a scratch repo, or the best available means).
- 2026-12-15 — Removed the inline comment from the `status:` line: the build-progress parser needs the bare value.
- 2026-12-15 — Check Once Built #1 (permission half), real run with Claude Code 2.1.347, haiku, the exact S4 claude flags, in a scratch git repo: the root `ROUTER.md` edit was applied (stale `gone/` line removed), an edit to `notes.txt` was denied under `dontAsk`, and a new nested `src/ROUTER.md` was created via Write. Claude prints a notice that `Write(...)` allow rules are ignored for file checks (`Edit(...)` rules cover all file-editing tools); harmless, so the Spec argv is kept. End-to-end half (next `stale --json` clean) to run on the integrated build.
- 2026-12-15 — Choice: T3, hook run memory: an unreadable or malformed `last-run.json` is ignored and refresh proceeds.
- 2026-12-15 — Choice: T3, hook lock check: an error while inspecting `fixer.lock` proceeds to spawn.
- 2026-12-15 — Choice: T3, hook: a nonzero `stale` exit, bad JSON shape, failed `git rev-parse --git-path` or mkdir failure all print the single "router check unavailable" diagnostic (unreported; listed from the scout).
- 2026-12-15 — Choice: T3, hook args: any unrecognised argument or duplicate `--host` disables refresh with the unknown-host diagnostic, printed before stdin is read (unreported).
- 2026-12-15 — Choice: T3, hook: the stderr spawn note prints only after Popen succeeds (unreported).
- 2026-12-15 — Choice: T3, tests: `test_claude_code_hook_configuration_shares_script` now checks type, timeout and `--host` strings instead of handler equality (configs now differ by `--host`) (unreported).
- 2026-12-15 — T3 accepted (band: bigger-scout): 272 tests passed on re-run. Minor test gaps accepted (no assertion on stale argv/timeout, `--host=` form, byte-identical stdout). The non-object `last-run.json` hole goes to Accepted Risks as a rare path.
- 2026-12-15 — T1: worker didn't report its choices; I listed 4: snapshot written compact with a trailing newline via `mkstemp` (mode 0600) in the gitgps dir; git subprocess timeouts of 5 s; `stale` repository is a required positional; `check_staleness` resolves `root` itself.
- 2026-12-15 — T1 accepted (band: bigger-scout): 264 tests passed on re-run (`PYTHONPATH=src`); `stale . --json` on this worktree gives `{"missing": [], "new": []}`. An OSError writing the first snapshot (read-only `.git`) escapes as a traceback with a non-zero exit; minor, and the hook fails open.
- 2026-12-15 — T2: worker didn't report its choices; I listed 6: its own `_atomic_json` helper in `refresh.py` (duplicates the one in `staleness.py`); lock file mode 0600, fd closed right after writing, at most one retry after removing an abandoned lock; missing CLI detected by `build_command` raising `FileNotFoundError`; broad `except Exception` for the fallback hash; prompt wording and its format example (a shorter example than the hook's); `refresh-routers` help text.
- 2026-12-15 — T2 accepted (band: bigger-scout): 291 tests passed on re-run; `--host bogus` exits 2 (argparse). Minor: `last-run.json` is not written when the staleness check itself raises (the hook's own `stale` call fails first, so no fixer starts); thin tests for 124/126 and the prompt's secrets text.
- 2026-12-15 — T3 reopened: integrated end-to-end run (Check Once Built #1) showed the hook's `__main__` calls `main()` without `sys.argv[1:]`, so `--host` is never read and no fixer starts. The brief required `main(sys.argv[1:])`; the scout missed it and the tests only call `main()` directly. Attempt 2 brief is sharpened (exact one-line fix plus tests that run the script as a program). Same tier rung (light, transcription brief); no escalation.
- 2026-12-15 — Check Once Built #1 end-to-end on the integrated build (commit cc65c4a code, with the one-line `main(sys.argv[1:])` fix applied to a scratch copy of the hook pending T3 attempt 2), real Claude Code haiku, scratch repo whose root ROUTER.md listed a deleted `gone/`: hook exit 0, stdout empty, stderr note printed; the runner edited only the root `ROUTER.md` (removed `gone/`), `last-run.json` recorded exit 0, `stale --json` afterwards `{"missing": [], "new": []}`. Second run: a new top-level `loaders/` was reported as new, the fixer added `- loaders/ — data loaders; csv_loader.py reads CSV files into lists of rows`, stale clean afterwards; a third prompt started no fixer. Re-run on the merged hook after T3 attempt 2.
- 2026-12-15 — T3 attempt 2 (worker-4) applied the entry-point fix but its runpy test failed twice on an uncaught `SystemExit(0)` (my brief did not say `runpy` triggers `sys.exit`); worker stopped per the guardrail. Attempt 3 (worker-5) continues the same branch with `--replaces` and a brief naming the exact `pytest.raises(SystemExit)` wrap. Same rung: brief defect, not a model defect.
- 2026-12-15 — T3 attempt 3 (worker-5) added the `SystemExit` wrap; the runpy test still failed twice (no `ROUTER.md` in its tmp repo, and the mock omitted the `git rev-parse --git-path` call). Brief defect again; attempt 4 (worker-6, same branch) gets the exact test code. Escalation rung: effort raised one step (light, `--effort high`) per Settings after a failed try.
- 2026-12-15 — Choice: T3 (attempts 2-4), tests: the entry-point tests run the hook as a real subprocess (no network: `cwd=/nonexistent`), with 30 s timeouts; the runpy test writes `ROUTER.md` and `.gitgps/fixer.log` under `tmp_path` (unreported; listed from the scout).
- 2026-12-15 — T3 accepted (band: scout): hook entry point now `sys.exit(main(sys.argv[1:]))`; 294 tests passed on re-run.
- 2026-12-15 — Check Once Built #1 PASSED on the merged build (HEAD 46bd6ea) through the real `.claude/settings.json` command: hook exit 0, stdout empty, stderr note; haiku fixer removed `gone/` from the root ROUTER.md only; `stale --json` afterwards `{"missing": [], "new": []}`.
- 2026-12-15 — Real Codex run (`refresh-routers --host codex`, codex-cli 0.169.1, `gpt-6-luna`): model accepted, exit 0, stale entry removed, stale clean afterwards, 6,709 tokens. But it also rewrote the two valid entries using the prompt's placeholder example text ("Implements the application."). T2 reopened: the prompt gets a "do not change other entries" rule and the hook's example (the T2 brief had asked for the hook's example; the worker wrote its own).
- 2026-12-15 — Choice: T2 attempt 2, tests: replaced the old `Edit only files named ROUTER.md` assert with the new prompt's `Fix only these problems, by editing only files named ROUTER.md` (unreported; needed since the old text is gone).
- 2026-12-15 — T2 attempt 2 accepted (band: scout): prompt matches the brief word for word; 294 tests passed. Real Codex re-run (`gpt-6-luna`) with one missing and one new path: minimal edit only (`gone/` removed, `- loaders/ — CSV file loading` added, valid entries untouched), stale clean afterwards.
- 2026-12-15 — T4 added: this repo's own `src/repo_router/ROUTER.md` did not list the two new modules.
- 2026-12-15 — T4 accepted (band: scout): exact brief text; 294 tests passed. Worker needed one nudge to post its result.
- 2026-12-15 — All tasks done; COMPLETION.md written; status verifying. Verification level: full; `review_families: both`, all builders ran on gpt → one top-tier verifier with `--not-provider gpt`. No root AGENTS.md, so the project is not opted in to the test picker; the whole suite is a validation command.
- 2026-12-15 — Verification attempt 1 (gemini-3.8-flash-high, `--not-provider gpt`) on ece2768: PASS, no gaps, 0 rare paths. Not opted in to a full run (no root AGENTS.md).
