# Map: Unlisted-file fallback

Checked commit: `09238d0f63f374b13cb5a1a541a05acd7e08c9e4`
Reused maps: `docs/maps/router-format-resolution.md` (no changes since `562f4a6`), `docs/maps/benchmark-routing.md`, `docs/maps/prompt-hook.md`, `docs/maps/bootstrap-init.md`, `docs/maps/tests.md` (updated to `09238d0`).

## Current end-to-end flow

Every prompt or benchmark call routes only over entries parsed from `ROUTER.md` files (`engine.py:72-73,178-184`). Unlisted files and directories without a nested `ROUTER.md` cannot be chosen.

```text
prompt hook (25s subprocess timeout; --strategy jev --multi --top-k 4 --threshold 0.5 --json)
  or CLI route / benchmark (jev-multi mirrors hook flags; keyword/jev use route_repository)
  -> read root ROUTER.md (router.py:10-23)
  -> parse_router -> DirectoryEntry / FileEntry list (parser.py:34-63)
  -> strategy.decide (single) or strategy.decide_many (multi)
       jev: 1 HTTP POST per call (60s timeout) with semantic IDs (jev.py:71-103,143-175)
       keyword: single-route only, 2*path_hits + desc_hits (decision.py:61-73)
       laya: single-route HTTP only (laya.py:51-130)
  -> resolve target inside repo root (engine.py:88-90,206-209)
       file -> exists: FOUND | missing: MISSING_TARGET
       dir  -> cycle: CYCLE | max_depth: MAX_DEPTH
            -> multi only: not is_dir(): MISSING_TARGET
            -> no target/ROUTER.md: MISSING_ROUTER (stops here; search_root = target)
            -> has target/ROUTER.md: descend / enqueue
  -> hook validates JSON status in hardcoded STATUSES, paths <= 240 chars, <= 16 per section
```

## Key details for this change

### 1. Where routing stops today (`src/repo_router/engine.py`)
- **Single path** (`route_repository`, `engine.py:45-122`):
  - Passes `[*document.directories, *document.files]` to `strategy.decide` (`:73`).
  - Returns `MISSING_ROUTER` with `path=None, search_root=target_relative` when `(target / "ROUTER.md").is_file()` is false (`:114-115`).
  - **Bug/quirk**: does not check `target.is_dir()` before checking `target / "ROUTER.md"`, so a deleted listed directory also returns `MISSING_ROUTER` instead of `MISSING_TARGET` (`:113-115`). Any fallback must check `target.is_dir()` first so it does not scan a nonexistent path.
  - `visited` tracks visited directories (`:63,71,107-108`); `max_depth` limits transitions after root (`:54,109-110`).
- **Multi path** (`route_repository_multi`, `engine.py:141-233`):
  - BFS queue of `(current, contents, depth, visited)` (`:160`); `nodes` starts at `1` for root and counts every selected target including duplicates and failed targets (`:148-150,165,190-195`).
  - Enforces that strategies cannot return entries outside `entries`: `selected = list(dict.fromkeys(entry for entry in selected if entry in entries))` (`:184`).
  - Looks up per-entry `probability` using `entries_by_semantic_id(entries)` (`:188,196-204`).
  - Checks `not target.is_dir()` (`MISSING_TARGET`), `target in visited` (`CYCLE`), `depth >= max_depth` (`MAX_DEPTH`), then `not (target / "ROUTER.md").is_file()` (`MISSING_ROUTER`, `search_root=target_relative`) (`:215-222`).
  - Status precedence: `BUDGET_EXCEEDED` if `exhausted`, else `FOUND` if `paths`, else `branches[0].status` (`:230-231`).
  - `search_roots` holds only fallback directories from branches with `path is None` (`:168-173`).

### 2. Two distinct unreachable-file cases
- **Directory has no `ROUTER.md`** (e.g. `src/flask/json/`): engine hits `MISSING_ROUTER` at `engine.py:114` (single) and `engine.py:222` (multi).
- **Directory has a `ROUTER.md`, but the file is unlisted** (e.g. `src/flask/config.py`): engine never sees the file because only `[*document.directories, *document.files]` are passed to the strategy (`engine.py:73,180`). Reaching it requires inspecting real files in that directory either alongside listed entries (same strategy call, larger prompt) or as a fallback when no listed entry matches / after routing (extra strategy call, latency/cost).

### 3. Entries, IDs, and strategies (`parser.py`, `route_ids.py`, `jev.py`, `decision.py`, `laya.py`)
- `DirectoryEntry(path, description)` and `FileEntry(path, description)` are frozen dataclasses (`parser.py:7-16`). Both Jev and keyword format/score `description` directly (`jev.py:86-99,152-160`, `decision.py:67-68`), so synthetic entries for real files on disk need a description string (e.g., empty or derived).
- `route_ids.py:9-35`: `semantic_id` lowercases, maps `[^a-z0-9]+` to `_`, prefixes leading digits with `path_`, hex-encodes empty ids; `entries_by_semantic_id` suffixes collisions deterministically without colliding with reserved base IDs.
- `JevRoutingStrategy` (`jev.py:55-240`):
  - `decide_many` batches all entries into one HTTP POST of independent `noul` questions (`jev.py:71-103`), criteria string `f"{'directory' if isinstance(entry, DirectoryEntry) else 'file'} {entry.path}: {entry.description}"` (`:89-93`). Filters `score > 0` and `score >= threshold`, sorts descending, slices `[:top_k]` (`:137-142`).
  - `decide` sends one `choice` question with the same criteria format (`:143-175`).
  - Every non-empty `decide`/`decide_many` call makes one network request (`timeout=60.0`, `:58,64`). Extra calls or very large candidate lists directly add latency, tokens, and cost.
