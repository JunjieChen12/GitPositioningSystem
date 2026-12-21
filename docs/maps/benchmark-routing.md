# Routing and benchmark map

Checked commit: `09238d0f63f374b13cb5a1a541a05acd7e08c9e4`
Files: `src/repo_router/cli.py`, `src/repo_router/engine.py`, `src/repo_router/router.py`, `src/repo_router/parser.py`, `src/repo_router/decision.py`, `src/repo_router/jev.py`, `src/repo_router/laya.py`, `src/repo_router/hook.py`, `src/repo_router/benchmark.py`, `tests/conftest.py`, `tests/test_jev.py`, `tests/test_cli.py`, `tests/test_multi.py`, `tests/test_benchmark.py`, `pyproject.toml`

`git-gps route` defaults to keyword single-route selection, or Jev when `--multi` is supplied; multi mode requires Jev (`cli.py:63-98`). The engine reads the root `ROUTER.md`, parses listed directories/files, calls the strategy at each visited router and resolves selected entries under the repository (`engine.py:61-91,159-212`). Multi mode explores selected branches breadth-first, with per-router top-k/threshold and depth/node limits (`engine.py:141-233`).

```text
CLI route -> read/parse ROUTER.md -> strategy decision -> resolve selected entry
  single route -> nested router -> repeat -> found file or terminal status
  multi route -> selected branches -> breadth-first traversal -> files and fallback roots
```

Jev sends an OpenRouter Decisions POST to `https://openrouter.ai/api/alpha/decisions` using model `typesafe/jev-1.13` by default, configurable through `JEV_BASE_URL` and `JEV_MODEL`; its timeout defaults to 60 seconds (`jev.py:16-18,58-66,197-240`). Single mode sends one `choice` question per router level; multi mode batches independent `noul` relevance questions for that router into one request (`jev.py:71-142,143-195`). The response may include `model`, `usage`, confidence and probability fields; decision metadata preserves usage/model for the engine trace (`jev.py:126-135,179-189`). Laya is another single-choice HTTP strategy with a configurable local endpoint and 60 second timeout; its answer metadata has no usage field (`laya.py:14-16,34-50,51-130`). Keyword mode makes no HTTP request (`decision.py:58-73`).

CLI `--trace` prints each selected router path and, in multi mode, probability when available; JSON output suppresses trace and emits `status`, `relevant_paths` and `search_roots` only (`cli.py:72-77,167-195`). Trace data can include strategy metadata including Jev usage, but the CLI does not print it (`engine.py:75-83,181-205`). The prompt hook runs `git-gps route . <prompt> --strategy jev --multi --top-k 4 --threshold 0.5 --json` with a 25 second subprocess timeout and turns returned paths into prompt context (`hook.py:395-405`). In Wheelchair sessions it skips prompts without a root router and disables refresh (`hook.py:347-354,377-394`).

`git-gps bench` (`cli.py:79-91`, `benchmark.py:255-307`) runs task files across `keyword`, `jev`, and `jev-multi` (the multi mode mirrors the hook flags: `top_k=4, threshold=0.5, max_nodes=20`, `benchmark.py:156-168`). `RecordingStrategy` wraps the strategy to time each invocation, capture `usage` from `decision_metadata()`, and retry temporary Jev failures once with a 1-second wait (`benchmark.py:22-77`). Scoring sets `file_hit` when any returned file path is in `expected`, `area_hit` when `file_hit` or any path/search root (excluding root `.`) is an ancestor of an `expected` file, `precision` as hits divided by returned paths for `jev-multi`, and `hook_timeout` when `jev-multi` exceeds 25 seconds (`benchmark.py:133-137,174,179`). `--out` writes version-1 JSON with `routers_sha256` (hashing `ROUTER.md` files only, `benchmark.py:89-95`), `--repeat` runs multiple passes, and `--compare` prints metric deltas (`benchmark.py:246-252,289-306`).

Tests block network by default and require explicit `urlopen` mocks for Jev/Laya (`tests/conftest.py:8-20`). Jev tests inspect request payload/model, environment overrides, errors and preservation of mock usage (`tests/test_jev.py:33-215`); multi-route fixtures supply mock model and usage, then exercise score ranking, trace and CLI behavior (`tests/test_multi.py:15-454`). Benchmark tests verify validation, scoring, usage accounting, retries, repeats, and comparison (`tests/test_benchmark.py`).

Not inspected: OpenRouter billing semantics, Jev service-side timing/token accounting, production `ROUTER.md` quality, external benchmark corpora (including Flask), or `pyproject.toml` changes (diff not checked for `pyproject.toml`).
