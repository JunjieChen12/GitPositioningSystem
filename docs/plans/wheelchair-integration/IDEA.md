---
slug: wheelchair-integration
status: confirmed   # draft | confirmed
mode: thorough   # thorough | two-part | proof-of-concept
created: 2026-12-15
---

# Git GPS for every wheelchair agent

## What we're building

A way to install Git GPS once on a machine so that every agent wheelchair runs, in any
project, gets routed file suggestions. The hook learns to recognise when it runs inside
wheelchair and behaves accordingly.

## Why — the problem

Today the hook only runs in repos that carry a copy of it. Inside wheelchair it also
runs on wheelchair's own messages between agents (wasting routing calls), lets any agent
start writing routers, and its background router fixer leaves ROUTER.md edits in
wheelchair's per-thread checkouts where nothing commits them.

## What good looks like

- One install step on the server; afterwards new wheelchair threads in any project get
  Git GPS routing with nothing copied into the project.
- Wheelchair's internal messages to agents do not trigger routing.
- Agents that must not write files (reviewers, verifiers) never get asked to create
  routers, and no stray ROUTER.md edits are left behind in thread checkouts.
- Outside wheelchair, plain Claude Code and Codex sessions get the same routing and router
  setup from the machine-wide hook (as Codex already does on this machine), but background
  router fixing still runs only in repos that carry their own copy of the hook.

## Not doing

- Changing wheelchair itself.
- Changing how Jev routing chooses paths.

## Constraints

- Runs on Ubuntu with Python 3.10+, for both Claude Code and Codex.
- The hook must keep failing open: if anything goes wrong, the agent's turn carries on.
