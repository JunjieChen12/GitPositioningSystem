---
slug: router-auto-refresh
status: planning   # planning | ready-for-review | approved | implementing | verifying | done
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

### Q3: Which cheap model, and can the user change it?
- **Options:** fixed default per CLI; default plus an environment variable override.
- **Recommendation:** default (Haiku for Claude Code, the smallest Codex model) plus an override variable.

## Watch List

Things noticed that need looking into — not yet decisions for the user. Written down the
moment they're spotted so they can't be forgotten, surfaced to the user one line at a
time as they appear, and emptied before Stage 1 exits.

Each item ends up settled by the agent (noted in the Log), promoted to an Open Question,
promoted to a Constraint or Accepted Risk, or waved off by the user.

| # | Noticed | What needs looking into | Raised to user? | Outcome |
|---|---------|-------------------------|-----------------|---------|
| 1 | The fixer's own prompt fires the same UserPromptSubmit hook | Must not recurse (e.g. an env marker the hook checks) | no | |
| 2 | Two prompts in quick succession | Must not start two fixers at once (lock) | no | |
| 3 | Hook must know whether it runs under Codex or Claude Code | To pick the right CLI for the fixer | no | |

## Decision Log

Append-only. A reversal is a new entry superseding the old, never an edit.

| # | Decision | Rationale | Source |
|---|----------|-----------|--------|
| 1 | The hook itself launches the cheap fixer agent in the background; the user's prompt is routed without waiting, and the fix applies from the next prompt. README's "no nested process" rule changes accordingly. | Only way the main model spends no tokens and no reliance on the main agent following an instruction. (card f3b6d5e6) | user |
| 2 | Out of date = a router lists a path that no longer exists, OR a new folder or source file has appeared that no router mentions (git-ignored, generated, binary and secret files excluded). | User wants new code described, not just dead entries removed. (card b16d4fd3) | user |
| 3 | "New" is judged against a snapshot of the repo's file list saved after the last refresh, kept under the git directory (not committed). With no snapshot, the hook saves one and triggers nothing. | Routers list only important files, so "any unlisted file" would fire on every prompt; a snapshot catches only what was added since. | defaulted |

## Spec

A plan with visible work lists its agreed mockups under “Mockups” (path, screen/state, size) instead of describing the look in prose.

The settled design, grown as decisions land. Bar: a fresh agent with no conversation
history can implement from this section alone — behavior, boundaries, edge cases,
non-goals, and concrete validation commands.

A Mermaid diagram of the flow belongs here, added by Stage 2 at approval — not while the
Spec is still churning. See `protocol/diagrams.md`.

### S1. Who fixes stale routers
- When the staleness check (S2) finds a problem, the hook starts a cheap fixer agent as a detached background process and returns at once; the current prompt is routed with the routers as they are.
- The fixer is a CLI agent run non-interactively on a cheap model (S3), scoped to editing ROUTER.md files only.
- The README section stating that no nested process is launched is rewritten to describe this.

### S2. What counts as out of date
- A router entry whose path no longer exists (reuse the engine's `missing_target` / `missing_router` conditions).
- A folder or source file present now but absent from the saved snapshot (Decision 3), using the same exclusions as `git-gps init` (git ignores, secrets, generated, binary, symlinks).
- The check runs locally with no model call and must keep prompts as fast as today when nothing is stale.
- After a successful fix, the snapshot is refreshed; with no snapshot, one is written and nothing is triggered.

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

### Round 1 — <date>

**Lanes:** <family / model>; <family / model>; cross-family: <yes|no>.

**Input:** `<spec-revision>`. **State:** reserved.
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
