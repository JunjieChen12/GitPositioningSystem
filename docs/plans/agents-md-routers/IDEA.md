---
slug: agents-md-routers
status: confirmed   # draft | confirmed
mode: two-part   # thorough | two-part | proof-of-concept
created: 2026-12-22
---

# Teach Git GPS to read AGENTS.md routers

## What we're building

Git GPS learns to route through AGENTS.md files, the folder guides wheelchair already
keeps, as well as its own ROUTER.md files. A repository with only AGENTS.md guides can
be routed without anyone writing ROUTER.md.

## Why — the problem

Wheelchair already guides agents with a root AGENTS.md and one per major folder, and its
agents keep them current. Its owner declined adding parallel ROUTER.md files
(brilliantshine/wheelchair#405) and asked that Git GPS read AGENTS.md instead. Today Git
GPS only knows ROUTER.md, so it cannot route in wheelchair at all.

## What good looks like

- Routing a request in wheelchair, starting from its root AGENTS.md, reaches files under
  machine/, viewer/ and protocol/app/ with no ROUTER.md present.
- Repositories that use ROUTER.md behave exactly as before; the existing tests pass.
- In a repository that already has AGENTS.md guides, Git GPS does not ask the agent to
  create ROUTER.md.

## Not doing

- No change to wheelchair or its AGENTS.md files.
- No new router format of our own; AGENTS.md is read as wheelchair writes it.

## Constraints

- ROUTER.md behaviour (hook, bootstrap, refresh) stays unchanged for ROUTER.md repos.
- Python 3.10+, no new dependencies.
