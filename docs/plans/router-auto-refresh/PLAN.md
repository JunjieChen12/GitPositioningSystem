---
slug: router-auto-refresh
status: ready-for-review   # planning | ready-for-review | approved | implementing | verifying | done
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

## Spec

A plan with visible work lists its agreed mockups under “Mockups” (path, screen/state, size) instead of describing the look in prose.

The settled design, grown as decisions land. Bar: a fresh agent with no conversation
history can implement from this section alone — behavior, boundaries, edge cases,
non-goals, and concrete validation commands.

A Mermaid diagram of the flow belongs here, added by Stage 2 at approval — not while the
Spec is still churning. See `protocol/diagrams.md`.

### S1. Who fixes stale routers
- When the staleness check (S2) finds anything, the hook starts the fixer (S4) as a detached background process and returns at once. The current prompt is then routed exactly as today, with the routers as they are; the fix helps from a later prompt.
- With `GIT_GPS_FIXER=1` in the environment the hook does nothing and prints nothing (Decision 5).
- No root `ROUTER.md`: unchanged bootstrap behaviour; no staleness check, no fixer.

### S2. What counts as out of date
- **Missing:** an entry in any router reachable from the root (following listed directories that have a `ROUTER.md`) whose resolved path does not exist. A listed directory that exists but has no `ROUTER.md` is not a finding (routers may list plain directories).
- **New:** a directory or file present now but absent from the snapshot (S3). Candidates come from `git ls-files --cached --others --exclude-standard`, filtered with the same exclusions as `bootstrap.py` (`SKIP_DIRS`, secret names/content rules, binaries, symlinks). `ROUTER.md` files themselves are never "new".
- New paths already mentioned by some router (as an entry) are not findings.
- The check is local: no model, network or API key. When nothing is stale it adds well under one second on this repository.

### S3. Snapshot
- Stored at `$(git rev-parse --git-path gitgps)/snapshot.json`: the sorted candidate path list, written atomically. Never committed.
- No snapshot: write one from the current tree and report nothing new (missing-path findings still count).
- The fixer runner captures the candidate list when it starts and writes it as the new snapshot only if the fixer exits 0.

### S4. The fixer runner
- Lives in the package as `git-gps refresh-routers <repo> --host <claude|codex>` (the hook spawns `"$GIT_GPS_EXECUTABLE" refresh-routers ...` detached, stdin/stdout/stderr to a log file `$(git rev-parse --git-path gitgps)/fixer.log`, overwritten each run).
- Takes the lock (Decision 6) at `<gitgps dir>/fixer.lock` or exits quietly if held. Releases it on every exit path.
- Model: `GIT_GPS_FIXER_MODEL`, else `haiku` (claude) or the Codex default constant `CODEX_FIXER_MODEL` (worker picks the smallest model the installed Codex CLI accepts and records the name in README).
- Commands (run in the repo root, env includes `GIT_GPS_FIXER=1`, 10-minute timeout then kill):
  - claude: `claude -p <prompt> --model <model> --allowedTools Read,Glob,Grep,Edit,Write` 
  - codex: `codex exec -m <model> --sandbox workspace-write <prompt>`
- If the CLI is not on PATH, log a one-line diagnostic and exit non-zero (counts as failure for Decision 8).
- Prompt: lists the findings (missing entries with the router that lists them; new paths), says to edit only `ROUTER.md` files, to remove or correct missing entries, describe new folders/files by reading them (concise functional descriptions, router format as in the existing bootstrap text), add nested routers only for major new directories, never read or summarize secrets, and to do nothing else.
- Failure memory (Decision 8): `<gitgps dir>/last-failure.json` holds a hash of the findings and a timestamp; the hook skips starting a fixer when the current findings hash matches and less than 1 hour has passed.

### S5. Hook wiring
- `.claude/settings.json` and `.codex/hooks.json` add `--host claude` / `--host codex` to the script call; the script accepts and validates it (Decision 7).
- Order in the hook: env marker check → root discovery → (no root router: bootstrap as today) → staleness check via `git-gps stale <repo> --json` (a new CLI subcommand returning `{"missing": [...], "new": [...]}`) → maybe spawn fixer → route as today.
- Any failure in the check or spawn is swallowed with a short stderr diagnostic; routing still runs (fail-open). The stale check shares the existing 25-second budget concept: give it its own 10-second timeout.
- Hook stdout is unchanged except one optional line when a fixer was started: `Git GPS: routers look out of date; refreshing them in the background.`

### S6. Docs
- README: replace the "no nested process" wording with how background refresh works, the snapshot/lock/log location under `.git`, `GIT_GPS_FIXER_MODEL`, `--host`, and that router edits appear as uncommitted changes for the user to review and commit.

### Non-goals
- Detecting a file whose behaviour changed but whose path did not.
- Blocking or delaying the current prompt for a fix.
- Changing bootstrap for repos without a root router.

### Validation
- `python -m pytest tests/test_codex_hook.py` (hook: env marker, `--host`, spawn on stale, no spawn when fresh, failure backoff, fail-open, unchanged routing argv)
- `python -m pytest tests/test_staleness.py` (new: missing entries, new files/dirs vs snapshot, exclusions, first-run snapshot, `stale --json` output)
- `python -m pytest tests/test_refresh.py` (new: lock, CLI command lines per host with mocked subprocess, model override, snapshot written only on success, missing CLI)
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

## Check Once Built

Review findings only the built code can settle, per `protocol/app/realism.md`. Record each
row as a scenario and observable expected outcome drawn from the Spec. Applicable rows are
validated by the assigned task or by the sub-lead on the integrated build, and verifiers
check them against the built code in Full and Quick. A listed row is settled for later
review rounds and stays as review history.

| # | What to check | Round |
|---|---------------|-------|

## Review Rounds

At most eight numbered rounds per thread. Commit `**Input:**` and `**State:** reserved`
before dispatching the first reviewer. Persist `**Outcome:** clean` or `**Outcome:** unclean`
with triage (superseding `**State:** reserved`), or `**State:** abandoned` when discarding
a round's reports for a reopened plan.

### Round 1 — 2026-12-15

**Lanes:** intent; mechanics (filled on dispatch).

**Input:** `PLAN.md at the commit reserving this round`. **State:** reserved.
<!-- Replace **State:** reserved with **Outcome:** clean | unclean on triage, or **State:** abandoned if discarded. -->

Written for every round, including one where the table below stays empty. The table gets a row
per finding, so a clean round would otherwise leave no record of which gate ran — which is the
round where knowing it matters most.

<!-- Before any round has completed: whole Spec in scope. After a completed round: list what changed since the last completed round's Input (saved before/after Spec reference or explicit diff, including changes in abandoned briefs and after-approval edits; for legacy plans without recorded refs, an explicit changed-sections diff from saved history). -->

**Changed since Round N-1:** n/a (initial whole-Spec review)

| Lane | Reported | Finding | Lead verdict | Resolution |
|------|----------|---------|--------------|------------|

Reported severity is the reviewer's opinion; the lead verdict
(`upheld`/`downgraded`/`declined`/`accepted-risk`/`check-once-built`/`user-decision`) is what gates the
exit. Downgrades and declines cite evidence.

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

Session id = the `thread_id` of a `codex exec` lane, so remediation can resume it.

## Log

Free-form running notes: deviations discovered mid-implementation, scope events,
anything a future session needs that fits nowhere above.
