---
slug: wheelchair-integration
status: planning   # planning | ready-for-review | approved | implementing | verifying | done
created: 2026-12-15
---

# Git GPS for every wheelchair agent

**Idea:** `IDEA.md` — read it first. Map: `MAP.md`.

## Open Questions

## Watch List

| # | Noticed | What needs looking into | Raised to user? | Outcome |
|---|---------|-------------------------|-----------------|---------|
| W1 | Wheelchair may type an agent's first message as `[wc:role] Role: <role>\nRead <prompt file> before responding:` (machine/service.js:2828) with the brief in the file, not the message | Decide how a brief delivered this way gets routed, so "all roles" actually reaches workers/reviewers on every provider | no | |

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

## Spec

### S1. Router upkeep inside wheelchair
- In a wheelchair session (Decision 5) the hook skips the stale check and never launches `git-gps refresh-routers`, whatever `--host` says. Routing still runs against the routers as they are.
- Outside wheelchair, stale check and background fixer behave exactly as today.
- README documents how to refresh routers by hand.

### S2. Which prompts are routed inside wheelchair
- Every role is routed (lead, sub-lead, worker, reviewer, verifier, mapper, designer, researcher, and any unknown role).
- Prompts whose text starts with `[wc:from `, `[wc:context `, `[wc:follow-update`, `[wc:init]` or `[card ` produce no routing and no output.
- Outside wheelchair no prompt is skipped by these rules.

### S3. Repos without routers inside wheelchair
- Inside wheelchair, when the repo has no usable root ROUTER.md, the hook prints no bootstrap instructions, runs no routing and exits 0.
- Outside wheelchair, bootstrap behaves exactly as today.

## Accepted Risks

| Risk | Why accepted | Round |
|------|--------------|-------|

## Check Once Built

| # | What to check | Round |
|---|---------------|-------|

## Review Rounds

## Implementation Tasks

| # | Objective | Ownership boundary | Lane | Session id | Validation | Status |
|---|-----------|--------------------|------|-----------|------------|--------|

## Log
