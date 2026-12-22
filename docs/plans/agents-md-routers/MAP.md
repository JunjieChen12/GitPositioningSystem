# Map: AGENTS.md routers

At `1b1f828d63e16262ecbc5e91b06f6fe1e4386014`, Git GPS is built around the single `ROUTER.md` filename and three fixed section names. The discovery, parser, fallback, bootstrap/hook, stale check, refresh, and test paths are traced in [agents-md-routers.md](../../maps/agents-md-routers.md).

```text
root ROUTER.md -> parse bullets -> route selected entry + eligible unlisted paths
  directory -> nested ROUTER.md -> repeat
bootstrap / hook / stale / refresh -> also assume ROUTER.md
```

Wheelchair's root and major-directory AGENTS.md files demonstrate table columns, headings, Markdown router links, child-router paths, and README routes that the current bullet grammar does not cover. ROUTER.md behavior is explicit in each direct filename dependency and should remain the unchanged path when both formats are supported. The existing maps whose covered-file deltas against `origin/main` were empty remain trusted and unchanged.

Not inspected: benchmark datasets, all wheelchair routers, and connectors contents. No tests were run.
