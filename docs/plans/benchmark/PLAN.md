---
slug: benchmark
status: planning   # planning | ready-for-review | approved | implementing | verifying | done
created: 2026-12-20
---

# Benchmark Git GPS performance

**Idea:** `IDEA.md` — read it first. Map: `MAP.md`.

## Open Questions

### Q1: Which repositories do the sample tasks run against?
- **Context:** Accuracy needs tasks with known right files, written against a repo that has ROUTER.md files. This repo is small (~20 source files). On this machine `~/flask` (236 files) and `~/calendarApp` (80 files) also have ROUTER.md, but those routers exist only locally, not upstream.
- **Options:** this repo only; this repo plus flask; a benchmark that takes any repo plus a tasks file, shipping task sets for this repo and flask.
- **Recommendation:** take any repo plus a tasks file; ship this repo's set and a flask set.

### Q2: Which routing modes are benchmarked?
- **Context:** keyword (free, local), Jev single route, Jev multi route (what the prompt hook uses: `--multi --top-k 4 --threshold 0.5`).
- **Recommendation:** all three, so the free baseline shows what Jev adds.

## Watch List

| # | Noticed | What needs looking into | Raised to user? | Outcome |
|---|---------|-------------------------|-----------------|---------|

## Decision Log

| # | Decision | Rationale | Source |
|---|----------|-----------|--------|
| 1 | Mode two-part. | User picked it on the mode card. | user |
| 2 | Measure right files, speed and cost. | User picked "All three". | user |
| 3 | New files must be listed in the affected ROUTER.md in the same PR. | CONTRIBUTING.md (repo law). | defaulted |

## Spec

To be written as decisions land.

## Deferred

| # | Item | Why it can wait | Source | Notes for the follow-up |
|---|------|-----------------|--------|-------------------------|

## Accepted Risks

| Risk | Why accepted | Round |
|------|--------------|-------|

## Review Rounds

## Implementation Tasks

| # | Objective | Ownership boundary | Lane | Session id | Validation | Status |
|---|-----------|--------------------|------|-----------|------------|--------|

## Log
