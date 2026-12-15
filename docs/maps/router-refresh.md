# Router refresh map

Checked commit: `afba5c06e1d779f5542462e95a96ae1a7af52192`
Files: `.codex/hooks/gitgps_route.py`, `src/repo_router/staleness.py`, `src/repo_router/refresh.py`, `src/repo_router/cli.py`

With `--host`, the prompt hook runs `git-gps stale . --json`, skips clean results, and suppresses identical findings for one hour or while a lock is younger than 15 minutes (`.codex/hooks/gitgps_route.py:126-167`). It starts `git-gps refresh-routers <root> --host <host>` detached, with output appended to `fixer.log` (`:160-165`). Staleness compares missing listed targets and new eligible files/directories at reachable router levels against a saved snapshot (`staleness.py:47-104,107-180`). Candidates are Git-visible, nonignored safe text files; content is not read, symlinks and `ROUTER.md` are excluded (`:47-94`). First stale check creates the baseline snapshot and therefore reports no new files (`:161-165`).

```text
prompt hook -> stale check -> clean: route now
                         -> findings + recent run/lock: route now
                         -> findings: detached refresh -> route now
refresh -> acquire lock -> inspect findings -> launch host agent
         -> success: update snapshot -> record remaining findings -> release lock
```

The state path comes from `git rev-parse --git-path gitgps` (`staleness.py:18-25`). In this linked worktree it resolves to `/home/junjie/GitPositioningSystem/.git/worktrees/fdceaa5ed210/gitgps`, while the common dir is `/home/junjie/GitPositioningSystem/.git`; state is therefore in the per-worktree git dir, outside the checkout and history. It contains `snapshot.json`, `last-run.json`, `fixer.lock` and hook-created `fixer.log` (`staleness.py:43-45`; `refresh.py:97-139`; hook `:139-165`). This keeps state isolated per thread worktree, but does not protect router files from edits.

The fixer runs Claude `-p` with restricted ROUTER.md tools or `codex exec` with workspace-write; defaults are `haiku` and `gpt-6-luna`, overridable by `GIT_GPS_FIXER_MODEL` (`refresh.py:13-35`). Its prompt limits edits to routers and forbids commits, but Codex scope is prompt-limited rather than enforced by CLI (`:38-59`). It runs in the worktree root with `GIT_GPS_FIXER=1`, max 600 seconds, writes a snapshot only on status 0, records exit and findings, and releases the lock (`:95-140`). In wheelchair thread worktrees, any successful router edit is an uncommitted worktree change; current code has no wheelchair/role guard and no commit mechanism. A later broad commit could include it.

Not inspected: behavior of fixer CLIs beyond command construction and tests.
