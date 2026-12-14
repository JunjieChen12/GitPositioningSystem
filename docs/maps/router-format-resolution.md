# Router format and resolution map

Checked commit: `562f4a60b1b1048a9142f46e7349a4221c8a75de`
Files: `src/repo_router/parser.py`, `src/repo_router/router.py`, `src/repo_router/engine.py`, `src/repo_router/route_ids.py`

The parser reads `## Purpose`, `## Directories`, and `## Important Files`; nonempty supported-section lines must be `- path — description`, while missing sections are empty and other sections ignored (`parser.py:30-63`). Root loading requires a directory and a regular root `ROUTER.md`, read as UTF-8 (`router.py:10-23`). The engine selects only listed entries, resolves each against the directory of the router that listed it, and rejects a resolved target escaping the repository (`engine.py:71-91,176-208`).

```text
root ROUTER.md -> parse entries -> select listed path
  file -> existing file: found; absent: missing_target
  directory -> existing directory + nested ROUTER.md: parse there
             -> absent directory: missing_target
             -> absent nested ROUTER.md: missing_router
```

Single routing returns immediately on a missing listed file as `MISSING_TARGET` (`engine.py:94-106`); a chosen directory without a nested router returns `MISSING_ROUTER`, and a missing target directory is not separately checked in the single path before looking for its router (`:108-119`). Multi-routing distinguishes nonexistent directory (`MISSING_TARGET`) from existing directory without router (`MISSING_ROUTER`), retaining fallback search roots (`:210-225`). These statuses are concrete stale-router signals. New unlisted files/directories are invisible to resolution because decisions are made only from parsed entries (`:73-74,179-185`); finding them requires comparing router entries with repository contents. Nested router discovery occurs only by following a listed directory (`:113-121,221-225`), not by independently scanning the tree.

Multi-routing IDs are lowercased paths with non-alphanumerics mapped to underscores, leading digits prefixed, and collisions deterministically suffixed (`route_ids.py:9-35`).

Tests: parser syntax and malformed lines are in `tests/test_parser.py:14-70`; root read failures in `tests/test_router.py:10-35`; missing targets, nested routers, cycles and traversal are exercised in `tests/test_engine.py` and `tests/test_multi.py` (see `tests/test_multi.py:261-289,322-325`).

Not inspected: decision strategy ranking internals except semantic ID generation.
