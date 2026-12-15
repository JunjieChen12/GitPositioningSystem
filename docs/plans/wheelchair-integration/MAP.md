# Wheelchair integration map

Checked commit: `afba5c06e1d779f5542462e95a96ae1a7af52192`

The current checked-in hook is repository-local. Its prompt event resolves the repository and executable, bootstraps only when root `ROUTER.md` is absent, and routes otherwise. Stale checking and refresh only run with `--host`; the global machine Codex hook currently omits it. No code skips `[wc:` messages or identifies wheelchair roles from session token/tmux name, so role-specific bootstrap/fixer protection is not present (`docs/maps/prompt-hook.md`).

```text
wheelchair prompt -> current global hook -> Git GPS route
                  -> (no wheelchair/role check)
                  -> stale check only if host flag exists -> optional background fixer
```

Refresh state uses `git rev-parse --git-path gitgps`; the observed linked worktree resolves this to its private `.git/worktrees/<id>/gitgps`, not the common `.git/gitgps`. State is outside the checkout, while ROUTER.md edits happen in the worktree. A successful background fixer may therefore leave an uncommitted router edit in that thread checkout; the code does not commit it (`docs/maps/router-refresh.md`).

The CLI entry point is installable via `pip install -e .`; README only documents copying per-repository hook files. Existing tests cover hook/refresh mechanics but not machine-wide installation or wheelchair behavior (`docs/maps/cli-install.md`, `docs/maps/tests.md`).

Not inspected: runtime behavior of Codex/Claude event delivery, machine-level Claude settings, or whether any other machine-wide hook is installed.