- `KeywordRoutingStrategy` (`decision.py:58-73`): implements `decide` only (no `decide_many`; `cli.py:95-96` rejects `--multi` with non-`jev`). Scores `2 * path_keyword_hits + description_keyword_hits`, returning `None` if 0. Works on unlisted filenames even without descriptions.
- `LayaRoutingStrategy` (`laya.py:31-130`): implements `decide` only with the same criteria format; shares the single-route `engine.py` path.

### 4. Hook contract and latency budget (`hook.py`)
- Outer wrapper timeout is 120s (`.codex/hooks.json:7-9`, `.claude/settings.json:7-9`), but `hook.py` kills `git-gps route` after **25 seconds** (`hook.py:395-399`).
- `hook.py:15-16` hardcodes `STATUSES = {"found", "no_match", "missing_router", "missing_target", "max_depth", "cycle", "budget_exceeded"}`. Any new `RouteStatus` will fail `routing_context` validation and silently drop hook output unless `STATUSES` is updated too.
- `routing_context` validates stdout <= 65,536 bytes, paths relative and inside `repo_root`, <= 240 chars, existing files in `relevant_paths`, existing dirs in `search_roots`, max 16 per section (`hook.py:17,104-142`).

### 5. Reusable file filtering (`bootstrap.py`, `staleness.py`)
- `bootstrap.SKIP_DIRS` (13 dirs: `.git`, `.venv`, `venv`, `node_modules`, `__pycache__`, `build`, `dist`, `coverage`, `target`, `.pytest_cache`, `.mypy_cache`, `.next`, `.ssh`) (`bootstrap.py:11-12`).
- `bootstrap.TEXT_SUFFIXES` (39 extensions, `bootstrap.py:13-16`) plus `Dockerfile`, `Makefile`, `Procfile` (`bootstrap.py:76`).
- `bootstrap._safe_path` rejects `SKIP_DIRS`, `.env`/`.env.*`, secret names, SSH keys, key/cert suffixes, control chars, newlines, `" — "`, backslashes, absolute paths, and `..` (`bootstrap.py:40-50`).
- `staleness.py:68,70,92` already reuses `bootstrap._safe_path` and `bootstrap.TEXT_SUFFIXES` without reading file bytes or capping at `MAX_FILES = 600` (unlike `bootstrap.inspect_repository`, `bootstrap.py:23,81-97`).
- Gotchas: `_safe_path` rejects filenames containing `" — "` and `bootstrap.py:74` skips `ROUTER.md`. Listing one directory directly with `Path.iterdir()` avoids `git ls-files` / `git check-ignore` subprocesses on every prompt, but does not consult `.gitignore`. Also check symlinks before returning files.

### 6. Measuring impact (`benchmark.py`)
- `jev-multi` runs with `top_k=4, threshold=0.5, max_nodes=20` (`benchmark.py:156-168`).
- `file_hit = any(p in expected for p in paths)` (`:133-135`): only real files in `paths`/`result.path` count, never `search_roots`.
- `precision` is hit fraction of returned `paths` for `jev-multi` (`:174`). Extra noisy files lower precision.
- `hook_timeout` flags `jev-multi` routes taking `> 25s` (`:179`).
- `RecordingStrategy` automatically times and sums `usage`/cost for every non-empty `decide`/`decide_many` call (`:44-75,172-173`).
- `_hash_routers` hashes `ROUTER.md` files only (`:89-95`); `--compare` will not warn about engine code changes, only `gitgps_commit` records them (`:287,303`).

### 7. Existing tests that encode current stop-at-`MISSING_ROUTER` behavior
- `tests/test_engine.py:218-224`: expects `RouteResult(RouteStatus.MISSING_ROUTER, None, "backend")` when `backend/ROUTER.md` is deleted (`backend/` still exists with `auth/`).
- `tests/test_cli.py:252-272`: expects `status: missing_router` / `search_root: backend` (with and without `--trace`).
- `tests/test_multi.py:261-289`: expects `missing_router` branch stop with `search_roots == ["static"]` when `static/ROUTER.md` is deleted — note `static/script.js` still exists on disk (`tests/test_multi.py:203-206,271-272`).
- `tests/test_multi.py:251-258`: `test_strategy_cannot_invent_entries` guards against strategies returning non-supplied entries.
- `tests/test_multi.py:303-305`: `test_exact_budget_completes` assumes exact node count `5`.
- `tests/test_codex_hook.py:245`: checks `hook.routing_context` with `"missing_router"`.

### 8. Repo law
- `CONTRIBUTING.md:1`: any change that adds, moves, renames or deletes files, or changes what a file is for, must update the affected `ROUTER.md` in the same pull request.

## Not inspected
- External Flask repository and its task file / `ROUTER.md` layout (not in this worktree).
- Test execution results (`pytest` was not run).
- `src/repo_router/refresh.py`, `src/repo_router/install_hooks.py`, and machine-level Codex/Claude configs.
- `tests/test_parser.py`, `tests/test_router.py`, `tests/test_bootstrap.py`, `tests/test_staleness.py`, `tests/test_refresh.py`, `tests/test_install_hooks.py`, `tests/test_api_key.py`, `tests/test_laya.py`, and full contents of `tests/test_hook_wheelchair.py` / `tests/test_benchmark.py` (only grep'd `test_benchmark.py` for scoring/assertion names).
- OpenRouter server-side payload-size limits or latency scaling with many `noul` questions.
