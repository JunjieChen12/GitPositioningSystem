---
slug: router-auto-refresh
status: confirmed   # draft | confirmed
mode: thorough   # thorough | two-part | proof-of-concept
created: 2026-12-15
---

# Keep routers up to date, fixed by the cheapest model

## What we're building

Each time you send a prompt in Codex or Claude Code, Git GPS checks whether the repository's
ROUTER.md files still match the code. If they don't, the cheapest available model updates
them, so routing keeps pointing at the right places without spending the main model's tokens.

## Why — the problem

Routers are written once, when a repository has none, and never revisited. As code is added,
moved or deleted they drift: this repo's own root router already lists a `docs/` folder that
doesn't exist. Routing trusts the routers, so stale ones send the agent to wrong or missing
places, and new code is invisible to routing until someone edits a router by hand.

## What good looks like

- Delete or rename a folder a router lists, send a prompt: the router is corrected without
  you asking.
- Add a new major folder or file, send a prompt: a router now describes it.
- The fixing is done by a lightweight model, not the one you are chatting with.
- When routers are already up to date, prompts feel no slower than today.
- If the check or the fix fails, your prompt still goes ahead as it does today.

## Not doing

- Rewriting routers from scratch on every change.
- Noticing when a file still exists but now does something different (that needs a model to
  reread the code on every prompt).
- Creating routers for a repo that has none; that already works and stays as it is.

## Constraints

- Works for both Codex and Claude Code through the same hook script.
- Never puts secrets into routers; keeps the existing safe-inspection rules.
- Fails open: a broken check or fix never blocks the user's prompt.
