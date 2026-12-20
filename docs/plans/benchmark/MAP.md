# Benchmark plan map

Checked against `origin/main` at `daa63af3e6a89f9d7ef0eae84e058861a310eaa8`.

Routing starts at `git-gps route`: keyword is the default for one path, while multi selects Jev and can return several paths (`src/repo_router/cli.py:63-86`). Traversal reads and parses each reached ROUTER.md and calls the chosen strategy once per router in single mode, or once per visited router in multi mode (`src/repo_router/engine.py:61-83,141-181`). Jev single routing therefore makes one OpenRouter request per depth; Jev multi batches entry relevance questions into one request per visited router (`src/repo_router/jev.py:71-103,143-173`).

The most actionable measurements are elapsed route time (separating local traversal from hosted calls), optional OpenRouter `usage` values, and path quality against task-to-file labels. Response usage/model are already available through strategy metadata, but `--trace` prints only route choices and optional probabilities and JSON output contains only status/paths/search roots (`src/repo_router/jev.py:126-134,179-189`; `src/repo_router/cli.py:155-179`). Fixtures mock hosted responses and test known selections, but do not constitute an independently labeled corpus (`tests/conftest.py:8-20`; `tests/test_multi.py:15-45`). Hook callers additionally have a 25 second subprocess timeout and hard-coded multi-route limits (`src/repo_router/hook.py:395-408`).

See [routing and benchmark map](../../maps/benchmark-routing.md) for line-level flow, constraints and files not inspected.
