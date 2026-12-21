---
slug: unlisted-file-fallback
status: planning   # planning | ready-for-review | approved | implementing | verifying | done
created: 2026-12-21
---

# Route to files the routers don't list

**Idea:** `IDEA.md` — what this is for and why, in plain language. Read it first; it is
the north star this plan serves. Goal and Constraints live there, not here.

**Map:** `MAP.md`.

## Open Questions

### Q1: Which gaps should routing fill from disk?
- **Context:** Two cases leave files unreachable (MAP.md §2). (a) A listed folder has no
  `ROUTER.md` (`src/flask/json/`): routing stops with `missing_router`. (b) A folder has a
  router, but some of its real files or subfolders aren't listed (`src/flask/config.py`,
  reached through `src/ROUTER.md`, which lists only some files under `flask/`). In the
  Flask benchmark, (a) covers 2 of the 5 unreachable tasks; (b) covers the other 3.
- **Options:** (a) only — routers that exist are used exactly as today. (a) and (b) —
  unlisted entries are offered alongside listed ones, marked as not described by the
  router, so Jev can still prefer described entries.
- **Recommendation:** (a) and (b).

## Watch List

| # | Noticed | What needs looking into | Raised to user? | Outcome |
|---|---------|-------------------------|-----------------|---------|

## Decision Log

Append-only. A reversal is a new entry superseding the old, never an edit.

| # | Decision | Rationale | Source |
|---|----------|-----------|--------|
| 1 | Mode: thorough. | User picked it on the mode question. | user |
| 2 | Unlisted files are judged by their path and name only; file contents are never read. | IDEA.md "Not doing" excludes reading code files; names like `config.py` already carry the signal. | defaulted |
| 3 | Every strategy (keyword, Jev, Laya, multi-route Jev) receives the same added entries; no strategy-specific logic. | The engine builds the entry list before calling any strategy (MAP.md §3), so one change covers all. | defaulted |
| 4 | No new route status. A file reached through a disk-filled entry is `found`; a router-less folder with nothing usable on disk still ends as `missing_router`. | A new status would need the hook's hardcoded status list changed (MAP.md §4) and gives the user nothing. | defaulted |

## Spec

To be written once the open questions are settled.

## Accepted Risks

| Risk | Why accepted | Round |
|------|--------------|-------|

## Review Rounds

## Implementation Tasks

| # | Objective | Ownership boundary | Lane | Session id | Validation | Status |
|---|-----------|--------------------|------|-----------|------------|--------|

## Log
