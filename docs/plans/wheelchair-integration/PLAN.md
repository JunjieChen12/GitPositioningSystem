---
slug: wheelchair-integration
status: planning   # planning | ready-for-review | approved | implementing | verifying | done
created: 2026-12-15
---

# Git GPS for every wheelchair agent

**Idea:** `IDEA.md` — read it first. Map: `MAP.md`.

## Open Questions

### Q1: Keeping routers up to date inside wheelchair
- **Context:** The background router fixer edits ROUTER.md in the checkout the agent runs in. In wheelchair that is a per-thread worktree whose commits go only through named paths, so fixer edits are left uncommitted, swept into "WIP: archived", or written into read-only reviewer/verifier copies (MAP.md, router-refresh map). The user's main checkout can be far behind (currently 54 commits behind origin).
- **Options:** (a) no background fixer inside wheelchair; (b) fixer runs on the project's main checkout instead; (c) the hook tells the agent which routers are stale and the thread fixes them in its own pull request.
- **Recommendation:** (a).

### Q2: Which wheelchair agents get routing
- **Context:** Every agent role runs the user-level hook. Routing only adds suggested paths to context, but each call costs an OpenRouter request.
- **Options:** (a) every role, skipping wheelchair's internal `[wc:` messages; (b) only leads, sub-leads and workers; (c) only workers.
- **Recommendation:** (a).

### Q3: Projects with no root ROUTER.md, inside wheelchair
- **Context:** Today the hook asks the current agent to write routers. In wheelchair most roles may not commit ROUTER.md (leads commit only plan files on planned threads; reviewers and verifiers are read-only).
- **Options:** (a) skip routing and say routers are missing; routers are created once outside wheelchair (or by a wheelchair thread asked to do it); (b) let only a lead on a small fix create and commit them.
- **Recommendation:** (a).

## Watch List

| # | Noticed | What needs looking into | Raised to user? | Outcome |
|---|---------|-------------------------|-----------------|---------|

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

## Spec

_Filled as decisions land._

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
