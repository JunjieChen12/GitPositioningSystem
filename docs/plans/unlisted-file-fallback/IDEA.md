---
slug: unlisted-file-fallback
status: confirmed   # draft | confirmed
mode: thorough   # thorough | two-part | proof-of-concept
created: 2026-12-21
---

# Route to files the routers don't list

## What we're building

When Git GPS walks down the routers and reaches a folder with no router of its own, or
the right file simply isn't listed, it currently stops and only says "look in this
folder". Instead, it will let the routing choice be made among the real files in that
folder, so it can still point to the specific file.

## Why — the problem

Routers are written by hand (or by an agent) and are rarely complete; they also go stale
as code changes. In the Flask benchmark, 5 of the 15 tasks could never be answered
because the files they need (such as `config.py`, `logging.py` or anything in
`src/flask/json/`) are not listed in any router. Every agent prompt that needs one of
those files gets a vaguer answer than it could.

## What good looks like

- On the Flask benchmark, tasks whose files no router lists can now be answered, and the
  file-hit rate rises compared with today's run (Jev 40%, multi-route 38%).
- Repositories with complete routers route the same as before.
- Routing stays fast enough for the prompt hook: no noticeable slowdown per prompt.
- Running the benchmark with `--compare` against today's results shows the change.

## Not doing

- Editing or generating `ROUTER.md` files; routers stay as they are.
- Reading the contents of code files to judge relevance.
- Changing the benchmark's tasks or how it scores folder hits.
- Improving how Jev chooses between files that routers already list.

## Constraints

- Must work for every strategy Git GPS offers, not only Jev, or clearly say which.
- Must stay within the prompt hook's time budget.
